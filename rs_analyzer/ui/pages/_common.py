"""Small helpers shared by the earthquake-module pages."""

from __future__ import annotations

from typing import Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QGridLayout,
    QLabel,
    QLineEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...core.motion import parse_number
from ..widgets.chart import ChartPanel


def card(parent: QWidget | None = None) -> QFrame:
    frame = QFrame(parent)
    frame.setObjectName("Card")
    return frame


def card_body(frame: QFrame, title: str | None = None, spacing: int = 9) -> QVBoxLayout:
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(16, 14, 16, 14)
    lay.setSpacing(spacing)
    if title:
        label = QLabel(title, frame)
        label.setObjectName("SectionTitle")
        lay.addWidget(label)
    return lay


def field(
    grid: QGridLayout,
    row: int,
    label: str,
    widget: QWidget,
    tip: str = "",
) -> None:
    text = QLabel(label, grid.parentWidget())
    text.setObjectName("FieldLabel")
    if tip:
        text.setToolTip(tip)
        widget.setToolTip(tip)
    grid.addWidget(text, row, 0)
    grid.addWidget(widget, row, 1)


def num_edit(text: str, parent: QWidget | None = None, width: int = 110) -> QLineEdit:
    edit = QLineEdit(text, parent)
    edit.setFixedWidth(width)
    edit.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
    return edit


def read_float(edit: QLineEdit, name: str) -> float:
    text = edit.text().strip()
    if not text:
        raise ValueError(f"مقدار «{name}» وارد نشده است.")
    try:
        return parse_number(text)
    except ValueError:
        raise ValueError(f"مقدار «{name}» عدد معتبر نیست.") from None


def table(headers: Sequence[str], parent: QWidget | None = None) -> QTableWidget:
    widget = QTableWidget(0, len(headers), parent)
    widget.setHorizontalHeaderLabels(list(headers))
    widget.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    widget.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    widget.setAlternatingRowColors(True)
    widget.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    widget.verticalHeader().setVisible(False)
    widget.horizontalHeader().setStretchLastSection(True)
    widget.setWordWrap(False)
    return widget


def fill_table(
    widget: QTableWidget,
    rows: Sequence[Sequence[object]],
    formats: Sequence[str] | None = None,
) -> None:
    widget.setRowCount(len(rows))
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            if isinstance(value, float) and formats and c < len(formats):
                text = format(value, formats[c])
            elif isinstance(value, float):
                text = f"{value:.6g}"
            else:
                text = str(value)
            item = QTableWidgetItem(text)
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            widget.setItem(r, c, item)
    widget.resizeColumnsToContents()


def chart(parent: QWidget | None = None, min_height: int = 260) -> ChartPanel:
    return ChartPanel(parent, min_height=min_height)


def hint(text: str, parent: QWidget | None = None) -> QLabel:
    label = QLabel(text, parent)
    label.setObjectName("Hint")
    label.setWordWrap(True)
    return label
