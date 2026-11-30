"""Scientific validation of the SDOF / response-spectrum engine.

Run from the ``spectrum_app`` folder:

    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import math
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rs_analyzer.core.engine import (  # noqa: E402
    G,
    AnalysisSettings,
    MotionData,
    newmark_beta,
    response_spectrum,
    run_analysis,
)
from rs_analyzer.core.export import (  # noqa: E402
    export_csv,
    export_excel,
    export_report_html,
)
from rs_analyzer.core.motion import (  # noqa: E402
    format_acc_text,
    parse_acc_text,
    read_csv_motion,
    synthetic_motion,
)


def _rk4_peak(acc, dt, period, zeta, substeps=20):
    """Independent RK4 solution (linear load interpolation) for one SDOF."""
    w = 2.0 * math.pi / period
    c = 2.0 * zeta * w
    k = w * w
    n = len(acc)
    h = dt / substeps

    def load(t):
        i = int(t / dt)
        if i >= n - 1:
            return float(acc[-1])
        frac = (t - i * dt) / dt
        return float(acc[i] * (1.0 - frac) + acc[i + 1] * frac)

    def deriv(t, y):
        u, v = y
        return np.array([v, -load(t) - c * v - k * u])

    y = np.array([0.0, 0.0])
    t = 0.0
    peak = 0.0
    for _ in range((n - 1) * substeps):
        k1 = deriv(t, y)
        k2 = deriv(t + h / 2.0, y + h * k1 / 2.0)
        k3 = deriv(t + h / 2.0, y + h * k2 / 2.0)
        k4 = deriv(t + h, y + h * k3)
        y = y + h * (k1 + 2.0 * k2 + 2.0 * k3 + k4) / 6.0
        t += h
        peak = max(peak, abs(float(y[0])))
    return peak


class FreeVibrationTest(unittest.TestCase):
    """Compare against the closed-form free-vibration solution."""

    def test_undamped_free_vibration(self):
        period = 1.0
        dt = 0.0005
        n = int(4.0 / dt) + 1
        response = newmark_beta(np.zeros(n), dt, period, 0.0, u0=1.0, v0=0.0)

        w = 2.0 * math.pi / period
        exact = np.cos(w * response.time)
        error = np.max(np.abs(response.u - exact))
        self.assertLess(error, 0.005, msg=f"max |u - cos(wt)| = {error:.4g}")

    def test_damped_free_vibration(self):
        period = 1.2
        zeta = 0.05
        dt = 0.0005
        n = int(5.0 / dt) + 1
        response = newmark_beta(np.zeros(n), dt, period, zeta, u0=1.0, v0=0.0)

        w = 2.0 * math.pi / period
        wd = w * math.sqrt(1.0 - zeta**2)
        t = response.time
        exact = np.exp(-zeta * w * t) * (
            np.cos(wd * t) + zeta / math.sqrt(1.0 - zeta**2) * np.sin(wd * t)
        )
        error = np.max(np.abs(response.u - exact)) / np.max(np.abs(exact))
        self.assertLess(error, 0.01, msg=f"relative error = {error:.4g}")

    def test_initial_acceleration_is_consistent(self):
        dt = 0.01
        acc = np.full(50, 0.0)
        response = newmark_beta(acc, dt, 1.0, 0.0, u0=0.2, v0=0.0)
        w = 2.0 * math.pi
        self.assertAlmostEqual(float(response.a_rel[0]), -w * w * 0.2, places=8)


class AnalyticSpectrumTest(unittest.TestCase):
    """Ground acceleration step has a closed-form response spectrum."""

    def test_step_acceleration_gives_psa_of_twice_the_step(self):
        step = 1.0                       # m/s^2
        dt = 0.002
        n = int(10.0 / dt) + 1
        ag = np.full(n, step)

        for period in (0.5, 1.0, 2.0):
            spectrum = response_spectrum(ag, dt, [period], 0.0)
            expected = 2.0 * step        # PSA of an undamped step response
            self.assertAlmostEqual(
                float(spectrum.psa[0]) / expected,
                1.0,
                delta=0.01,
                msg=f"T={period}: PSA={spectrum.psa[0]:.5f}, expected {expected:.5f}",
            )


class SpectrumRelationsTest(unittest.TestCase):
    def test_pseudo_spectral_relations(self):
        motion = synthetic_motion(duration=5.0, dt=0.01, seed=11)
        periods = np.linspace(0.05, 2.0, 25)
        spectrum = response_spectrum(motion.acc_ms2(), motion.dt, periods, 0.05)
        w = 2.0 * np.pi / periods
        np.testing.assert_allclose(spectrum.psv, w * spectrum.sd, rtol=1e-12)
        np.testing.assert_allclose(spectrum.psa, w * w * spectrum.sd, rtol=1e-12)
        np.testing.assert_allclose(spectrum.psa_g, spectrum.psa / G, rtol=1e-12)
        self.assertTrue(np.all(spectrum.sd >= 0.0))

    def test_short_period_psa_tends_to_pga(self):
        motion = synthetic_motion(duration=4.0, dt=0.0005, seed=5)
        spectrum = response_spectrum(motion.acc_ms2(), motion.dt, [0.02], 0.0)
        ratio = float(spectrum.psa[0]) / (motion.pga_g * G)
        self.assertAlmostEqual(ratio, 1.0, delta=0.05, msg=f"PSA/PGA = {ratio:.4f}")


class ReferenceSolverTest(unittest.TestCase):
    """Newmark results versus an independent RK4 integrator."""

    def test_matches_rk4_reference(self):
        motion = synthetic_motion(duration=10.0, dt=0.01, seed=7)
        ag = motion.acc_ms2()
        for period in (0.3, 1.2):
            spectrum = response_spectrum(ag, motion.dt, [period], 0.05)
            reference = _rk4_peak(ag, motion.dt, period, 0.05)
            rel = abs(spectrum.sd[0] - reference) / reference
            self.assertLess(
                rel,
                0.03,
                msg=f"T={period}: Newmark={spectrum.sd[0]:.6g}, RK4={reference:.6g}",
            )


class DampingTest(unittest.TestCase):
    def test_peak_psa_decreases_with_damping(self):
        motion = synthetic_motion(duration=12.0, dt=0.01, seed=23)
        settings = AnalysisSettings(
            dt=motion.dt,
            damping_percent=(0.0, 5.0, 10.0),
            t_min=0.05,
            t_max=2.0,
            n_points=60,
        )
        result = run_analysis(motion, settings)
        peaks = [p.max_psa_g for p in result.peaks()]
        self.assertEqual(len(peaks), 3)
        self.assertGreater(peaks[0], peaks[1])
        self.assertGreater(peaks[0], peaks[2])


class AnalysisTest(unittest.TestCase):
    def test_multi_damping_result_shape(self):
        motion = synthetic_motion(duration=4.0, dt=0.02, seed=3)
        settings = AnalysisSettings(
            dt=motion.dt,
            damping_percent=(5.0, 10.0),
            t_min=0.1,
            t_max=1.0,
            n_points=10,
            spacing="log",
        )
        result = run_analysis(motion, settings)
        self.assertEqual(len(result.spectra), 2)
        self.assertEqual(result.total_points(), 20)
        self.assertEqual(len(result.rows()), 20)
        self.assertGreater(result.elapsed, 0.0)
        self.assertAlmostEqual(result.metrics["pga_g"], motion.pga_g, places=9)
        self.assertGreater(result.metrics["arias"], 0.0)
        periods = result.spectra[0].periods
        self.assertAlmostEqual(float(periods[0]), 0.1, places=9)
        self.assertAlmostEqual(float(periods[-1]), 1.0, places=9)

    def test_motion_validation(self):
        with self.assertRaises(ValueError):
            MotionData(acc_g=[0.1, 0.2], dt=0.01)
        with self.assertRaises(ValueError):
            MotionData(acc_g=[0.1, np.nan, 0.2], dt=0.01)
        with self.assertRaises(ValueError):
            MotionData(acc_g=[0.1, 0.2, 0.3], dt=0.0)


class SettingsTest(unittest.TestCase):
    def test_invalid_settings_raise(self):
        with self.assertRaises(ValueError):
            AnalysisSettings(dt=0.01, t_min=1.0, t_max=0.5).validate()
        with self.assertRaises(ValueError):
            AnalysisSettings(dt=0.01, damping_percent=()).validate()
        with self.assertRaises(ValueError):
            AnalysisSettings(dt=0.0).validate()
        with self.assertRaises(ValueError):
            AnalysisSettings(dt=0.01, n_points=2).validate()

    def test_small_period_warning(self):
        warnings = AnalysisSettings(dt=0.02, t_min=0.05).validate()
        self.assertTrue(any("گام زمانی" in w for w in warnings))


class MotionParsingTest(unittest.TestCase):
    def test_persian_digits_and_text_parsing(self):
        acc = parse_acc_text("0.1\n۰.۲\n\n# comment\n0.3 0.4\n")
        np.testing.assert_allclose(acc, [0.1, 0.2, 0.3, 0.4])

    def test_bad_line_reports_line_number(self):
        with self.assertRaises(ValueError) as ctx:
            parse_acc_text("0.1\nabc\n0.3")
        self.assertIn("2", str(ctx.exception))

    def test_format_roundtrip(self):
        values = np.array([0.0, 0.015, -0.034, 0.5])
        parsed = parse_acc_text(format_acc_text(values))
        np.testing.assert_allclose(parsed, values, atol=1e-6)


class CsvReadingTest(unittest.TestCase):
    def test_two_column_with_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rec.csv"
            path.write_text("time,acc\n0.00,0.000\n0.01,0.015\n0.02,0.020\n", encoding="utf-8")
            motion = read_csv_motion(path)
        self.assertEqual(motion.n, 3)
        self.assertAlmostEqual(motion.dt, 0.01, places=6)
        np.testing.assert_allclose(motion.acc_g, [0.0, 0.015, 0.02])

    def test_single_column_uses_default_dt(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "acc.txt"
            path.write_text("0.0\n0.1\n-0.1\n0.05\n", encoding="utf-8")
            motion = read_csv_motion(path, default_dt=0.005)
        self.assertEqual(motion.n, 4)
        self.assertAlmostEqual(motion.dt, 0.005)

    def test_single_column_without_dt_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "acc.txt"
            path.write_text("0.0\n0.1\n-0.1\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                read_csv_motion(path)

    def test_non_uniform_time_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.csv"
            path.write_text("t,a\n0.0,0.0\n0.01,0.1\n0.03,0.2\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                read_csv_motion(path)


class ExportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        motion = synthetic_motion(duration=3.0, dt=0.02, seed=3)
        settings = AnalysisSettings(
            dt=motion.dt,
            damping_percent=(5.0,),
            t_min=0.05,
            t_max=1.0,
            n_points=6,
        )
        cls.result = run_analysis(motion, settings)

    def test_csv_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = export_csv(self.result, Path(tmp) / "results.csv")
            text = path.read_text(encoding="utf-8")
        self.assertIn("T_s", text.splitlines()[0])
        self.assertEqual(len(text.strip().splitlines()), 7)  # header + 6 rows

    def test_excel_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = export_excel(self.result, Path(tmp) / "results.xlsx")
            self.assertTrue(path.exists())
            self.assertGreater(path.stat().st_size, 4000)

    def test_html_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = export_report_html(self.result, Path(tmp) / "report.html", {})
            html = path.read_text(encoding="utf-8")
        self.assertIn("گزارش تحلیل طیف پاسخ", html)
        self.assertIn("Newmark", html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
