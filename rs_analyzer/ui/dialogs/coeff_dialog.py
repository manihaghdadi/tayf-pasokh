"""Editor of the Standard 2800 coefficient tables.

The tables live in a JSON file so the official numbers come from the code
text rather than from the program.  This dialog edits that file in place:
every soil row of ``Fs``, ``F1`` and ``FPGA`` is a grid row, and the
importance factors and ``TL`` are plain fields.  Nothing is written unless
the user saves.
"""

from __future__ import annotations

import copy
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ...core.design_spectrum import (
    DEFAULT_COEFFICIENTS_PATH,
    SOIL_LABELS,
    load_coefficients,
    save_coefficients,
)
from ...core.motion import parse_number


class CoefficientDialog(QDialog):
    """Edit ``Fs`` / ``F1`` / ``FPGA`` and the importance factors."""

    def __init__(self, coefficients: dict, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("ضرایب استاندارد ۲۸۰۰ — ویرایش")
        self.resize(760, 560)
        self._original = copy.deepcopy(coefficients)
        self._tables: dict[str, QTableWidget] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 14)
        root.setSpacing(10)

        note = QLabel(
            "مقادیر این جدول‌ها از متن آیین‌نامه (ویرایش پنجم) وارد شده‌اند. "
            "پیش از استفادهٔ طراحی، هر سطر را با نسخهٔ رسمی چاپ‌شده مقایسه کنید؛ "
            "برنامه اعدادی را که در فایل «نیازمند بازبینی» علامت خورده‌اند هشدار می‌دهد.",
            self,
        )
        note.setObjectName("Hint")
        note.setWordWrap(True)
        root.addWidget(note)

        tabs = QTabWidget(self)
        tables = coefficients.get("soil_tables", {})
        for key, title in (("fs", "Fs — دورهٔ کوتاه"), ("f1", "F1 — یک ثانیه"), ("fpga", "FPGA — شتاب بیشینه")):
            table_data = tables.get(key, {})
            if not table_data:
                continue
            tabs.addTab(self._build_table(key, table_data), title)
        root.addWidget(tabs, 1)

        form = QFormLayout()
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(6)
        self.importance_edits: dict[str, QLineEdit] = {}
        importance = coefficients.get("importance", {})
        row = QHBoxLayout()
        for group in ("1", "2", "3", "4"):
            edit = QLineEdit(str(importance.get(group, "")), self)
            edit.setFixedWidth(64)
            edit.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
            self.importance_edits[group] = edit
            row.addWidget(QLabel(f"گروه {group}", self))
            row.addWidget(edit)
        row.addStretch(1)
        form.addRow("ضریب اهمیت Ie", row)

        self.tl_edit = QLineEdit(str(coefficients.get("tl", 6.0)), self)
        self.tl_edit.setFixedWidth(64)
        self.tl_edit.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        form.addRow("TL (ثانیه)", self.tl_edit)
        root.addLayout(form)

        buttons = QDialogButtonBox(self)
        save_btn = QPushButton("ذخیره در فایل…", self)
        save_btn.setObjectName("Secondary")
        restore_btn = QPushButton("بازنشانی از فایل پیش‌فرض", self)
        restore_btn.setObjectName("Ghost")
        buttons.addButton(save_btn, QDialogButtonBox.ButtonRole.ActionRole)
        buttons.addButton(restore_btn, QDialogButtonBox.ButtonRole.ResetRole)
        buttons.addButton(QDialogButtonBox.StandardButton.Ok)
        buttons.addButton(QDialogButtonBox.StandardButton.Cancel)
        save_btn.clicked.connect(self.save_to_file)
        restore_btn.clicked.connect(self.restore_defaults)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    # ------------------------------------------------------------------
    def _build_table(self, key: str, table: dict) -> QWidget:
        xs = table.get("x", [])
        rows = table.get("rows", {})
        widget = QTableWidget(len(rows), len(xs) + 1, self)
        widget.setHorizontalHeaderLabels([f"{table.get('x_label', 'x')} = {x:g}" for x in xs])
        widget.setVerticalHeaderLabels([SOIL_LABELS.get(soil, soil).split("—")[0].strip() for soil in rows])
        widget.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
            | QAbstractItemView.EditTrigger.SelectedClicked
        )
        widget.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        for r, (_soil, values) in enumerate(rows.items()):
            for c, value in enumerate(values):
                item = QTableWidgetItem(f"{float(value):g}")
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                widget.setItem(r, c, item)
        widget.resizeColumnsToContents()
        widget.horizontalHeader().setStretchLastSection(True)
        self._tables[key] = widget
        return widget

    # ------------------------------------------------------------------
    def coefficients(self) -> dict:
        """The edited coefficient mapping (raises ValueError on bad input)."""
        data = copy.deepcopy(self._original)
        tables = data.setdefault("soil_tables", {})
        for key, widget in self._tables.items():
            table = tables.setdefault(key, {"x": []})
            rows = table.setdefault("rows", {})
            xs = table.get("x", [])
            for r, soil in enumerate(list(rows.keys())):
                values: list[float] = []
                for c in range(len(xs)):
                    item = widget.item(r, c)
                    text = item.text().strip() if item else ""
                    try:
                        values.append(parse_number(text))
                    except ValueError:
                        raise ValueError(
                            f"جدول {key}، سطر {soil}، ستون {c + 1}: «{text}» عدد نیست."
                        ) from None
                if len(values) != len(xs):
                    raise ValueError(f"جدول {key}: تعداد ستون‌ها با محور {table.get('x_label', 'x')} برابر نیست.")
                rows[soil] = values
        importance: dict[str, float] = {}
        for group, edit in self.importance_edits.items():
            text = edit.text().strip()
            if not text:
                continue
            try:
                importance[group] = parse_number(text)
            except ValueError:
                raise ValueError(f"ضریب اهمیت گروه {group} عدد نیست.") from None
        data["importance"] = importance
        try:
            data["tl"] = parse_number(self.tl_edit.text())
        except ValueError:
            raise ValueError("مقدار TL باید یک عدد باشد.") from None
        if not (0 < data["tl"] <= 20):
            raise ValueError("TL باید بین ۰ و ۲۰ ثانیه باشد.")
        return data

    def save_to_file(self) -> None:
        try:
            data = self.coefficients()
        except ValueError as exc:
            QMessageBox.warning(self, "ورودی نامعتبر", str(exc))
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "ذخیرهٔ ضرایب", str(Path(DEFAULT_COEFFICIENTS_PATH).name), "JSON (*.json)"
        )
        if not path:
            return
        try:
            save_coefficients(data, path)
        except Exception as exc:  # pragma: no cover - disk errors
            QMessageBox.critical(self, "خطا در ذخیره", str(exc))
            return
        QMessageBox.information(self, "ذخیره شد", f"ضرایب در {path} ذخیره شد.")

    def restore_defaults(self) -> None:
        try:
            data = load_coefficients()
        except Exception as exc:  # pragma: no cover - missing file
            QMessageBox.critical(self, "خطا", str(exc))
            return
        self._original = copy.deepcopy(data)
        for key, widget in self._tables.items():
            rows = data.get("soil_tables", {}).get(key, {}).get("rows", {})
            for r, (_soil, values) in enumerate(rows.items()):
                for c, value in enumerate(values):
                    widget.item(r, c).setText(f"{float(value):g}")
        for group, edit in self.importance_edits.items():
            edit.setText(str(data.get("importance", {}).get(group, "")))
        self.tl_edit.setText(str(data.get("tl", 6.0)))

    def accept(self) -> None:  # noqa: D102
        try:
            self._result = self.coefficients()
        except ValueError as exc:
            QMessageBox.warning(self, "ورودی نامعتبر", str(exc))
            return
        self._original = self._result
        super().accept()

    def result_coefficients(self) -> dict:
        """Coefficients accepted by the dialog (the original if untouched)."""
        return getattr(self, "_result", self._original)
