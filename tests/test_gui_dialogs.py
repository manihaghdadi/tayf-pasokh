"""The file dialogs and message boxes, with the modal windows mocked.

Only ``QFileDialog`` and ``QMessageBox`` are replaced: the loading, exporting
and error-handling code that runs after them is the real widget code, so these
tests cover the file paths the page tests cannot reach offscreen.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from rs_analyzer.core.engine import AnalysisSettings, run_analysis  # noqa: E402
from rs_analyzer.core.motion import synthetic_motion  # noqa: E402
from rs_analyzer.ui.main_window import MainWindow  # noqa: E402
from rs_analyzer.ui.theme import apply_theme  # noqa: E402

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
EL_CENTRO = SAMPLES / "el_centro_1940_ns.csv"

RECORD_MODULE = "rs_analyzer.ui.pages.record_page"
DATA_MODULE = "rs_analyzer.ui.pages.data_page"
RESULTS_MODULE = "rs_analyzer.ui.pages.results_page"
DUHAMEL_MODULE = "rs_analyzer.ui.pages.duhamel_page"
CHARTS_MODULE = "rs_analyzer.ui.pages.charts_page"
DESIGN_MODULE = "rs_analyzer.ui.pages.design_page"


def write_at2(path: Path, values: np.ndarray, dt: float) -> Path:
    lines = [
        "PEER NGA STRONG MOTION DATABASE RECORD",
        f"El Centro test, NPTS= {values.size}, DT= {dt:.4f} SEC",
        "ACCELERATION UNITS: G",
        "",
    ]
    for start in range(0, values.size, 8):
        lines.append(" ".join(f"{value:.6f}" for value in values[start : start + 8]))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


class DialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])
        apply_theme(cls.app)
        cls.window = MainWindow()
        cls.motion = synthetic_motion(duration=8.0, dt=0.005, seed=77)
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

    # -- loading -------------------------------------------------------
    def test_record_page_loads_an_at2_file(self) -> None:
        values = synthetic_motion(duration=4.0, dt=0.01, seed=11).acc_g
        at2 = write_at2(self.path("test.AT2"), values, 0.01)
        page = self.window.record
        with patch(f"{RECORD_MODULE}.QFileDialog.getOpenFileName", return_value=(str(at2), "")):
            page.load_at2_dialog()
        self.assertIsNotNone(page._original)
        self.assertEqual(page._original.n, values.size)
        self.assertAlmostEqual(page._original.dt, 0.01)
        self.assertIn("AT2", page.source_label.text())

    def test_record_page_reports_an_unreadable_file(self) -> None:
        page = self.window.record
        missing = str(self.path("nothing.AT2"))
        with patch(
            f"{RECORD_MODULE}.QFileDialog.getOpenFileName", return_value=(missing, "")
        ), patch(f"{RECORD_MODULE}.QMessageBox.critical") as critical:
            page.load_at2_dialog()
        critical.assert_called_once()

    def test_data_page_loads_the_sample_record(self) -> None:
        page = self.window.data_page
        with patch(
            f"{DATA_MODULE}.QFileDialog.getOpenFileName", return_value=(str(EL_CENTRO), "")
        ):
            page.load_csv_dialog()
        motion, _settings, _warnings = page.collect()
        self.assertEqual(motion.n, 2688)
        self.assertAlmostEqual(motion.pga_g, 0.3487, places=3)

    # -- exporting -----------------------------------------------------
    def test_results_page_writes_csv_excel_and_report(self) -> None:
        page = self.window.results
        cases = (
            (page.export_csv, "results.csv"),
            (page.export_excel, "results.xlsx"),
            (page.export_report, "results.html"),
        )
        for method, name in cases:
            target = self.path(name)
            with patch(
                f"{RESULTS_MODULE}.QFileDialog.getSaveFileName",
                return_value=(str(target), ""),
            ):
                method()
            self.assertTrue(target.exists(), msg=name)
            self.assertGreater(target.stat().st_size, 200, msg=name)

    def test_duhamel_page_exports_its_table(self) -> None:
        page = self.window.duhamel
        page.compute()
        target = self.path("duhamel.csv")
        with patch(
            f"{DUHAMEL_MODULE}.QFileDialog.getSaveFileName",
            return_value=(str(target), ""),
        ):
            page.export_csv()
        self.assertTrue(target.exists())
        self.assertGreater(target.read_text(encoding="utf-8").count("\n"), 10)

    def test_charts_page_saves_the_current_png(self) -> None:
        page = self.window.charts
        target = self.path("chart.png")
        with patch(
            f"{CHARTS_MODULE}.QFileDialog.getSaveFileName",
            return_value=(str(target), ""),
        ):
            page.save_current_chart()
        self.assertTrue(target.exists())
        self.assertTrue(target.read_bytes().startswith(b"\x89PNG"))

    # -- coefficient file ----------------------------------------------
    def test_design_page_reads_a_coefficient_file(self) -> None:
        coeffs = self.path("coeffs.json")
        coeffs.write_text(
            json.dumps(
                {
                    "note": "test",
                    "regions": {"1": {"A": 0.35}},
                    "soil": {"2": {"S": 1.5}},
                    "importance": {"1": 1.0},
                }
            ),
            encoding="utf-8",
        )
        page = self.window.design
        with patch(
            f"{DESIGN_MODULE}.QFileDialog.getOpenFileName", return_value=(str(coeffs), "")
        ):
            page.load_coeff_file()
        self.assertIn("2", page.coeff_label.text())

    def test_design_page_reports_a_broken_coefficient_file(self) -> None:
        broken = self.path("broken.json")
        broken.write_text("{not json", encoding="utf-8")
        page = self.window.design
        with patch(
            f"{DESIGN_MODULE}.QFileDialog.getOpenFileName", return_value=(str(broken), "")
        ), patch(f"{DESIGN_MODULE}.QMessageBox.critical") as critical:
            page.load_coeff_file()
        critical.assert_called_once()

    def test_design_page_adds_records_from_the_dialog(self) -> None:
        page = self.window.design
        page.clear_records()
        with patch(
            f"{DESIGN_MODULE}.QFileDialog.getOpenFileNames",
            return_value=([str(EL_CENTRO)], ""),
        ):
            page.add_records()
        self.assertEqual(len(page._records), 1)
        self.assertEqual(page.record_table.rowCount(), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
