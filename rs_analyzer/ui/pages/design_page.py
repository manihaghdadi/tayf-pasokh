"""Design spectrum page and multi-record mean spectrum by soil class."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...core.design_spectrum import (
    available_soil_types,
    design_spectrum_2800,
    group_by_soil,
    load_coefficients,
    mean_std_spectra,
    normalize_to_pga,
)
from ...core.engine import AnalysisResult, MotionData, response_spectrum
from ...core.motion import read_csv_motion
from ...core.record_tools import read_at2
from ..theme import PALETTE
from ..widgets.cards import StatCard
from ..widgets.chart import ChartPanel
from ._common import card, card_body, field, hint, num_edit, read_float


class DesignPage(QWidget):
    status_message = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._result: AnalysisResult | None = None
        self._records: list[tuple[str, str, MotionData]] = []
        self._design = None

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 18)
        root.setSpacing(12)
        self.tabs = QTabWidget(self)
        self.tabs.addTab(self._build_design_tab(), "طیف طرح")
        self.tabs.addTab(self._build_multi_tab(), "چند رکورد و خاک")
        root.addWidget(self.tabs, 1)

    # ------------------------------------------------------------------
    def _build_design_tab(self) -> QWidget:
        page = QWidget(self)
        lay = QHBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)

        controls = card(page)
        controls.setFixedWidth(320)
        body = card_body(controls, "پارامترهای طیف طرح", scroll=True)
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        self.sds_edit = num_edit("0.8", controls)
        self.sd1_edit = num_edit("0.5", controls)
        self.npoints_edit = num_edit("200", controls)
        field(grid, 0, "SDS (g)", self.sds_edit, "شتاب طیفی در ناحیهٔ ثابت")
        field(grid, 1, "SD1 (g·s)", self.sd1_edit, "شتاب طیفی در دورهٔ ۱ ثانیه")
        field(grid, 2, "تعداد نقاط", self.npoints_edit)
        body.addLayout(grid)

        run_btn = QPushButton("رسم طیف طرح", controls)
        run_btn.setObjectName("Primary")
        run_btn.clicked.connect(self.compute_design)
        body.addWidget(run_btn)

        coeff_btn = QPushButton("بارگذاری فایل ضرایب ۲۸۰۰ (JSON)", controls)
        coeff_btn.setObjectName("Secondary")
        coeff_btn.clicked.connect(self.load_coeff_file)
        body.addWidget(coeff_btn)
        self.coeff_label = QLabel("فایل ضرایب بارگذاری نشده است", controls)
        self.coeff_label.setObjectName("Hint")
        self.coeff_label.setWordWrap(True)
        body.addWidget(self.coeff_label)
        body.addStretch(1)
        body.addWidget(
            hint(
                "شکل سه‌شاخه با T₀ = 0.2·SD1/SDS و Ts = SD1/SDS رسم می‌شود. "
                "ضرایب رسمی استاندارد ۲۸۰۰ در برنامه ذخیره نشده‌اند؛ باید از متن "
                "آیین‌نامه در فایل JSON وارد شوند.",
                controls,
            )
        )
        lay.addWidget(controls)

        results = card(page)
        body = card_body(results, "طیف طرح و مقایسه با طیف پاسخ رکورد")
        cards = QHBoxLayout()
        self.design_cards = {
            "t0": StatCard("T₀ (s)", color=PALETTE["accent"]),
            "ts": StatCard("Ts (s)", color=PALETTE["navy_soft"]),
            "sds": StatCard("SDS (g)", color=PALETTE["success"]),
            "sd1": StatCard("SD1 (g·s)", color=PALETTE["warning"]),
        }
        for widget in self.design_cards.values():
            cards.addWidget(widget)
        body.addLayout(cards)
        self.design_panel = ChartPanel(results, min_height=320)
        self.design_panel.set_title_fa("طیف طرح سه‌شاخه")
        body.addWidget(self.design_panel, 1)
        lay.addWidget(results, 1)
        return page

    def _build_multi_tab(self) -> QWidget:
        page = QWidget(self)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        top = QHBoxLayout()
        add_btn = QPushButton("افزودن رکوردها (AT2/CSV)", page)
        add_btn.setObjectName("Secondary")
        add_btn.clicked.connect(self.add_records)
        clear_btn = QPushButton("پاک کردن فهرست", page)
        clear_btn.setObjectName("Ghost")
        clear_btn.clicked.connect(self.clear_records)
        self.zeta_edit = num_edit("5", page, 70)
        run_btn = QPushButton("محاسبهٔ میانگین و انحراف معیار", page)
        run_btn.setObjectName("Primary")
        run_btn.clicked.connect(self.compute_multi)
        zeta_label = QLabel("میرایی ζ (%)", page)
        zeta_label.setObjectName("FieldLabel")
        top.addWidget(add_btn)
        top.addWidget(clear_btn)
        top.addStretch(1)
        top.addWidget(zeta_label)
        top.addWidget(self.zeta_edit)
        top.addWidget(run_btn)
        lay.addLayout(top)

        self.record_table = QTableWidget(0, 3, page)
        self.record_table.setHorizontalHeaderLabels(["فایل", "گروه خاک", "PGA (g)"])
        self.record_table.horizontalHeader().setStretchLastSection(True)
        self.record_table.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
        )
        self.record_table.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.record_table.setMaximumHeight(170)
        lay.addWidget(self.record_table)

        self.multi_panel = ChartPanel(page, min_height=280)
        self._show_empty_multi()
        lay.addWidget(self.multi_panel, 1)
        self.multi_note = hint(
            "هر رکورد به PGA خودش نرمال می‌شود (Sa/PGA). گروه خاک را در جدول "
            "ویرایش کنید؛ با کمتر از ۳ رکورد، میانگین و انحراف معیار معنادار نیست.",
            page,
        )
        lay.addWidget(self.multi_note)
        return page

    # ------------------------------------------------------------------
    def set_result(self, result: AnalysisResult) -> None:
        self._result = result
        if self._design is not None:
            self.compute_design()

    def compute_design(self) -> None:
        try:
            sds = read_float(self.sds_edit, "SDS")
            sd1 = read_float(self.sd1_edit, "SD1")
            n = int(round(read_float(self.npoints_edit, "تعداد نقاط")))
            periods = np.geomspace(0.01, 4.0, max(n, 10))
            design = design_spectrum_2800(periods, sds, sd1)
        except ValueError as exc:
            QMessageBox.warning(self, "ورودی نامعتبر", str(exc))
            return
        self._design = design
        self.design_cards["t0"].set_value(f"{design.t0:.4f}")
        self.design_cards["ts"].set_value(f"{design.ts:.4f}")
        self.design_cards["sds"].set_value(f"{design.sds:.4f}")
        self.design_cards["sd1"].set_value(f"{design.sd1:.4f}")

        canvas = self.design_panel.canvas
        canvas.clear_axes()
        canvas.set_labels("Design spectrum", "Period T (s)", "Sa (g)")
        canvas.add_series(
            design.periods, design.sa_g, label="design spectrum", color=PALETTE["danger"],
            linewidth=2.0,
        )
        if self._result is not None and self._result.spectra:
            for index, spectrum in enumerate(self._result.spectra[:2]):
                canvas.add_series(
                    spectrum.periods,
                    spectrum.psa_g,
                    label=f"record ζ={spectrum.damping_percent:g}%",
                    color=PALETTE["chart_series"][index],
                    linewidth=1.2,
                )
        canvas.ax.axvline(design.t0, color="#b9c6d4", linewidth=0.8, linestyle=":")
        canvas.ax.axvline(design.ts, color="#b9c6d4", linewidth=0.8, linestyle=":")
        canvas.finalize(legend=True, log_x=True)
        self.status_message.emit(
            f"طیف طرح: T₀ = {design.t0:.3f} s، Ts = {design.ts:.3f} s"
        )

    def load_coeff_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "فایل ضرایب ۲۸۰۰", "", "JSON (*.json)"
        )
        if not path:
            return
        try:
            coefficients = load_coefficients(path)
        except Exception as exc:
            QMessageBox.critical(self, "خطا در فایل ضرایب", str(exc))
            return
        soils = available_soil_types(coefficients)
        if soils:
            self.coeff_label.setText("گروه‌های خاک در فایل: " + "، ".join(soils))
        else:
            self.coeff_label.setText(
                "فایل بارگذاری شد اما گروه‌های خاک خالی است؛ ضرایب رسمی را وارد کنید."
            )
        self.status_message.emit("فایل ضرایب ۲۸۰۰ بارگذاری شد.")

    # ------------------------------------------------------------------
    def add_records(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "افزودن رکوردها",
            "",
            "رکورد (*.AT2 *.at2 *.csv *.txt *.dat);;همه فایل‌ها (*.*)",
        )
        for path in paths:
            try:
                motion = (
                    read_at2(path)
                    if Path(path).suffix.lower() in (".at2",)
                    else read_csv_motion(path, default_dt=0.01)
                )
            except Exception as exc:
                QMessageBox.warning(self, "رکورد خوانده نشد", f"{Path(path).name}\n{exc}")
                continue
            self._records.append((Path(path).name, "نامشخص", motion))
        self._refresh_record_table()

    def clear_records(self) -> None:
        self._records.clear()
        self._refresh_record_table()
        self._show_empty_multi()

    def _show_empty_multi(self) -> None:
        """Empty state as a Qt title: matplotlib cannot shape Persian text."""
        self.multi_panel.set_title_fa(
            "طیف‌های نرمال‌شده و میانگین گروه — هنوز رکوردی برای مقایسه افزوده نشده است"
        )
        self.multi_panel.canvas.empty_message("")

    def _refresh_record_table(self) -> None:
        self.record_table.setRowCount(len(self._records))
        for row, (name, soil, motion) in enumerate(self._records):
            for column, text in enumerate(
                (name, soil, f"{motion.pga_g:.4f}")
            ):
                item = QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if column != 1:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.record_table.setItem(row, column, item)
        self.record_table.resizeColumnsToContents()

    def _current_soils(self) -> list[str]:
        soils = []
        for row in range(self.record_table.rowCount()):
            item = self.record_table.item(row, 1)
            soils.append(item.text().strip() if item else "نامشخص")
        return soils

    def compute_multi(self) -> None:
        if not self._records:
            QMessageBox.information(self, "چند رکورد", "ابتدا رکوردها را اضافه کنید.")
            return
        try:
            zeta = read_float(self.zeta_edit, "میرایی") / 100.0
            if not (0 <= zeta < 1):
                raise ValueError("میرایی باید بین ۰ و ۱۰۰ درصد باشد.")
            periods = np.geomspace(0.02, 4.0, 80)
            soils = self._current_soils()
            normalised = []
            for (_name, _soil, motion), soil in zip(self._records, soils):
                spectrum = response_spectrum(
                    motion.acc_ms2(), motion.dt, periods, zeta
                )
                normalised.append((soil, normalize_to_pga(spectrum.psa_g, motion.pga_g)))
        except Exception as exc:
            QMessageBox.warning(self, "خطا در محاسبه", str(exc))
            return

        groups = group_by_soil(normalised)
        self.multi_panel.set_title_fa("طیف‌های نرمال‌شده و میانگین گروه")
        canvas = self.multi_panel.canvas
        canvas.clear_axes()
        canvas.set_labels("Sa/PGA", "Period T (s)", "Sa / PGA")
        warnings: list[str] = []
        for index, (name, group) in enumerate(groups.items()):
            color = PALETTE["chart_series"][index % len(PALETTE["chart_series"])]
            for curve in group.curves:
                canvas.add_series(
                    periods, curve, label=f"{name} (رکورد)", color=color,
                    linewidth=0.8, linestyle=":",
                )
            mean, _std, mean_plus = mean_std_spectra(group.curves)
            canvas.add_series(
                periods, mean, label=f"میانگین {name}", color=color, linewidth=1.8
            )
            if group.count >= 2:
                canvas.add_series(
                    periods, mean_plus, label=f"میانگین+σ {name}", color=color,
                    linewidth=0.9, linestyle="--",
                )
            if group.warning:
                warnings.append(group.warning)
        canvas.finalize(legend=True)
        if warnings:
            self.multi_note.setText(" ".join(warnings))
            self.status_message.emit(warnings[0])
        else:
            self.multi_note.setText(
                "رکوردها به PGA نرمال شده‌اند؛ میانگین و میانگین+انحراف معیار هر گروه رسم شد."
            )
            self.status_message.emit("میانگین طیف گروه‌ها محاسبه شد.")
