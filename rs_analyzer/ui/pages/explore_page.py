"""System explorer: pick ω (or T) and ζ and see what the oscillator does.

The page solves the response history of one SDOF oscillator for the selected
period immediately, draws it next to the response spectrum of the same damping
ratio, and links the two charts:

* clicking anywhere on the spectrum selects that period (the history redraws),
* clicking the history shows the state of the oscillator at that instant.
"""

from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ...core.engine import G, MotionData, SdofResponse, newmark_beta
from ..theme import PALETTE
from ..widgets.cards import StatCard, section_title
from ..widgets.chart import ChartPanel

SPECTRUM_POINTS = 90


def _spin(
    minimum: float,
    maximum: float,
    value: float,
    step: float,
    decimals: int,
) -> QDoubleSpinBox:
    box = QDoubleSpinBox()
    box.setRange(minimum, maximum)
    box.setSingleStep(step)
    box.setDecimals(decimals)
    box.setValue(value)
    box.setKeyboardTracking(False)
    box.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    return box


class ExplorePage(QWidget):
    """Interactive single-oscillator view linked to the response spectrum."""

    status_message = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._motion: MotionData | None = None
        self._response: SdofResponse | None = None
        self._periods = np.empty(0)
        self._psa_g = np.empty(0)
        self._psa_at_t = 0.0
        self._t_marker: float | None = None
        self._syncing = False

        self._build_ui()

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(200)
        self._debounce.timeout.connect(self._rebuild_spectrum)

        self._show_empty()

    # ------------------------------------------------------------------
    # construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 18)
        root.setSpacing(12)

        root.addWidget(self._build_controls())

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)
        self.cards = {
            "period": StatCard("دوره تناوب T", "s", PALETTE["accent"], self),
            "omega": StatCard("بسامد زاویه‌ای ω", "rad/s", PALETTE["accent"], self),
            "sd": StatCard("Sd — بیشینه جابه‌جایی", "cm", PALETTE["success"], self),
            "psa": StatCard("PSA — شتاب شبه‌طیفی", "g", PALETTE["warning"], self),
            "amax": StatCard("بیشینه شتاب مطلق", "g", "#475569", self),
        }
        for col, key in enumerate(("period", "omega", "sd", "psa", "amax")):
            grid.addWidget(self.cards[key], 0, col)
        root.addLayout(grid)

        splitter = QSplitter(Qt.Orientation.Horizontal, self)
        splitter.setChildrenCollapsible(False)

        self.history_panel = ChartPanel(self, min_height=250)
        self.history_panel.set_title_fa("پاسخ زمانی سیستم یک‌درجه‌آزادی")
        self.spectrum_panel = ChartPanel(self, min_height=250)
        self.spectrum_panel.set_title_fa(
            "طیف پاسخ همان میرایی — روی منحنی کلیک کنید تا دوره انتخاب شود"
        )
        splitter.addWidget(self.history_panel)
        splitter.addWidget(self.spectrum_panel)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([560, 380])
        root.addWidget(splitter, 1)

        self.readout = QLabel("", self)
        self.readout.setObjectName("Hint")
        self.readout.setWordWrap(True)
        self.readout.setMinimumHeight(22)
        root.addWidget(self.readout)

        self.history_panel.clicked.connect(self._on_history_click)
        self.spectrum_panel.clicked.connect(self._on_spectrum_click)

    def _build_controls(self) -> QWidget:
        card = QFrame(self)
        card.setObjectName("Card")
        lay = QHBoxLayout(card)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(14)

        lay.addWidget(section_title("سیستم یک‌درجه‌آزادی", card))

        self.omega_spin = _spin(0.1, 200.0, 13.37, 0.1, 2)
        self.period_spin = _spin(0.01, 60.0, 0.47, 0.01, 3)
        self.zeta_spin = _spin(0.0, 40.0, 5.0, 0.5, 1)

        for text, widget, tip in (
            (
                "ω (rad/s)",
                self.omega_spin,
                "بسامد زاویه‌ای طبیعی؛ با تغییر آن دوره تناوب هم به‌روز می‌شود.",
            ),
            ("T (s)", self.period_spin, "دوره تناوب طبیعی؛ رابطه: ω = 2π/T"),
            ("ζ (%)", self.zeta_spin, "نسبت میرایی؛ روی پاسخ زمانی و طیف اثر می‌گذارد."),
        ):
            box = QVBoxLayout()
            box.setSpacing(3)
            label = QLabel(text, card)
            label.setObjectName("FieldLabel")
            label.setToolTip(tip)
            widget.setToolTip(tip)
            box.addWidget(label)
            box.addWidget(widget)
            lay.addLayout(box)

        quantity_box = QVBoxLayout()
        quantity_box.setSpacing(3)
        quantity_label = QLabel("کمیت نمایش پاسخ", card)
        quantity_label.setObjectName("FieldLabel")
        self.quantity_combo = QComboBox(card)
        self.quantity_combo.addItems(
            ["جابه‌جایی u (cm)", "شتاب مطلق (g)", "سرعت v (m/s)"]
        )
        self.quantity_combo.currentIndexChanged.connect(self._draw_history)
        quantity_box.addWidget(quantity_label)
        quantity_box.addWidget(self.quantity_combo)
        lay.addLayout(quantity_box)

        lay.addStretch(1)

        peak_btn = QPushButton("پرش به دوره بیشینه PSA", card)
        peak_btn.setObjectName("Secondary")
        peak_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        peak_btn.setToolTip("دوره‌ای را انتخاب می‌کند که طیف در آن بیشترین مقدار را دارد.")
        peak_btn.clicked.connect(self._jump_to_peak)
        lay.addWidget(peak_btn)

        self.period_spin.valueChanged.connect(self._on_period_changed)
        self.omega_spin.valueChanged.connect(self._on_omega_changed)
        self.zeta_spin.valueChanged.connect(self._on_zeta_changed)
        return card

    # ------------------------------------------------------------------
    # public API
    # ------------------------------------------------------------------
    def set_motion(self, motion: MotionData) -> None:
        self._motion = motion
        self._t_marker = None
        self._rebuild_spectrum()
        self.status_message.emit(
            f"کاوش سیستم به‌روزرسانی شد | {motion.n} نمونه | dt = {motion.dt:g} s"
        )

    def clear(self) -> None:
        self._motion = None
        self._response = None
        self._periods = np.empty(0)
        self._psa_g = np.empty(0)
        self._t_marker = None
        self._show_empty()

    # ------------------------------------------------------------------
    # inputs
    # ------------------------------------------------------------------
    def _zeta_percent(self) -> float:
        return float(self.zeta_spin.value())

    def _on_period_changed(self, value: float) -> None:
        if self._syncing:
            return
        self._syncing = True
        self.omega_spin.setValue(2.0 * math.pi / value)
        self._syncing = False
        self._recompute()

    def _on_omega_changed(self, value: float) -> None:
        if self._syncing:
            return
        self._syncing = True
        self.period_spin.setValue(2.0 * math.pi / value)
        self._syncing = False
        self._recompute()

    def _on_zeta_changed(self, _value: float) -> None:
        self._recompute()
        self._debounce.start()

    def _set_period(self, period: float) -> None:
        period = min(max(period, self.period_spin.minimum()), self.period_spin.maximum())
        self._syncing = True
        self.period_spin.setValue(period)
        self.omega_spin.setValue(2.0 * math.pi / period)
        self._syncing = False
        self._recompute()

    def _jump_to_peak(self) -> None:
        if self._psa_g.size == 0:
            self.status_message.emit("ابتدا رکورد شتاب را بارگذاری کنید.")
            return
        index = int(np.argmax(self._psa_g))
        period = float(self._periods[index])
        self._set_period(period)
        self.status_message.emit(
            f"دوره بیشینه PSA انتخاب شد: T = {period:.3f} s | "
            f"PSA = {self._psa_at_t:.4f} g"
        )

    # ------------------------------------------------------------------
    # chart interaction
    # ------------------------------------------------------------------
    def _on_spectrum_click(self, x: float, _y: float) -> None:
        if self._periods.size == 0:
            return
        self._set_period(float(x))
        self.status_message.emit(
            f"دوره انتخاب‌شده از روی طیف: T = {float(self.period_spin.value()):.3f} s"
        )

    def _on_history_click(self, x: float, _y: float) -> None:
        response = self._response
        if response is None:
            return
        self._t_marker = min(max(float(x), 0.0), float(response.time[-1]))
        self._draw_history()
        self._update_readout()

    # ------------------------------------------------------------------
    # computation
    # ------------------------------------------------------------------
    def _rebuild_spectrum(self) -> None:
        motion = self._motion
        if motion is None:
            self._periods = np.empty(0)
            self._psa_g = np.empty(0)
            self._show_empty()
            return
        zeta = self._zeta_percent() / 100.0
        t_min = max(0.05, 3.0 * motion.dt)
        t_max = max(t_min * 4.0, min(6.0, max(1.0, 0.5 * motion.duration)))
        periods = np.linspace(t_min, t_max, SPECTRUM_POINTS)
        acc = motion.acc_ms2()
        psa = np.empty(periods.size)
        for index, period in enumerate(periods):
            response = newmark_beta(acc, motion.dt, float(period), zeta)
            w = 2.0 * math.pi / float(period)
            psa[index] = w * w * float(np.max(np.abs(response.u))) / G
        self._periods = periods
        self._psa_g = psa
        self._recompute()

    def _recompute(self) -> None:
        motion = self._motion
        if motion is None:
            self._show_empty()
            return
        period = float(self.period_spin.value())
        zeta = self._zeta_percent() / 100.0
        try:
            response = newmark_beta(motion.acc_ms2(), motion.dt, period, zeta)
        except ValueError as exc:
            self.status_message.emit(str(exc))
            return

        self._response = response
        w = 2.0 * math.pi / period
        sd_cm = float(np.max(np.abs(response.u))) * 100.0
        self._psa_at_t = (w * w * sd_cm / 100.0) / G
        amax_g = float(np.max(np.abs(response.a_abs))) / G
        t_peak = float(response.time[int(np.argmax(np.abs(response.u)))])

        self.cards["period"].set_value(f"{period:.3f}")
        self.cards["omega"].set_value(f"{w:.2f}")
        self.cards["sd"].set_value(f"{sd_cm:.3f}")
        self.cards["psa"].set_value(
            f"{self._psa_at_t:.4f}",
            f"PSA = ω²·Sd  |  ζ = {self._zeta_percent():g}٪",
        )
        self.cards["amax"].set_value(f"{amax_g:.4f}", f"بیشینه در t = {t_peak:.2f} s")

        self._draw_history()
        self._draw_spectrum()
        self._update_readout()

    # ------------------------------------------------------------------
    # drawing
    # ------------------------------------------------------------------
    def _draw_history(self) -> None:
        response = self._response
        canvas = self.history_panel.canvas
        if response is None:
            return

        mode = self.quantity_combo.currentIndex()
        if mode == 1:
            y = response.a_abs / G
            ylabel = "a_abs (g)"
        elif mode == 2:
            y = response.v
            ylabel = "v (m/s)"
        else:
            y = response.u * 100.0
            ylabel = "u (cm)"

        canvas.clear_axes()
        canvas.set_labels("SDOF response history", "Time (s)", ylabel)
        canvas.add_series(
            response.time,
            y,
            color=PALETTE["accent"],
            linewidth=1.0,
        )
        if self._t_marker is not None:
            canvas.ax.axvline(
                self._t_marker, color="#94a3b8", linewidth=0.9, linestyle=":"
            )
        canvas.formatter = (
            lambda _label, x, value: f"t = {x:.3f} s   |   {ylabel} = {value:.4f}"
        )
        canvas.finalize(legend=False)

    def _draw_spectrum(self) -> None:
        canvas = self.spectrum_panel.canvas
        if self._periods.size == 0:
            canvas.empty_message("پس از بارگذاری رکورد، طیف اینجا محاسبه می‌شود.")
            return

        canvas.clear_axes()
        canvas.set_labels("PSA spectrum", "Period T (s)", "PSA (g)")
        canvas.add_series(
            self._periods,
            self._psa_g,
            label=f"ζ = {self._zeta_percent():g}%",
            color=PALETTE["accent"],
            linewidth=1.5,
        )
        period = float(self.period_spin.value())
        canvas.ax.axvline(period, color="#94a3b8", linewidth=0.9, linestyle=":")
        canvas.ax.plot(
            [period],
            [self._psa_at_t],
            "o",
            color=PALETTE["warning"],
            markersize=6,
            zorder=5,
        )
        canvas.formatter = (
            lambda _label, x, value: f"T = {x:.3f} s   |   PSA = {value:.4f} g"
        )
        canvas.finalize(legend=False)

    def _show_empty(self) -> None:
        for key in self.cards:
            self.cards[key].set_value("—")
        self.history_panel.canvas.empty_message(
            "برای دیدن پاسخ زمانی، رکورد شتاب را در صفحه «داده و تنظیمات» وارد کنید."
        )
        self.spectrum_panel.canvas.empty_message(
            "نمودار طیف پس از بارگذاری رکورد نمایش داده می‌شود."
        )
        self.readout.setText(
            "ω یا T و میرایی را وارد کنید؛ با کلیک روی منحنی طیف، دوره انتخاب می‌شود "
            "و پاسخ زمانی همان سیستم رسم می‌شود."
        )

    def _update_readout(self) -> None:
        response = self._response
        if response is None:
            return
        period = float(self.period_spin.value())
        w = 2.0 * math.pi / period
        sd_cm = float(np.max(np.abs(response.u))) * 100.0
        psv = w * sd_cm / 100.0
        amax_g = float(np.max(np.abs(response.a_abs))) / G
        t_peak = float(response.time[int(np.argmax(np.abs(response.u)))])
        text = (
            f"T = {period:.3f} s  |  ω = {w:.3f} rad/s  |  "
            f"ζ = {self._zeta_percent():g}٪  |  Sd = {sd_cm:.3f} cm  |  "
            f"PSV = {psv:.4f} m/s  |  PSA = {self._psa_at_t:.4f} g  |  "
            f"بیشینه شتاب مطلق = {amax_g:.4f} g در t = {t_peak:.2f} s"
        )
        if self._t_marker is not None:
            index = int(
                np.argmin(np.abs(response.time - self._t_marker))
            )
            text += (
                f"\nنشانگر: t = {float(response.time[index]):.3f} s  →  "
                f"u = {float(response.u[index]) * 100.0:.3f} cm،  "
                f"v = {float(response.v[index]):.4f} m/s،  "
                f"a_abs = {float(response.a_abs[index]) / G:.4f} g"
            )
        self.readout.setText(text)
