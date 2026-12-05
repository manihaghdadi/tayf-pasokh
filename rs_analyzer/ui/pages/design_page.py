"""Design spectrum of Standard 2800, record statistics and component
combination.

The page has three tabs:

* **طیف طرح ۲۸۰۰** — builds the spectrum of the 5th edition from ``Ss``/``S1``,
  the site soil type and the building importance group, with an editor for the
  coefficient tables.
* **چند رکورد و آماره‌ها** — mean, median, 16/84 percentiles and the lognormal
  spread of a set of records, grouped by soil description.
* **ترکیب مؤلفه‌ها** — SRSS and the 100/30 rule of two horizontal components.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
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
    SOIL_LABELS,
    available_soil_types,
    build_2800_spectrum,
    combine_spectra,
    group_by_soil,
    importance_factor,
    load_coefficients,
    normalize_to_pga,
    spectrum_statistics,
)
from ...core.engine import AnalysisResult, MotionData, response_spectrum
from ...core.motion import read_csv_motion
from ...core.record_tools import read_at2
from ..dialogs.coeff_dialog import CoefficientDialog
from ..theme import PALETTE
from ..widgets.cards import StatCard
from ..widgets.chart import ChartPanel
from ._common import card, card_body, field, fill_table, hint, num_edit, read_float, table

STAT_PERIODS = (0.05, 0.1, 0.2, 0.5, 1.0, 2.0, 3.0, 4.0)
COMPONENT_RULES = (("srss", "جذر مجموع مربعات (SRSS)"), ("percent30", "قاعدهٔ ۱۰۰/۳۰"))


def _read_motion(path: str) -> MotionData:
    if Path(path).suffix.lower() == ".at2":
        return read_at2(path)
    return read_csv_motion(path, default_dt=0.01)


class DesignPage(QWidget):
    status_message = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._result: AnalysisResult | None = None
        self._records: list[tuple[str, str, MotionData]] = []
        self._components: list[tuple[str, MotionData]] = []
        self._design = None
        self._coefficients = self._safe_coefficients()

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 18)
        root.setSpacing(12)
        self.tabs = QTabWidget(self)
        self.tabs.addTab(self._build_design_tab(), "طیف طرح ۲۸۰۰")
        self.tabs.addTab(self._build_multi_tab(), "چند رکورد و آماره‌ها")
        self.tabs.addTab(self._build_components_tab(), "ترکیب مؤلفه‌ها")
        root.addWidget(self.tabs, 1)

    @staticmethod
    def _safe_coefficients() -> dict:
        try:
            return load_coefficients()
        except Exception:  # pragma: no cover - missing/corrupt file
            return {"soil_tables": {}, "importance": {}, "tl": 6.0}

    # ------------------------------------------------------------------
    # tab 1 — Standard 2800 design spectrum
    # ------------------------------------------------------------------
    def _build_design_tab(self) -> QWidget:
        page = QWidget(self)
        lay = QHBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)

        controls = card(page)
        controls.setFixedWidth(330)
        body = card_body(controls, "پارامترهای طیف طرح", scroll=False)
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        self.ss_edit = num_edit("0.35", controls)
        self.s1_edit = num_edit("0.15", controls)
        self.npoints_edit = num_edit("200", controls)
        self.soil_combo = QComboBox(controls)
        for soil in ("I", "II", "III", "IV", "V", "VI"):
            self.soil_combo.addItem(SOIL_LABELS[soil], soil)
        self.soil_combo.setCurrentIndex(1)
        self.importance_combo = QComboBox(controls)
        for group in ("1", "2", "3", "4"):
            label = self._coefficients.get("importance_labels", {}).get(
                group, f"گروه {group}"
            )
            self.importance_combo.addItem(label, group)
        self.importance_combo.setCurrentIndex(2)
        field(grid, 0, "Ss (g)", self.ss_edit, "شتاب طیفی سنگ بستر در دورهٔ کوتاه")
        field(grid, 1, "S1 (g)", self.s1_edit, "شتاب طیفی سنگ بستر در ۱ ثانیه")
        field(grid, 2, "نوع زمین", self.soil_combo)
        field(grid, 3, "گروه اهمیت", self.importance_combo)
        field(grid, 4, "تعداد نقاط", self.npoints_edit)
        body.addLayout(grid)

        run_btn = QPushButton("ساخت طیف طرح ۲۸۰۰", controls)
        run_btn.setObjectName("Primary")
        run_btn.clicked.connect(self.compute_design)
        body.addWidget(run_btn)

        edit_btn = QPushButton("ویرایش ضرایب…", controls)
        edit_btn.setObjectName("Secondary")
        edit_btn.clicked.connect(self.edit_coefficients)
        body.addWidget(edit_btn)
        load_btn = QPushButton("بارگذاری فایل ضرایب (JSON)", controls)
        load_btn.setObjectName("Ghost")
        load_btn.clicked.connect(self.load_coeff_file)
        body.addWidget(load_btn)

        self.coeff_label = QLabel(self._coefficient_label(), controls)
        self.coeff_label.setObjectName("Hint")
        self.coeff_label.setWordWrap(True)
        body.addWidget(self.coeff_label)
        self.design_warning = QLabel("", controls)
        self.design_warning.setWordWrap(True)
        self.design_warning.setStyleSheet("color:#b45309;")
        body.addWidget(self.design_warning)
        body.addStretch(1)
        body.addWidget(
            hint(
                "طیف مطابق بندهای ۲-۳ تا ۲-۵ ویرایش پنجم: SDS = ۲/۳·Fs·Ss، "
                "SD1 = ۲/۳·F1·S1 (بدون Ie؛ Ie فقط در C = Sa × Ie / Ru و گروه طراحی لرزه‌ای)، "
                "شاخهٔ نزولی SD1/T و شاخهٔ بلندمدت "
                "SD1·TL/T² با TL = ۶ ثانیه.",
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
            "pga": StatCard("PGA سطح زمین (g)", color=PALETTE["danger"]),
        }
        for widget in self.design_cards.values():
            cards.addWidget(widget)
        body.addLayout(cards)
        self.design_panel = ChartPanel(results, min_height=320)
        self.design_panel.set_title_fa("طیف طرح استاندارد ۲۸۰۰ (بدون ضریب اهمیت)")
        body.addWidget(self.design_panel, 1)
        lay.addWidget(results, 1)
        return page

    def _coefficient_label(self) -> str:
        soils = available_soil_types(self._coefficients)
        if not soils:
            return "فایل ضرایب بارگذاری نشده است."
        unverified = self._coefficients.get("unverified", [])
        text = "ضرایب موجود برای خاک: " + "، ".join(soils)
        if unverified:
            text += f"  |  {len(unverified)} خانه نیازمند بازبینی است."
        return text

    def compute_design(self) -> None:
        try:
            ss = read_float(self.ss_edit, "Ss")
            s1 = read_float(self.s1_edit, "S1")
            count = int(round(read_float(self.npoints_edit, "تعداد نقاط")))
            soil = str(self.soil_combo.currentData())
            group = str(self.importance_combo.currentData())
            importance = importance_factor(self._coefficients, group)
            periods = np.geomspace(0.01, 8.0, max(count, 10))
            design = build_2800_spectrum(
                periods, ss, s1, soil, importance, self._coefficients
            )
        except ValueError as exc:
            QMessageBox.warning(self, "ورودی نامعتبر", str(exc))
            return
        except Exception as exc:  # pragma: no cover - coefficient file issues
            QMessageBox.critical(self, "خطا در ضرایب", str(exc))
            return

        self._design = design
        self.design_cards["t0"].set_value(f"{design.t0:.4f}")
        self.design_cards["ts"].set_value(f"{design.ts:.4f}")
        self.design_cards["sds"].set_value(f"{design.sds:.4f}")
        self.design_cards["sd1"].set_value(f"{design.sd1:.4f}")
        self.design_cards["pga"].set_value(f"{design.meta.get('pga_site_g', 0.0):.4f}")
        ie_note = (
            f"ضریب اهمیت Ie = {importance:g} روی نمودار طیف اثر ندارد (طیف برای Ie = 1 است)؛ "
            f"فقط در C = Sa·Ie/Ru و گروه طراحی لرزه‌ای (جدول ۶-۲) به کار می‌رود: "
            f"Ie·SDS = {design.meta['sds_ie']:.4f} g، Ie·SD1 = {design.meta['sd1_ie']:.4f} g."
        )
        unverified_note = (
            "ضرایب F1 برای خاک نوع "
            f"{soil} در فایل ضرایب «نیازمند بازبینی» علامت خورده‌اند؛ "
            "پیش از استفادهٔ طراحی آن را با متن رسمی مقایسه کنید. "
            if design.meta.get("unverified")
            else ""
        )
        self.design_warning.setText(unverified_note + ie_note)

        canvas = self.design_panel.canvas
        canvas.clear_axes()
        canvas.set_labels("", "دوره تناوب (s)", "Sa (g)")
        canvas.add_series(
            design.periods,
            design.sa_g,
            label="طیف طرح ۲۸۰۰",
            color=PALETTE["danger"],
            linewidth=2.0,
        )
        if self._result is not None and self._result.spectra:
            for index, spectrum in enumerate(self._result.spectra[:2]):
                canvas.add_series(
                    spectrum.periods,
                    spectrum.psa_g,
                    label=f"رکورد ζ={spectrum.damping_percent:g}%",
                    color=PALETTE["chart_series"][index],
                    linewidth=1.2,
                )
        canvas.ax.axvline(design.t0, color="#b9c6d4", linewidth=0.8, linestyle=":")
        canvas.ax.axvline(design.ts, color="#b9c6d4", linewidth=0.8, linestyle=":")
        canvas.ax.axvline(design.tl, color="#d7e0ea", linewidth=0.8, linestyle="--")
        canvas.finalize(legend=True, log_x=True)
        self.status_message.emit(
            f"طیف طرح: SDS = {design.sds:.3f} g، SD1 = {design.sd1:.3f} g·s، "
            f"Ts = {design.ts:.3f} s"
        )

    def edit_coefficients(self) -> None:
        dialog = CoefficientDialog(self._coefficients, self)
        if dialog.exec() == dialog.DialogCode.Accepted:
            self._coefficients = dialog.result_coefficients()
            self.coeff_label.setText(self._coefficient_label())
            self.compute_design()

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
        self._coefficients = coefficients
        self.coeff_label.setText(self._coefficient_label())
        if not available_soil_types(coefficients):
            self.coeff_label.setText(
                "فایل بارگذاری شد اما گروه‌های خاک خالی است؛ ضرایب رسمی را وارد کنید."
            )
        self.status_message.emit("فایل ضرایب ۲۸۰۰ بارگذاری شد.")

    # ------------------------------------------------------------------
    # tab 2 — many records and their statistics
    # ------------------------------------------------------------------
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
        run_btn = QPushButton("محاسبهٔ آماره‌ها", page)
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
        self.record_table.setMaximumHeight(150)
        lay.addWidget(self.record_table)

        self.multi_panel = ChartPanel(page, min_height=250)
        self._show_empty_multi()
        lay.addWidget(self.multi_panel, 1)

        self.stats_table = table(
            ["دوره (s)", "میانگین", "میانه", "صدک ۱۶", "صدک ۸۴", "σ_ln"], page
        )
        self.stats_table.setMaximumHeight(190)
        lay.addWidget(self.stats_table)

        self.multi_note = hint(
            "هر رکورد به PGA خودش نرمال می‌شود (Sa/PGA). گروه خاک را در جدول "
            "ویرایش کنید؛ با کمتر از ۳ رکورد، میانگین و انحراف معیار معنادار نیست.",
            page,
        )
        lay.addWidget(self.multi_note)
        return page

    def clear_records(self) -> None:
        self._records.clear()
        self._refresh_record_table()
        self._show_empty_multi()
        self.stats_table.setRowCount(0)

    def _show_empty_multi(self) -> None:
        """Empty state as a Qt title: matplotlib cannot shape Persian text."""
        self.multi_panel.set_title_fa(
            "طیف‌های نرمال‌شده و میانگین گروه — هنوز رکوردی برای مقایسه افزوده نشده است"
        )
        self.multi_panel.canvas.empty_message("")

    def add_records(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "افزودن رکوردها",
            "",
            "رکورد (*.AT2 *.at2 *.csv *.txt *.dat);;همه فایل‌ها (*.*)",
        )
        for path in paths:
            try:
                motion = _read_motion(path)
            except Exception as exc:
                QMessageBox.warning(self, "رکورد خوانده نشد", f"{Path(path).name}\n{exc}")
                continue
            self._records.append((Path(path).name, "نامشخص", motion))
        self._refresh_record_table()

    def _refresh_record_table(self) -> None:
        self.record_table.setRowCount(len(self._records))
        for row, (name, soil, motion) in enumerate(self._records):
            for column, text in enumerate((name, soil, f"{motion.pga_g:.4f}")):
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
            normalised: list[tuple[str, np.ndarray]] = []
            for (_name, _soil, motion), soil in zip(self._records, soils):
                spectrum = response_spectrum(
                    motion.acc_ms2(), motion.dt, periods, zeta
                )
                normalised.append(
                    (soil, normalize_to_pga(spectrum.psa_g, motion.pga_g))
                )
            stats = spectrum_statistics([curve for _soil, curve in normalised], periods)
        except Exception as exc:
            QMessageBox.warning(self, "خطا در محاسبه", str(exc))
            return

        groups = group_by_soil(normalised)
        self.multi_panel.set_title_fa("پوش صدک ۱۶–۸۴، میانه و میانگین گروه‌های خاک")
        canvas = self.multi_panel.canvas
        canvas.clear_axes()
        canvas.set_labels("", "دوره تناوب (s)", "Sa / PGA")
        warnings: list[str] = []
        for index, (name, group) in enumerate(groups.items()):
            color = PALETTE["chart_series"][index % len(PALETTE["chart_series"])]
            group_stats = spectrum_statistics(group.curves, periods)
            for curve in group.curves:
                canvas.add_series(
                    periods, curve, label="", color=color, linewidth=0.7,
                    linestyle=":",
                )
            canvas.ax.fill_between(
                periods, group_stats.p16, group_stats.p84, color=color, alpha=0.12
            )
            canvas.add_series(
                periods, group_stats.median, label=f"میانهٔ {name}",
                color=color, linewidth=1.8,
            )
            canvas.add_series(
                periods, group_stats.mean, label=f"میانگین {name}",
                color=color, linewidth=1.0, linestyle="--",
            )
            if group.warning:
                warnings.append(group.warning)
        canvas.finalize(legend=True, log_x=True)

        rows = []
        for target in STAT_PERIODS:
            index = int(np.argmin(np.abs(periods - target)))
            rows.append(
                (
                    float(periods[index]),
                    float(stats.mean[index]),
                    float(stats.median[index]),
                    float(stats.p16[index]),
                    float(stats.p84[index]),
                    float(stats.log_sigma[index]),
                )
            )
        fill_table(
            self.stats_table,
            rows,
            ["0.3f", "0.4f", "0.4f", "0.4f", "0.4f", "0.3f"],
        )
        if warnings:
            self.multi_note.setText(" ".join(warnings))
            self.status_message.emit(warnings[0])
        else:
            self.multi_note.setText(
                f"{stats.count} رکورد روی {len(groups)} گروه خاک؛ جدول آماره‌ها برای "
                "کل رکوردها و نرمال‌شده به PGA است."
            )
            self.status_message.emit("آماره‌های چند رکورد محاسبه شد.")

    # ------------------------------------------------------------------
    # tab 3 — combination of two horizontal components
    # ------------------------------------------------------------------
    def _build_components_tab(self) -> QWidget:
        page = QWidget(self)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        top = QHBoxLayout()
        self.comp_a_btn = QPushButton("مؤلفه A…", page)
        self.comp_a_btn.setObjectName("Secondary")
        self.comp_a_btn.clicked.connect(lambda: self._pick_component("A"))
        self.comp_b_btn = QPushButton("مؤلفه B…", page)
        self.comp_b_btn.setObjectName("Secondary")
        self.comp_b_btn.clicked.connect(lambda: self._pick_component("B"))
        self.rule_combo = QComboBox(page)
        for key, label in COMPONENT_RULES:
            self.rule_combo.addItem(label, key)
        self.comp_zeta = num_edit("5", page, 64)
        run_btn = QPushButton("ترکیب مؤلفه‌ها", page)
        run_btn.setObjectName("Primary")
        run_btn.clicked.connect(self.compute_components)
        top.addWidget(self.comp_a_btn)
        top.addWidget(self.comp_b_btn)
        top.addStretch(1)
        top.addWidget(QLabel("میرایی ζ (%)", page))
        top.addWidget(self.comp_zeta)
        top.addWidget(self.rule_combo)
        top.addWidget(run_btn)
        lay.addLayout(top)

        self.comp_label = hint("دو مؤلفهٔ افقی یک زلزله (مثلاً N-S و E-W) را انتخاب کنید.", page)
        lay.addWidget(self.comp_label)

        self.comp_panel = ChartPanel(page, min_height=300)
        self.comp_panel.set_title_fa("طیف دو مؤلفه و طیف ترکیب‌شده")
        lay.addWidget(self.comp_panel, 1)

        self.comp_table = table(["کمیت", "مؤلفه A", "مؤلفه B", "ترکیب"], page)
        self.comp_table.setMaximumHeight(150)
        lay.addWidget(self.comp_table)
        return page

    def _pick_component(self, which: str) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            f"مؤلفهٔ {which}",
            "",
            "رکورد (*.AT2 *.at2 *.csv *.txt *.dat);;همه فایل‌ها (*.*)",
        )
        if not path:
            return
        try:
            motion = _read_motion(path)
        except Exception as exc:
            QMessageBox.warning(self, "رکورد خوانده نشد", f"{Path(path).name}\n{exc}")
            return
        name = f"{which}: {Path(path).name}"
        if which == "A":
            self._components = [(name, motion)] + self._components[1:]
        else:
            self._components = self._components[:1] + [(name, motion)]
        labels = [
            f"{item[0]} (PGA {item[1].pga_g:.3f} g)" for item in self._components
        ]
        self.comp_label.setText(" | ".join(labels) + " — هر دو مؤلفه باید گام زمانی مستقل داشته باشند.")

    def compute_components(self) -> None:
        if len(self._components) < 2:
            QMessageBox.information(
                self, "ترکیب مؤلفه‌ها", "ابتدا دو مؤلفه را انتخاب کنید."
            )
            return
        try:
            zeta = read_float(self.comp_zeta, "میرایی") / 100.0
            if not (0 < zeta < 1):
                raise ValueError("میرایی باید بین ۰ و ۱۰۰ درصد باشد.")
            periods = np.geomspace(0.02, 4.0, 120)
            spectra = [
                response_spectrum(motion.acc_ms2(), motion.dt, periods, zeta).psa_g
                for _name, motion in self._components[:2]
            ]
            rule = str(self.rule_combo.currentData())
            combined = combine_spectra(spectra[0], spectra[1], rule)
        except Exception as exc:
            QMessageBox.warning(self, "خطا در ترکیب", str(exc))
            return

        canvas = self.comp_panel.canvas
        canvas.clear_axes()
        canvas.set_labels("", "دوره تناوب (s)", "Sa (g)")
        canvas.add_series(periods, spectra[0], label="مؤلفه A", color=PALETTE["chart_series"][0], linewidth=1.2)
        canvas.add_series(periods, spectra[1], label="مؤلفه B", color=PALETTE["chart_series"][1], linewidth=1.2)
        canvas.add_series(periods, combined, label="ترکیب", color=PALETTE["danger"], linewidth=1.9)
        canvas.ax.axhline(max(float(np.max(spectra[0])), float(np.max(spectra[1]))),
                          color="#cbd5e1", linewidth=0.8, linestyle="--")
        canvas.finalize(legend=True, log_x=True)

        rows = []
        for target in (0.1, 0.2, 0.5, 1.0, 2.0, 3.0):
            index = int(np.argmin(np.abs(periods - target)))
            rows.append(
                (
                    float(periods[index]),
                    float(spectra[0][index]),
                    float(spectra[1][index]),
                    float(combined[index]),
                )
            )
        fill_table(self.comp_table, rows, ["0.3f", "0.4f", "0.4f", "0.4f"])
        rule_name = "SRSS" if rule == "srss" else "۱۰۰/۳۰"
        self.status_message.emit(
            f"ترکیب {rule_name}: بیشینهٔ طیف ترکیب {float(np.max(combined)):.4f} g"
        )

    # ------------------------------------------------------------------
    def set_result(self, result: AnalysisResult) -> None:
        self._result = result
        if self._design is not None:
            self.compute_design()

    def run_current(self) -> None:
        """Run the calculation of the tab that is currently visible."""
        index = self.tabs.currentIndex()
        if index == 1:
            self.compute_multi()
        elif index == 2:
            self.compute_components()
        else:
            self.compute_design()
