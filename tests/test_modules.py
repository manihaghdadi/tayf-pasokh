"""Tests for the new earthquake modules (record tools, harmonic, Duhamel,
piecewise exact, Fourier, design spectrum).

Every expected value is either a closed-form solution or an independent
numerical integration computed here; no value is copied from a table.
"""

from __future__ import annotations

import math
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rs_analyzer.core.design_spectrum import (  # noqa: E402
    design_spectrum_2800,
    group_by_soil,
    mean_std_spectra,
    normalize_to_pga,
)
from rs_analyzer.core.duhamel import (  # noqa: E402
    duhamel_response,
    pulses,
)
from rs_analyzer.core.engine import (  # noqa: E402
    G,
    MotionData,
    exact_spectrum,
    newmark_beta,
    response_spectrum,
)
from rs_analyzer.core.motion import synthetic_motion  # noqa: E402
from rs_analyzer.core.fourier import (  # noqa: E402
    amplitude_spectrum,
    moving_average,
)
from rs_analyzer.core.harmonic import (  # noqa: E402
    dynamic_factor,
    resonance_peak,
    solve_harmonic,
)
from rs_analyzer.core.piecewise_exact import (  # noqa: E402
    piecewise_linear_response,
    triangular_pulse_response,
)
from rs_analyzer.core.record_tools import (  # noqa: E402
    acceleration_to_g,
    baseline_correction,
    crop_window,
    filter_motion,
    linear_detrend,
    read_at2,
    remove_mean,
    scale_to_pga,
)


def _rk4(mass, stiffness, zeta, load, duration, dt, sub=20, u0=0.0, v0=0.0):
    """Fine RK4 reference for ``m u'' + c u' + k u = load(t)``."""
    w = math.sqrt(stiffness / mass)
    c = 2.0 * zeta * w * mass
    h = dt / sub
    steps = int(round(duration / dt))
    u, v, t = u0, v0, 0.0
    peaks = [abs(u)]

    def deriv(tt, uu, vv):
        return vv, (load(tt) - c * vv - stiffness * uu) / mass

    for _ in range(steps * sub):
        k1u, k1v = deriv(t, u, v)
        k2u, k2v = deriv(t + h / 2, u + h * k1u / 2, v + h * k1v / 2)
        k3u, k3v = deriv(t + h / 2, u + h * k2u / 2, v + h * k2v / 2)
        k4u, k4v = deriv(t + h, u + h * k3u, v + h * k3v)
        u += h * (k1u + 2 * k2u + 2 * k3u + k4u) / 6.0
        v += h * (k1v + 2 * k2v + 2 * k3v + k4v) / 6.0
        t += h
        peaks.append(abs(u))
    return max(peaks)


class RecordToolsTest(unittest.TestCase):
    def test_unit_conversion_is_consistent(self):
        values = np.array([0.0, 0.25, -0.5])
        g = acceleration_to_g(values, "g")
        ms2 = acceleration_to_g(values * G, "m/s2")
        cms2 = acceleration_to_g(values * G * 100.0, "cm/s2")
        np.testing.assert_allclose(g, values)
        np.testing.assert_allclose(ms2, values)
        np.testing.assert_allclose(cms2, values)

    def test_remove_mean_and_detrend(self):
        dt = 0.01
        t = np.arange(1000) * dt
        motion = MotionData(acc_g=0.2 + 0.05 * t + 0.01 * np.sin(2 * np.pi * 3 * t), dt=dt)
        centered = remove_mean(motion)
        self.assertAlmostEqual(float(np.mean(centered.acc_g)), 0.0, places=12)
        detrended = linear_detrend(centered)
        slope = np.polyfit(t, detrended.acc_g, 1)[0]
        self.assertAlmostEqual(float(slope), 0.0, places=6)

    def test_zero_phase_bandpass(self):
        dt = 0.005
        t = np.arange(4000) * dt
        low = 0.1 * np.sin(2 * np.pi * 0.1 * t)
        use = 1.0 * np.sin(2 * np.pi * 1.0 * t)
        high = 0.5 * np.sin(2 * np.pi * 5.0 * t)
        motion = MotionData(acc_g=low + use + high, dt=dt)
        filtered = filter_motion(motion, low=0.5, high=2.0, order=4)
        spectrum = amplitude_spectrum(filtered.acc_g, dt, window="hann")

        def amplitude_at(freq: float) -> float:
            index = int(np.argmin(np.abs(spectrum.freqs_hz - freq)))
            return float(spectrum.amplitude[index])

        self.assertLess(amplitude_at(5.0), 0.05 * 0.5)
        self.assertLess(amplitude_at(0.1), 0.05 * 0.1)
        self.assertGreater(amplitude_at(1.0), 0.9 * 1.0)

    def test_at2_reader_with_glued_numbers(self):
        text = (
            "PEER NGA STRONG MOTION DATABASE RECORD\n"
            "NPTS= 6, DT= .0100 SEC\n"
            "ACCELERATION TIME SERIES IN UNITS OF G\n"
            " -.1234E-01-.5678E-02 0.001000 0.002000\n"
            " 0.003000 0.004000 0.005000\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rec.AT2"
            path.write_text(text, encoding="utf-8")
            motion = read_at2(path)
        self.assertEqual(motion.n, 6)
        self.assertAlmostEqual(motion.dt, 0.01)
        np.testing.assert_allclose(
            motion.acc_g,
            [-0.01234, -0.005678, 0.001, 0.002, 0.003, 0.004],
            atol=1e-12,
        )

    def test_crop_and_scale(self):
        motion = MotionData(acc_g=[0.1, 0.2, -0.3, 0.4, -0.5], dt=0.1)
        cropped = crop_window(motion, 0.1, 0.3)
        self.assertEqual(cropped.n, 3)
        scaled = scale_to_pga(motion, 0.5)
        self.assertAlmostEqual(scaled.pga_g, 0.5, places=12)


class BaselineCorrectionTest(unittest.TestCase):
    def test_removes_a_velocity_drift(self):
        dt = 0.01
        t = np.arange(2000) * dt
        drift = 0.05 + 0.3 * np.sin(2 * np.pi * 2.0 * t)
        motion = MotionData(acc_g=drift, dt=dt, source="drift", note="")
        raw_end = float(np.sum(0.5 * (drift[1:] + drift[:-1]) * dt))
        corrected = baseline_correction(motion, order=1)
        end = float(np.sum(0.5 * (corrected.acc_g[1:] + corrected.acc_g[:-1]) * dt))
        self.assertAlmostEqual(raw_end, 1.0, places=2)
        self.assertLess(abs(end), 0.01)

    def test_preserves_the_peak_and_the_length(self):
        motion = synthetic_motion(duration=10.0, dt=0.01, seed=5)
        corrected = baseline_correction(motion, order=2, correct_displacement=True)
        self.assertEqual(corrected.n, motion.n)
        self.assertAlmostEqual(corrected.pga_g, motion.pga_g, delta=0.02 * motion.pga_g)

    def test_rejects_negative_order(self):
        motion = synthetic_motion(duration=2.0, dt=0.01, seed=3)
        with self.assertRaises(ValueError):
            baseline_correction(motion, order=-1)


class HarmonicTest(unittest.TestCase):
    def test_matches_independent_rk4(self):
        mass, stiffness = 1000.0, 400000.0
        p0, omega = 5000.0, 12.0
        cases = [(0.0, 0.5), (0.05, 0.5), (0.0, 1.0), (0.05, 1.0), (0.0, 2.0), (0.05, 2.0)]
        for zeta, beta in cases:
            w = math.sqrt(stiffness / mass)
            exc = beta * w
            duration = 6.0 * 2 * math.pi / exc
            dt = 0.002
            result = solve_harmonic(mass, stiffness, zeta, p0, exc, duration=duration, dt=dt)
            peak = _rk4(
                mass,
                stiffness,
                zeta,
                lambda tt: p0 * math.sin(exc * tt),
                duration,
                dt,
                sub=10,
            )
            rel = abs(result.peak_u - peak) / peak
            self.assertLess(rel, 1e-3, msg=f"zeta={zeta} beta={beta} rel={rel:.3g}")

    def test_nonzero_initial_conditions(self):
        mass, stiffness, zeta = 500.0, 200000.0, 0.05
        p0, omega = 3000.0, 10.0
        duration, dt = 3.0, 0.001
        result = solve_harmonic(
            mass, stiffness, zeta, p0, omega,
            duration=duration, dt=dt, u0=0.002, v0=-0.03,
        )
        peak = _rk4(
            mass, stiffness, zeta,
            lambda tt: p0 * math.sin(omega * tt),
            duration, dt, sub=10, u0=0.002, v0=-0.03,
        )
        self.assertLess(abs(result.peak_u - peak) / peak, 1e-3)

    def test_steady_state_is_reached(self):
        mass, stiffness, zeta = 1000.0, 160000.0, 0.05
        omega = 0.9 * math.sqrt(stiffness / mass)
        result = solve_harmonic(
            mass, stiffness, zeta, 2000.0, omega,
            duration=120.0 * 2 * math.pi / omega, dt=0.002,
        )
        late = np.abs(result.u_total[result.time > result.time.max() * 0.8])
        self.assertAlmostEqual(float(np.max(late)) / result.amplitude, 1.0, delta=0.01)

    def test_resonance_limit_is_finite_and_linear(self):
        mass, stiffness = 1000.0, 160000.0
        w = math.sqrt(stiffness / mass)
        result = solve_harmonic(mass, stiffness, 0.0, 1000.0, w, n_cycles=8, dt=0.001)
        self.assertTrue(np.all(np.isfinite(result.u_total)))
        self.assertGreater(result.peak_u, 5.0 * result.static_deflection)

    def test_example_27_quasi_static(self):
        mass, stiffness = 200.0, 4000.0 / 0.01  # 4000 N/cm -> 4e5 N/m
        result = solve_harmonic(mass, stiffness, 0.05, 4000.0, 0.5, n_cycles=6, dt=0.001)
        self.assertAlmostEqual(result.omega, 44.72135955, places=5)
        self.assertAlmostEqual(result.beta, 0.011180, places=5)
        self.assertAlmostEqual(result.static_deflection, 0.01, places=9)
        self.assertAlmostEqual(result.dynamic_factor, 1.000, places=3)

    def test_resonance_peak_values(self):
        beta, peak = resonance_peak(0.05)
        self.assertAlmostEqual(beta, math.sqrt(1 - 2 * 0.05**2), places=10)
        self.assertAlmostEqual(peak, 1 / (2 * 0.05 * math.sqrt(1 - 0.05**2)), places=8)
        self.assertAlmostEqual(float(dynamic_factor(1.0, 0.05)), 10.0, places=10)
        self.assertAlmostEqual(float(dynamic_factor(1.0, 0.25)), 2.0, places=10)
        beta2, peak2 = resonance_peak(0.25)
        self.assertAlmostEqual(beta2, math.sqrt(1 - 2 * 0.0625), places=10)
        self.assertAlmostEqual(peak2, 2.06559, places=4)


class DuhamelTest(unittest.TestCase):
    def test_simpson_matches_the_exact_pulse(self):
        """Regression: Simpson used to add the tail interval twice (≈50% high)."""
        mass, stiffness, zeta = 200.0, 400000.0, 0.05
        dt = 0.002
        t = np.arange(int(1.5 / dt) + 1) * dt
        p = np.interp(t, [0.0, 0.6, 1.5], [0.0, 4000.0, 0.0])
        exact = piecewise_linear_response(t, p, mass, stiffness, zeta)
        numeric = duhamel_response(p, dt, mass, stiffness, zeta, method="simpson")
        peak = float(np.max(np.abs(numeric.u)))
        self.assertLess(abs(peak - exact.peak_u) / exact.peak_u, 0.01)


    def test_linear_ramp_against_closed_form(self):
        mass, stiffness, zeta = 1000.0, 400000.0, 0.0
        w = math.sqrt(stiffness / mass)
        p0, td = 5000.0, 1.5
        dt = 0.001
        t = np.arange(int(td / dt) + 1) * dt
        p = p0 * (1.0 - t / td)
        result = duhamel_response(p, dt, mass, stiffness, zeta, method="trapezoid")
        exact = (p0 / stiffness) * (
            1.0 - t / td - np.cos(w * t) + np.sin(w * t) / (w * td)
        )
        error = np.max(np.abs(result.u - exact)) / np.max(np.abs(exact))
        self.assertLess(error, 5e-3, msg=f"relative error {error:.3g}")

    def test_simpson_converges_with_step(self):
        mass, stiffness = 1000.0, 400000.0
        errors = []
        for dt in (0.01, 0.0025):
            t, p = pulses(1.0, dt, kind="half_sine", amplitude=8000.0, t_rise=1.0)
            result = duhamel_response(p, dt, mass, stiffness, 0.05, method="simpson")
            errors.append(result.peak_u)
        self.assertLess(abs(errors[1] - errors[0]) / errors[1], 0.02)
        self.assertAlmostEqual(errors[1], errors[0], delta=0.01 * errors[1])

    def test_slide_18_example_all_methods_agree(self):
        mass = 600000.0
        period, zeta = 0.6, 0.01
        w = 2 * math.pi / period
        stiffness = mass * w * w
        dt = 0.001
        t = np.arange(int(6.0 / dt) + 1) * dt
        p = np.interp(t, [0.0, 1.0, 3.0, 6.0], [0.0, 400000.0, 0.0, 0.0])
        num = duhamel_response(p, dt, mass, stiffness, zeta, method="trapezoid")
        exact = piecewise_linear_response(t, p, mass, stiffness, zeta)
        peak_num = np.max(np.abs(num.u))
        peak_exact = exact.peak_u
        self.assertLess(abs(peak_num - peak_exact) / peak_exact, 0.02)
        self.assertGreater(peak_exact, 0.006)
        self.assertLess(peak_exact, 0.008)


class PiecewiseExactTest(unittest.TestCase):
    def test_step_size_independence(self):
        mass, stiffness, zeta = 1000.0, 400000.0, 0.05
        peaks = []
        for dt in (0.02, 0.002):
            result = triangular_pulse_response(
                mass, stiffness, zeta, 8000.0, 1.0, 2.0, 4.0, dt
            )
            peaks.append(result.peak_u)
        self.assertLess(abs(peaks[0] - peaks[1]) / peaks[1], 0.02)

    def test_matches_rk4(self):
        mass, stiffness, zeta = 500.0, 250000.0, 0.08
        dt = 0.002
        t = np.arange(int(2.0 / dt) + 1) * dt
        p = np.interp(t, [0.0, 0.4, 1.2, 2.0], [0.0, 6000.0, 2000.0, 0.0])
        result = piecewise_linear_response(t, p, mass, stiffness, zeta)
        load = lambda tt: float(np.interp(tt, t, p))  # noqa: E731
        peak = _rk4(mass, stiffness, zeta, load, 2.0, dt, sub=10)
        self.assertLess(abs(result.peak_u - peak) / peak, 1e-3)

    def test_nonuniform_grid(self):
        mass, stiffness, zeta = 800.0, 300000.0, 0.05
        t = np.array([0.0, 0.1, 0.35, 0.5, 1.0, 1.7, 2.0])
        p = np.array([0.0, 2000.0, 5000.0, 3000.0, 0.0, -1000.0, 0.0])
        result = piecewise_linear_response(t, p, mass, stiffness, zeta)
        self.assertEqual(result.u.size, t.size)
        self.assertTrue(np.all(np.isfinite(result.u)))


class FourierTest(unittest.TestCase):
    def test_sine_peak_frequency_and_amplitude(self):
        dt = 0.002
        t = np.arange(5000) * dt
        amplitude, freq = 0.4, 2.0
        result = amplitude_spectrum(
            amplitude * np.sin(2 * np.pi * freq * t), dt, window="rectangular"
        )
        self.assertAlmostEqual(result.dominant_hz, freq, delta=0.02)
        self.assertAlmostEqual(result.dominant_amplitude, amplitude, delta=0.01)

    def test_parseval(self):
        rng = np.random.default_rng(4)
        dt = 0.01
        signal = rng.standard_normal(4096) * 0.3
        result = amplitude_spectrum(signal, dt, window="rectangular")
        mean_square = float(np.mean((signal - signal.mean()) ** 2))
        amp = result.amplitude
        reconstructed = amp[0] ** 2 + amp[-1] ** 2 + np.sum(amp[1:-1] ** 2) / 2.0
        self.assertAlmostEqual(reconstructed / mean_square, 1.0, places=6)

    def test_moving_average(self):
        values = np.array([0.0, 0.0, 3.0, 0.0, 0.0])
        smoothed = moving_average(values, 3)
        self.assertLess(smoothed[2], 3.0)
        self.assertAlmostEqual(float(smoothed.sum()), 3.0, places=9)


class DesignSpectrumTest(unittest.TestCase):
    def test_three_branch_shape(self):
        sds, sd1 = 0.8, 0.5
        periods = np.array([0.0, 0.01, 0.125, 0.625, 1.0, 2.0])
        design = design_spectrum_2800(periods, sds, sd1)
        self.assertAlmostEqual(design.t0, 0.125, places=12)
        self.assertAlmostEqual(design.ts, 0.625, places=12)
        self.assertAlmostEqual(design.sa_g[0], 0.4 * sds, places=12)
        self.assertAlmostEqual(design.sa_g[3], sds, places=12)
        self.assertAlmostEqual(design.sa_g[4], sd1 / 1.0, places=12)
        self.assertAlmostEqual(design.sa_g[5], sd1 / 2.0, places=12)
        self.assertLess(design.sa_g[5], design.sa_g[4])

    def test_mean_and_std(self):
        curve = np.array([0.2, 0.4, 0.3])
        mean, std, mean_plus = mean_std_spectra([curve, curve])
        np.testing.assert_allclose(mean, curve)
        np.testing.assert_allclose(std, np.zeros(3), atol=1e-15)
        np.testing.assert_allclose(mean_plus, curve)

    def test_pga_normalisation_and_soil_warning(self):
        normalised = normalize_to_pga(np.array([0.2, 0.4]), 0.4)
        np.testing.assert_allclose(normalised, [0.5, 1.0])
        groups = group_by_soil([("سخت", np.array([1.0])), ("سخت", np.array([1.1]))])
        self.assertIn("سخت", groups)
        self.assertTrue(groups["سخت"].warning)
        groups["سخت"].curves.append(np.array([1.2]))
        self.assertEqual(groups["سخت"].warning, "")


class ExactSpectrumTest(unittest.TestCase):
    def test_short_period_accuracy_against_fine_newmark(self):
        dt = 0.02
        rng = np.random.default_rng(11)
        n = 1000
        raw = rng.standard_normal(n)
        spectrum = np.fft.rfft(raw)
        freqs = np.fft.rfftfreq(n, dt)
        spectrum *= np.exp(-((freqs - 2.0) ** 2) / (2 * 1.2**2))
        acc = np.fft.irfft(spectrum, n=n)
        acc *= 0.3 / np.max(np.abs(acc))
        periods = [0.04, 0.10, 0.20, 0.50, 1.0]
        sd, _v, _a = exact_spectrum(acc * G, dt, periods, 0.05)
        from rs_analyzer.core.engine import _refine_load

        fine = _refine_load(acc * G, dt, 50)
        for period, value in zip(periods, sd):
            reference = np.max(np.abs(newmark_beta(fine, dt / 50, period, 0.05).u))
            self.assertLess(
                abs(value - reference) / reference,
                0.01,
                msg=f"T={period}: exact={value:.6g}, reference={reference:.6g}",
            )

    def test_spectral_limits(self):
        dt = 0.0005
        t = np.arange(int(6.0 / dt) + 1) * dt
        acc = 0.2 * np.sin(2 * np.pi * 1.0 * t) + 0.1 * np.sin(2 * np.pi * 5.0 * t)
        spectrum = response_spectrum(acc * G, dt, [0.001, 0.02, 4.0], 0.0)
        # a very short oscillator follows the ground: PSA tends to PGA
        self.assertAlmostEqual(float(spectrum.psa_g[0]), 0.3, delta=0.02)
        self.assertAlmostEqual(float(spectrum.psa_g[1]), 0.3, delta=0.03)
        # a 4 s oscillator is driven quasi-statically by the 1 Hz component
        self.assertLess(float(spectrum.psa_g[2]), 0.35)

    def test_broadband_long_period_psa_decays(self):
        from rs_analyzer.core.motion import synthetic_motion

        motion = synthetic_motion(duration=12.0, dt=0.0005, seed=9)
        spectrum = response_spectrum(motion.acc_ms2(), motion.dt, [0.02, 4.0], 0.05)
        ratio = float(spectrum.psa_g[1]) / float(spectrum.psa_g[0])
        self.assertLess(ratio, 0.6, msg=f"PSA(4s)/PSA(0.02s) = {ratio:.3f}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
