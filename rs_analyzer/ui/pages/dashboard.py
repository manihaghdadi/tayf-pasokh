"""Dashboard: key figures, record information and a quick chart."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...core.engine import G, AnalysisResult, MotionData, ground_motion_metrics
from ..theme import PALETTE
from ..widgets.cards import InfoRow, StatCard, section_title
from ..widgets.chart import ChartCanvas


class DashboardPage(QWidget):
    request_page = Signal(str)
    request_run = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._result: AnalysisResult | None = None
        self._motion: MotionData | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 18)
        root.setSpacing(14)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)
        self.cards = {
            "pga": StatCard("PGA — بیشینه شتاب زمین", "g", PALETTE["accent"], self),
            "psa": StatCard("بیشینه PSA", "g", PALETTE["warning"], self),
            "period": StatCard("دوره در بیشینه PSA", "s", PALETTE["success"], self),
            "samples": StatCard("تعداد نمونه", "", "#475569", self),
        }
        for col, key in enumerate(("pga", "psa", "period", "samples")):
            grid.addWidget(self.cards[key], 0, col)
        root.addLayout(grid)

        bottom = QHBoxLayout()
        bottom.setSpacing(14)

        info_card = QFrame(self)
        info_card.setObjectName("Card")
        info_card.setFixedWidth(318)
        info_lay = QVBoxLayout(info_card)
        info_lay.setContentsMargins(16, 14, 16, 14)
        info_lay.setSpacing(8)
        info_lay.addWidget(section_title("اطلاعات رکورد", info_card))

        self.rows = {
            "pgv": InfoRow("PGV (ادغام ساده)", info_card),
            "pgd": InfoRow("PGD (ادغام ساده)", info_card),
            "duration": InfoRow("مدت رکورد", info_card),
            "dt": InfoRow("گام زمانی", info_card),
            "damping": InfoRow("میرایی‌های تحلیل", info_card),
            "range": InfoRow("بازه دوره تناوب", info_card),
            "method": InfoRow("روش محاسبه", info_card),
        }
        for row in self.rows.values():
            info_lay.addWidget(row)
        info_lay.addStretch(1)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        data_btn = QPushButton("ورود داده", info_card)
        data_btn.setObjectName("Secondary")
        data_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        data_btn.clicked.connect(lambda: self.request_page.emit("data"))
        run_btn = QPushButton("اجرای تحلیل", info_card)
        run_btn.setObjectName("Primary")
        run_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        run_btn.clicked.connect(self.request_run.emit)
        buttons.addWidget(data_btn)
        buttons.addWidget(run_btn)
        info_lay.addLayout(buttons)

        chart_card = QFrame(self)
        chart_card.setObjectName("Card")
        chart_lay = QVBoxLayout(chart_card)
        chart_lay.setContentsMargins(14, 12, 14, 8)
        chart_lay.setSpacing(4)
        self.quick_title = section_title("شتاب‌نگاشت ورودی", chart_card)
        chart_lay.addWidget(self.quick_title)
        self.chart = ChartCanvas(chart_card, min_height=210)
        self.chart.formatter = lambda _label, x, y: f"t = {x:.2f} s   |   a = {y:.4f} g"
        chart_lay.addWidget(self.chart, 1)

        bottom.addWidget(info_card)
        bottom.addWidget(chart_card, 1)
        root.addLayout(bottom, 1)

        self.rows["method"].set_value("Nigam–Jennings (دقیق)")
        self.rows["damping"].set_value("—")
        self.rows["range"].set_value("—")
        self.chart.empty_message("برای نمایش نمودار، رکوردی وارد کنید یا داده نمونه را بارگذاری کنید.")

    # ------------------------------------------------------------------
    def set_motion(self, motion: MotionData) -> None:
        self._motion = motion
        metrics = ground_motion_metrics(motion)
        self.cards["pga"].set_value(f"{motion.pga_g:.4f}", f"{motion.pga_g * G:.3f} m/s²")
        self.cards["samples"].set_value(f"{motion.n:,}".replace(",", "٬"))
        self.rows["pgv"].set_value(f"{metrics['pgv']:.4f} m/s")
        self.rows["pgd"].set_value(f"{metrics['pgd']:.5f} m")
        self.rows["duration"].set_value(f"{metrics['duration']:.2f} s")
        self.rows["dt"].set_value(f"{motion.dt:g} s")
        if self._result is None:
            self._draw_motion(motion)

    def set_result(self, result: AnalysisResult) -> None:
        self._result = result
        self._motion = result.motion
        peaks = result.peaks()
        first = peaks[0]
        self.cards["psa"].set_value(f"{first.max_psa_g:.4f}", f"ζ = {first.damping:g}%")
        self.cards["period"].set_value(f"{first.t_at_max_psa:.3f}")
        settings = result.settings
        self.rows["damping"].set_value(
            "، ".join(f"{z:g}٪" for z in settings.damping_percent)
        )
        self.rows["range"].set_value(f"{settings.t_min:g} – {settings.t_max:g} s")
        self._draw_spectra(result)

    def reset_result(self) -> None:
        self._result = None
        self.cards["psa"].set_value("—")
        self.cards["period"].set_value("—")
        if self._motion is not None:
            self._draw_motion(self._motion)

    # ------------------------------------------------------------------
    def _draw_motion(self, motion: MotionData) -> None:
        self.chart.clear_axes()
        self.quick_title.setText("شتاب‌نگاشت ورودی زمین")
        self.quick_title.setText("شتاب‌نگاشت ورودی زمین")
        self.chart.set_labels(
            "Ground acceleration",
            "Time (s)",
            "Acceleration (g)",
        )
        self.chart.add_series(
            motion.time(),
            motion.acc_g,
            label="a(t)",
            color=PALETTE["accent"],
            linewidth=1.1,
        )
        self.chart.formatter = lambda _label, x, y: f"t = {x:.2f} s   |   a = {y:.4f} g"
        self.chart.finalize(legend=False)

    def _draw_spectra(self, result: AnalysisResult) -> None:
        self.chart.clear_axes()
        self.quick_title.setText("طیف شتاب شبه‌طیفی PSA")
        self.quick_title.setText("طیف شتاب شبه‌طیفی PSA")
        self.chart.set_labels(
            "Pseudo-acceleration spectrum",
            "Period T (s)",
            "PSA (g)",
        )
        for i, spectrum in enumerate(result.spectra):
            self.chart.add_series(
                spectrum.periods,
                spectrum.psa_g,
                label=f"ζ = {spectrum.damping_percent:g}%",
                color=PALETTE["chart_series"][i % len(PALETTE["chart_series"])],
                linewidth=1.7,
            )
        self.chart.formatter = lambda label, x, y: f"T = {x:.3f} s   |   {label}: {y:.4f} g"
        self.chart.finalize(legend=True)
