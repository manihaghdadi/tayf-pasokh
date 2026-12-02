"""Headless smoke test of the Qt user interface (offscreen platform)."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication  # noqa: E402

from rs_analyzer.core.engine import run_analysis  # noqa: E402
from rs_analyzer.ui.main_window import MainWindow  # noqa: E402
from rs_analyzer.ui.theme import APP_QSS  # noqa: E402


class GuiSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyleSheet(APP_QSS)

    def test_end_to_end_flow(self):
        window = MainWindow()
        self.assertEqual(window.stack.count(), len(window.pages))

        motion, settings, _warnings = window.data_page.collect()
        settings.damping_percent = (0.0, 5.0)
        settings.n_points = 40
        settings.t_max = 3.0

        result = run_analysis(motion, settings)
        window._on_analysis_done(result)

        self.assertIs(window.stack.currentWidget(), window.charts)
        self.assertEqual(window.results.model.rowCount(), 80)
        self.assertEqual(len(window.charts.panels["psa"].canvas._series), 2)
        self.assertEqual(
            set(window.charts.chart_images()),
            {"motion", "psa", "psv", "sd", "psa_sa", "psv_sv"},
        )
        self.assertFalse(window.grab().isNull())

        window.navigate("dashboard")
        self.assertIs(window.stack.currentWidget(), window.dashboard)
        window.navigate("results")
        self.assertIs(window.stack.currentWidget(), window.results)

        # system explorer: chart click selects the period and rebuilds the response
        window.navigate("explore")
        self.assertIs(window.stack.currentWidget(), window.explore)
        self.assertGreater(window.explore._psa_g.size, 0)
        window.explore._on_spectrum_click(0.8, 0.1)
        self.assertAlmostEqual(window.explore.period_spin.value(), 0.8, places=3)
        self.assertAlmostEqual(
            window.explore.omega_spin.value(), 2.0 * 3.141592653589793 / 0.8, places=2
        )
        window.explore._on_history_click(1.5, 0.0)
        self.assertIsNotNone(window.explore._t_marker)
        self.assertNotEqual(window.explore.cards["sd"].value_label.text(), "—")

        # search filter narrows the table
        window.results.search_edit.setText("0.0500")
        self.assertLessEqual(window.results.proxy.rowCount(), 80)

        window.close()

    def test_header_run_uses_the_current_page(self):
        """The header button must not analyse the data page from another page."""
        window = MainWindow()

        window.navigate("harmonic")
        self.assertEqual(window.run_button.text(), "محاسبه پاسخ")
        window.trigger_analysis()
        self.assertIs(window.stack.currentWidget(), window.harmonic)
        self.assertIsNotNone(window.harmonic._result)

        window.navigate("duhamel")
        window.trigger_analysis()
        self.assertIs(window.stack.currentWidget(), window.duhamel)
        self.assertIsNotNone(window.duhamel._duhamel)

        # Pages without their own calculation keep the spectrum-analysis path.
        window.navigate("data")
        self.assertIsNone(window._page_action())
        self.assertEqual(window.run_button.text(), "اجرای تحلیل")
        window.navigate("charts")
        self.assertIsNone(window._page_action())

        # The design label follows its tab.
        window.navigate("design")
        self.assertEqual(window.run_button.text(), "طیف طرح")
        window.design.tabs.setCurrentIndex(1)
        self.assertEqual(window.run_button.text(), "میانگین رکوردها")
        window.close()

    def test_earthquake_pages(self):
        from rs_analyzer.core.engine import AnalysisSettings, run_analysis
        from rs_analyzer.core.motion import synthetic_motion

        window = MainWindow()
        motion = synthetic_motion(duration=6.0, dt=0.02, seed=21)

        window.record.set_motion(motion)
        window.record.filter_on.setChecked(True)
        window.record.low_edit.setText("0.2")
        window.record.high_edit.setText("8")
        corrected = window.record.apply()
        self.assertIsNotNone(corrected)
        self.assertEqual(window.record.summary_table.rowCount(), 8)

        window.navigate("harmonic")
        window.harmonic.load_example()
        self.assertIsNotNone(window.harmonic._result)
        self.assertGreater(window.harmonic._result.peak_u, 0.0)

        window.navigate("duhamel")
        window.duhamel.compute()
        self.assertIsNotNone(window.duhamel._duhamel)
        self.assertGreater(window.duhamel.table.rowCount(), 10)

        settings = AnalysisSettings(
            dt=motion.dt,
            damping_percent=(5.0,),
            t_min=0.05,
            t_max=2.0,
            n_points=30,
        )
        result = run_analysis(motion, settings)
        window._on_analysis_done(result)

        window.navigate("timehistory")
        self.assertIsNotNone(window.time_history._response)
        window.navigate("fourier")
        self.assertIsNotNone(window.fourier._spectrum)
        window.navigate("design")
        window.design.compute_design()
        self.assertIsNotNone(window.design._design)
        self.assertFalse(window.grab().isNull())
        window.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
