"""Regression tests for the four engine/UI fixes (checked against SciPy)."""
from __future__ import annotations

import math
import re
import sys
import unittest
from pathlib import Path

import numpy as np
from scipy.integrate import solve_ivp

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rs_analyzer.core.duhamel import duhamel_response, pulses  # noqa: E402
from rs_analyzer.core.engine import MotionData, exact_sdof_response, exact_spectrum  # noqa: E402
from rs_analyzer.core.harmonic import solve_base_excitation, solve_harmonic  # noqa: E402
from rs_analyzer.core.record_tools import filter_motion  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def reference_base(m, k, zeta, a0, omega_exc, t, u0=0.0, v0=0.0):
    """u'' + 2 zeta w u' + w^2 u = -a0 sin(Omega t), integrated by DOP853."""
    w = math.sqrt(k / m)

    def rhs(tt, y):
        return [y[1], -a0 * math.sin(omega_exc * tt) - 2 * zeta * w * y[1] - w * w * y[0]]

    sol = solve_ivp(rhs, (t[0], t[-1]), [u0, v0], t_eval=t, method="DOP853", rtol=1e-11, atol=1e-13)
    return sol.y[0]


class BaseExcitationSignTest(unittest.TestCase):
    def test_matches_independent_ode_with_sign(self):
        for zeta, beta in ((0.05, 0.5), (0.05, 1.0), (0.2, 1.7), (0.0, 0.4)):
            m, k, a0 = 2.0, 800.0, 1.5
            w = math.sqrt(k / m)
            res = solve_base_excitation(m, k, zeta, a0, beta * w, n_cycles=8)
            ref = reference_base(m, k, zeta, a0, beta * w, res.time)
            np.testing.assert_allclose(res.u_total, ref, atol=1e-9, rtol=1e-7)

    def test_initial_conditions_keep_their_sign(self):
        m, k, a0, zeta = 1.0, 100.0, 2.0, 0.1
        res = solve_base_excitation(m, k, zeta, a0, 7.0, u0=0.03, v0=-0.2, n_cycles=6)
        ref = reference_base(m, k, zeta, a0, 7.0, res.time, u0=0.03, v0=-0.2)
        self.assertAlmostEqual(float(res.u_total[0]), 0.03, places=12)
        np.testing.assert_allclose(res.u_total, ref, atol=1e-9, rtol=1e-7)

    def test_steady_part_is_consistent(self):
        res = solve_base_excitation(1.0, 100.0, 0.1, 2.0, 7.0, n_cycles=40)
        np.testing.assert_allclose(res.u_total, res.u_steady + res.u_transient, atol=1e-12)
        self.assertLess(abs(res.u_total[-1] - res.u_steady[-1]), 1e-6)

    def test_peak_amplitude_unchanged_and_force_problem_untouched(self):
        a = solve_base_excitation(1.0, 100.0, 0.05, 2.0, 7.0)
        b = solve_harmonic(1.0, 100.0, 0.05, p0=2.0, omega_exc=7.0)
        np.testing.assert_allclose(a.u_total, -b.u_total, atol=1e-14)
        self.assertAlmostEqual(a.peak_u, b.peak_u, places=12)


class ExploreUsesExactTest(unittest.TestCase):
    def test_page_no_longer_uses_raw_dt_newmark(self):
        src = (ROOT / "rs_analyzer/ui/pages/explore_page.py").read_text(encoding="utf-8")
        self.assertNotIn("newmark_beta", src)
        self.assertIsNone(re.search(r"3\.0 \* motion\.dt", src))

    def test_short_period_exact_vs_ode(self):
        dt, period, zeta = 0.02, 0.05, 0.05   # T = 2.5 dt: Newmark at raw dt is not reliable here
        rng = np.random.default_rng(3)
        ag = np.convolve(rng.normal(size=400), np.ones(5) / 5, "same")  # m/s^2
        t = np.arange(ag.size) * dt
        w = 2 * math.pi / period

        def rhs(tt, y):
            a = np.interp(tt, t, ag)
            return [y[1], -a - 2 * zeta * w * y[1] - w * w * y[0]]

        sol = solve_ivp(rhs, (0, t[-1]), [0, 0], t_eval=np.arange(0, t[-1], dt / 40),
                        method="DOP853", rtol=1e-10, atol=1e-13, max_step=dt / 4)
        sd_ref = float(np.max(np.abs(sol.y[0])))
        sd_exact, _, _ = exact_spectrum(ag, dt, [period], zeta)
        self.assertAlmostEqual(float(sd_exact[0]) / sd_ref, 1.0, delta=2e-3)
        resp = exact_sdof_response(ag, dt, period, zeta)
        self.assertAlmostEqual(float(np.max(np.abs(resp.u))) / sd_ref, 1.0, delta=2e-3)


class FilterPaddingTest(unittest.TestCase):
    def test_no_wraparound_from_one_end_to_the_other(self):
        dt = 0.01
        n = 1500
        t = np.arange(n) * dt
        acc = np.where(t < 1.0, np.sin(2 * np.pi * 2.0 * t), 0.0)   # burst at the start
        motion = MotionData(acc_g=acc, dt=dt)
        got = filter_motion(motion, low=0.5, high=None, order=4).acc_g
        # reference: same filter on a record padded by 20 s of zeros on both sides
        big = 2000
        ext = np.zeros(n + 2 * big)
        ext[big : big + n] = acc
        ref = filter_motion(MotionData(acc_g=ext, dt=dt), low=0.5, high=None, order=4).acc_g[big : big + n]
        self.assertLess(float(np.max(np.abs(got - ref))), 0.02)
        # the old periodic behaviour is clearly worse, which the padding removes
        old = np.fft.irfft(
            np.fft.rfft(acc) * __import__("rs_analyzer.core.record_tools", fromlist=["x"]).butterworth_magnitude(
                np.fft.rfftfreq(n, dt), 0.5, None, 4), n=n)
        self.assertGreater(float(np.max(np.abs(old - ref))), 3 * float(np.max(np.abs(got - ref))))

    def test_length_and_zero_phase_preserved(self):
        dt = 0.005
        t = np.arange(4000) * dt
        acc = np.sin(2 * np.pi * 1.0 * t)
        out = filter_motion(MotionData(acc_g=acc, dt=dt), low=0.2, high=10.0).acc_g
        self.assertEqual(out.size, acc.size)
        mid = slice(1000, 3000)
        self.assertLess(float(np.max(np.abs(out[mid] - acc[mid]))), 0.02)


class DuhamelOverflowTest(unittest.TestCase):
    def test_long_record_large_decay_is_finite_and_correct(self):
        m, k, zeta, dt = 1.0, (2 * math.pi) ** 2, 0.5, 0.01   # w = 2 pi, zeta w t > 709 for t > 226 s
        _, p = pulses(2.0, dt, "half_sine", amplitude=1.0)
        force = np.concatenate([p, np.zeros(30000 - p.size)])    # 300 s
        for method in ("trapezoid", "simpson"):
            res = duhamel_response(force, dt, m, k, zeta, method=method)
            self.assertTrue(np.all(np.isfinite(res.u)), method)
            self.assertTrue(res.ab_overflow)
            self.assertTrue(np.all(np.isnan(res.a_integral[-1:])))
            # the exact solver gets a_g = -p/m on the same step
            ref = exact_sdof_response(-force / m, dt, 2 * math.pi / math.sqrt(k / m), zeta).u[:: 1]
            ref_t = exact_sdof_response(-force / m, dt, 1.0, zeta).time
            ref_u = np.interp(res.time, ref_t, ref)
            self.assertLess(float(np.max(np.abs(res.u - ref_u))), 2e-3 * float(np.max(np.abs(ref_u))))
            self.assertLess(abs(float(res.u[-1])), 1e-12)

    def test_normal_record_a_b_still_reconstruct_u(self):
        m, k, zeta, dt = 200.0, 4e5, 0.05, 0.002
        _, p = pulses(1.0, dt, "triangular", amplitude=500.0)
        res = duhamel_response(p, dt, m, k, zeta, method="simpson")
        self.assertFalse(res.ab_overflow)
        w = math.sqrt(k / m)
        wd = w * math.sqrt(1 - zeta**2)
        rebuilt = np.exp(-zeta * w * res.time) * (res.a_integral * np.sin(wd * res.time) - res.b_integral * np.cos(wd * res.time))
        np.testing.assert_allclose(rebuilt, res.u, atol=1e-12, rtol=1e-9)




class FilterMethodsAgreeTest(unittest.TestCase):
    """The FFT path must have the filtfilt gain (|H|^2), also AT the corner."""

    def test_corner_gain_is_half_for_both_methods(self):
        dt, n = 0.01, 6000
        t = np.arange(n) * dt
        tone = MotionData(acc_g=np.sin(2 * np.pi * 0.5 * t), dt=dt)
        mid = slice(2000, 4000)
        for method in ("fft", "filtfilt"):
            out = filter_motion(tone, low=0.5, order=4, method=method).acc_g
            self.assertAlmostEqual(float(np.max(np.abs(out[mid]))), 0.5, delta=0.01, msg=method)

    def test_stopband_slope_matches(self):
        dt, n = 0.01, 6000
        t = np.arange(n) * dt
        tone = MotionData(acc_g=np.sin(2 * np.pi * 0.25 * t), dt=dt)
        a = filter_motion(tone, low=0.5, order=4, method="fft").acc_g[2000:4000]
        b = filter_motion(tone, low=0.5, order=4, method="filtfilt").acc_g[2000:4000]
        np.testing.assert_allclose(a, b, atol=2e-3)


if __name__ == "__main__":
    unittest.main()
