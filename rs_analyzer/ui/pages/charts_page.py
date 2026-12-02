"""Charts page: input motion and the three response spectra, with zoom."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ...core.engine import AnalysisResult
from ..theme import PALETTE
from ..widgets.chart import ChartPanel


class ChartsPage(QWidget):
    status_message = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._result: AnalysisResult | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 18)
        root.setSpacing(12)
        toolbar = QHBoxLayout()
        toolbar.setSpacing(10)
        label = QLabel("میرایی نمایش‌داده‌شده:", self)
        label.setObjectName("FieldLabel")
        self.damping_combo = QComboBox(self)
        self.damping_combo.setMinimumWidth(150)
        self.damping_combo.addItem("همه میرایی‌ها", None)
        self.damping_combo.currentIndexChanged.connect(self._redraw)
        self.log_check = QCheckBox("محور دوره تناوب لگاریتمی", self)
        self.log_check.toggled.connect(self._redraw)
        save_btn = QPushButton("ذخیره نمودار (PNG)", self)
        save_btn.setObjectName("Secondary")
        save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_btn.clicked.connect(self.save_current_chart)

        toolbar.addWidget(label)
        toolbar.addWidget(self.damping_combo)
        toolbar.addWidget(self.log_check)
        toolbar.addStretch(1)
        toolbar.addWidget(save_btn)
        root.addLayout(toolbar)

        self.tabs = QTabWidget(self)
        self.panels: dict[str, ChartPanel] = {}
        for key, tab_title, full_title in (
            ("motion", "شتاب ورودی", "شتاب‌نگاشت ورودی زمین"),
            ("psa", "طیف شتاب PSA", "طیف شتاب شبه‌طیفی PSA"),
            ("psv", "طیف سرعت PSV", "طیف سرعت شبه‌طیفی PSV"),
            ("sd", "طیف جابه‌جایی Sd", "طیف جابه‌جایی Sd"),
            ("psa_sa", "PSA و SA واقعی", "مقایسه شتاب شبه‌طیفی و شتاب مطلق واقعی"),
            ("psv_sv", "PSV و SV واقعی", "مقایسه سرعت شبه‌طیفی و سرعت نسبی واقعی"),
        ):
            panel = ChartPanel(self, min_height=300)
            panel.set_title_fa(full_title)
            panel.canvas.formatter = self._make_formatter(key)
            panel.canvas.hovered.connect(self._on_hover)
            self.panels[key] = panel
            self.tabs.addTab(panel, tab_title)
        root.addWidget(self.tabs, 1)

        self.readout = QLabel("نشانگر ماوس را روی نمودار ببرید تا مقادیر نقطه نمایش داده شود.", self)
        self.readout.setObjectName("Hint")
        self.readout.setMinimumHeight(20)
        root.addWidget(self.readout)

        self._show_empty()

    # ------------------------------------------------------------------
    def _make_formatter(self, key: str):
        if key == "motion":
            return lambda _label, x, y: f"t = {x:.3f} s   |   a = {y:.4f} g"
        unit = {"psa": "g", "psv": "m/s", "sd": "m", "psa_sa": "g", "psv_sv": "m/s"}[key]
        return lambda label, x, y: f"T = {x:.3f} s   |   {label}  →  {y:.4f} {unit}"

    def _on_hover(self, text: str) -> None:
        if text:
            self.readout.setText(text)
        else:
            self.readout.setText("نشانگر ماوس را روی نمودار ببرید تا مقادیر نقطه نمایش داده شود.")

    def _show_empty(self) -> None:
        for panel in self.panels.values():
            panel.canvas.empty_message("پس از اجرای تحلیل، نمودارها اینجا نمایش داده می‌شوند.")

    # ------------------------------------------------------------------
    def set_result(self, result: AnalysisResult) -> None:
        self._result = result
        current = self.damping_combo.currentData()
        self.damping_combo.blockSignals(True)
        self.damping_combo.clear()
        self.damping_combo.addItem("همه میرایی‌ها", None)
        for spectrum in result.spectra:
            self.damping_combo.addItem(f"ζ = {spectrum.damping_percent:g}%", spectrum.damping_percent)
        index = self.damping_combo.findData(current)
        self.damping_combo.setCurrentIndex(index if index >= 0 else 0)
        self.damping_combo.blockSignals(False)
        self._redraw()

    def clear(self) -> None:
        self._result = None
        self._show_empty()

    def _selected_damping(self) -> float | None:
        return self.damping_combo.currentData()

    def _redraw(self) -> None:
        result = self._result
        if result is None:
            self._show_empty()
            return

        log_x = self.log_check.isChecked()
        selected = self._selected_damping()

        motion_panel = self.panels["motion"]
        motion_panel.canvas.clear_axes()
        motion_panel.canvas.set_labels(
            "Ground acceleration",
            "Time (s)",
            "Acceleration (g)",
        )
        motion_panel.canvas.add_series(
            result.motion.time(),
            result.motion.acc_g,
            label="a(t)",
            color=PALETTE["accent"],
            linewidth=1.0,
        )
        motion_panel.canvas.finalize(legend=False)

        specs = (
            ("psa", "PSA spectrum", "PSA (g)", lambda s: s.psa_g),
            ("psv", "PSV spectrum", "PSV (m/s)", lambda s: s.psv),
            ("sd", "Sd spectrum", "Sd (m)", lambda s: s.sd),
        )
        for i, (key, title, ylabel, getter) in enumerate(specs):
            panel = self.panels[key]
            canvas = panel.canvas
            canvas.clear_axes()
            canvas.set_labels(title, "Period T (s)", ylabel)
            for j, spectrum in enumerate(result.spectra):
                if selected is not None and abs(spectrum.damping_percent - selected) > 1e-9:
                    continue
                canvas.add_series(
                    spectrum.periods,
                    getter(spectrum),
                    label=f"ζ = {spectrum.damping_percent:g}%",
                    color=PALETTE["chart_series"][j % len(PALETTE["chart_series"])],
                    linewidth=1.7,
                )
            canvas.finalize(legend=True, log_x=log_x)

        pairs = (
            ("psa_sa", "PSA vs SA (g)", "a (g)", lambda s: s.psa_g, lambda s: s.sa_g),
            ("psv_sv", "PSV vs SV (m/s)", "v (m/s)", lambda s: s.psv, lambda s: s.v_rel_peak),
        )
        for key, title, ylabel, pseudo, true in pairs:
            canvas = self.panels[key].canvas
            canvas.clear_axes()
            canvas.set_labels(title, "Period T (s)", ylabel)
            for spectrum in result.spectra:
                if selected is not None and abs(spectrum.damping_percent - selected) > 1e-9:
                    continue
                canvas.add_series(
                    spectrum.periods,
                    pseudo(spectrum),
                    label=f"شبه‌طیفی ζ={spectrum.damping_percent:g}%",
                    color=PALETTE["accent"],
                    linewidth=1.5,
                )
                canvas.add_series(
                    spectrum.periods,
                    true(spectrum),
                    label=f"واقعی ζ={spectrum.damping_percent:g}%",
                    color=PALETTE["warning"],
                    linewidth=1.1,
                    linestyle="--",
                )
            canvas.finalize(legend=True, log_x=log_x)

    # ------------------------------------------------------------------
    def save_current_chart(self) -> None:
        if self._result is None:
            QMessageBox.information(self, "ذخیره نمودار", "ابتدا تحلیل را اجرا کنید.")
            return
        key = list(self.panels.keys())[self.tabs.currentIndex()]
        default = f"chart_{key}.png"
        path, _ = QFileDialog.getSaveFileName(
            self, "ذخیره نمودار", default, "تصویر PNG (*.png)"
        )
        if not path:
            return
        if not path.lower().endswith(".png"):
            path += ".png"
        try:
            self.panels[key].canvas.save_png(path)
        except Exception as exc:
            QMessageBox.critical(self, "خطا در ذخیره", str(exc))
            return
        self.status_message.emit(f"نمودار ذخیره شد: {path}")

    def chart_images(self) -> dict[str, bytes]:
        if self._result is None:
            return {}
        images: dict[str, bytes] = {}
        for key, panel in self.panels.items():
            try:
                images[key] = panel.canvas.png_bytes()
            except Exception:
                continue
        return images
