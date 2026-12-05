"""Regression tests for the independent audit findings (MDOF step, table input, help text)."""
from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rs_analyzer.core.engine import exact_sdof_response  # noqa: E402
from rs_analyzer.core.mdof import assemble_shear_frame, mdof_newmark, modal_analysis  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def modal_reference(ag, dt, md, zeta):
    t = np.arange(ag.size) * dt
    u = 0
    for j in range(md.n_modes):
        q = exact_sdof_response(ag, dt, md.periods[j], zeta, points_per_period=128)
        u = u + np.outer(md.shapes[:, j] * md.participation[j], np.interp(t, q.time, q.u))
    return u


class MdofRawStepTest(unittest.TestCase):
    def setUp(self):
        m = np.array([100, 80, 60]) * 1000.0
        k = np.array([200, 150, 100]) * 1e6
        self.M, self.K = assemble_shear_frame(m, k)
        self.md = modal_analysis(self.M, self.K, 0.05)   # T = 0.291, 0.125, 0.086 s

    def test_raw_dt_is_refined_to_resolve_the_highest_mode(self):
        for seed in (1, 2, 3):
            dt = 0.02            # dt / T3 = 0.23 : unresolved without refinement
            rng = np.random.default_rng(seed)
            t = np.arange(int(30 / dt)) * dt
            ag = 2 * np.sin(2 * np.pi * t / 1.1) + 0.7 * rng.normal(size=t.size)
            r = mdof_newmark(ag, dt, self.M, self.K, 0.05, modes=self.md)
            ref = modal_reference(ag, dt, self.md, 0.05)
            err = np.max(np.abs(np.max(np.abs(r.u), 1) / np.max(np.abs(ref), 1) - 1))
            self.assertLess(err, 0.006, f"seed {seed}")
            self.assertEqual(r.u.shape, (3, t.size))          # reported on the original grid
            self.assertTrue(np.allclose(r.time, t))

    def test_fine_records_are_untouched(self):
        dt = 0.002
        t = np.arange(int(10 / dt)) * dt
        ag = np.sin(2 * np.pi * t / 0.9)
        r = mdof_newmark(ag, dt, self.M, self.K, 0.05, modes=self.md)
        self.assertEqual(r.u.shape[1], t.size)
        ref = modal_reference(ag, dt, self.md, 0.05)
        self.assertLess(float(np.max(np.abs(r.u - ref)) / np.max(np.abs(ref))), 2e-3)


class HelpTextTest(unittest.TestCase):
    def test_design_help_does_not_multiply_by_ie(self):
        src = (ROOT / "rs_analyzer/ui/pages/design_page.py").read_text(encoding="utf-8")
        self.assertNotIn("Fs·Ss·Ie", src)
        self.assertNotIn("F1·S1·Ie", src)


@unittest.skipUnless(importlib.util.find_spec("PySide6"), "PySide6 not installed")
class PersianTableTest(unittest.TestCase):
    def test_persian_comma_and_digits(self):
        from rs_analyzer.ui.pages.duhamel_page import DuhamelPage

        t, p = DuhamelPage._parse_table("۰٫۰، ۰\n۱٫۰، ۴۰۰۰۰۰\n۳٫۰، ۰")
        np.testing.assert_allclose(t, [0, 1, 3])
        np.testing.assert_allclose(p, [0, 400000, 0])


if __name__ == "__main__":
    unittest.main()
