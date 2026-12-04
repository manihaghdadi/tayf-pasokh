"""Record input and correction page (AT2 / CSV, units, filters, baseline).

Every number shown after an edit is recomputed from the corrected record; the
"before" column is always the file as read, so the effect of each operation is
visible.  PGV/PGD are simple trapezoidal integrations of the acceleration and
are labelled as such.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ...core.engine import MotionData, integrate_ground
from ...core.motion import read_csv_motion
from ...core.record_tools import (
    RecordSummary,
    acceleration_to_g,
    baseline_correction,
    baseline_correction_iterative,
    crop_window,
    filter_motion,
    linear_detrend,
    read_at2,
    remove_mean,
    scale_to_pga,
    tukey_window,
)
from ..theme import PALETTE
from ..widgets.chart import ChartPanel
from ._common import card, card_body, field, fill_table, hint, num_edit, read_float, table


class RecordPage(QWidget):
    motion_changed = Signal(object)
    status_message = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._original: MotionData | None = None
        self._corrected: MotionData | None = None

        root = QHBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 18)
        root.setSpacing(14)
        root.addWidget(self._build_controls(), 0)
        root.addWidget(self._build_results(), 1)

    # ------------------------------------------------------------------
    def _build_controls(self) -> QWidget:
        frame = card(self)
        frame.setFixedWidth(360)
        lay = card_body(frame, "ورودی و تصحیح رکورد", spacing=7, scroll=True)

        source_row = QHBoxLayout()
        self.source_label = QLabel("فایلی بارگذاری نشده است", frame)
        self.source_label.setObjectName("Hint")
        self.source_label.setWordWrap(True)
        source_row.addWidget(self.source_label, 1)
        lay.addLayout(source_row)

        buttons = QHBoxLayout()
        at2_btn = QPushButton("فایل AT2 (PEER)", frame)
        at2_btn.setObjectName("Secondary")
        at2_btn.clicked.connect(self.load_at2_dialog)
        csv_btn = QPushButton("فایل CSV", frame)
        csv_btn.setObjectName("Secondary")
        csv_btn.clicked.connect(self.load_csv_dialog)
        buttons.addWidget(at2_btn)
        buttons.addWidget(csv_btn)
        lay.addLayout(buttons)

        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)

        self.unit_combo = QComboBox(frame)
        self.unit_combo.addItems(["g", "m/s²", "cm/s²"])
        self.dt_edit = num_edit("0.01", frame)
        field(grid, 0, "واحد شتاب فایل", self.unit_combo, "واحد ستون شتاب در فایل ورودی")
        field(grid, 1, "گام زمانی (s)", self.dt_edit, "برای فایل تک‌ستونی الزامی است")

        self.mean_check = QCheckBox("حذف میانگین", frame)
        self.detrend_check = QCheckBox("حذف روند خطی", frame)
        lay.addLayout(grid)
        checks = QHBoxLayout()
        checks.addWidget(self.mean_check)
        checks.addWidget(self.detrend_check)
        checks.addStretch(1)
        lay.addLayout(checks)

        self.baseline_combo = QComboBox(frame)
        self.baseline_combo.addItems(
            ["بدون", "درجهٔ ۰", "درجهٔ ۱", "درجهٔ ۲", "تکرارشونده + بالاگذر ۰٫۱ Hz"]
        )
        self.baseline_combo.setToolTip(
            "چندجمله‌ای به سرعت انتگرال‌شده برازش می‌شود و از شتاب حذف می‌گردد؛ "
            "گزینهٔ آخر همین کار را چند بار تکرار می‌کند و سپس بالاگذر صفر فاز می‌زند"
        )
        field(grid, 2, "تصحیح خط مبنا", self.baseline_combo)
        self.baseline_disp = QCheckBox("روی جابه‌جایی هم اعمال شود", frame)
        self.taper_check = QCheckBox("پنجرهٔ کسینوسی ۵٪ در دو انتها", frame)
        lay.addWidget(self.baseline_disp)
        lay.addWidget(self.taper_check)

        filter_title = QLabel("فیلتر صفر فاز (باترورث)", frame)
        filter_title.setObjectName("FieldLabel")
        self.filter_on = QCheckBox("فعال", frame)
        filter_row = QHBoxLayout()
        filter_row.addWidget(filter_title)
        filter_row.addStretch(1)
        filter_row.addWidget(self.filter_on)
        lay.addLayout(filter_row)
        filter_grid = QGridLayout()
        filter_grid.setHorizontalSpacing(8)
        filter_grid.setVerticalSpacing(8)
        self.low_edit = num_edit("", frame)
        self.low_edit.setPlaceholderText("0.5")
        self.high_edit = num_edit("", frame)
        self.high_edit.setPlaceholderText("25")
        self.order_edit = num_edit("4", frame, 70)
        field(
            filter_grid,
            0,
            "فرکانس پایین (Hz)",
            self.low_edit,
            "نقطهٔ نیم‌دامنه (−۶ dB)؛ خالی بگذارید تا بالاگذر نباشد",
        )
        field(
            filter_grid,
            1,
            "فرکانس بالا (Hz)",
            self.high_edit,
            "نقطهٔ نیم‌دامنه (−۶ dB)؛ خالی بگذارید تا پایین‌گذر نباشد",
        )
        field(filter_grid, 2, "مرتبه", self.order_edit)
        self.filter_method = QComboBox(frame)
        self.filter_method.addItems(["filtfilt (زمانی، صفر فاز)", "FFT (دامنهٔ باترورث، |H|²)"])
        self.filter_method.setToolTip(
            "هر دو صفر فاز و هم‌دامنه‌اند و در میانهٔ رکورد یکی می‌دهند؛ تفاوتشان "
            "در رفتار دو انتهاست: filtfilt با بازتاب فرد و FFT با صفرگذاری"
        )
        field(filter_grid, 3, "روش فیلتر", self.filter_method)
        lay.addLayout(filter_grid)

        crop_grid = QGridLayout()
        crop_grid.setHorizontalSpacing(8)
        crop_grid.setVerticalSpacing(8)
        self.crop_on = QCheckBox("برش زمانی", frame)
        self.t1_edit = num_edit("", frame)
        self.t2_edit = num_edit("", frame)
        field(crop_grid, 0, "از (s)", self.t1_edit)
        field(crop_grid, 1, "تا (s)", self.t2_edit)
        lay.addWidget(self.crop_on)
        lay.addLayout(crop_grid)

        scale_grid = QGridLayout()
        scale_grid.setHorizontalSpacing(8)
        self.scale_on = QCheckBox("مقیاس به PGA", frame)
        self.pga_edit = num_edit("", frame)
        self.pga_edit.setPlaceholderText("0.35")
        field(scale_grid, 0, "PGA هدف (g)", self.pga_edit)
        lay.addWidget(self.scale_on)
        lay.addLayout(scale_grid)

        # The action buttons stay pinned below the scrolling body so they are
        # reachable at any window height.
        outer = frame.layout()
        footer = QWidget(frame)
        foot = QVBoxLayout(footer)
        foot.setContentsMargins(16, 8, 16, 12)
        foot.setSpacing(6)

        actions = QHBoxLayout()
        apply_btn = QPushButton("اعمال و مقایسه", footer)
        apply_btn.setObjectName("Primary")
        apply_btn.clicked.connect(self.apply)
        reset_btn = QPushButton("بازگشت به فایل", footer)
        reset_btn.setObjectName("Ghost")
        reset_btn.clicked.connect(self.reset)
        use_btn = QPushButton("استفاده در تحلیل", footer)
        use_btn.setObjectName("Secondary")
        use_btn.clicked.connect(self.use_in_analysis)
        actions.addWidget(apply_btn)
        actions.addWidget(reset_btn)
        foot.addLayout(actions)
        foot.addWidget(use_btn)
        foot.addWidget(
            hint(
                "PGV و PGD با انتگرال دقیق رکورد خطی‌شده (بدون خطای گسسته‌سازی "
                "خود انتگرال) به‌دست می‌آیند؛ ولی رکورد دارای دریفت همچنان دریفت "
                "دارد، پس برای صفر شدن سرعت و جابه‌جایی انتهایی تصحیح خط مبنا را "
                "فعال کنید. هر دو روش فیلتر صفر فازند و فرکانس‌های داده‌شده نقطهٔ "
                "نیم‌دامنهٔ (−۶ dB) فیلتر اعمال‌شده‌اند؛ همان قرارداد filtfilt.",
                footer,
            )
        )
        outer.addWidget(footer)
        return frame

    def _build_results(self) -> QWidget:
        frame = card(self)
        lay = card_body(frame, "پیش و پس از تصحیح")
        self.summary_table = table(["کمیت", "قبل", "بعد"], frame)
        self.summary_table.setMaximumHeight(170)
        lay.addWidget(self.summary_table)

        self.tabs = QTabWidget(frame)
        self.panels: dict[str, ChartPanel] = {}
        for key, title in (
            ("acc", "شتاب"),
            ("vel", "سرعت (انتگرال ساده)"),
            ("disp", "جابه‌جایی (انتگرال ساده)"),
        ):
            # The tab already names the quantity, so no extra panel title here.
            panel = ChartPanel(frame, min_height=250)
            self.panels[key] = panel
            self.tabs.addTab(panel, title)
        lay.addWidget(self.tabs, 1)
        lay.addWidget(
            hint(
                "رکورد اصلاح‌شده در صفحهٔ «داده و تنظیمات» به‌عنوان ورودی تحلیل قرار می‌گیرد.",
                frame,
            )
        )
        return frame

    # ------------------------------------------------------------------
    def set_motion(self, motion: MotionData) -> None:
        self._original = motion
        self._corrected = motion
        self.dt_edit.setText(f"{motion.dt:.8g}")
        self.source_label.setText(f"{motion.source}\n{motion.note}")
        self._refresh_plots()

    def load_at2_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "انتخاب فایل AT2", "", "فایل AT2 (*.AT2 *.at2 *.txt);;همه فایل‌ها (*.*)"
        )
        if path:
            self.load_at2(path)

    def load_csv_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "انتخاب فایل CSV", "", "فایل داده (*.csv *.txt *.dat);;همه فایل‌ها (*.*)"
        )
        if path:
            self.load_csv(path)

    def load_at2(self, path: str) -> bool:
        unit = self.unit_combo.currentText()
        try:
            motion = read_at2(path, unit_override=unit)
        except Exception as exc:
            QMessageBox.critical(self, "خطا در خواندن AT2", str(exc))
            self.status_message.emit("فایل AT2 خوانده نشد.")
            return False
        self.set_motion(motion)
        self.status_message.emit(
            f"AT2 خوانده شد: {Path(path).name} | {motion.n} نمونه | dt = {motion.dt:g} s"
        )
        return True

    def load_csv(self, path: str) -> bool:
        try:
            default_dt = read_float(self.dt_edit, "گام زمانی")
        except ValueError:
            default_dt = None
        try:
            motion = read_csv_motion(path, default_dt=default_dt)
            unit = self.unit_combo.currentText()
            if unit != "g":
                motion = MotionData(
                    acc_g=acceleration_to_g(motion.acc_g, unit),
                    dt=motion.dt,
                    source=motion.source,
                    note=f"واحد ورودی {unit} | {motion.note}",
                )
        except Exception as exc:
            QMessageBox.critical(self, "خطا در خواندن فایل", str(exc))
            self.status_message.emit("فایل CSV خوانده نشد.")
            return False
        self.set_motion(motion)
        self.status_message.emit(
            f"CSV خوانده شد: {Path(path).name} | {motion.n} نمونه | dt = {motion.dt:g} s"
        )
        return True

    def reset(self) -> None:
        if self._original is None:
            return
        self._corrected = self._original
        self._refresh_plots()
        self.status_message.emit("رکورد به نسخهٔ فایل بازگشت.")

    def apply(self) -> MotionData | None:
        if self._original is None:
            QMessageBox.information(self, "رکورد", "ابتدا یک رکورد بارگذاری کنید.")
            return None
        motion = self._original
        try:
            if self.crop_on.isChecked():
                motion = crop_window(
                    motion,
                    read_float(self.t1_edit, "شروع برش"),
                    read_float(self.t2_edit, "پایان برش"),
                )
            if self.detrend_check.isChecked():
                motion = linear_detrend(motion)
            if self.mean_check.isChecked():
                motion = remove_mean(motion)
            baseline_index = self.baseline_combo.currentIndex()
            if baseline_index == 4:
                motion = baseline_correction_iterative(motion, low_corner=0.1)
            elif baseline_index > 0:
                motion = baseline_correction(
                    motion,
                    order=baseline_index - 1,
                    correct_displacement=self.baseline_disp.isChecked(),
                )
            if self.taper_check.isChecked():
                motion = tukey_window(motion, 0.05)
            if self.filter_on.isChecked():
                low = self._optional_float(self.low_edit)
                high = self._optional_float(self.high_edit)
                order = int(round(read_float(self.order_edit, "مرتبه فیلتر")))
                method = "filtfilt" if self.filter_method.currentIndex() == 0 else "fft"
                motion = filter_motion(
                    motion, low=low, high=high, order=order, method=method
                )
            if self.scale_on.isChecked():
                motion = scale_to_pga(motion, read_float(self.pga_edit, "PGA هدف"))
        except ValueError as exc:
            QMessageBox.warning(self, "عملیات نامعتبر", str(exc))
            return None
        self._corrected = motion
        self._refresh_plots()
        self.status_message.emit(
            f"رکورد اصلاح شد | PGA = {motion.pga_g:.4f} g | {motion.n} نمونه"
        )
        return motion

    def _optional_float(self, edit) -> float | None:  # noqa: ANN001 - QLineEdit
        text = edit.text().strip()
        if not text:
            return None
        return read_float(edit, "فرکانس")

    def use_in_analysis(self) -> None:
        motion = self.apply()
        if motion is None:
            return
        self.motion_changed.emit(motion)

    # ------------------------------------------------------------------
    def _refresh_plots(self) -> None:
        before = self._original
        after = self._corrected
        if before is None or after is None:
            return
        self._fill_summary(before, after)
        unit = self.unit_combo.currentText()
        self._plot(before, after, "acc", unit)

    def _fill_summary(self, before: MotionData, after: MotionData) -> None:
        b = RecordSummary.of(before)
        a = RecordSummary.of(after)
        rows = [
            ("تعداد نمونه", str(before.n), str(after.n)),
            ("مدت (s)", f"{before.duration:.2f}", f"{after.duration:.2f}"),
            ("PGA (g)", f"{b.pga_g:.4f}", f"{a.pga_g:.4f}"),
            ("PGV (m/s)", f"{b.pgv_ms:.5f}", f"{a.pgv_ms:.5f}"),
            ("PGD (m)", f"{b.pgd_m:.6f}", f"{a.pgd_m:.6f}"),
            ("شدت آریاس (m/s)", f"{b.arias:.5f}", f"{a.arias:.5f}"),
            ("مدت دوام ۵–۹۵٪ (s)", f"{b.duration_595:.3f}", f"{a.duration_595:.3f}"),
            ("میانگین (g)", f"{b.mean_g:.6f}", f"{a.mean_g:.6f}"),
        ]
        fill_table(self.summary_table, rows)

    def _plot(self, before: MotionData, after: MotionData, key: str, unit: str) -> None:
        acc_before = before.acc_g
        acc_after = after.acc_g
        if key == "acc":
            y_before, y_after = acc_before, acc_after
            ylabel = f"Acceleration ({unit})"
        elif key in ("vel", "disp"):
            integ = "vel" if key == "vel" else "disp"
            y_before = _integrate(acc_before, before.dt, integ)
            y_after = _integrate(acc_after, after.dt, integ)
            ylabel = "Velocity (m/s)" if integ == "vel" else "Displacement (m)"
        else:  # pragma: no cover - defensive
            return
        panel = self.panels[key]
        canvas = panel.canvas
        canvas.clear_axes()
        canvas.set_labels("", "زمان (s)", ylabel)
        canvas.add_series(
            before.time(), y_before, label="قبل", color="#94a3b8", linewidth=1.0
        )
        canvas.add_series(
            after.time(), y_after, label="بعد", color=PALETTE["accent"], linewidth=1.2
        )
        canvas.finalize(legend=True)

    def show_tab(self, key: str) -> None:
        index = list(self.panels).index(key)
        self.tabs.setCurrentIndex(index)


def _integrate(acc: np.ndarray, dt: float, kind: str) -> np.ndarray:
    """Velocity or displacement of the piecewise-linear record (exact)."""
    vel, dis = integrate_ground(acc, dt)
    return vel if kind == "vel" else dis
