"""Envelope (peak-vs-period) of a force table, checked against SciPy."""
from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

import numpy as np
from scipy.integrate import solve_ivp

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rs_analyzer.core.force_spectrum import envelope_spectra, prepare_table  # noqa: E402
from rs_analyzer.core.piecewise_exact import piecewise_linear_response  # noqa: E402


def ode_peaks(t, p, m, period, zeta):
    w = 2 * math.pi / period
    q = p / m
    tt = np.arange(0, t[-1] + 1e-12, 0.0005 * min(1.0, period))

    def rhs(x, y):
        return [y[1], np.interp(x, t, q) - 2 * zeta * w * y[1] - w * w * y[0]]

    sol = solve_ivp(rhs, (0, t[-1]), [0, 0], t_eval=tt, method="DOP853",
                    rtol=1e-10, atol=1e-14, max_step=0.02 * period)
    u, v = sol.y
    return (np.max(np.abs(u)), np.max(np.abs(v)),
            np.max(np.abs(2 * zeta * w * v + w * w * u)))


class PrepareTableTest(unittest.TestCase):
    def test_table_not_starting_at_zero_gets_a_zero_start(self):
        t, p, dt, note = prepare_table([0.02, 0.04, 0.06], [20, 40, 120])
        np.testing.assert_allclose(t, [0, 0.02, 0.04, 0.06])
        np.testing.assert_allclose(p, [0, 20, 40, 120])
        self.assertAlmostEqual(dt, 0.02)
        self.assertTrue(note)

    def test_table_from_zero_is_untouched(self):
        t, p, dt, note = prepare_table([0, 0.01, 0.02], [0, 10, -15])
        np.testing.assert_allclose(t, [0, 0.01, 0.02])
        self.assertEqual(note, "")

    def test_bad_tables(self):
        with self.assertRaises(ValueError):
            prepare_table([0, 0.02, 0.05], [1, 2, 3])        # not equally spaced
        with self.assertRaises(ValueError):
            prepare_table([0, 0.02, 0.02], [1, 2, 3])        # not increasing
        with self.assertRaises(ValueError):
            prepare_table([0.03, 0.05, 0.07], [1, 2, 3])     # 0.03 is not a multiple of 0.02


class EnvelopeTest(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(5)
        self.t = np.arange(0, 6.0 + 1e-9, 0.02)
        self.p = 10 * np.convolve(rng.normal(size=self.t.size), np.ones(6) / 6, "same")  # +/- values
        self.m = 250.0

    def test_against_independent_ode(self):
        periods = [0.1, 0.35, 1.0, 2.5]
        zetas = [0.02, 0.05, 0.2]
        env = envelope_spectra(self.t, self.p, self.m, zetas, periods, tail=0)
        for i, T in enumerate(periods):
            for j, z in enumerate(zetas):
                ref = ode_peaks(self.t, self.p, self.m, T, z)
                self.assertAlmostEqual(env.sd[i, j] / ref[0], 1.0, delta=2e-3, msg=f"Sd T={T} z={z}")
                self.assertAlmostEqual(env.sv[i, j] / ref[1], 1.0, delta=2e-3, msg=f"Sv T={T} z={z}")
                self.assertAlmostEqual(env.sa[i, j] / ref[2], 1.0, delta=2e-3, msg=f"Sa T={T} z={z}")

    def test_matches_step_by_step_solution_at_the_nodes(self):
        # one period: peak of the exact step-by-step history on a refined table
        T, z = 0.8, 0.05
        fine_t = np.linspace(self.t[0], self.t[-1], 40 * (self.t.size - 1) + 1)
        fine_p = np.interp(fine_t, self.t, self.p)
        k = self.m * (2 * math.pi / T) ** 2
        ref = piecewise_linear_response(fine_t, fine_p, self.m, k, z).peak_u
        got = envelope_spectra(self.t, self.p, self.m, [z], [T], tail=0).sd[0, 0]
        self.assertAlmostEqual(got / ref, 1.0, delta=1e-4)

    def test_mass_cancels_and_sign_does_not_matter(self):
        a = envelope_spectra(self.t, self.p, 1.0, [0.05], [0.5, 1.0])
        b = envelope_spectra(self.t, -self.p * 7.0, 7.0, [0.05], [0.5, 1.0])
        np.testing.assert_allclose(a.sd, b.sd, rtol=1e-9)

    def test_more_damping_lowers_the_envelope(self):
        env = envelope_spectra(self.t, self.p, self.m, [0.02, 0.05, 0.1], np.linspace(0.1, 3, 25))
        self.assertTrue(np.all(env.sd[:, 0] >= env.sd[:, 1] - 1e-12))
        self.assertTrue(np.all(env.sd[:, 1] >= env.sd[:, 2] - 1e-12))

    def test_free_vibration_after_a_record_that_ends_at_zero(self):
        t, p = [0, 0.02, 0.04, 0.06, 0.08], [0, 20, 40, 20, 0]
        inside = envelope_spectra(t, p, 1000.0, [0.05], [1.0]).sd[0, 0]       # default tail = 0
        full = envelope_spectra(t, p, 1000.0, [0.05], [1.0], tail=1.0).sd[0, 0]
        self.assertGreater(full, 1.5 * inside)       # the peak is after the record
        tt = np.arange(0, 3.0, 0.0005)
        w = 2 * math.pi
        q = np.interp(tt, t, np.array(p) / 1000.0, right=0.0)

        def rhs(x, y):
            return [y[1], np.interp(x, tt, q) - 2 * 0.05 * w * y[1] - w * w * y[0]]

        sol = solve_ivp(rhs, (0, 3.0), [0, 0], t_eval=tt, method="DOP853",
                        rtol=1e-10, atol=1e-14, max_step=0.01)
        self.assertAlmostEqual(full / float(np.max(np.abs(sol.y[0]))), 1.0, delta=2e-3)

    def test_the_three_point_example_runs(self):
        env = envelope_spectra([0.02, 0.04, 0.06], [20, 40, 120], 1000.0, [0.05], [0.1, 0.5, 1.0])
        self.assertTrue(np.all(np.isfinite(env.sd)) and np.all(env.sd > 0))


if __name__ == "__main__":
    unittest.main()
