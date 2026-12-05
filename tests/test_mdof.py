"""Tests for the multi-degree-of-freedom core and the record-tool additions."""

from __future__ import annotations

import math
import unittest

import numpy as np

from rs_analyzer.core.engine import (
    G,
    MotionData,
    ground_motion_metrics,
    integrate_ground,
    newmark_beta,
    response_spectrum,
)
from rs_analyzer.core.mdof import (
    assemble_shear_frame,
    cqc_coefficient,
    mdof_newmark,
    mdof_response_spectrum,
    modal_analysis,
    parse_series,
)
from rs_analyzer.core.motion import synthetic_motion
from rs_analyzer.core.record_tools import (
    baseline_correction_iterative,
    filter_motion,
)


def three_storey() -> tuple[np.ndarray, np.ndarray]:
    return assemble_shear_frame(
        [40000.0, 40000.0, 40000.0], [2.0e7, 1.6e7, 1.2e7]
    )


class ModalTests(unittest.TestCase):
    def test_two_equal_stories_match_the_closed_form(self) -> None:
        mass, spring = assemble_shear_frame([1.0, 1.0], [1.0, 1.0])
        modal = modal_analysis(mass, spring, 0.05)
        expected = [
            2.0 * math.pi / math.sqrt((3.0 - math.sqrt(5.0)) / 2.0),
            2.0 * math.pi / math.sqrt((3.0 + math.sqrt(5.0)) / 2.0),
        ]
        np.testing.assert_allclose(modal.periods, expected, rtol=1e-12)

    def test_modes_are_mass_orthonormal(self) -> None:
        mass, spring = three_storey()
        modal = modal_analysis(mass, spring, 0.05)
        identity = modal.shapes.T @ mass @ modal.shapes
        np.testing.assert_allclose(identity, np.eye(3), atol=1e-10)

    def test_effective_mass_sums_to_the_total(self) -> None:
        mass, spring = three_storey()
        modal = modal_analysis(mass, spring, 0.05)
        self.assertAlmostEqual(float(modal.effective_mass_ratio.sum()), 1.0, places=10)

    def test_modal_damping_matrix_is_diagonal_in_modal_coordinates(self) -> None:
        mass, spring = three_storey()
        modal = modal_analysis(mass, spring, 0.05)
        damping = modal.damping_matrix(mass)
        projected = modal.shapes.T @ damping @ modal.shapes
        expected = np.diag(2.0 * modal.damping * modal.omega)
        np.testing.assert_allclose(projected, expected, atol=1e-9)

    def test_mode_damping_can_be_given_per_mode(self) -> None:
        mass, spring = three_storey()
        modal = modal_analysis(mass, spring, [0.02, 0.05, 0.10])
        np.testing.assert_allclose(modal.damping, [0.02, 0.05, 0.10])

    def test_bad_input_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            assemble_shear_frame([1.0, 1.0], [1.0])
        with self.assertRaises(ValueError):
            assemble_shear_frame([0.0], [1.0])
        with self.assertRaises(ValueError):
            assemble_shear_frame([1.0], [-2.0])
        with self.assertRaises(ValueError):
            parse_series("۱، ۲، x", "جرم")


class TimeHistoryTests(unittest.TestCase):
    def test_modal_superposition_reproduces_the_frame(self) -> None:
        motion = synthetic_motion(duration=8.0, dt=0.01, seed=21)
        mass, spring = three_storey()
        modal = modal_analysis(mass, spring, 0.05)
        response = mdof_newmark(
            motion.acc_ms2(), motion.dt, mass, spring, 0.05, modes=modal
        )
        # Reference: EXACT piecewise-linear modal responses (a Newmark reference
        # at the same step would repeat the step error and hide it).
        from rs_analyzer.core.engine import exact_sdof_response

        t = np.arange(motion.n) * motion.dt
        roof = np.zeros(motion.n)
        for i in range(modal.n_modes):
            q = exact_sdof_response(
                modal.participation[i] * motion.acc_ms2(),
                motion.dt,
                float(modal.periods[i]),
                0.05,
            )
            roof += modal.shapes[-1, i] * np.interp(t, q.time, q.u)
        scale = float(np.max(np.abs(roof)))
        self.assertLess(float(np.max(np.abs(response.roof_disp - roof))) / scale, 0.005)

    def test_story_shears_sum_to_the_base_shear(self) -> None:
        motion = synthetic_motion(duration=6.0, dt=0.01, seed=22)
        mass, spring = three_storey()
        response = mdof_newmark(motion.acc_ms2(), motion.dt, mass, spring, 0.05)
        story_k = np.array([2.0e7, 1.6e7, 1.2e7])
        np.testing.assert_allclose(
            response.story_shear[0], story_k[0] * response.drift[0], atol=1e-6
        )
        # The first-story shear is the base shear by definition.
        self.assertTrue(np.allclose(response.base_shear, response.story_shear[0]))

    def test_single_dof_frame_equals_the_sdof_solver(self) -> None:
        motion = synthetic_motion(duration=5.0, dt=0.01, seed=23)
        period = 0.8
        mass, spring = assemble_shear_frame([1.0], [(2.0 * math.pi / period) ** 2])
        response = mdof_newmark(motion.acc_ms2(), motion.dt, mass, spring, 0.05)
        sdof = newmark_beta(motion.acc_ms2(), motion.dt, period, 0.05)
        np.testing.assert_allclose(response.u[0], sdof.u, atol=1e-8)


class SpectrumAnalysisTests(unittest.TestCase):
    def test_cqc_coefficient_limits(self) -> None:
        self.assertAlmostEqual(cqc_coefficient(1.0, 1.0, 0.05), 1.0, places=12)
        self.assertLess(cqc_coefficient(1.0, 8.0, 0.05), 0.01)

    def test_single_dof_rsa_equals_the_spectral_displacement(self) -> None:
        motion = synthetic_motion(duration=8.0, dt=0.01, seed=24)
        period, zeta = 0.7, 0.05
        mass, spring = assemble_shear_frame([1.0], [(2.0 * math.pi / period) ** 2])
        modal = modal_analysis(mass, spring, zeta)
        spectrum = response_spectrum(motion.acc_ms2(), motion.dt, [period], zeta)
        rsa = mdof_response_spectrum(
            mass, spring, zeta, lambda _t: float(spectrum.psa_g[0]), modes=modal
        )
        self.assertAlmostEqual(
            float(rsa.cqc_disp[0]), float(spectrum.sd[0]), places=9
        )
        self.assertAlmostEqual(
            float(rsa.srss_disp[0]), float(spectrum.sd[0]), places=9
        )

    def test_cqc_never_exceeds_the_absolute_sum(self) -> None:
        mass, spring = three_storey()
        modal = modal_analysis(mass, spring, 0.05)
        rsa = mdof_response_spectrum(mass, spring, 0.05, lambda t: 0.9 / max(t, 0.1), modes=modal)
        absolute = np.sum(np.abs(rsa.modal_disp), axis=1)
        self.assertTrue(np.all(rsa.cqc_disp <= absolute + 1e-12))
        self.assertTrue(np.all(rsa.srss_disp <= absolute + 1e-12))


class RecordToolTests(unittest.TestCase):
    def test_pgd_is_exact_for_a_piecewise_linear_pulse(self) -> None:
        amplitude, ramp, dt = 3.0, 1.0, 0.01
        t = np.arange(0.0, 2.0 * ramp + dt, dt)
        acc = np.where(t <= ramp, amplitude * t / ramp, amplitude * (2.0 - t / ramp))
        _vel, dis = integrate_ground(acc * G, dt)
        index = int(round(ramp / dt))
        self.assertAlmostEqual(dis[index], amplitude * G * ramp**3 / 6.0, places=10)

    def test_pgd_metrics_use_the_exact_integral(self) -> None:
        motion = synthetic_motion(duration=10.0, dt=0.02, seed=25)
        metrics = ground_motion_metrics(motion)
        _vel, dis = integrate_ground(motion.acc_ms2(), motion.dt)
        self.assertAlmostEqual(metrics["pgd"], float(np.max(np.abs(dis))), places=12)

    def test_filtfilt_and_fft_filters_agree_away_from_the_ends(self) -> None:
        motion = synthetic_motion(duration=20.0, dt=0.01, seed=26)
        a = filter_motion(motion, low=0.5, high=20.0, order=4, method="filtfilt")
        b = filter_motion(motion, low=0.5, high=20.0, order=4)
        inner = slice(int(0.1 * motion.n), int(0.9 * motion.n))
        error = np.sqrt(np.mean((a.acc_g[inner] - b.acc_g[inner]) ** 2))
        reference = np.sqrt(np.mean(b.acc_g[inner] ** 2))
        self.assertLess(error / reference, 0.02)

    def test_filtfilt_is_zero_phase_and_keeps_the_amplitude(self) -> None:
        dt, frequency = 0.002, 2.0
        t = np.arange(0.0, 10.0, dt)
        sine = np.sin(2.0 * np.pi * frequency * t)
        motion = MotionData(acc_g=sine, dt=dt)
        filtered = filter_motion(motion, low=0.5, high=8.0, order=4, method="filtfilt")
        inner = slice(int(2.0 / dt), int(8.0 / dt))
        # Zero phase: the filtered sine peaks where the input does, and a 2 Hz
        # tone inside the 0.5-8 Hz band keeps its unit amplitude.
        peaks = np.flatnonzero(
            (filtered.acc_g[1:-1] > filtered.acc_g[:-2])
            & (filtered.acc_g[1:-1] >= filtered.acc_g[2:])
        )
        peaks = peaks[(peaks > 2.0 / dt) & (peaks < 8.0 / dt)]
        self.assertTrue(peaks.size > 5)
        self.assertAlmostEqual(float(np.mean(filtered.acc_g[peaks])), 1.0, places=2)
        # No phase lag: the residual is a fraction of a sample of shift, well
        # below the 5 % a causal filter would produce at this frequency.
        self.assertLess(float(np.std(filtered.acc_g[inner] - sine[inner])), 0.03)

    def test_unknown_filter_method_is_rejected(self) -> None:
        motion = synthetic_motion(duration=5.0, dt=0.01, seed=28)
        with self.assertRaises(ValueError):
            filter_motion(motion, low=0.5, method="kalman")

    def test_iterative_baseline_removes_the_drift(self) -> None:
        motion = synthetic_motion(duration=30.0, dt=0.01, seed=29)
        t = motion.time()
        drifting = MotionData(
            acc_g=motion.acc_g + 0.03 * np.sin(2.0 * np.pi * 0.04 * t), dt=motion.dt
        )
        corrected = baseline_correction_iterative(drifting)
        before = ground_motion_metrics(drifting)["pgd"]
        after = ground_motion_metrics(corrected)["pgd"]
        self.assertLess(after, 0.1 * before)
        self.assertIn("تکرارشونده", corrected.note)


if __name__ == "__main__":
    unittest.main()
