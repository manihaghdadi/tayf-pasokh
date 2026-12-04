"""Tests of the new features: 2800 design spectrum, statistics, component
combination, the bilinear solver and the command line interface.

Every expected number here is computed from the definition it tests: the
table values of the coefficient file, the algebra of the statistics, the
closed form of the hysteresis loop, or the output file the CLI promises.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rs_analyzer.cli import main  # noqa: E402
from rs_analyzer.core.design_spectrum import (  # noqa: E402
    DESIGN_FACTOR,
    build_2800_spectrum,
    combine_spectra,
    design_spectrum_sds_sd1,
    importance_factor,
    load_coefficients,
    spectrum_statistics,
)
from rs_analyzer.core.engine import G, exact_sdof_response, response_spectrum  # noqa: E402
from rs_analyzer.core.motion import synthetic_motion  # noqa: E402
from rs_analyzer.core.nonlinear import bilinear_response  # noqa: E402

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
EL_CENTRO = SAMPLES / "el_centro_1940_ns.csv"


class Standard2800Test(unittest.TestCase):
    def setUp(self) -> None:
        self.coefficients = load_coefficients()

    def test_design_values_follow_the_definition(self) -> None:
        ss, s1, ie = 0.5, 0.25, 1.2
        design = build_2800_spectrum(
            [0.1, 0.5, 2.0], ss, s1, "II", ie, self.coefficients
        )
        fs = np.interp(ss, self.coefficients["soil_tables"]["fs"]["x"],
                       self.coefficients["soil_tables"]["fs"]["rows"]["II"])
        f1 = np.interp(s1, self.coefficients["soil_tables"]["f1"]["x"],
                       self.coefficients["soil_tables"]["f1"]["rows"]["II"])
        # Ie is NOT part of the spectrum (it enters only C = Sa*Ie/Ru and table 6-2)
        self.assertAlmostEqual(design.sds, DESIGN_FACTOR * fs * ss, places=12)
        self.assertAlmostEqual(design.sd1, DESIGN_FACTOR * f1 * s1, places=12)
        self.assertAlmostEqual(design.meta["sds_ie"], design.sds * ie, places=12)
        self.assertAlmostEqual(design.t0, 0.2 * design.sd1 / design.sds, places=12)
        self.assertAlmostEqual(design.ts, design.sd1 / design.sds, places=12)
        self.assertEqual(design.tl, 6.0)

    def test_branches_and_corner_periods(self) -> None:
        # SDS = 0.8, SD1 = 0.5 give T0 = 0.125 s, Ts = 0.625 s and TL = 6 s.
        design = design_spectrum_sds_sd1([0.0, 0.3, 2.0, 6.0, 12.0], 0.8, 0.5)
        self.assertAlmostEqual(design.t0, 0.125, places=12)
        self.assertAlmostEqual(design.ts, 0.625, places=12)
        self.assertAlmostEqual(float(design.sa_g[0]), 0.4 * 0.8, places=12)
        self.assertAlmostEqual(float(design.sa_g[1]), 0.8, places=12)
        self.assertAlmostEqual(float(design.sa_g[2]), design.sd1 / 2.0, places=12)
        self.assertAlmostEqual(float(design.sa_g[3]), design.sd1 / 6.0, places=12)
        self.assertAlmostEqual(float(design.sa_g[4]), design.sd1 * 6.0 / 144.0, places=12)

    def test_importance_groups(self) -> None:
        for group, value in (("1", 1.4), ("2", 1.2), ("3", 1.0), ("4", 0.8)):
            self.assertAlmostEqual(importance_factor(self.coefficients, group), value)

    def test_soil_six_needs_a_site_spectrum(self) -> None:
        with self.assertRaises(ValueError):
            build_2800_spectrum([0.1], 0.5, 0.2, "VI", 1.0, self.coefficients)

    def test_unverified_cells_are_reported_when_listed(self) -> None:
        # the shipped file has been re-extracted and compared with the code text,
        # so nothing is flagged; a user-edited file can still flag cells.
        flagged = dict(self.coefficients, unverified=["f1:IV"])
        design = build_2800_spectrum([0.1], 0.5, 0.25, "IV", 1.0, flagged)
        self.assertEqual(design.meta["unverified"], ["f1"])
        clean = build_2800_spectrum([0.1], 0.5, 0.25, "IV", 1.0, self.coefficients)
        self.assertEqual(clean.meta["unverified"], [])

    def test_site_pga_uses_the_rock_ratio(self) -> None:
        design = build_2800_spectrum(
            [0.1], 0.5, 0.2, "II", 1.0, self.coefficients
        )
        pga = design.meta["pga_site_g"]
        # PGA(rock) = 0.4*0.5 = 0.2 g -> FPGA(II, 0.2) = 1.2 (table 2-3)
        self.assertAlmostEqual(pga, 0.2 * 1.2, places=12)


class StatisticsAndCombinationTest(unittest.TestCase):
    def test_statistics_of_known_curves(self) -> None:
        periods = np.array([0.1, 0.5, 1.0])
        curves = [
            np.array([1.0, 2.0, 4.0]),
            np.array([2.0, 4.0, 8.0]),
            np.array([3.0, 6.0, 16.0]),
        ]
        stats = spectrum_statistics(curves, periods)
        self.assertEqual(stats.count, 3)
        np.testing.assert_allclose(stats.mean, [2.0, 4.0, 28.0 / 3.0])
        np.testing.assert_allclose(stats.median, [2.0, 4.0, 8.0])
        self.assertAlmostEqual(float(stats.p16[2]), float(np.percentile([4.0, 8.0, 16.0], 16)))
        self.assertAlmostEqual(float(stats.p84[2]), float(np.percentile([4.0, 8.0, 16.0], 84)))
        # lognormal spread of [4, 8, 16] is the sample std of ln(.)
        expected = np.std(np.log([4.0, 8.0, 16.0]), ddof=1)
        self.assertAlmostEqual(float(stats.log_sigma[2]), float(expected), places=12)
        self.assertAlmostEqual(float(stats.log_median[2]), 8.0, places=12)

    def test_srss_and_percent_rule(self) -> None:
        a = np.array([3.0, 5.0, 0.0])
        b = np.array([4.0, 12.0, 2.0])
        np.testing.assert_allclose(combine_spectra(a, b, "srss"), [5.0, 13.0, 2.0])
        expected = np.maximum(a + 0.3 * b, b + 0.3 * a)
        np.testing.assert_allclose(combine_spectra(a, b, "percent30"), expected)
        with self.assertRaises(ValueError):
            combine_spectra(a, b, "mean")

    def test_bad_input_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            spectrum_statistics([], [0.1])
        with self.assertRaises(ValueError):
            spectrum_statistics([np.array([1.0])], [0.1, 0.2])


class BilinearTest(unittest.TestCase):
    def setUp(self) -> None:
        self.motion = synthetic_motion(duration=10.0, dt=0.005, seed=5)

    def test_energy_balance_closes(self) -> None:
        response = bilinear_response(
            self.motion.acc_ms2(), self.motion.dt, 0.8, 0.05, 0.01, 0.05
        )
        self.assertLess(response.energy_error, 1e-2)
        self.assertGreater(response.input_energy, 0.0)

    def test_elastic_limit_matches_the_linear_solution(self) -> None:
        period = 0.7
        nonlinear = bilinear_response(
            self.motion.acc_ms2(), self.motion.dt, period, 0.05, 5.0, 0.0
        )
        linear = exact_sdof_response(
            self.motion.acc_ms2(), self.motion.dt, period, 0.05
        )
        expected = float(np.max(np.abs(linear.u)))
        self.assertAlmostEqual(nonlinear.peak_u / expected, 1.0, delta=0.01)
        self.assertFalse(nonlinear.yielded)

    def test_quasi_static_cycle_area(self) -> None:
        period, zeta, uy, alpha = 0.5, 0.05, 0.01, 0.05
        k = (2.0 * np.pi / period) ** 2
        te, dt, cycles = 20.0, 0.01, 6
        t = np.arange(int(round(cycles * te / dt)) + 1) * dt
        amplitude = k * (alpha * 4.0 * uy + (1.0 - alpha) * uy)
        response = bilinear_response(
            amplitude * np.sin(2.0 * np.pi * t / te), dt, period, zeta, uy, alpha
        )
        start = int(round((cycles - 1) * te / dt))
        u = response.u[start:]
        f = response.f_s[start:]
        z = response.z[start:]
        work = float(np.sum(0.5 * (f[:-1] + f[1:]) * np.diff(u)))
        strain = 0.5 * alpha * k * u**2 + 0.5 * (1.0 - alpha) * k * z**2
        hysteretic = work - (float(strain[-1]) - float(strain[0]))
        expected = 4.0 * k * uy * (1.0 - alpha) * (float(np.max(np.abs(u))) - uy)
        self.assertAlmostEqual(hysteretic / expected, 1.0, delta=0.02)


class CommandLineTest(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)

    def tearDown(self) -> None:
        self.folder.cleanup()

    def test_spectrum_batch_writes_a_summary(self) -> None:
        out = self.root / "results"
        code = main(
            ["spectrum", str(EL_CENTRO), "--points", "20", "--zeta", "5,10",
             "--out", str(out)]
        )
        self.assertEqual(code, 0)
        self.assertTrue((out / "el_centro_1940_ns_spectrum.csv").exists())
        summary = out / "summary.csv"
        self.assertTrue(summary.exists())
        lines = summary.read_text(encoding="utf-8").strip().splitlines()
        self.assertEqual(len(lines), 2)  # header + one record (first damping)
        columns = lines[1].split(",")
        self.assertEqual(len(columns), 10)
        self.assertEqual(columns[1], "2688")
        self.assertEqual(columns[4], "5")

    def test_spectrum_reports_an_unreadable_file(self) -> None:
        missing = self.root / "missing.csv"
        code = main(["spectrum", str(missing), "--points", "10", "--out", str(self.root / "o")])
        self.assertEqual(code, 1)

    def test_design_command_writes_the_spectrum(self) -> None:
        target = self.root / "design.csv"
        code = main(
            ["design", "--ss", "0.5", "--s1", "0.25", "--soil", "II",
             "--importance", "3", "--points", "30", "--out", str(target)]
        )
        self.assertEqual(code, 0)
        data = np.loadtxt(target, delimiter=",", skiprows=1)
        self.assertEqual(data.shape[0], 30)
        self.assertGreater(float(np.max(data[:, 1])), 0.0)

    def test_design_rejects_soil_six(self) -> None:
        code = main(
            ["design", "--ss", "0.5", "--s1", "0.2", "--soil", "VI",
             "--out", str(self.root / "d.csv")]
        )
        self.assertEqual(code, 1)

    def test_validate_command_passes(self) -> None:
        self.assertEqual(main(["validate"]), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
