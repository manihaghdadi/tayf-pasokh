"""Developer helper: render the UI to PNG files for visual checking.

Uses the real platform plugin so the font database is populated, but the
window is created with WA_DontShowOnScreen so nothing appears on the desktop.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.pop("QT_QPA_PLATFORM", None)
PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from rs_analyzer.core.engine import run_analysis  # noqa: E402
from rs_analyzer.ui.main_window import MainWindow  # noqa: E402
from rs_analyzer.ui.theme import APP_QSS  # noqa: E402


def main() -> int:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)

    app = QApplication([])
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(APP_QSS)

    window = MainWindow()
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    window.resize(1280, 820)
    window.show()
    app.processEvents()

    def shoot(name: str) -> None:
        for _ in range(3):
            app.processEvents()
        window.grab().save(str(out / f"{name}.png"))

    shoot("01_dashboard_empty")

    motion, settings, _warnings = window.data_page.collect()
    settings.damping_percent = (2.0, 5.0, 10.0)
    settings.n_points = 120
    settings.t_max = 3.0
    result = run_analysis(motion, settings)
    window._on_analysis_done(result)

    for key in ("dashboard", "data", "charts", "results", "help"):
        window.navigate(key)
        shoot(f"02_{key}")

    window.navigate("charts")
    window.charts.tabs.setCurrentIndex(1)
    shoot("03_charts_psa")
    window.charts.tabs.setCurrentIndex(0)
    shoot("03b_charts_motion")

    window.navigate("results")
    shoot("04_results")
    window.close()
    print("snapshots written to", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
