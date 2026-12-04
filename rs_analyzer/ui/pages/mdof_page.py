"""MDOF page: shear frame modes, time history and SRSS/CQC combination.

The page is the graphical face of :mod:`rs_analyzer.core.mdof`.  The user gives
the floor masses and story stiffnesses; the page reports the modal properties,
integrates the record through the frame with Newmark, and compares the peak
story quantities with the response-spectrum (SRSS and CQC) estimate, so the
difference between a time-history run and the usual design combination is
visible instead of assumed.
"""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QWidget,
)

from ...core.engine import G, AnalysisResult, MotionData
from ...core.mdof import (
    MDOFResponse,
    assemble_shear_frame,
    mdof_newmark,
    mdof_response_spectrum,
    modal_analysis,
    parse_series,
    spectrum_peaks,
)
from ..theme import PALETTE
from ..widgets.cards import StatCard
from ..widgets.chart import ChartPanel
from ._common import card, card_body, field, fill_table, hint, num_edit, read_float, table

DEFAULT_MASSES = "40, 40, 30"
DEFAULT_STIFFNESSES = "20000, 18000, 15000"


class MdofPage(QWidget):
    status_message = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._motion: MotionData | None = None
        self._response: MDOFResponse | None = None

        root = QHBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 18)
        root.setSpacing(14)
        root.addWidget(self._build_controls(), 0)
        root.addWidget(self._build_results(), 1)

    # ------------------------------------------------------------------
    def _build_controls(self) -> QWidget:
        frame = card(self)
        frame.setFixedWidth(340)
        lay = card_body(frame, "سازهٔ چنددرجهٔ آزادی", scroll=True)
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)

        self.mass_edit = num_edit(DEFAULT_MASSES, frame, 170)
        self.stiff_edit = num_edit(DEFAULT_STIFFNESSES, frame, 170)
        self.zeta_edit = num_edit("5", frame, 70)
        field(grid, 0, "جرم طبقه‌ها (t)", self.mass_edit, "از پایین به بالا، با کاما")
        field(grid, 1, "سختی طبقه‌ها (kN/m)", self.stiff_edit, "طبقهٔ اول تا آخر، با کاما")
        field(grid, 2, "میرایی ζ (%)", self.zeta_edit, "برای همهٔ مودها یکسان")
        lay.addLayout(grid)

        run_btn = QPushButton("محاسبهٔ سازه", frame)
        run_btn.setObjectName("Primary")
        run_btn.clicked.connect(self.compute)
        lay.addWidget(run_btn)
        self.source_label = hint("رکورد: از صفحهٔ «داده و تنظیمات» گرفته می‌شود.", frame)
        lay.addWidget(self.source_label)
        lay.addStretch(1)
        lay.addWidget(
            hint(
                "مدل: ساختمان برشی با یک درجهٔ آزادی افقی در هر طبقه؛ ماتریس "
                "میرایی مودال (C = MΦ·diag(2ζω)·ΦᵀM) تا هر مود دقیقاً همان "
                "میرایی را داشته باشد. پاسخ با نیومارک (β=۱/۴) انتگرال‌گیری "
                "می‌شود و با ترکیب SRSS و CQC طیف پاسخ مقایسه می‌گردد. "
                "رفتار غیرخطی سازهٔ چنددرجه‌ای در این صفحه نیست.",
                frame,
            )
        )
        return frame

    def _build_results(self) -> QWidget:
        frame = card(self)
        lay = card_body(frame, "نتایج سازه")

        cards = QHBoxLayout()
        self.cards = {
            "t1": StatCard("دورهٔ مود اول (s)", color=PALETTE["navy_soft"]),
            "roof": StatCard("جابه‌جایی بام (mm)", color=PALETTE["accent"]),
            "shear": StatCard("برش پایه — تاریخچه (kN)", color=PALETTE["warning"]),
            "rsa": StatCard("برش پایه — CQC (kN)", color=PALETTE["danger"]),
        }
        for widget in self.cards.values():
            cards.addWidget(widget)
        lay.addLayout(cards)

        self.panel = ChartPanel(frame, min_height=250)
        self.panel.set_title_fa("جابه‌جایی بام از تاریخچهٔ زمانی")
        lay.addWidget(self.panel, 1)

        self.tabs = QTabWidget(frame)
        self.mode_table = table(["مود", "دوره (s)", "ضریب مشارکت Γ", "جرم مؤثر (%)"], frame)
        self.story_table = table(
            ["طبقه", "u تاریخچه (mm)", "u CQC (mm)", "دریفت (mm)", "برش (kN)"], frame
        )
        self.tabs.addTab(self.mode_table, "مودها")
        self.tabs.addTab(self.story_table, "طبقه‌ها")
        lay.addWidget(self.tabs)
        lay.addWidget(
            hint(
                "جابه‌جایی‌ها نسبت به زمین‌اند؛ دریفت طبقه اختلاف جابه‌جایی دو "
                "طبقهٔ متوالی است و برش طبقه از k·دریفت به‌دست می‌آید. "
                "نسبت برش CQC به تاریخچه معمولاً نزدیک ۱ است، ولی برای رکورد "
                "کوتاه یا مودهای نزدیک می‌تواند چند درصد اختلاف داشته باشد.",
                frame,
            )
        )
        return frame

    # ------------------------------------------------------------------
    def set_motion(self, motion: MotionData) -> None:
        self._motion = motion
        self.source_label.setText(
            f"رکورد: {motion.source} | PGA = {motion.pga_g:.4f} g | dt = {motion.dt:g} s"
        )

    def set_result(self, result: AnalysisResult) -> None:
        self.set_motion(result.motion)
        if self._response is not None:
            self.compute()

    def _system(self) -> tuple[np.ndarray, np.ndarray, float]:
        masses = parse_series(self.mass_edit.text(), "جرم طبقه‌ها") * 1000.0   # t -> kg
        stiff = parse_series(self.stiff_edit.text(), "سختی طبقه‌ها") * 1000.0  # kN/m -> N/m
        zeta = read_float(self.zeta_edit, "میرایی") / 100.0
        if not (0 <= zeta < 1):
            raise ValueError("میرایی باید بین ۰ و ۱۰۰ درصد باشد.")
        mass, spring = assemble_shear_frame(masses, stiff)
        return mass, spring, zeta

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
            mass, spring, zeta = self._system()
            modal = modal_analysis(mass, spring, zeta)
            sd, sa_g = spectrum_peaks(
                motion.acc_ms2(), motion.dt, modal.periods, zeta
            )
            order = np.argsort(modal.periods)
            sa_fn = lambda period: float(
                np.interp(period, modal.periods[order], sa_g[order])
            )
            spectrum = mdof_response_spectrum(mass, spring, zeta, sa_fn, modes=modal)
            response = mdof_newmark(
                motion.acc_ms2(), motion.dt, mass, spring, zeta, modes=modal
            )
        except ValueError as exc:
            QMessageBox.warning(self, "ورودی نامعتبر", str(exc))
            return
        except Exception as exc:  # pragma: no cover - solver guard
            QMessageBox.critical(self, "خطا در تحلیل سازه", str(exc))
            return

        self._response = response
        peaks = response.peaks()
        self.cards["t1"].set_value(f"{float(modal.periods[0]):.3f}")
        self.cards["roof"].set_value(f"{float(peaks['disp'][-1]) * 1000:.1f}")
        self.cards["shear"].set_value(f"{float(np.max(np.abs(response.base_shear))) / 1000:.1f}")
        self.cards["rsa"].set_value(f"{spectrum.cqc_base_shear / 1000:.1f}")

        canvas = self.panel.canvas
        canvas.clear_axes()
        canvas.set_labels("", "زمان (s)", "u بام (mm)")
        canvas.add_series(
            response.time,
            response.roof_disp * 1000.0,
            label="تاریخچهٔ زمانی",
            color=PALETTE["accent"],
            linewidth=1.3,
        )
        canvas.finalize(legend=True)

        mode_rows = []
        for index in range(modal.n_modes):
            mode_rows.append(
                (
                    float(index + 1),
                    float(modal.periods[index]),
                    float(modal.participation[index]),
                    float(modal.effective_mass_ratio[index]) * 100.0,
                )
            )
        fill_table(self.mode_table, mode_rows, ["0.0f", "0.4f", "0.3f", "0.2f"])

        story_rows = []
        for index in range(response.n_dof):
            story_rows.append(
                (
                    float(index + 1),
                    float(peaks["disp"][index]) * 1000.0,
                    float(abs(spectrum.cqc_disp[index])) * 1000.0,
                    float(peaks["drift"][index]) * 1000.0,
                    float(peaks["shear"][index]) / 1000.0,
                )
            )
        fill_table(
            self.story_table, story_rows, ["0.0f", "0.2f", "0.2f", "0.2f", "0.1f"]
        )

        ratio = (
            100.0 * spectrum.cqc_base_shear / max(float(np.max(np.abs(response.base_shear))), 1e-12)
        )
        self.status_message.emit(
            f"سازهٔ {response.n_dof} درجه‌آزادی: T1 = {float(modal.periods[0]):.3f} s | "
            f"جمع جرم مؤثر = {float(modal.effective_mass_ratio.sum()) * 100:.1f}٪ | "
            f"برش پایهٔ CQC = {ratio:.1f}٪ تاریخچه"
        )
