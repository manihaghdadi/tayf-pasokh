"""Nonlinear page: ductility demand of a bilinear oscillator.

The core solver (:mod:`rs_analyzer.core.nonlinear`) integrates the equation of
motion with Newmark's method and a Newton iteration on the bilinear restoring
force, and returns the energy balance of the run.  This page compares the
inelastic demand with the elastic one (``Sd / u_y``), which is the practical
way to see how much the yield displacement changes the response.
"""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QMessageBox,
    QPushButton,
    QWidget,
)

from ...core.engine import G, AnalysisResult, MotionData, response_spectrum
from ...core.nonlinear import bilinear_spectrum
from ..theme import PALETTE
from ..widgets.cards import StatCard
from ..widgets.chart import ChartPanel
from ._common import card, card_body, field, fill_table, hint, num_edit, read_float, table

TABLE_PERIODS = (0.1, 0.2, 0.35, 0.5, 0.8, 1.0, 1.5, 2.0, 3.0)


class NonlinearPage(QWidget):
    status_message = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._motion: MotionData | None = None
        self._spectrum = None

        root = QHBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 18)
        root.setSpacing(14)
        root.addWidget(self._build_controls(), 0)
        root.addWidget(self._build_results(), 1)

    def _build_controls(self) -> QWidget:
        frame = card(self)
        frame.setFixedWidth(330)
        lay = card_body(frame, "نوسانگر دوخطی", scroll=True)
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        self.tmin_edit = num_edit("0.05", frame)
        self.tmax_edit = num_edit("3.0", frame)
        self.points_edit = num_edit("60", frame)
        self.zeta_edit = num_edit("5", frame)
        self.uy_edit = num_edit("20", frame)
        self.alpha_edit = num_edit("0.05", frame)
        field(grid, 0, "حداقل دوره (s)", self.tmin_edit)
        field(grid, 1, "حداکثر دوره (s)", self.tmax_edit)
        field(grid, 2, "تعداد نقاط", self.points_edit)
        field(grid, 3, "میرایی ζ (%)", self.zeta_edit)
        field(grid, 4, "جابه‌جایی تسلیم uy (mm)", self.uy_edit, "پارامتر مقاومت سازه")
        field(grid, 5, "سختی پس از تسلیم α", self.alpha_edit, "۰ = الاستوپلاستیک کامل")
        lay.addLayout(grid)

        run_btn = QPushButton("محاسبهٔ طیف غیرخطی", frame)
        run_btn.setObjectName("Primary")
        run_btn.clicked.connect(self.compute)
        lay.addWidget(run_btn)
        self.source_label = hint("رکورد: از صفحهٔ «داده و تنظیمات» گرفته می‌شود.", frame)
        lay.addWidget(self.source_label)
        lay.addStretch(1)
        lay.addWidget(
            hint(
                "مدل: f_s = α·k·u + (۱−α)·k·z با |z| ≤ uy (هیسترزیس دوخطی با "
                "سخت‌شدگی سینماتیک). انتگرال‌گیری Newmark با تکرار نیوتن؛ "
                "برنامه توازن انرژی هر اجرا را می‌سنجد.",
                frame,
            )
        )
        return frame

    def _build_results(self) -> QWidget:
        frame = card(self)
        lay = card_body(frame, "تقاضای شکل‌پذیری")
        cards = QHBoxLayout()
        self.cards = {
            "duct": StatCard("بیشینه شکل‌پذیری μ", color=PALETTE["danger"]),
            "period": StatCard("دوره در μ بیشینه (s)", color=PALETTE["warning"]),
            "disp": StatCard("جابه‌جایی بیشینه (mm)", color=PALETTE["accent"]),
            "energy": StatCard("انرژی هیسترزیس (J/kg)", color=PALETTE["navy_soft"]),
        }
        for widget in self.cards.values():
            cards.addWidget(widget)
        lay.addLayout(cards)

        self.panel = ChartPanel(frame, min_height=300)
        self.panel.set_title_fa("شکل‌پذیری غیرخطی در برابر تقاضای ارتجاعی (Sd/uy)")
        lay.addWidget(self.panel, 1)

        self.table = table(
            ["دوره (s)", "u بیشینه (mm)", "شکل‌پذیری μ", "نیرو (N/kg)", "E هیسترزیس"], frame
        )
        self.table.setMaximumHeight(220)
        lay.addWidget(self.table)
        return frame

    # ------------------------------------------------------------------
    def set_motion(self, motion: MotionData) -> None:
        self._motion = motion
        self.source_label.setText(
            f"رکورد: {motion.source} | PGA = {motion.pga_g:.4f} g | dt = {motion.dt:g} s"
        )

    def set_result(self, result: AnalysisResult) -> None:
        self.set_motion(result.motion)
        if self._spectrum is not None:
            self.compute()

    def compute(self) -> None:
        motion = self._motion
        if motion is None:
            QMessageBox.information(
                self,
                "رکورد",
                "ابتدا در صفحهٔ «داده و تنظیمات» رکورد را بارگذاری یا تحلیل را اجرا کنید.",
            )
            return
        try:
            t_min = read_float(self.tmin_edit, "حداقل دوره")
            t_max = read_float(self.tmax_edit, "حداکثر دوره")
            count = int(round(read_float(self.points_edit, "تعداد نقاط")))
            zeta = read_float(self.zeta_edit, "میرایی") / 100.0
            uy = read_float(self.uy_edit, "جابه‌جایی تسلیم") / 1000.0
            alpha = read_float(self.alpha_edit, "سختی پس از تسلیم")
            if not (0 < t_min < t_max):
                raise ValueError("بازهٔ دوره تناوب نامعتبر است.")
            if not (0 <= zeta < 1):
                raise ValueError("میرایی باید بین ۰ و ۱۰۰ درصد باشد.")
            if uy <= 0:
                raise ValueError("جابه‌جایی تسلیم باید مثبت باشد.")
            if not (0 <= alpha <= 1):
                raise ValueError("سختی پس از تسلیم باید بین ۰ و ۱ باشد.")
            periods = np.geomspace(max(t_min, 0.02), min(t_max, 8.0), max(count, 5))
            inelastic = bilinear_spectrum(
                motion.acc_ms2(), motion.dt, periods, zeta, uy, alpha
            )
            elastic = response_spectrum(motion.acc_ms2(), motion.dt, periods, zeta)
        except ValueError as exc:
            QMessageBox.warning(self, "ورودی نامعتبر", str(exc))
            return
        except Exception as exc:  # pragma: no cover - convergence guard
            QMessageBox.critical(self, "خطا در تحلیل غیرخطی", str(exc))
            return

        self._spectrum = inelastic
        duct = inelastic.ductility
        index = int(np.argmax(duct))
        self.cards["duct"].set_value(f"{float(duct[index]):.2f}")
        self.cards["period"].set_value(f"{float(periods[index]):.3f}")
        self.cards["disp"].set_value(f"{float(inelastic.peak_u[index]) * 1000:.1f}")
        self.cards["energy"].set_value(f"{float(inelastic.hysteretic_energy[index]):.3f}")

        canvas = self.panel.canvas
        canvas.clear_axes()
        canvas.set_labels("", "دوره تناوب (s)", "μ = u / uy")
        canvas.add_series(
            periods,
            duct,
            label="تقاضای شکل‌پذیری (غیرخطی)",
            color=PALETTE["danger"],
            linewidth=1.9,
        )
        canvas.add_series(
            periods,
            elastic.sd / uy,
            label="نسبت جابه‌جایی ارتجاعی به uy",
            color=PALETTE["chart_series"][1],
            linewidth=1.1,
            linestyle="--",
        )
        canvas.finalize(legend=True, log_x=True)

        rows = []
        for target in TABLE_PERIODS:
            idx = int(np.argmin(np.abs(periods - target)))
            if abs(periods[idx] - target) > 0.25 * target:
                continue
            rows.append(
                (
                    float(periods[idx]),
                    float(inelastic.peak_u[idx]) * 1000.0,
                    float(duct[idx]),
                    float(inelastic.peak_force[idx]),
                    float(inelastic.hysteretic_energy[idx]),
                )
            )
        fill_table(self.table, rows, ["0.3f", "0.2f", "0.3f", "0.2f", "0.4f"])
        self.status_message.emit(
            f"تحلیل غیرخطی: uy = {uy * 1000:.1f} mm، بیشینه μ = {float(np.max(duct)):.2f} "
            f"در T = {float(periods[index]):.2f} s"
        )
