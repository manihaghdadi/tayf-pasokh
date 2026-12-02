"""Data entry page: record editor, analysis settings and input preview."""

from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...core.engine import AnalysisSettings, MotionData, ground_motion_metrics
from ...core.motion import (
    format_acc_text,
    parse_acc_text,
    parse_number,
    read_csv_motion,
    synthetic_motion,
    validate_record,
)
from ..theme import PALETTE
from ..widgets.cards import section_title
from ..widgets.chart import ChartCanvas


class DataPage(QWidget):
    analysis_requested = Signal(object, object)   # MotionData, AnalysisSettings
    motion_changed = Signal(object)
    status_message = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._source = "ورود دستی"
        self._note = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 18)
        root.setSpacing(14)
        body = QGridLayout()
        body.setHorizontalSpacing(14)
        body.setVerticalSpacing(14)
        body.addWidget(self._build_settings_card(), 0, 0)
        body.addWidget(self._build_editor_card(), 0, 1)
        body.addWidget(self._build_preview_card(), 1, 0, 1, 2)
        body.setColumnStretch(1, 1)
        body.setRowStretch(0, 3)
        body.setRowStretch(1, 2)
        root.addLayout(body, 1)

    # ------------------------------------------------------------------
    def _build_settings_card(self) -> QWidget:
        card = QFrame(self)
        card.setObjectName("Card")
        card.setFixedWidth(330)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)
        lay.addWidget(section_title("تنظیمات تحلیل", card))

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(9)
        grid.setColumnStretch(1, 1)

        self.dt_edit = QLineEdit("0.01", card)
        self.damping_edit = QLineEdit("5", card)
        self.tmin_edit = QLineEdit("0.02", card)
        self.tmax_edit = QLineEdit("4", card)
        self.npoints_edit = QLineEdit("200", card)
        self.spacing_combo = QComboBox(card)
        self.spacing_combo.addItems(["خطی", "لگاریتمی"])

        fields = [
            ("گام زمانی dt (s)", self.dt_edit, "فاصله زمانی بین نمونه‌ها"),
            ("میرایی ζ (%)", self.damping_edit, "چند مقدار را با کاما جدا کنید: 5, 10"),
            ("حداقل دوره تناوب (s)", self.tmin_edit, ""),
            ("حداکثر دوره تناوب (s)", self.tmax_edit, ""),
            ("تعداد نقاط طیف", self.npoints_edit, ""),
            ("توزیع دوره‌ها", self.spacing_combo, ""),
        ]
        for row, (label, widget, tip) in enumerate(fields):
            lbl = QLabel(label, card)
            lbl.setObjectName("FieldLabel")
            if tip:
                lbl.setToolTip(tip)
                widget.setToolTip(tip)
            grid.addWidget(lbl, row, 0)
            grid.addWidget(widget, row, 1)
        lay.addLayout(grid)

        sep = QFrame(card)
        sep.setObjectName("BrandRule")
        sep.setStyleSheet("background:#eef3f8;max-height:1px;border:none;")
        lay.addWidget(sep)

        method = QLabel("روش: حل دقیق Nigam–Jennings با ۶۴ نمونه در هر دوره", card)
        method.setObjectName("Hint")
        method.setWordWrap(True)
        lay.addWidget(method)

        tip = QLabel(
            "میرایی را می‌توانید برای چند مقدار هم‌زمان وارد کنید تا چند طیف محاسبه شود.",
            card,
        )
        tip.setObjectName("Hint")
        tip.setWordWrap(True)
        lay.addWidget(tip)
        lay.addStretch(1)
        return card

    def _build_editor_card(self) -> QWidget:
        card = QFrame(self)
        card.setObjectName("Card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(9)

        head = QHBoxLayout()
        head.addWidget(section_title("رکورد شتاب ورودی (g)", card))
        head.addStretch(1)
        sample_btn = QPushButton("داده نمونه", card)
        sample_btn.setObjectName("Ghost")
        sample_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        sample_btn.clicked.connect(self.load_sample)
        clear_btn = QPushButton("پاک کردن", card)
        clear_btn.setObjectName("Ghost")
        clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        clear_btn.clicked.connect(self.clear_data)
        head.addWidget(sample_btn)
        head.addWidget(clear_btn)
        lay.addLayout(head)

        self.editor = QPlainTextEdit(card)
        self.editor.setObjectName("AccEditor")
        self.editor.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.editor.setUndoRedoEnabled(False)
        font = QFont("Consolas", 9)
        font.setStyleHint(QFont.StyleHint.Monospace)
        self.editor.setFont(font)
        self.editor.setPlaceholderText("هر خط یک مقدار شتاب بر حسب g — مثال:\n0.000\n0.015\n0.038")
        lay.addWidget(self.editor, 1)

        self.editor_info = QLabel("هر خط یک مقدار شتاب بر حسب g؛ خطوط خالی نادیده گرفته می‌شوند.", card)
        self.editor_info.setObjectName("Hint")
        lay.addWidget(self.editor_info)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        csv_btn = QPushButton("بارگذاری فایل CSV", card)
        csv_btn.setObjectName("Secondary")
        csv_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        csv_btn.clicked.connect(self.load_csv_dialog)
        preview_btn = QPushButton("اعتبارسنجی و پیش‌نمایش", card)
        preview_btn.setObjectName("Secondary")
        preview_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        preview_btn.clicked.connect(self.preview)
        self.run_btn = QPushButton("اجرای تحلیل", card)
        self.run_btn.setObjectName("Primary")
        self.run_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.run_btn.clicked.connect(self.on_run)

        actions.addWidget(csv_btn)
        actions.addStretch(1)
        actions.addWidget(preview_btn)
        actions.addWidget(self.run_btn)
        lay.addLayout(actions)
        return card

    def _build_preview_card(self) -> QWidget:
        card = QFrame(self)
        card.setObjectName("Card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 12, 16, 10)
        lay.setSpacing(4)

        head = QHBoxLayout()
        head.addWidget(section_title("پیش‌نمایش رکورد ورودی", card))
        head.addStretch(1)
        self.summary_label = QLabel("—", card)
        self.summary_label.setObjectName("Hint")
        head.addWidget(self.summary_label)
        lay.addLayout(head)

        self.preview_chart = ChartCanvas(card, min_height=150)
        self.preview_chart.formatter = (
            lambda _label, x, y: f"t = {x:.2f} s   |   a = {y:.4f} g"
        )
        lay.addWidget(self.preview_chart, 1)
        self.preview_chart.empty_message("برای مشاهده پیش‌نمایش، دکمه «اعتبارسنجی و پیش‌نمایش» را بزنید.")
        return card

    # ------------------------------------------------------------------
    # settings / record collection
    # ------------------------------------------------------------------
    def _read_float(self, edit: QLineEdit, name: str) -> float:
        text = edit.text().strip()
        if not text:
            raise ValueError(f"مقدار «{name}» وارد نشده است.")
        try:
            return parse_number(text)
        except ValueError:
            raise ValueError(f"مقدار «{name}» عدد معتبر نیست.") from None

    def _read_dampings(self) -> tuple[float, ...]:
        raw = self.damping_edit.text().strip()
        tokens = [t for t in re.split(r"[\s,;،؛]+", raw) if t]
        if not tokens:
            raise ValueError("حداقل یک نسبت میرایی وارد کنید.")
        values: list[float] = []
        for token in tokens:
            try:
                value = parse_number(token)
            except ValueError:
                raise ValueError(f"مقدار میرایی «{token}» معتبر نیست.") from None
            if not (0.0 <= value <= 100.0):
                raise ValueError("نسبت میرایی باید بین ۰ تا ۱۰۰ درصد باشد.")
            if all(abs(value - v) > 1e-9 for v in values):
                values.append(value)
        return tuple(sorted(values))

    def collect(self) -> tuple[MotionData, AnalysisSettings, list[str]]:
        """Parse the page and return (motion, settings, warnings)."""
        acc = parse_acc_text(self.editor.toPlainText())
        dt = self._read_float(self.dt_edit, "گام زمانی")
        dampings = self._read_dampings()
        t_min = self._read_float(self.tmin_edit, "حداقل دوره تناوب")
        t_max = self._read_float(self.tmax_edit, "حداکثر دوره تناوب")
        try:
            n_points = int(round(self._read_float(self.npoints_edit, "تعداد نقاط طیف")))
        except ValueError:
            raise ValueError("تعداد نقاط طیف باید عدد صحیح باشد.") from None
        spacing = "log" if self.spacing_combo.currentIndex() == 1 else "linear"

        motion = MotionData(
            acc_g=acc,
            dt=dt,
            source=self._source,
            note=self._note,
        )
        settings = AnalysisSettings(
            dt=dt,
            damping_percent=dampings,
            t_min=t_min,
            t_max=t_max,
            n_points=n_points,
            spacing=spacing,
        )
        warnings = validate_record(motion) + settings.validate()
        return motion, settings, warnings

    # ------------------------------------------------------------------
    # actions
    # ------------------------------------------------------------------
    def preview(self) -> None:
        try:
            motion, settings, warnings = self.collect()
        except ValueError as exc:
            QMessageBox.warning(self, "داده نامعتبر", str(exc))
            self.status_message.emit(str(exc))
            return

        metrics = ground_motion_metrics(motion)
        self.preview_chart.clear_axes()
        self.preview_chart.set_labels("Ground acceleration", "Time (s)", "Acceleration (g)")
        self.preview_chart.add_series(
            motion.time(), motion.acc_g, label="a(t)", color=PALETTE["accent"], linewidth=1.0
        )
        self.preview_chart.finalize(legend=False)

        self.summary_label.setText(
            f"{motion.n} نمونه  |  dt = {motion.dt:g} s  |  "
            f"مدت {metrics['duration']:.2f} s  |  PGA = {motion.pga_g:.4f} g  |  "
            f"{len(settings.damping_percent)} میرایی"
        )
        if warnings:
            self.summary_label.setToolTip("\n".join(warnings))
            self.status_message.emit("رکورد معتبر است؛ " + str(len(warnings)) + " هشدار: " + warnings[0])
        else:
            self.summary_label.setToolTip("")
            self.status_message.emit(
                f"رکورد معتبر است | {motion.n} نمونه | PGA = {motion.pga_g:.4f} g"
            )
        self.motion_changed.emit(motion)

    def on_run(self) -> None:
        try:
            motion, settings, _warnings = self.collect()
        except ValueError as exc:
            QMessageBox.warning(self, "خطا در تنظیمات", str(exc))
            self.status_message.emit(str(exc))
            return
        self.preview()
        self.analysis_requested.emit(motion, settings)

    def load_csv_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "انتخاب فایل رکورد زلزله",
            "",
            "فایل داده (*.csv *.txt *.dat);;همه فایل‌ها (*.*)",
        )
        if path:
            self.load_csv(path)

    def load_csv(self, path: str) -> bool:
        default_dt: float | None
        try:
            default_dt = parse_number(self.dt_edit.text())
            if default_dt <= 0:
                default_dt = None
        except ValueError:
            default_dt = None
        try:
            motion = read_csv_motion(path, default_dt=default_dt)
        except Exception as exc:
            QMessageBox.critical(self, "خطا در خواندن فایل", str(exc))
            self.status_message.emit("فایل خوانده نشد.")
            return False

        self._source = Path(path).name
        self._note = motion.note
        self.dt_edit.setText(f"{motion.dt:.8g}")
        self.editor.setPlainText(format_acc_text(motion.acc_g))
        self.preview()
        self.status_message.emit(
            f"فایل «{Path(path).name}» بارگذاری شد | {motion.n} نمونه | dt = {motion.dt:g} s"
        )
        return True

    def load_motion(self, motion: MotionData) -> None:
        """Accept a record prepared on another page (e.g. the record tools)."""
        self._source = motion.source
        self._note = motion.note
        self.dt_edit.setText(f"{motion.dt:.8g}")
        self.editor.setPlainText(format_acc_text(motion.acc_g))
        self.preview()
        self.status_message.emit(
            f"رکورد «{motion.source}» برای تحلیل تنظیم شد | {motion.n} نمونه"
        )

    def load_sample(self) -> None:
        motion = synthetic_motion(duration=20.0, dt=0.01, seed=1404)
        self._source = motion.source
        self._note = motion.note
        self.dt_edit.setText(f"{motion.dt:g}")
        self.editor.setPlainText(format_acc_text(motion.acc_g))
        self.status_message.emit("داده نمونه مصنوعی بارگذاری شد (رکورد واقعی نیست).")
        self.preview()

    def clear_data(self) -> None:
        self.editor.clear()
        self.preview_chart.empty_message("داده‌ای وجود ندارد.")
        self.summary_label.setText("—")
        self._source = "ورود دستی"
        self._note = ""
        self.status_message.emit("داده‌ها پاک شدند.")

    def set_busy(self, busy: bool) -> None:
        self.run_btn.setEnabled(not busy)
        self.run_btn.setText("در حال محاسبه…" if busy else "اجرای تحلیل")
