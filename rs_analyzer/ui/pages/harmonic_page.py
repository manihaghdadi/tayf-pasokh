"""Harmonic loading page: closed-form response, amplification and phase."""

from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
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

from ...core.harmonic import (
    dynamic_factor,
    frequency_response_table,
    resonance_peak,
    solve_base_excitation,
    solve_harmonic,
)
from ..theme import PALETTE
from ..widgets.cards import StatCard
from ..widgets.chart import ChartPanel
from ._common import card, card_body, field, fill_table, hint, num_edit, read_float, table


class HarmonicPage(QWidget):
    status_message = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._result = None

        root = QHBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 18)
        root.setSpacing(14)
        root.addWidget(self._build_controls(), 0)
        root.addWidget(self._build_results(), 1)

    # ------------------------------------------------------------------
    def _build_controls(self) -> QWidget:
        frame = card(self)
        frame.setFixedWidth(340)
        lay = card_body(frame, "پارامترهای سیستم و بار")

        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        self.mass_edit = num_edit("1000", frame)
        self.stiff_edit = num_edit("400000", frame)
        self.zeta_edit = num_edit("5", frame)
        self.p0_edit = num_edit("5000", frame)
        self.omega_edit = num_edit("12.5", frame)
        self.dt_edit = num_edit("0.002", frame)
        self.cycles_edit = num_edit("10", frame)
        self.u0_edit = num_edit("0", frame)
        self.v0_edit = num_edit("0", frame)

        field(grid, 0, "جرم m (kg)", self.mass_edit)
        field(grid, 1, "سختی k (N/m)", self.stiff_edit)
        field(grid, 2, "میرایی ζ (%)", self.zeta_edit)
        field(grid, 3, "دامنه بار p₀ (N)", self.p0_edit)
        field(grid, 4, "فرکانس بار Ω (rad/s)", self.omega_edit)
        field(grid, 5, "گام زمانی (s)", self.dt_edit)
        field(grid, 6, "تعداد سیکل بار", self.cycles_edit)
        field(grid, 7, "جابه‌جایی اولیه (m)", self.u0_edit)
        field(grid, 8, "سرعت اولیه (m/s)", self.v0_edit)
        lay.addLayout(grid)

        self.mode_combo = QComboBox(frame)
        self.mode_combo.addItems(["بار نیرویی", "شتاب پایه (a_g)"])
        lay.addWidget(self.mode_combo)

        run_btn = QPushButton("محاسبه پاسخ", frame)
        run_btn.setObjectName("Primary")
        run_btn.clicked.connect(self.compute)
        lay.addWidget(run_btn)

        example_btn = QPushButton("مثال ۲۷ (m=200، k=4000 N/cm)", frame)
        example_btn.setObjectName("Ghost")
        example_btn.clicked.connect(self.load_example)
        lay.addWidget(example_btn)
        lay.addStretch(1)
        lay.addWidget(
            hint(
                "حل بسته است؛ حالت β=1 و ξ=0 با حد رشد خطی زمان جای‌گذاری می‌شود "
                "و هرگز بر صفر تقسیم نمی‌شود. همهٔ واحدها در ورودی صریح‌اند.",
                frame,
            )
        )
        return frame

    def _build_results(self) -> QWidget:
        frame = card(self)
        lay = card_body(frame, "پاسخ و منحنی بزرگ‌نمایی")

        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.cards = {
            "omega": StatCard("ω (rad/s)", color=PALETTE["accent"]),
            "beta": StatCard("β = Ω/ω", color=PALETTE["navy_soft"]),
            "rd": StatCard("R_D", color=PALETTE["success"]),
            "rho": StatCard("ρ (m)", color=PALETTE["warning"]),
            "theta": StatCard("θ (deg)", color=PALETTE["navy"]),
            "peak": StatCard("بیشینه u (m)", color=PALETTE["danger"]),
        }
        for widget in self.cards.values():
            cards.addWidget(widget)
        lay.addLayout(cards)

        self.tabs = QTabWidget(frame)
        self.time_panel = ChartPanel(frame, min_height=250)
        self.time_panel.set_title_fa("پاسخ زمانی: گذرا، ماندگار و کل")
        self.rd_panel = ChartPanel(frame, min_height=250)
        self.rd_panel.set_title_fa("ضریب بزرگ‌نمایی برحسب β")
        self.theta_panel = ChartPanel(frame, min_height=250)
        self.theta_panel.set_title_fa("زاویه فاز برحسب β")
        self.tabs.addTab(self.time_panel, "پاسخ زمانی")
        self.tabs.addTab(self.rd_panel, "بزرگ‌نمایی")
        self.tabs.addTab(self.theta_panel, "فاز")
        lay.addWidget(self.tabs, 1)

        self.table = table(["کمیت", "مقدار"], frame)
        self.table.setMaximumHeight(170)
        lay.addWidget(self.table)
        return frame

    # ------------------------------------------------------------------
    def load_example(self) -> None:
        self.mass_edit.setText("200")
        self.stiff_edit.setText("400000")
        self.zeta_edit.setText("5")
        self.p0_edit.setText("4000")
        self.omega_edit.setText("0.5")
        self.dt_edit.setText("0.001")
        self.cycles_edit.setText("6")
        self.compute()

    def compute(self) -> None:
        try:
            mass = read_float(self.mass_edit, "جرم")
            stiffness = read_float(self.stiff_edit, "سختی")
            zeta = read_float(self.zeta_edit, "میرایی") / 100.0
            amplitude = read_float(self.p0_edit, "دامنه")
            omega = read_float(self.omega_edit, "فرکانس بار")
            dt = read_float(self.dt_edit, "گام زمانی")
            cycles = read_float(self.cycles_edit, "تعداد سیکل")
            u0 = read_float(self.u0_edit, "جابه‌جایی اولیه")
            v0 = read_float(self.v0_edit, "سرعت اولیه")
            if cycles <= 0:
                raise ValueError("تعداد سیکل باید مثبت باشد.")
            duration = cycles * 2.0 * math.pi / omega
            if self.mode_combo.currentIndex() == 1:
                result = solve_base_excitation(
                    mass, stiffness, zeta, amplitude, omega,
                    duration=duration, dt=dt, u0=u0, v0=v0,
                )
            else:
                result = solve_harmonic(
                    mass, stiffness, zeta, amplitude, omega,
                    duration=duration, dt=dt, u0=u0, v0=v0,
                )
        except ValueError as exc:
            QMessageBox.warning(self, "ورودی نامعتبر", str(exc))
            return

        self._result = result
        self.cards["omega"].set_value(f"{result.omega:.3f}")
        self.cards["beta"].set_value(f"{result.beta:.4f}")
        self.cards["rd"].set_value(f"{result.dynamic_factor:.4g}")
        self.cards["rho"].set_value(f"{result.amplitude:.4g}")
        self.cards["theta"].set_value(f"{result.phase_deg:.2f}")
        self.cards["peak"].set_value(f"{result.peak_u:.4g}")
        self._draw_time(result)
        self._draw_curves(result)
        self._fill_table(result)
        self.status_message.emit(
            f"بار هارمونیک: β = {result.beta:.4f}، R_D = {result.dynamic_factor:.4g}"
        )

    def _draw_time(self, result) -> None:  # noqa: ANN001
        canvas = self.time_panel.canvas
        canvas.clear_axes()
        canvas.set_labels("u(t) — total / steady / transient", "Time (s)", "u (m)")
        canvas.add_series(
            result.time, result.u_total, label="کل", color=PALETTE["accent"], linewidth=1.7
        )
        canvas.add_series(
            result.time, result.u_steady, label="ماندگار", color=PALETTE["warning"],
            linewidth=1.1, linestyle="--",
        )
        canvas.add_series(
            result.time, result.u_transient, label="گذرا", color=PALETTE["navy_soft"],
            linewidth=1.0, linestyle=":",
        )
        canvas.finalize(legend=True)

    def _draw_curves(self, result) -> None:  # noqa: ANN001
        betas = np.geomspace(0.02, 4.0, 400)
        table_ = frequency_response_table(betas, [result.zeta, 0.05, 0.2])
        rd_canvas = self.rd_panel.canvas
        theta_canvas = self.theta_panel.canvas
        rd_canvas.clear_axes()
        rd_canvas.set_labels("R_D", "β", "R_D")
        theta_canvas.clear_axes()
        theta_canvas.set_labels("θ", "β", "θ (deg)")
        for index, (zeta, (rd, theta)) in enumerate(table_.items()):
            color = PALETTE["chart_series"][index % len(PALETTE["chart_series"])]
            rd_canvas.add_series(betas, rd, label=f"ζ = {zeta:.0%}", color=color)
            theta_canvas.add_series(betas, theta, label=f"ζ = {zeta:.0%}", color=color)
        rd_canvas.ax.plot(
            [result.beta], [result.dynamic_factor], "o",
            color=PALETTE["danger"], markersize=5,
        )
        rd_canvas.finalize(legend=True, log_x=True)
        theta_canvas.finalize(legend=True, log_x=True)

    def _fill_table(self, result) -> None:  # noqa: ANN001
        beta_peak, rd_max = resonance_peak(result.zeta)
        i_max = int(np.argmax(np.abs(result.u_total)))
        rows = [
            ("ω (rad/s)", result.omega),
            ("ω_D (rad/s)", result.omega_d),
            ("β", result.beta),
            ("ζ (%)", result.zeta * 100.0),
            ("جابه‌جایی استاتیکی p₀/k (m)", result.static_deflection),
            ("دامنه ماندگار ρ (m)", result.amplitude),
            ("R_D", result.dynamic_factor),
            ("θ (deg)", result.phase_deg),
            ("بیشینه پاسخ (m)", result.peak_u),
            ("زمان بیشینه (s)", float(result.time[i_max])),
            ("β قله", beta_peak),
            ("R_D بیشینه", rd_max),
        ]
        fill_table(self.table, [(name, value) for name, value in rows])
