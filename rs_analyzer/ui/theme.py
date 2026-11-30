"""Central theme (QSS) of the application."""

from __future__ import annotations

PALETTE = {
    "canvas": "#eef2f6",
    "surface": "#ffffff",
    "border": "#e1e8f0",
    "text": "#152238",
    "muted": "#6b7a90",
    "navy": "#12263f",
    "navy_soft": "#1c3f63",
    "accent": "#0e7490",
    "accent_dark": "#0b5d75",
    "accent_soft": "#e6f2f5",
    "success": "#15803d",
    "warning": "#b45309",
    "danger": "#b91c1c",
    "chart_series": [
        "#0e7490",
        "#b45309",
        "#7c3aed",
        "#dc2626",
        "#15803d",
        "#1d4ed8",
        "#c2410c",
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
    border: none;
    padding: 6px 10px;
    border-radius: 6px;
}}

/* ---------------- sidebar ---------------- */
QFrame#Sidebar {{
    background: {PALETTE['navy']};
    border: none;
}}
QLabel#Brand {{
    color: #ffffff;
    font-size: 16pt;
    font-weight: 700;
}}
QLabel#BrandSub {{
    color: #8fa6c0;
    font-size: 8.5pt;
}}
QFrame#BrandRule {{
    background: #23405f;
    border: none;
    max-height: 1px;
}}
QPushButton#Nav {{
    color: #c3d4e6;
    background: transparent;
    border: none;
    border-radius: 9px;
    padding: 11px 14px;
    text-align: right;
    font-size: 10.5pt;
}}
QPushButton#Nav:hover {{
    background: rgba(255, 255, 255, 0.07);
    color: #ffffff;
}}
QPushButton#Nav:checked {{
    background: {PALETTE['navy_soft']};
    color: #ffffff;
    font-weight: 700;
}}
QLabel#SidebarFoot {{
    color: #7f95ae;
    font-size: 8.5pt;
}}

/* ---------------- header ---------------- */
QFrame#Header {{
    background: {PALETTE['surface']};
    border: none;
    border-bottom: 1px solid {PALETTE['border']};
}}
QLabel#PageTitle {{
    font-size: 15pt;
    font-weight: 700;
    color: {PALETTE['navy']};
}}
QLabel#PageSub {{
    font-size: 9pt;
    color: {PALETTE['muted']};
}}
QLabel#Chip {{
    background: {PALETTE['accent_soft']};
    color: {PALETTE['accent']};
    border-radius: 10px;
    padding: 5px 12px;
    font-size: 9pt;
    font-weight: 600;
}}
QLabel#ChipWarn {{
    background: #fff4e0;
    color: {PALETTE['warning']};
    border-radius: 10px;
    padding: 5px 12px;
    font-size: 9pt;
    font-weight: 600;
}}

/* ---------------- cards ---------------- */
QFrame#Card {{
    background: {PALETTE['surface']};
    border: 1px solid {PALETTE['border']};
    border-radius: 12px;
}}
QFrame#CardTight {{
    background: {PALETTE['surface']};
    border: 1px solid {PALETTE['border']};
    border-radius: 10px;
}}
QLabel#SectionTitle {{
    font-size: 11pt;
    font-weight: 700;
    color: {PALETTE['navy']};
}}
QLabel#CardTitle {{
    font-size: 9pt;
    color: {PALETTE['muted']};
}}
QLabel#CardValue {{
    font-size: 17pt;
    font-weight: 700;
    color: {PALETTE['navy']};
}}
QLabel#CardUnit {{
    font-size: 9pt;
    color: #82909f;
}}
QLabel#Hint {{
    color: #7a8798;
    font-size: 9pt;
}}
QLabel#FieldLabel {{
    color: #44556b;
    font-size: 9.5pt;
}}
QLabel#Mono {{
    font-family: "Consolas", "Courier New", monospace;
    color: #44556b;
    font-size: 9pt;
}}

/* ---------------- buttons ---------------- */
QPushButton#Primary {{
    background: {PALETTE['accent']};
    color: #ffffff;
    border: none;
    border-radius: 9px;
    padding: 9px 20px;
    font-weight: 700;
}}
QPushButton#Primary:hover {{ background: {PALETTE['accent_dark']}; }}
QPushButton#Primary:pressed {{ background: #094c60; }}
QPushButton#Primary:disabled {{ background: #b9c8d3; color: #f2f6f9; }}
QPushButton#Secondary {{
    background: #ffffff;
    color: #1c3a55;
    border: 1px solid #cfdae6;
    border-radius: 9px;
    padding: 8px 18px;
    font-weight: 600;
}}
QPushButton#Secondary:hover {{ background: #f2f7fb; border-color: #a9bccf; }}
QPushButton#Secondary:disabled {{ color: #9aa9b8; border-color: #e2e9f0; }}
QPushButton#Ghost {{
    background: transparent;
    color: #5d7085;
    border: none;
    border-radius: 8px;
    padding: 7px 14px;
}}
QPushButton#Ghost:hover {{ background: #eaf0f6; color: {PALETTE['navy']}; }}

/* ---------------- inputs ---------------- */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background: #ffffff;
    border: 1px solid #d7e1ec;
    border-radius: 8px;
    padding: 7px 10px;
    selection-background-color: {PALETTE['accent']};
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border: 1px solid {PALETTE['accent']};
}}
QLineEdit:read-only {{ background: #f6f9fc; color: #5d7085; }}
QComboBox::drop-down {{ border: none; width: 20px; }}
QComboBox QAbstractItemView {{
    background: #ffffff;
    border: 1px solid #d7e1ec;
    selection-background-color: {PALETTE['accent_soft']};
    selection-color: {PALETTE['navy']};
    padding: 4px;
}}
QPlainTextEdit, QTextBrowser {{
    background: #fbfdff;
    border: 1px solid #d7e1ec;
    border-radius: 10px;
    padding: 8px;
    selection-background-color: {PALETTE['accent']};
    selection-color: #ffffff;
}}
QCheckBox {{ spacing: 7px; color: #41556b; }}
QCheckBox::indicator {{
    width: 15px;
    height: 15px;
    border: 1px solid #c6d4e1;
    border-radius: 4px;
    background: #ffffff;
}}
QCheckBox::indicator:checked {{
    background: {PALETTE['accent']};
    border-color: {PALETTE['accent']};
    image: none;
}}

/* ---------------- tables ---------------- */
QTableView {{
    background: #ffffff;
    border: 1px solid {PALETTE['border']};
    border-radius: 10px;
    gridline-color: #eef3f8;
    selection-background-color: #e2eff5;
    selection-color: #0b2b3c;
    alternate-background-color: #fafcfe;
}}
QTableView::item {{ padding: 4px 8px; }}
QHeaderView::section {{
    background: #f2f6fa;
    color: #41556b;
    border: none;
    border-bottom: 1px solid {PALETTE['border']};
    border-left: 1px solid #eef3f8;
    padding: 8px 6px;
    font-weight: 700;
    font-size: 9pt;
}}
QTableCornerButton::section {{ background: #f2f6fa; border: none; }}

/* ---------------- tabs ---------------- */
QTabWidget::pane {{ border: none; background: transparent; }}
QTabBar::tab {{
    background: transparent;
    color: {PALETTE['muted']};
    padding: 9px 20px;
    border-bottom: 2px solid transparent;
    font-weight: 600;
}}
QTabBar::tab:selected {{ color: {PALETTE['accent']}; border-bottom: 2px solid {PALETTE['accent']}; }}
QTabBar::tab:hover {{ color: {PALETTE['navy']}; }}

/* ---------------- misc ---------------- */
QProgressBar {{
    background: #e6edf4;
    border: none;
    border-radius: 4px;
    max-height: 8px;
    min-height: 8px;
    text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{ background: {PALETTE['accent']}; border-radius: 4px; }}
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
QMenuBar::item {{ padding: 6px 12px; background: transparent; border-radius: 6px; }}
QMenuBar::item:selected {{ background: #eef4f9; }}
QMenu {{ background: #ffffff; border: 1px solid #dde5ee; padding: 6px; }}
QMenu::item {{ padding: 7px 26px 7px 12px; border-radius: 6px; }}
QMenu::item:selected {{ background: #eef4f9; }}
QMenu::separator {{ height: 1px; background: #eef3f8; margin: 5px 8px; }}
QToolBar {{ background: transparent; border: none; spacing: 2px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #cbd8e4; border-radius: 5px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #adc0d2; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #cbd8e4; border-radius: 5px; min-width: 30px; }}
QScrollBar::handle:horizontal:hover {{ background: #adc0d2; }}
QSplitter::handle {{ background: transparent; }}
"""
