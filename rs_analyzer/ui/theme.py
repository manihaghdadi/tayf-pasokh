"""Central theme (QSS) of the application.

One palette and one stylesheet for the whole window: every page only sets
object names, so the look can be changed here without touching the pages.
"""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

PALETTE = {
    "canvas": "#f1f5fa",
    "surface": "#ffffff",
    "surface_soft": "#fbfdff",
    "border": "#e2e9f2",
    "border_strong": "#cbd8e5",
    "text": "#0e1a2b",
    "muted": "#66768b",
    "navy": "#0a1b2c",
    "navy_soft": "#16324b",
    "accent": "#0e7490",
    "accent_dark": "#0a5a6e",
    "accent_bright": "#29b6cc",
    "accent_soft": "#e8f4f7",
    "success": "#15803d",
    "warning": "#b45309",
    "danger": "#be3a2f",
    "chart_series": [
        "#0e7490",
        "#e2832c",
        "#7c5cd6",
        "#d9483f",
        "#1a9e74",
        "#2f6fed",
        "#a855f7",
    ],
}

FONT_FAMILY = '"Segoe UI", "Tahoma", "Arial", sans-serif'

APP_QSS = f"""
* {{
    font-family: {FONT_FAMILY};
    outline: none;
}}
QWidget {{
    color: {PALETTE['text']};
    font-size: 10pt;
}}
QMainWindow, QWidget#Root {{
    background: {PALETTE['canvas']};
}}
QToolTip {{
    background: {PALETTE['navy']};
    color: #ffffff;
    border: 1px solid #22415f;
    padding: 6px 10px;
    border-radius: 7px;
}}

/* ---------------- sidebar ---------------- */
QFrame#Sidebar {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #0d2338, stop:1 #071421);
    border: none;
}}
QLabel#Brand {{
    color: #ffffff;
    font-size: 16pt;
    font-weight: 700;
}}
QLabel#BrandSub {{
    color: #8ba4bd;
    font-size: 8.5pt;
}}
QFrame#BrandRule {{
    background: #1d3853;
    border: none;
    max-height: 1px;
}}
QPushButton#Nav {{
    color: #b8cadb;
    background: transparent;
    border: none;
    border-radius: 10px;
    padding: 7px 14px;
    text-align: right;
    font-size: 10.5pt;
}}
QPushButton#Nav:hover {{
    background: rgba(255, 255, 255, 0.06);
    color: #ffffff;
}}
QPushButton#Nav:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #1d4364, stop:1 #16334e);
    color: #ffffff;
    font-weight: 700;
}}
QLabel#SidebarFoot {{
    color: #7a91a9;
    font-size: 8.5pt;
}}

/* ---------------- header ---------------- */
QFrame#Header {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #ffffff, stop:1 #fbfdff);
    border: none;
    border-bottom: 1px solid {PALETTE['border']};
}}
QLabel#PageTitle {{
    font-size: 16pt;
    font-weight: 700;
    color: {PALETTE['navy']};
}}
QLabel#PageSub {{
    font-size: 9.5pt;
    color: {PALETTE['muted']};
}}
QLabel#Chip {{
    background: {PALETTE['accent_soft']};
    color: {PALETTE['accent']};
    border: 1px solid #cfe7ee;
    border-radius: 13px;
    padding: 5px 13px;
    font-size: 9pt;
    font-weight: 600;
}}
QLabel#ChipWarn {{
    background: #fff5e6;
    color: {PALETTE['warning']};
    border: 1px solid #f2dfbc;
    border-radius: 13px;
    padding: 5px 13px;
    font-size: 9pt;
    font-weight: 600;
}}

/* ---------------- cards ---------------- */
QFrame#Card {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #ffffff, stop:1 #fcfdff);
    border: 1px solid {PALETTE['border']};
    border-radius: 14px;
}}
QFrame#CardTight {{
    background: {PALETTE['surface']};
    border: 1px solid {PALETTE['border']};
    border-radius: 11px;
}}
QLabel#SectionTitle {{
    font-size: 11.5pt;
    font-weight: 700;
    color: {PALETTE['navy']};
}}
QLabel#CardTitle {{
    font-size: 8.8pt;
    color: {PALETTE['muted']};
}}
QLabel#CardValue {{
    font-size: 18pt;
    font-weight: 700;
    color: {PALETTE['navy']};
}}
QLabel#CardUnit {{
    font-size: 9pt;
    color: #8593a4;
}}
QLabel#Hint {{
    color: #77869a;
    font-size: 9pt;
}}
QLabel#FieldLabel {{
    color: #3f5168;
    font-size: 9.5pt;
}}
QLabel#Mono {{
    font-family: "Consolas", "Courier New", monospace;
    color: #3f5168;
    font-size: 9pt;
}}

/* ---------------- buttons ---------------- */
QPushButton#Primary {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #1291ad, stop:1 {PALETTE['accent_dark']});
    color: #ffffff;
    border: 1px solid #0a5a6e;
    border-radius: 10px;
    padding: 9px 20px;
    font-weight: 700;
}}
QPushButton#Primary:hover {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #17a3c1, stop:1 #0b677e);
}}
QPushButton#Primary:pressed {{
    background: #094c60;
    border-color: #083f4f;
}}
QPushButton#Primary:disabled {{
    background: #c3d1dc;
    border-color: #c3d1dc;
    color: #f4f8fb;
}}
QPushButton#Secondary {{
    background: #ffffff;
    color: #1b3a55;
    border: 1px solid #cfdae6;
    border-radius: 10px;
    padding: 8px 18px;
    font-weight: 600;
}}
QPushButton#Secondary:hover {{
    background: #f4f9fd;
    border-color: #a9bccf;
}}
QPushButton#Secondary:pressed {{ background: #eaf1f8; }}
QPushButton#Secondary:disabled {{ color: #9aa9b8; border-color: #e6ecf3; }}
QPushButton#Ghost {{
    background: transparent;
    color: #5d7085;
    border: none;
    border-radius: 9px;
    padding: 7px 14px;
}}
QPushButton#Ghost:hover {{ background: #eaf0f6; color: {PALETTE['navy']}; }}

/* ---------------- inputs ---------------- */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background: #ffffff;
    border: 1px solid #d3dfec;
    border-radius: 9px;
    padding: 7px 11px;
    selection-background-color: {PALETTE['accent']};
}}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {{
    border-color: #b8cadb;
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border: 1px solid {PALETTE['accent']};
    background: #fbfeff;
}}
QLineEdit:read-only {{ background: #f5f9fc; color: #5d7085; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{
    background: #ffffff;
    border: 1px solid #d7e1ec;
    border-radius: 8px;
    selection-background-color: {PALETTE['accent_soft']};
    selection-color: {PALETTE['navy']};
    padding: 4px;
}}
QPlainTextEdit, QTextBrowser {{
    background: {PALETTE['surface_soft']};
    border: 1px solid #d7e1ec;
    border-radius: 11px;
    padding: 8px;
    selection-background-color: {PALETTE['accent']};
    selection-color: #ffffff;
}}
QCheckBox {{ spacing: 8px; color: #3f5168; }}
QCheckBox::indicator {{
    width: 15px;
    height: 15px;
    border: 1px solid #c2d1e0;
    border-radius: 4px;
    background: #ffffff;
}}
QCheckBox::indicator:hover {{ border-color: {PALETTE['accent']}; }}
QCheckBox::indicator:checked {{
    background: {PALETTE['accent']};
    border-color: {PALETTE['accent']};
    image: none;
}}

/* ---------------- tables ---------------- */
QTableView {{
    background: #ffffff;
    border: 1px solid {PALETTE['border']};
    border-radius: 11px;
    gridline-color: #edf2f8;
    selection-background-color: #e0eef4;
    selection-color: #08303f;
    alternate-background-color: #fafcfe;
}}
QTableView::item {{ padding: 4px 8px; }}
QTableView::item:hover {{ background: #f3f9fc; }}
QHeaderView::section {{
    background: #f5f9fd;
    color: #44576d;
    border: none;
    border-bottom: 1px solid {PALETTE['border']};
    border-left: 1px solid #eef3f9;
    padding: 8px 6px;
    font-weight: 700;
    font-size: 9pt;
}}
QTableCornerButton::section {{ background: #f5f9fd; border: none; }}

/* ---------------- tabs ---------------- */
QTabWidget::pane {{ border: none; background: transparent; }}
QTabBar {{ qproperty-drawBase: 0; }}
QTabBar::tab {{
    background: #eef3f9;
    color: #5b6c81;
    border: 1px solid transparent;
    border-radius: 9px;
    padding: 8px 18px;
    margin-left: 5px;
    margin-bottom: 4px;
    font-weight: 600;
}}
QTabBar::tab:hover {{ color: {PALETTE['navy']}; background: #e6eef6; }}
QTabBar::tab:selected {{
    background: #ffffff;
    color: {PALETTE['accent']};
    border: 1px solid #cfe0ea;
}}

/* ---------------- misc ---------------- */
QProgressBar {{
    background: #e4ecf4;
    border: none;
    border-radius: 5px;
    max-height: 9px;
    min-height: 9px;
    text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {PALETTE['accent']}, stop:1 {PALETTE['accent_bright']});
    border-radius: 5px;
}}
QStatusBar {{
    background: #ffffff;
    border-top: 1px solid {PALETTE['border']};
    color: #5d7085;
    font-size: 9pt;
}}
QStatusBar::item {{ border: none; }}
QMenuBar {{
    background: #ffffff;
    border-bottom: 1px solid {PALETTE['border']};
    padding: 2px 6px;
}}
QMenuBar::item {{ padding: 6px 12px; background: transparent; border-radius: 7px; }}
QMenuBar::item:selected {{ background: #eef4f9; }}
QMenu {{
    background: #ffffff;
    border: 1px solid #dde5ee;
    border-radius: 9px;
    padding: 6px;
}}
QMenu::item {{ padding: 7px 12px; border-radius: 7px; }}
QMenu::item:selected {{ background: #eef4f9; }}
QMenu::separator {{ height: 1px; background: #eef3f8; margin: 5px 8px; }}
QToolBar {{ background: transparent; border: none; spacing: 2px; }}
QScrollBar:vertical {{ background: #f4f8fc; width: 9px; margin: 2px; border-radius: 4px; }}
QScrollBar::handle:vertical {{ background: #c6d4e2; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #a9bccf; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollBar:horizontal {{ background: #f4f8fc; height: 9px; margin: 2px; border-radius: 4px; }}
QScrollBar::handle:horizontal {{ background: #c6d4e2; border-radius: 4px; min-width: 30px; }}
QScrollBar::handle:horizontal:hover {{ background: #a9bccf; }}
QSplitter::handle {{ background: transparent; }}
"""


def light_palette() -> QPalette:
    """A light palette, independent of the OS dark-mode setting.

    Windows in dark mode hands the application a dark base colour, which shows
    through every area the stylesheet does not paint (the empty part of a
    table, a scrollbar groove, a dialog).
    """
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(PALETTE["canvas"]))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(PALETTE["text"]))
    palette.setColor(QPalette.ColorRole.Base, QColor(PALETTE["surface"]))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#fafcfe"))
    palette.setColor(QPalette.ColorRole.Text, QColor(PALETTE["text"]))
    palette.setColor(QPalette.ColorRole.Button, QColor(PALETTE["surface"]))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(PALETTE["text"]))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(PALETTE["accent"]))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(PALETTE["navy"]))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(PALETTE["muted"]))
    return palette


def apply_theme(app: QApplication, *, direction_rtl: bool = True) -> None:
    """Apply the whole visual identity of the app to ``app``."""
    from PySide6.QtCore import Qt

    app.setStyle("Fusion")
    app.setPalette(light_palette())
    app.setFont(QFont("Segoe UI", 10))
    if direction_rtl:
        app.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    app.setStyleSheet(APP_QSS)
