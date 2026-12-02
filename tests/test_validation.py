"""Tests of the validation suite and of the bundled real record."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rs_analyzer.core.engine import G, exact_spectrum  # noqa: E402
from rs_analyzer.core.motion import read_csv_motion  # noqa: E402
from rs_analyzer.core.validation import CHECKS, run_validation, summarize  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "samples" / "el_centro_1940_ns.csv"


class ValidationSuiteTest(unittest.TestCase):
    def test_every_check_passes(self) -> None:
        results = run_validation()
        self.assertEqual(len(results), len(CHECKS))
        failed = [f"{c.name}: {c.error_pct:.3g}" for c in results if not c.passed]
        self.assertEqual(failed, [])
        self.assertEqual(summarize(results), (len(CHECKS), len(CHECKS)))

    def test_checks_use_an_independent_reference(self) -> None:
        results = run_validation()
        for check in results:
            self.assertTrue(check.reference, msg=check.name)
            self.assertGreater(check.tolerance_pct, 0.0, msg=check.name)


class RealRecordTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.motion = read_csv_motion(RECORD)

    def test_record_is_the_published_el_centro(self) -> None:
        motion = self.motion
        self.assertEqual(motion.n, 2688)
        self.assertAlmostEqual(motion.dt, 0.02, places=6)
        self.assertAlmostEqual(motion.pga_g, 0.3487, places=3)

    def test_spectrum_peak_matches_the_reference_solution(self) -> None:
        """ζ = 5%: peak PSA ≈ 0.92 g near T = 0.26 s (gmspy cross-check)."""
        periods = np.geomspace(0.05, 4.0, 60)
        sd, _v, _a = exact_spectrum(self.motion.acc_ms2(), self.motion.dt, periods, 0.05)
        psa = (2.0 * np.pi / periods) ** 2 * sd / G
        self.assertAlmostEqual(float(psa.max()), 0.9205, places=2)
        self.assertAlmostEqual(float(periods[int(np.argmax(psa))]), 0.26, places=2)

    def test_peak_psa_falls_with_damping(self) -> None:
        periods = np.linspace(0.2, 1.0, 9)
        peaks = []
        for zeta in (0.02, 0.10):
            sd, _v, _a = exact_spectrum(
                self.motion.acc_ms2(), self.motion.dt, periods, zeta
            )
            peaks.append(float(np.max((2.0 * np.pi / periods) ** 2 * sd / G)))
        self.assertLess(peaks[1], peaks[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
