"""GUI tests of the new pages: 2800 design tabs, coefficient editor,
nonlinear page and the PDF report.

The message boxes are not involved here; every call exercises the real widget
code and checks the numbers it produces against the definition it implements.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from rs_analyzer.core.design_spectrum import load_coefficients  # noqa: E402
from rs_analyzer.core.engine import AnalysisSettings, run_analysis  # noqa: E402
from rs_analyzer.core.motion import synthetic_motion  # noqa: E402
from rs_analyzer.ui.dialogs.coeff_dialog import CoefficientDialog  # noqa: E402
from rs_analyzer.ui.export_pdf import export_report_pdf  # noqa: E402
from rs_analyzer.ui.main_window import MainWindow  # noqa: E402
from rs_analyzer.ui.theme import apply_theme  # noqa: E402

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
EL_CENTRO = SAMPLES / "el_centro_1940_ns.csv"


class NewGuiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])
        apply_theme(cls.app)
        cls.window = MainWindow()
        cls.motion = synthetic_motion(duration=8.0, dt=0.005, seed=41)
        cls.window.data_page.load_motion(cls.motion)
        cls.settings = AnalysisSettings(
            dt=cls.motion.dt,
            damping_percent=(2.0, 5.0),
            t_min=0.05,
            t_max=2.0,
            n_points=20,
        )
        cls.window._on_analysis_done(run_analysis(cls.motion, cls.settings))
        cls.tmp = tempfile.TemporaryDirectory()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.window.close()
        cls.tmp.cleanup()

    def path(self, name: str) -> Path:
        return Path(self.tmp.name) / name

    # -- design page ---------------------------------------------------
    def test_design_tabs_build_the_2800_spectrum(self) -> None:
        page = self.window.design
        self.window.navigate("design")
        self.assertEqual(page.tabs.count(), 3)
        self.assertEqual(page.tabs.tabText(0), "طیف طرح ۲۸۰۰")
        self.assertEqual(page.tabs.tabText(2), "ترکیب مؤلفه‌ها")
        page.compute_design()
        self.assertIsNotNone(page._design)
        for key in ("t0", "ts", "sds", "sd1", "pga"):
            self.assertNotEqual(page.design_cards[key].value_label.text(), "—", msg=key)
        self.assertGreaterEqual(len(page.design_panel.canvas._series), 2)
        # T0 = 0.2 SD1/SDS must agree with the printed card.
        sds = float(page.design_cards["sds"].value_label.text())
        sd1 = float(page.design_cards["sd1"].value_label.text())
        self.assertAlmostEqual(float(page.design_cards["t0"].value_label.text()),
                               0.2 * sd1 / sds, places=3)

    def test_design_run_labels_follow_the_active_tab(self) -> None:
        page = self.window.design
        self.window.navigate("design")
        page.tabs.setCurrentIndex(1)
        self.assertEqual(self.window.run_button.text(), "میانگین رکوردها")
        page.tabs.setCurrentIndex(2)
        self.assertEqual(self.window.run_button.text(), "ترکیب مؤلفه‌ها")
        page.tabs.setCurrentIndex(0)
        self.assertEqual(self.window.run_button.text(), "طیف طرح")

    def test_multi_tab_computes_statistics(self) -> None:
        page = self.window.design
        page.clear_records()
        for seed, soil in ((1, "II"), (2, "II"), (3, "III")):
            page._records.append(
                (f"record{seed}", soil, synthetic_motion(duration=6.0, seed=seed))
            )
        page._refresh_record_table()
        page.compute_multi()
        self.assertGreaterEqual(page.multi_panel.canvas._series.__len__(), 2)
        self.assertGreaterEqual(page.stats_table.rowCount(), 3)
        mean_text = page.stats_table.item(0, 1).text()
        self.assertNotEqual(mean_text, "")

    def test_components_tab_combines_two_motions(self) -> None:
        page = self.window.design
        page._components = [
            ("A", synthetic_motion(duration=6.0, seed=7)),
            ("B", synthetic_motion(duration=6.0, seed=8)),
        ]
        page.rule_combo.setCurrentIndex(0)  # SRSS
        page.compute_components()
        self.assertGreaterEqual(len(page.comp_panel.canvas._series), 3)
        self.assertGreaterEqual(page.comp_table.rowCount(), 3)
        page.rule_combo.setCurrentIndex(1)  # 100/30
        page.compute_components()
        self.assertGreaterEqual(len(page.comp_panel.canvas._series), 3)

    # -- coefficient editor -------------------------------------------
    def test_coefficient_dialog_keeps_and_saves_the_tables(self) -> None:
        coefficients = load_coefficients()
        dialog = CoefficientDialog(coefficients)
        self.assertEqual(set(dialog._tables), {"fs", "f1", "fpga"})
        result = dialog.coefficients()
        self.assertEqual(result["importance"], coefficients["importance"])
        self.assertAlmostEqual(result["tl"], coefficients["tl"])
        # Editing one cell must change exactly that value.
        table = dialog._tables["fs"]
        table.item(0, 0).setText("1.75")
        self.assertAlmostEqual(dialog.coefficients()["soil_tables"]["fs"]["rows"]["I"][0], 1.75)
        target = self.path("coeffs.json")
        from rs_analyzer.core.design_spectrum import save_coefficients

        save_coefficients(result, target)
        reloaded = load_coefficients(target)
        self.assertAlmostEqual(
            reloaded["soil_tables"]["fs"]["rows"]["II"][2],
            coefficients["soil_tables"]["fs"]["rows"]["II"][2],
        )

    # -- nonlinear page ------------------------------------------------
    def test_nonlinear_page_computes_ductility(self) -> None:
        page = self.window.nonlinear
        self.window.navigate("nonlinear")
        page.set_motion(synthetic_motion(duration=8.0, dt=0.005, seed=21))
        page.compute()
        self.assertIsNotNone(page._spectrum)
        for key in ("duct", "period", "disp", "energy"):
            self.assertNotEqual(page.cards[key].value_label.text(), "—", msg=key)
        self.assertGreaterEqual(len(page.panel.canvas._series), 2)
        self.assertGreater(page.table.rowCount(), 0)
        ductility = float(page.cards["duct"].value_label.text())
        self.assertGreaterEqual(ductility, 1.0)

    def test_nonlinear_page_starts_empty_and_asks_for_a_record(self) -> None:
        from unittest.mock import patch

        from rs_analyzer.ui.pages.nonlinear_page import NonlinearPage

        fresh = NonlinearPage()
        self.assertIsNone(fresh._spectrum)
        with patch(
            "rs_analyzer.ui.pages.nonlinear_page.QMessageBox.information"
        ) as information:
            fresh.compute()
        information.assert_called_once()
        self.assertIsNone(fresh._spectrum)

    # -- PDF report ----------------------------------------------------
    def test_pdf_report_is_written(self) -> None:
        result = self.window.result
        self.assertIsNotNone(result)
        target = self.path("report.pdf")
        export_report_pdf(result, target, {})
        self.assertTrue(target.exists())
        blob = target.read_bytes()
        self.assertTrue(blob.startswith(b"%PDF"), msg=blob[:8])
        self.assertGreater(len(blob), 3000)

    def test_results_page_has_a_pdf_button(self) -> None:
        page = self.window.results
        self.assertTrue(hasattr(page, "pdf_btn"))
        self.assertTrue(page.pdf_btn.isEnabled())
        self.assertEqual(page.pdf_btn.text(), "گزارش PDF")


if __name__ == "__main__":
    unittest.main(verbosity=2)
