"""Page-by-page tests of the Qt interface (offscreen platform).

These go beyond the smoke test: every page has to build, react to the same
record/result as the rest of the app, and fill its own table or cards.
"""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication  # noqa: E402

from rs_analyzer.core.engine import AnalysisSettings, run_analysis  # noqa: E402
from rs_analyzer.core.motion import synthetic_motion  # noqa: E402
from rs_analyzer.core.validation import CHECKS  # noqa: E402
from rs_analyzer.ui.main_window import (  # noqa: E402
    NAV_ITEMS,
    PAGE_META,
    PAGE_RUN_LABEL,
    SPECTRUM_RUN_LABEL,
    MainWindow,
)
from rs_analyzer.ui.theme import apply_theme  # noqa: E402


class PageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])
        apply_theme(cls.app)
        cls.window = MainWindow()
        cls.motion = synthetic_motion(duration=8.0, dt=0.005, seed=99)
        cls.window.data_page.load_motion(cls.motion)
        cls.settings = AnalysisSettings(
            dt=cls.motion.dt,
            damping_percent=(2.0, 5.0),
            t_min=0.05,
            t_max=2.0,
            n_points=25,
        )
        cls.result = run_analysis(cls.motion, cls.settings)
        cls.window._on_analysis_done(cls.result)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.window.close()

    # ------------------------------------------------------------------
    def test_every_page_builds_and_names_its_action(self) -> None:
        for key, _label in NAV_ITEMS:
            self.window.navigate(key)
            self.assertIs(self.window.stack.currentWidget(), self.window.pages[key])
            self.assertEqual(self.window.title_label.text(), PAGE_META[key][0])
            expected = (
                PAGE_RUN_LABEL[key][0] if key in PAGE_RUN_LABEL else SPECTRUM_RUN_LABEL
            )
            self.assertEqual(self.window.run_button.text(), expected, msg=key)

    def test_dashboard_shows_the_result(self) -> None:
        self.window.navigate("dashboard")
        cards = self.window.dashboard.cards
        for key in ("pga", "psa", "period", "samples"):
            self.assertNotEqual(cards[key].value_label.text(), "—", msg=key)
        self.assertGreater(len(self.window.dashboard.chart._series), 0)

    def test_data_page_collects_and_rebuilds_periods(self) -> None:
        page = self.window.data_page
        motion, settings, _warnings = page.collect()
        self.assertGreater(motion.n, 100)
        self.assertGreater(settings.periods().size, 10)
        page.spacing_combo.setCurrentIndex(1)  # logarithmic spacing
        periods = page.collect()[1].periods()
        self.assertGreater(periods[1] / periods[0], periods[-1] / periods[-2])
        page.spacing_combo.setCurrentIndex(0)

    def test_record_page_corrects_the_record(self) -> None:
        page = self.window.record
        page.set_motion(self.motion)
        page.filter_on.setChecked(True)
        page.low_edit.setText("0.2")
        page.high_edit.setText("8")
        corrected = page.apply()
        self.assertIsNotNone(corrected)
        self.assertEqual(page.summary_table.rowCount(), 8)
        self.assertGreater(len(page.panels["acc"].canvas._series), 1)

    def test_harmonic_page_computes_its_own_result(self) -> None:
        page = self.window.harmonic
        self.window.navigate("harmonic")
        page.load_example()
        self.assertIsNotNone(page._result)
        for key in ("rd", "rho", "theta", "peak"):
            self.assertNotEqual(page.cards[key].value_label.text(), "—", msg=key)
        self.assertGreater(page.table.rowCount(), 0)
        self.assertEqual(page.tabs.count(), 3)

    def test_duhamel_page_agrees_with_the_exact_solution(self) -> None:
        # The built-in triangular pulse on the 0.002 s page grid.  Duhamel is an
        # approximation there, but the exact history is reported on the same grid,
        # so the two curves must agree to a fraction of a percent (measured 0.013 %);
        # the 5 % bound of the old test could not see a broken comparison.
        page = self.window.duhamel
        self.window.navigate("duhamel")
        page.manual_check.setChecked(False)
        page.mass_edit.setText("1000")
        page.stiff_edit.setText("400000")
        page.zeta_edit.setText("5")
        page.dt_edit.setText("0.002")
        page.kind_combo.setCurrentIndex(0)
        page.amp_edit.setText("8000")
        page.duration_edit.setText("3")
        page.rise_edit.setText("1")
        page.decay_edit.setText("2")
        page.compute()
        self.assertIsNotNone(page._duhamel)
        self.assertGreater(page.table.rowCount(), 10)
        error = float(page.cards["error"].value_label.text())
        self.assertLess(error, 0.1, msg=f"exact vs Duhamel differs by {error} %")

    def test_duhamel_page_compares_the_002s_table_where_the_peak_is(self) -> None:
        # Regression: solving the exact history only at the 0.02 s table nodes and
        # joining them with straight lines showed a fake error of about 9 % for a
        # correct solver.  The exact history must exist on the comparison grid, and
        # the disagreement with Duhamel must stay a fraction of a percent.
        page = self.window.duhamel
        self.window.navigate("duhamel")
        page.mass_edit.setText("1000")
        page.stiff_edit.setText("400000")
        page.zeta_edit.setText("5")
        page.dt_edit.setText("0.002")
        page.manual_check.setChecked(True)
        page.manual_edit.setPlainText("0.02, 20\n0.04, 40\n0.06, 120")
        try:
            page.compute()
            self.assertIsNotNone(page._duhamel)
            self.assertIsNotNone(page._exact)
            # not only the four table rows: every comparison node has an exact value
            self.assertGreater(page._exact.time.size, 4)
            self.assertGreaterEqual(page._exact.time.size, page._duhamel.time.size)
            error = float(page.cards["error"].value_label.text())
            self.assertLess(error, 0.5, msg=f"exact vs Duhamel differs by {error} %")
        finally:
            page.manual_check.setChecked(False)
            page.compute()

    def test_time_history_page_fills_three_panels(self) -> None:
        page = self.window.time_history
        self.window.navigate("timehistory")
        self.assertIsNotNone(page._response)
        for key in ("sd", "psv", "psa", "time"):
            self.assertNotEqual(page.cards[key].value_label.text(), "—", msg=key)
        for panel in (page.disp_panel, page.vel_panel, page.acc_panel):
            self.assertGreater(len(panel.canvas._series), 0)

    def test_fourier_page_finds_the_dominant_frequency(self) -> None:
        page = self.window.fourier
        self.window.navigate("fourier")
        self.assertIsNotNone(page._spectrum)
        self.assertGreater(page._spectrum.dominant_hz, 0.0)
        self.assertGreater(len(page.fourier_panel.canvas._series), 0)

    def test_design_page_branches_and_tabs(self) -> None:
        page = self.window.design
        self.window.navigate("design")
        page.compute_design()
        self.assertIsNotNone(page._design)
        self.assertGreater(page._design.sa_g.size, 0)
        for key in ("t0", "ts", "sds", "sd1"):
            self.assertNotEqual(
                page.design_cards[key].value_label.text(), "—", msg=key
            )
        page.tabs.setCurrentIndex(1)
        self.assertEqual(self.window.run_button.text(), "میانگین رکوردها")
        page.tabs.setCurrentIndex(0)
        self.assertEqual(self.window.run_button.text(), "طیف طرح")

    def test_explore_page_selects_a_period(self) -> None:
        page = self.window.explore
        self.window.navigate("explore")
        self.assertGreater(page._psa_g.size, 0)
        page._on_spectrum_click(0.75, 0.1)
        self.assertAlmostEqual(page.period_spin.value(), 0.75, places=3)
        self.assertNotEqual(page.cards["sd"].value_label.text(), "—")

    def test_charts_page_renders_every_panel(self) -> None:
        page = self.window.charts
        self.window.navigate("charts")
        self.assertEqual(len(page.panels), 6)
        for key, panel in page.panels.items():
            self.assertGreater(len(panel.canvas._series), 0, msg=key)
        image = page.panels["psa"].canvas.png_bytes()
        self.assertTrue(image.startswith(b"\x89PNG"))

    def test_results_page_rows_and_search(self) -> None:
        page = self.window.results
        self.window.navigate("results")
        self.assertEqual(page.model.rowCount(), 25 * 2)
        page.search_edit.setText("0.0500")
        self.assertLessEqual(page.proxy.rowCount(), page.model.rowCount())

    def test_help_page_runs_the_validation_suite(self) -> None:
        page = self.window.help
        self.window.navigate("help")
        results = page.run_checks()
        expected = len(CHECKS)
        self.assertEqual(len(results), expected)
        self.assertTrue(all(check.passed for check in results))
        self.assertEqual(page.results_table.rowCount(), expected)
        self.assertIn(f"{expected} از {expected}", page.summary.text())


if __name__ == "__main__":
    unittest.main(verbosity=2)
