"""Earthquake time-history page for one selected period and damping ratio."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ...core.engine import AnalysisResult, exact_sdof_response
from ..theme import PALETTE
from ..widgets.cards import StatCard
from ..widgets.chart import ChartPanel
from ._common import card, card_body, field, fill_table, hint, num_edit, read_float, table


class TimeHistoryPage(QWidget):
    status_message = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._result: AnalysisResult | None = None
        self._response = None

        root = QHBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 18)
        root.setSpacing(14)
        root.addWidget(self._build_controls(), 0)
        root.addWidget(self._build_results(), 1)

    def _build_controls(self) -> QWidget:
        frame = card(self)
        frame.setFixedWidth(330)
        lay = card_body(frame, "دوره و میرایی نوسانگر")
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        self.period_edit = num_edit("0.8", frame)
        self.zeta_edit = num_edit("5", frame)
        field(grid, 0, "دوره تناوب T (s)", self.period_edit)
        field(grid, 1, "میرایی ζ (%)", self.zeta_edit)
        lay.addLayout(grid)

        run_btn = QPushButton("محاسبه پاسخ زمانی", frame)
        run_btn.setObjectName("Primary")
        run_btn.clicked.connect(self.compute)
        lay.addWidget(run_btn)
        lay.addStretch(1)
        lay.addWidget(
            hint(
                "معادله: u'' + 2ξωu' + ω²u = −a_g(t) با حل دقیق برای رکورد "
                "خطی‌شده بین نمونه‌ها. بیشینه‌ها همان نقاطی هستند که در طیف پاسخ می‌آیند.",
                frame,
            )
        )
        return frame

    def _build_results(self) -> QWidget:
        frame = card(self)
        lay = card_body(frame, "پاسخ نوسانگر")

        cards = QHBoxLayout()
        self.cards = {
            "sd": StatCard("Sd = max|u| (m)", color=PALETTE["accent"]),
            "psv": StatCard("PSV (m/s)", color=PALETTE["navy_soft"]),
            "psa": StatCard("PSA (g)", color=PALETTE["success"]),
            "time": StatCard("زمان بیشینه (s)", color=PALETTE["warning"]),
        }
        for widget in self.cards.values():
            cards.addWidget(widget)
        lay.addLayout(cards)

        self.tabs = QTabWidget(frame)
        self.disp_panel = ChartPanel(frame, min_height=250)
        self.disp_panel.set_title_fa("جابه‌جایی نسبی u(t) با نقطهٔ بیشینه")
        self.vel_panel = ChartPanel(frame, min_height=250)
        self.vel_panel.set_title_fa("سرعت نسبی v(t)")
        self.acc_panel = ChartPanel(frame, min_height=250)
        self.acc_panel.set_title_fa("شتاب مطلق a_abs(t)")
        self.multi_panel = ChartPanel(frame, min_height=250)
        self.multi_panel.set_title_fa("پاسخ برای سه دورهٔ نمونه")
        self.tabs.addTab(self.disp_panel, "جابه‌جایی")
        self.tabs.addTab(self.vel_panel, "سرعت")
        self.tabs.addTab(self.acc_panel, "شتاب مطلق")
        self.tabs.addTab(self.multi_panel, "سه دوره")
        lay.addWidget(self.tabs, 1)

        self.table = table(["کمیت", "مقدار"], frame)
        self.table.setMaximumHeight(140)
        lay.addWidget(self.table)
        return frame

    # ------------------------------------------------------------------
    def set_result(self, result: AnalysisResult) -> None:
        self._result = result
        if result.spectra:
            self.zeta_edit.setText(f"{result.spectra[0].damping_percent:g}")
        self.compute()

    def _motion(self):
        return None if self._result is None else self._result.motion

    def compute(self) -> None:
        motion = self._motion()
        if motion is None:
            QMessageBox.information(
                self, "رکورد", "ابتدا در صفحهٔ «داده و تنظیمات» تحلیل را اجرا کنید."
            )
            return
        try:
            period = read_float(self.period_edit, "دوره تناوب")
            zeta = read_float(self.zeta_edit, "میرایی") / 100.0
            if not (0 <= zeta < 1):
                raise ValueError("میرایی باید بین ۰ و ۱۰۰ درصد باشد.")
            response = exact_sdof_response(
                motion.acc_ms2(), motion.dt, period, zeta
            )
        except ValueError as exc:
            QMessageBox.warning(self, "ورودی نامعتبر", str(exc))
            return

        self._response = response
        w = 2.0 * np.pi / period
        sd = float(np.max(np.abs(response.u)))
        psv = w * sd
        psa_g = w * w * sd / 9.80665
        i_peak = int(np.argmax(np.abs(response.u)))
        self.cards["sd"].set_value(f"{sd:.5g}")
        self.cards["psv"].set_value(f"{psv:.5g}")
        self.cards["psa"].set_value(f"{psa_g:.5g}")
        self.cards["time"].set_value(f"{response.time[i_peak]:.3f}")

        self._plot(response)
        self._plot_three(motion, period, zeta)
        fill_table(
            self.table,
            [
                ("دوره تناوب (s)", period),
                ("میرایی (%)", zeta * 100),
                ("Sd (m)", sd),
                ("PSV = ωSd (m/s)", psv),
                ("PSA = ω²Sd (g)", psa_g),
                ("|v| بیشینه (m/s)", float(np.max(np.abs(response.v)))),
                ("|a_abs| بیشینه (g)", float(np.max(np.abs(response.a_abs))) / 9.80665),
                ("زمان بیشینه جابه‌جایی (s)", float(response.time[i_peak])),
            ],
        )
        self.status_message.emit(
            f"پاسخ زمانی T = {period:g} s، ζ = {zeta*100:g}% | Sd = {sd:.5g} m"
        )

    def _plot(self, response) -> None:  # noqa: ANN001
        i_peak = int(np.argmax(np.abs(response.u)))
        for panel, values, label, color, unit in (
            (self.disp_panel, response.u, "u(t)", PALETTE["accent"], "u (m)"),
            (self.vel_panel, response.v, "v(t)", PALETTE["navy_soft"], "v (m/s)"),
            (self.acc_panel, response.a_abs, "a_abs(t)", PALETTE["warning"], "a (m/s²)"),
        ):
            canvas = panel.canvas
            canvas.clear_axes()
            canvas.set_labels(label, "Time (s)", unit)
            canvas.add_series(response.time, values, label=label, color=color, linewidth=1.2)
            canvas.ax.plot(
                [response.time[i_peak]],
                [values[i_peak]],
                "o",
                color=PALETTE["danger"],
                markersize=5,
            )
            canvas.finalize(legend=False)

    def _plot_three(self, motion, period: float, zeta: float) -> None:  # noqa: ANN001
        canvas = self.multi_panel.canvas
        canvas.clear_axes()
        canvas.set_labels("u(t) for three periods", "Time (s)", "u (m)")
        base = float(period)
        for index, factor in enumerate((0.5, 1.0, 2.0)):
            value = max(base * factor, 0.01)
            response = exact_sdof_response(motion.acc_ms2(), motion.dt, value, zeta)
            canvas.add_series(
                response.time,
                response.u,
                label=f"T = {value:g} s",
                color=PALETTE["chart_series"][index],
                linewidth=1.2,
            )
        canvas.finalize(legend=True)
