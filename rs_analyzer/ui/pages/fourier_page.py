"""Fourier amplitude spectrum and the D–V–A (tripartite) chart."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ...core.engine import G, AnalysisResult
from ...core.fourier import amplitude_spectrum
from ..theme import PALETTE
from ..widgets.cards import StatCard
from ..widgets.chart import ChartPanel
from ._common import card, card_body, field, fill_table, hint, num_edit, read_float, table


class FourierPage(QWidget):
    status_message = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._result: AnalysisResult | None = None
        self._spectrum = None

        root = QHBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 18)
        root.setSpacing(14)
        root.addWidget(self._build_controls(), 0)
        root.addWidget(self._build_results(), 1)

    def _build_controls(self) -> QWidget:
        frame = card(self)
        frame.setFixedWidth(300)
        lay = card_body(frame, "پردازش طیف فوریه")
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        self.window_combo = QComboBox(frame)
        self.window_combo.addItems(["هَن (Hann)", "مستطیلی", "همینگ", "توکی"])
        self.smooth_edit = num_edit("1", frame)
        self.log_freq = QCheckBox("محور فرکانس لگاریتمی", frame)
        self.log_amp = QCheckBox("محور دامنه لگاریتمی", frame)
        field(grid, 0, "پنجره", self.window_combo)
        field(grid, 1, "هموارسازی (تعداد نقطه)", self.smooth_edit)
        lay.addLayout(grid)
        lay.addWidget(self.log_freq)
        lay.addWidget(self.log_amp)

        run_btn = QPushButton("محاسبه طیف فوریه", frame)
        run_btn.setObjectName("Primary")
        run_btn.clicked.connect(self.compute)
        lay.addWidget(run_btn)
        lay.addStretch(1)
        lay.addWidget(
            hint(
                "دامنهٔ هر مؤلفه با مقیاس یک‌طرفه و جمع پنجره محاسبه می‌شود؛ "
                "برای موج سینوسی با دامنهٔ A، قلهٔ طیف برابر A است. رابطهٔ پارسوال "
                "در آزمون‌ها بررسی شده است.",
                frame,
            )
        )
        return frame

    def _build_results(self) -> QWidget:
        frame = card(self)
        lay = card_body(frame, "طیف فوریه و نمودار سه‌گانه")
        cards = QHBoxLayout()
        self.cards = {
            "dom": StatCard("فرکانس غالب (Hz)", color=PALETTE["accent"]),
            "period": StatCard("دورهٔ غالب (s)", color=PALETTE["navy_soft"]),
            "amp": StatCard("دامنهٔ غالب (g)", color=PALETTE["warning"]),
        }
        for widget in self.cards.values():
            cards.addWidget(widget)
        lay.addLayout(cards)

        self.tabs = QTabWidget(frame)
        self.fourier_panel = ChartPanel(frame, min_height=280)
        self.fourier_panel.set_title_fa("طیف دامنهٔ فوریه")
        self.tri_panel = ChartPanel(frame, min_height=280)
        self.tri_panel.set_title_fa("نمودار سه‌گانه D–V–A (محورهای لگاریتمی)")
        self.tabs.addTab(self.fourier_panel, "طیف فوریه")
        self.tabs.addTab(self.tri_panel, "سه‌گانه")
        lay.addWidget(self.tabs, 1)

        self.table = table(["کمیت", "مقدار"], frame)
        self.table.setMaximumHeight(150)
        lay.addWidget(self.table)
        return frame

    # ------------------------------------------------------------------
    def set_result(self, result: AnalysisResult) -> None:
        self._result = result
        self.compute()

    def compute(self) -> None:
        if self._result is None:
            QMessageBox.information(
                self, "رکورد", "ابتدا در صفحهٔ «داده و تنظیمات» تحلیل را اجرا کنید."
            )
            return
        motion = self._result.motion
        windows = ("hann", "rectangular", "hamming", "tukey")
        window = windows[self.window_combo.currentIndex()]
        try:
            smooth = int(round(read_float(self.smooth_edit, "هموارسازی")))
        except ValueError as exc:
            QMessageBox.warning(self, "ورودی نامعتبر", str(exc))
            return
        try:
            spectrum = amplitude_spectrum(
                motion.acc_g, motion.dt, window=window, smooth_points=max(1, smooth)
            )
        except ValueError as exc:
            QMessageBox.warning(self, "خطا", str(exc))
            return
        self._spectrum = spectrum
        self.cards["dom"].set_value(f"{spectrum.dominant_hz:.3f}")
        self.cards["period"].set_value(f"{spectrum.dominant_period:.3f}")
        self.cards["amp"].set_value(f"{spectrum.dominant_amplitude:.5f}")
        self._plot_fourier(spectrum)
        self._plot_tripartite()
        fill_table(
            self.table,
            [
                ("تعداد نمونه", spectrum.n_samples),
                ("گام زمانی (s)", spectrum.dt),
                ("پنجره", spectrum.window),
                ("فرکانس غالب (Hz)", spectrum.dominant_hz),
                ("دورهٔ غالب (s)", spectrum.dominant_period),
                ("دامنهٔ غالب (g)", spectrum.dominant_amplitude),
                ("گام فرکانسی (Hz)", float(spectrum.freqs_hz[1] - spectrum.freqs_hz[0])),
            ],
        )
        self.status_message.emit(
            f"فوریه: فرکانس غالب {spectrum.dominant_hz:.3f} هرتز"
        )

    def _plot_fourier(self, spectrum) -> None:  # noqa: ANN001
        canvas = self.fourier_panel.canvas
        canvas.clear_axes()
        canvas.set_labels("Fourier amplitude", "Frequency (Hz)", "Amplitude (g)")
        mask = spectrum.freqs_hz > 0
        canvas.add_series(
            spectrum.freqs_hz[mask],
            spectrum.amplitude[mask],
            label="|A(f)|",
            color=PALETTE["accent"],
            linewidth=1.2,
        )
        canvas.ax.axvline(
            spectrum.dominant_hz, color=PALETTE["danger"], linewidth=0.9, linestyle="--"
        )
        canvas.finalize(legend=False, log_x=self.log_freq.isChecked())
        if self.log_amp.isChecked():
            canvas.ax.set_yscale("log")
            canvas.draw_idle()

    def _plot_tripartite(self) -> None:
        canvas = self.tri_panel.canvas
        canvas.clear_axes()
        canvas.set_labels("D–V–A", "Period T (s)", "PSV (m/s)")
        if self._result is None or not self._result.spectra:
            return
        spectrum = self._result.spectra[0]
        periods = spectrum.periods
        canvas.add_series(
            periods, spectrum.psv, label="PSV", color=PALETTE["accent"], linewidth=1.6
        )
        for index, psa_g in enumerate((0.1, 0.3, 1.0)):
            guide = psa_g * G * periods / (2.0 * np.pi)
            canvas.add_series(
                periods,
                guide,
                label=f"PSA = {psa_g:g} g",
                color="#c3cfdc",
                linewidth=0.8,
                linestyle=":",
            )
        for sd in (0.01, 0.1, 1.0):
            guide = 2.0 * np.pi * sd / periods
            canvas.add_series(
                periods,
                guide,
                label=f"Sd = {sd:g} m",
                color="#d7e0ea",
                linewidth=0.8,
                linestyle="--",
            )
        canvas.finalize(legend=True, log_x=True)
        canvas.ax.set_yscale("log")
        canvas.draw_idle()
