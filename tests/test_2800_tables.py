"""Acceptance tests of the Standard 2800 (5th ed.) coefficient tables.

Expected values are the printed values of tables 2-1, 2-2 and 2-3, written
independently of the JSON file (the file is what is being tested).
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rs_analyzer.core.design_spectrum import (  # noqa: E402
    build_2800_spectrum,
    load_coefficients,
    site_pga,
    table_value,
)


class Tables2800Test(unittest.TestCase):
    def setUp(self) -> None:
        self.c = load_coefficients()
        self.t = self.c["soil_tables"]

    def fs(self, soil, ss):
        return table_value(self.t["fs"], soil, ss)

    def f1(self, soil, s1):
        return table_value(self.t["f1"], soil, s1)

    def test_fs(self):
        self.assertAlmostEqual(self.fs("II", 1.5), 1.0)
        self.assertAlmostEqual(self.fs("II", 2.0), 1.0)  # beyond the table
        self.assertAlmostEqual(self.fs("II", 0.5), 1.2)
        self.assertAlmostEqual(self.fs("II", 0.625), 1.2)
        self.assertAlmostEqual(self.fs("II", 1.0), 1.1)
        self.assertAlmostEqual(self.fs("III", 0.5), 1.3)
        self.assertAlmostEqual(self.fs("III", 1.5), 1.0)
        self.assertAlmostEqual(self.fs("IV", 1.5), 1.1)
        self.assertAlmostEqual(self.fs("V", 0.5), 1.6)

    def test_f1(self):
        self.assertAlmostEqual(self.f1("IV", 0.2), 3.3)
        self.assertAlmostEqual(self.f1("IV", 0.6), 2.8)
        self.assertAlmostEqual(self.f1("IV", 0.35), 3.25)
        self.assertAlmostEqual(self.f1("V", 0.2), 2.2)
        self.assertAlmostEqual(self.f1("V", 0.6), 2.1)
        self.assertAlmostEqual(self.f1("II", 0.2), 1.5)
        self.assertAlmostEqual(self.f1("II", 0.6), 1.3)

    def test_fpga(self):
        f = lambda soil, x: table_value(self.t["fpga"], soil, x)  # noqa: E731
        self.assertAlmostEqual(f("III", 0.2), 1.4)
        self.assertAlmostEqual(f("III", 0.3), 1.3)
        self.assertAlmostEqual(f("III", 0.6), 1.0)
        self.assertAlmostEqual(f("IV", 0.5), 1.2)
        self.assertAlmostEqual(f("V", 0.2), 1.6)

    def test_every_row_is_monotone_the_right_way(self):
        # amplification never grows with stronger shaking (soil nonlinearity)
        for name in ("fs", "f1", "fpga"):
            for soil, row in self.t[name]["rows"].items():
                self.assertEqual(row, sorted(row, reverse=True), f"{name}:{soil}")

    def test_full_example(self):
        d = build_2800_spectrum([0.0, 0.104, 0.52, 1.04, 12.0], 1.5, 0.6, "II", 1.0, self.c)
        m = d.meta
        self.assertAlmostEqual(m["sms"], 1.5)
        self.assertAlmostEqual(m["sm1"], 0.78)
        self.assertAlmostEqual(d.sds, 1.0)
        self.assertAlmostEqual(d.sd1, 0.52)
        self.assertAlmostEqual(d.t0, 0.104)
        self.assertAlmostEqual(d.ts, 0.52)
        self.assertEqual(d.tl, 6.0)
        self.assertAlmostEqual(float(d.sa_g[0]), 0.4)
        self.assertAlmostEqual(float(d.sa_g[1]), 1.0)
        self.assertAlmostEqual(float(d.sa_g[2]), 1.0)
        self.assertAlmostEqual(float(d.sa_g[3]), 0.52 / 1.04)
        self.assertAlmostEqual(float(d.sa_g[4]), 0.52 * 6.0 / 144.0)

    def test_importance_does_not_change_the_spectrum(self):
        per = [0.05, 0.3, 1.0, 3.0, 8.0]
        a = build_2800_spectrum(per, 0.9, 0.35, "III", 1.4, self.c)
        b = build_2800_spectrum(per, 0.9, 0.35, "III", 0.8, self.c)
        c = build_2800_spectrum(per, 0.9, 0.35, "III", 1.0, self.c)
        self.assertEqual(list(a.sa_g), list(b.sa_g))
        self.assertEqual(list(a.sa_g), list(c.sa_g))
        self.assertAlmostEqual(a.meta["sds_ie"], c.sds * 1.4)
        self.assertAlmostEqual(b.meta["sd1_ie"], c.sd1 * 0.8)

    def test_site_pga(self):
        # Ss = 0.5 -> PGA rock 0.2 g, soil III: FPGA = 1.4
        self.assertAlmostEqual(site_pga(0.5, "III", self.c), 0.2 * 1.4)


if __name__ == "__main__":
    unittest.main()
