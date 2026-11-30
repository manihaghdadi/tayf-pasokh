"""Small reusable UI building blocks."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QBoxLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


class StatCard(QFrame):
    """A KPI card: coloured edge, title, big value and unit."""

    def __init__(
        self,
        title: str,
        unit: str = "",
        color: str = "#0e7490",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setMinimumHeight(88)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        edge = QFrame(self)
        edge.setFixedWidth(4)
        edge.setStyleSheet(f"background:{color};border:none;border-radius:2px;")
        outer.addWidget(edge)

        inner = QVBoxLayout()
        inner.setContentsMargins(14, 11, 14, 11)
        inner.setSpacing(3)

        self.title_label = QLabel(title, self)
        self.title_label.setObjectName("CardTitle")

        value_row = QHBoxLayout()
        value_row.setContentsMargins(0, 0, 0, 0)
        value_row.setSpacing(5)
        value_row.setDirection(QBoxLayout.Direction.RightToLeft)
        self.value_label = QLabel("—", self)
        self.value_label.setObjectName("CardValue")
        self.unit_label = QLabel(unit, self)
        self.unit_label.setObjectName("CardUnit")
        value_row.addWidget(self.value_label)
        value_row.addWidget(self.unit_label, 0, Qt.AlignmentFlag.AlignBottom)
        value_row.addStretch(1)

        inner.addWidget(self.title_label)
        inner.addLayout(value_row)
        outer.addLayout(inner, 1)

        self.hint_label = QLabel("", self)
        self.hint_label.setObjectName("Hint")
        self.hint_label.setVisible(False)

    def set_value(self, value: str, hint: str | None = None) -> None:
        self.value_label.setText(value)
        if hint is None:
            return
        if hint:
            self.title_label.setToolTip(hint)
            self.value_label.setToolTip(hint)
            self.setToolTip(hint)


class InfoRow(QWidget):
    """A label/value line used inside information cards."""

    def __init__(self, label: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.label = QLabel(label, self)
        self.label.setObjectName("FieldLabel")
        self.value = QLabel("—", self)
        self.value.setObjectName("Mono")
        self.value.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.label)
        row.addStretch(1)
        row.addWidget(self.value)

    def set_value(self, text: str) -> None:
        self.value.setText(text)


def section_title(text: str, parent: QWidget | None = None) -> QLabel:
    label = QLabel(text, parent)
    label.setObjectName("SectionTitle")
    return label


def page_heading(title: str, subtitle: str, parent: QWidget | None = None) -> QWidget:
    box = QWidget(parent)
    lay = QVBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(2)
    t = QLabel(title, box)
    t.setObjectName("PageTitle")
    s = QLabel(subtitle, box)
    s.setObjectName("PageSub")
    lay.addWidget(t)
    lay.addWidget(s)
    return box
