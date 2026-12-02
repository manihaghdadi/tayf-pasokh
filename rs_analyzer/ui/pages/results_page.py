"""Results page: sortable/searchable table and CSV / Excel / report export."""

from __future__ import annotations

import datetime as _dt
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QSortFilterProxyModel, Qt, Signal
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from ...core.engine import AnalysisResult
from ...core.export import (
    COLUMNS,
    SHORT_HEADERS,
    export_csv,
    export_excel,
    export_report_html,
)
from ..export_pdf import export_report_pdf
from ..theme import PALETTE
from ..widgets.cards import StatCard


class _TableProxy(QSortFilterProxyModel):
    """Numeric sorting plus a free-text search over every column."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setSortRole(Qt.ItemDataRole.UserRole)
        self._needle = ""
        self._damping: float | None = None

    def _refresh(self) -> None:
        # Qt 6.10 deprecated invalidateFilter(); the begin/end pair is the
        # replacement and is also what keeps the row mapping consistent.
        if hasattr(self, "beginFilterChange"):
            self.beginFilterChange()
            self.endFilterChange(QSortFilterProxyModel.Direction.Rows)
        else:  # pragma: no cover - older Qt
            self.invalidateFilter()

    def set_needle(self, text: str) -> None:
        self._needle = text.strip().lower()
        self._refresh()

    def set_damping(self, damping: float | None) -> None:
        self._damping = damping
        self._refresh()

    def filterAcceptsRow(self, source_row: int, source_parent) -> bool:  # noqa: ANN001
        model = self.sourceModel()
        if model is None:
            return True
        if self._damping is not None:
            item = model.item(source_row, 1)
            value = item.data(Qt.ItemDataRole.UserRole) if item else None
            if value is None or abs(float(value) - self._damping) > 1e-9:
                return False
        if not self._needle:
            return True
        for column in range(model.columnCount()):
            item = model.item(source_row, column)
            if item is not None and self._needle in item.text().lower():
                return True
        return False


class ResultsPage(QWidget):
    status_message = Signal(str)

    def __init__(
        self,
        parent: QWidget | None = None,
        image_provider: Callable[[], dict[str, bytes]] | None = None,
    ) -> None:
        super().__init__(parent)
        self._result: AnalysisResult | None = None
        self._image_provider = image_provider

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 18)
        root.setSpacing(12)
        cards = QGridLayout()
        cards.setHorizontalSpacing(12)
        self.cards = {
            "psa": StatCard("بیشینه PSA", "g", PALETTE["warning"], self),
            "tpsa": StatCard("دوره در بیشینه PSA", "s", PALETTE["success"], self),
            "psv": StatCard("بیشینه PSV", "m/s", PALETTE["accent"], self),
            "sd": StatCard("بیشینه Sd", "m", "#7c3aed", self),
        }
        for col, key in enumerate(("psa", "tpsa", "psv", "sd")):
            cards.addWidget(self.cards[key], 0, col)
        root.addLayout(cards)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(9)
        self.search_edit = QLineEdit(self)
        self.search_edit.setPlaceholderText("جستجو در جدول…")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setMinimumWidth(220)
        self.search_edit.textChanged.connect(self._on_search)

        self.damping_combo = QComboBox(self)
        self.damping_combo.setMinimumWidth(150)
        self.damping_combo.addItem("همه میرایی‌ها", None)
        self.damping_combo.currentIndexChanged.connect(self._on_damping_filter)

        self.csv_btn = QPushButton("خروجی CSV", self)
        self.csv_btn.setObjectName("Secondary")
        self.excel_btn = QPushButton("خروجی Excel", self)
        self.excel_btn.setObjectName("Secondary")
        self.report_btn = QPushButton("گزارش HTML", self)
        self.report_btn.setObjectName("Secondary")
        self.pdf_btn = QPushButton("گزارش PDF", self)
        self.pdf_btn.setObjectName("Primary")
        for btn in (self.csv_btn, self.excel_btn, self.report_btn, self.pdf_btn):
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setEnabled(False)
        self.csv_btn.clicked.connect(self.export_csv)
        self.excel_btn.clicked.connect(self.export_excel)
        self.report_btn.clicked.connect(self.export_report)
        self.pdf_btn.clicked.connect(self.export_pdf)

        toolbar.addWidget(self.search_edit)
        toolbar.addWidget(self.damping_combo)
        toolbar.addStretch(1)
        toolbar.addWidget(self.csv_btn)
        toolbar.addWidget(self.excel_btn)
        toolbar.addWidget(self.report_btn)
        toolbar.addWidget(self.pdf_btn)
        root.addLayout(toolbar)

        table_card = QFrame(self)
        table_card.setObjectName("Card")
        table_lay = QVBoxLayout(table_card)
        table_lay.setContentsMargins(10, 10, 10, 8)
        table_lay.setSpacing(4)

        self.model = QStandardItemModel(0, len(COLUMNS), self)
        self.model.setHorizontalHeaderLabels(SHORT_HEADERS)
        for column, (_key, label, _fmt) in enumerate(COLUMNS):
            self.model.setHeaderData(
                column, Qt.Orientation.Horizontal, label, Qt.ItemDataRole.ToolTipRole
            )
        self.proxy = _TableProxy(self)
        self.proxy.setSourceModel(self.model)

        self.table = QTableView(table_card)
        self.table.setModel(self.proxy)
        self.table.setSortingEnabled(True)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(28)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        header.setHighlightSections(False)
        header.setSortIndicatorShown(True)
        table_lay.addWidget(self.table, 1)
        root.addWidget(table_card, 1)

        self.footer = QLabel("پس از اجرای تحلیل، نتایج در این جدول نمایش داده می‌شود.", self)
        self.footer.setObjectName("Hint")
        root.addWidget(self.footer)

    # ------------------------------------------------------------------
    def set_result(self, result: AnalysisResult) -> None:
        self._result = result
        self._fill_model(result)
        self._update_cards(result)
        self._update_damping_combo(result)
        for btn in (self.csv_btn, self.excel_btn, self.report_btn, self.pdf_btn):
            btn.setEnabled(True)
        self._update_footer()

    def clear(self) -> None:
        self._result = None
        self.model.removeRows(0, self.model.rowCount())
        for card in self.cards.values():
            card.set_value("—")
        for btn in (self.csv_btn, self.excel_btn, self.report_btn, self.pdf_btn):
            btn.setEnabled(False)
        self.footer.setText("پس از اجرای تحلیل، نتایج در این جدول نمایش داده می‌شود.")

    def _fill_model(self, result: AnalysisResult) -> None:
        self.model.removeRows(0, self.model.rowCount())
        self.model.setHorizontalHeaderLabels(SHORT_HEADERS)
        for row in result.rows():
            items: list[QStandardItem] = []
            for column, value in enumerate(row):
                item = QStandardItem(self._format(column, value))
                item.setData(float(value), Qt.ItemDataRole.UserRole)
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                items.append(item)
            self.model.appendRow(items)
        self.table.sortByColumn(0, Qt.SortOrder.AscendingOrder)

    _FORMATS = (".4f", "g", ".6f", ".5f", ".4f", ".4f", ".5f", ".4f")

    @classmethod
    def _format(cls, column: int, value: float) -> str:
        return format(value, cls._FORMATS[column])

    def _update_cards(self, result: AnalysisResult) -> None:
        peak = result.peaks()[0]
        self.cards["psa"].set_value(f"{peak.max_psa_g:.4f}", f"ζ = {peak.damping:g}%")
        self.cards["tpsa"].set_value(f"{peak.t_at_max_psa:.3f}")
        self.cards["psv"].set_value(f"{peak.max_psv:.4f}")
        self.cards["sd"].set_value(f"{peak.max_sd:.5f}")

    def _update_damping_combo(self, result: AnalysisResult) -> None:
        current = self.damping_combo.currentData()
        self.damping_combo.blockSignals(True)
        self.damping_combo.clear()
        self.damping_combo.addItem("همه میرایی‌ها", None)
        for spectrum in result.spectra:
            self.damping_combo.addItem(f"ζ = {spectrum.damping_percent:g}%", spectrum.damping_percent)
        index = self.damping_combo.findData(current)
        self.damping_combo.setCurrentIndex(index if index >= 0 else 0)
        self.damping_combo.blockSignals(False)

    def _update_footer(self) -> None:
        if self._result is None:
            return
        shown = self.proxy.rowCount()
        total = self._result.total_points()
        self.footer.setText(
            f"{shown} سطر نمایش داده شده از {total} سطر  |  "
            f"زمان محاسبه: {self._result.elapsed:.2f} ثانیه"
        )

    # ------------------------------------------------------------------
    def _on_search(self, text: str) -> None:
        self.proxy.set_needle(text)
        self._update_footer()

    def _on_damping_filter(self, _index: int) -> None:
        self.proxy.set_damping(self.damping_combo.currentData())
        self._update_footer()

    # ------------------------------------------------------------------
    def _default_path(self, suffix: str) -> str:
        stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M")
        return f"spectrum_results_{stamp}{suffix}"

    def export_csv(self) -> None:
        if self._result is None:
            QMessageBox.information(self, "خروجی CSV", "ابتدا تحلیل را اجرا کنید.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "ذخیره نتایج (CSV)", self._default_path(".csv"), "فایل CSV (*.csv)"
        )
        if not path:
            return
        if not path.lower().endswith(".csv"):
            path += ".csv"
        try:
            export_csv(self._result, path)
        except Exception as exc:
            QMessageBox.critical(self, "خطا در ذخیره", str(exc))
            return
        self.status_message.emit(f"خروجی CSV ذخیره شد: {path}")

    def export_excel(self) -> None:
        if self._result is None:
            QMessageBox.information(self, "خروجی Excel", "ابتدا تحلیل را اجرا کنید.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "ذخیره نتایج (Excel)", self._default_path(".xlsx"), "کارپوشه Excel (*.xlsx)"
        )
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        try:
            export_excel(self._result, path)
        except Exception as exc:
            QMessageBox.critical(self, "خطا در ذخیره", str(exc))
            return
        self.status_message.emit(f"خروجی Excel ذخیره شد: {path}")

    def export_pdf(self) -> None:
        if self._result is None:
            QMessageBox.information(self, "گزارش PDF", "ابتدا تحلیل را اجرا کنید.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "ذخیره گزارش PDF", self._default_path(".pdf"), "PDF (*.pdf)"
        )
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        images = self._image_provider() if self._image_provider else {}
        try:
            export_report_pdf(self._result, path, images)
        except Exception as exc:
            QMessageBox.critical(self, "خطا در ذخیره", str(exc))
            return
        self.status_message.emit(f"گزارش PDF ذخیره شد: {path}")

    def export_report(self) -> None:
        if self._result is None:
            QMessageBox.information(self, "گزارش", "ابتدا تحلیل را اجرا کنید.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "ذخیره گزارش", self._default_path(".html"), "گزارش HTML (*.html)"
        )
        if not path:
            return
        if not path.lower().endswith(".html"):
            path += ".html"
        images = self._image_provider() if self._image_provider else {}
        try:
            export_report_html(self._result, path, images)
        except Exception as exc:
            QMessageBox.critical(self, "خطا در ذخیره", str(exc))
            return
        self.status_message.emit(f"گزارش ذخیره شد: {path}")
