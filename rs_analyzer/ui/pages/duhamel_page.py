"""Duhamel integral and piecewise-exact page, with a method comparison."""

from __future__ import annotations

import csv
import math
from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QWidget,
)

from ...core.duhamel import duhamel_response, pulses
from ...core.force_spectrum import envelope_spectra
from ...core.motion import parse_number
from ...core.piecewise_exact import piecewise_linear_response
from ..theme import PALETTE
from ..widgets.cards import StatCard
from ..widgets.chart import ChartPanel
from ._common import card, card_body, field, fill_table, hint, num_edit, read_float, table


class DuhamelPage(QWidget):
    status_message = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._duhamel = None
        self._exact = None
        self._force_uniform = None

        root = QHBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 18)
        root.setSpacing(14)
        root.addWidget(self._build_controls(), 0)
        root.addWidget(self._build_results(), 1)

    # ------------------------------------------------------------------
    def _build_controls(self) -> QWidget:
        frame = card(self)
        frame.setFixedWidth(390)
        lay = card_body(frame, "سیستم و تاریخچهٔ بار", scroll=True)

        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        self.mass_edit = num_edit("1000", frame)
        self.stiff_edit = num_edit("400000", frame)
        self.zeta_edit = num_edit("5", frame)
        self.dt_edit = num_edit("0.002", frame)
        self.kind_combo = QComboBox(frame)
        self.kind_combo.addItems(
            ["مثلثی (بالا و پایین)", "مستطیلی", "نیم‌سینوسی", "رمپ (بالا و نگه‌داشتن)"]
        )
        self.amp_edit = num_edit("8000", frame)
        self.duration_edit = num_edit("3", frame)
        self.rise_edit = num_edit("1", frame)
        self.decay_edit = num_edit("2", frame)
        self.method_combo = QComboBox(frame)
        self.method_combo.addItems(["ذوزنقه (trapezoid)", "سیمپسون (simpson)"])
        self.env_zeta_edit = num_edit("5", frame)
        self.env_tmin_edit = num_edit("0.05", frame)
        self.env_tmax_edit = num_edit("3", frame)
        self.env_n_edit = num_edit("120", frame)
        self.env_tail_edit = num_edit("0", frame)

        field(grid, 0, "جرم m (kg)", self.mass_edit)
        field(grid, 1, "سختی k (N/m)", self.stiff_edit)
        field(grid, 2, "میرایی ζ (%)", self.zeta_edit)
        field(grid, 3, "گام زمانی (s)", self.dt_edit)
        field(grid, 4, "شکل بار", self.kind_combo)
        field(grid, 5, "دامنه (N)", self.amp_edit)
        field(grid, 6, "مدت (s)", self.duration_edit)
        field(grid, 7, "زمان اوج (s)", self.rise_edit)
        field(grid, 8, "زمان پایان (s)", self.decay_edit)
        field(grid, 9, "روش انتگرال", self.method_combo)
        field(grid, 10, "پوش: ζ (٪)", self.env_zeta_edit,
              "میرایی‌های پوش (٪)، با ویرگول جدا شوند؛ مثلاً ۲، ۵، ۱۰")
        field(grid, 11, "پوش: T کمینه (s)", self.env_tmin_edit, "کمترین دورهٔ تناوب در پوش")
        field(grid, 12, "پوش: T بیشینه (s)", self.env_tmax_edit, "بیشترین دورهٔ تناوب در پوش")
        field(grid, 13, "پوش: تعداد T", self.env_n_edit, "تعداد دوره‌های تناوب بین کمینه و بیشینه")
        field(grid, 14, "پوش: ارتعاش آزاد (s)", self.env_tail_edit,
              "مدت ارتعاش آزاد پس از پایان جدول (s)؛ صفر یعنی بدون ادامه")
        lay.addLayout(grid)

        self.manual_check = QCheckBox("جدول دستی (t, p در هر خط)", frame)
        lay.addWidget(self.manual_check)
        self.manual_edit = QPlainTextEdit(frame)
        self.manual_edit.setObjectName("AccEditor")
        self.manual_edit.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.manual_edit.setMaximumHeight(110)
        self.manual_edit.setPlaceholderText("0.0, 0\n1.0, 400000\n3.0, 0")
        lay.addWidget(self.manual_edit)

        run_btn = QPushButton("محاسبه و مقایسه", frame)
        run_btn.setObjectName("Primary")
        run_btn.clicked.connect(self.compute)
        lay.addWidget(run_btn)

        example_btn = QPushButton("مثال ۱۸ (m=600 t، T=0.6 s)", frame)
        example_btn.setObjectName("Ghost")
        example_btn.clicked.connect(self.load_example)
        lay.addWidget(example_btn)

        export_btn = QPushButton("ذخیرهٔ جدول (CSV)", frame)
        export_btn.setObjectName("Secondary")
        export_btn.clicked.connect(self.export_csv)
        lay.addWidget(export_btn)
        lay.addStretch(1)
        lay.addWidget(
            hint(
                "روش پله‌به‌پله برای بار خطی بین نقاط، حل دقیق است و به گام زمانی "
                "وابسته نیست؛ روش دوهامل تقریبی است و با ریزتر شدن گام به آن نزدیک می‌شود. "
                "پوش: برای هر دوره T کل تاریخچه حل می‌شود و فقط بیشینهٔ جابه‌جایی، "
                "سرعت و شتاب برداشته می‌شود؛ پوش‌ها برای چند ζ رسم می‌شوند. "
                "جدول پوش باید گام زمانی ثابت داشته باشد (مثلاً هر ۰٫۰۲ ثانیه). "
                "اگر جدول شتاب زمین است، جرم را ۱ بگذارید. "
                "پوش فقط بیشینه را داخل جدول می‌جوید؛ برای رکوردی که نزدیک صفر تمام می‌شود، "
                "مدت «ارتعاش آزاد پس از جدول» را (مثلاً برابر بزرگ‌ترین T) بگذارید.",
                frame,
            )
        )
        return frame

    def _build_results(self) -> QWidget:
        frame = card(self)
        lay = card_body(frame, "پاسخ و مقایسهٔ روش‌ها")

        cards = QHBoxLayout()
        self.cards = {
            "peak": StatCard("u دوهامل (m)", color=PALETTE["accent"]),
            "exact": StatCard("u دقیق (m)", color=PALETTE["success"]),
            "error": StatCard("اختلاف (%)", color=PALETTE["warning"]),
            "time": StatCard("زمان (s)", color=PALETTE["navy_soft"]),
        }
        for widget in self.cards.values():
            cards.addWidget(widget)
        lay.addLayout(cards)

        self.tabs = QTabWidget(frame)
        self.u_panel = ChartPanel(frame, min_height=240)
        self.u_panel.set_title_fa("جابه‌جایی: دوهامل در برابر حل دقیق")
        self.ab_panel = ChartPanel(frame, min_height=240)
        self.ab_panel.set_title_fa("انتگرال‌های A(t) و B(t)")
        self.tabs.addTab(self.u_panel, "پاسخ u(t)")
        self.tabs.addTab(self.ab_panel, "A(t) و B(t)")
        self.env_panels = {}
        for key, title, tab in (
            ("disp", "پوش جابه‌جایی: بیشینهٔ |u| در برابر دوره", "پوش جابه‌جایی"),
            ("vel", "پوش سرعت: بیشینهٔ |u̇| در برابر دوره", "پوش سرعت"),
            ("acc", "پوش شتاب: بیشینهٔ |2ζω·u̇ + ω²·u| در برابر دوره", "پوش شتاب"),
        ):
            panel = ChartPanel(frame, min_height=240)
            panel.set_title_fa(title)
            self.env_panels[key] = panel
            self.tabs.addTab(panel, tab)
        lay.addWidget(self.tabs, 1)

        self.table = table(
            ["t (s)", "p (N)", "sin(ω_D t)", "cos(ω_D t)", "p·sin", "p·cos", "A", "B", "u (m)"],
            frame,
        )
        self.table.setMaximumHeight(125)
        lay.addWidget(self.table)
        return frame

    # ------------------------------------------------------------------
    def load_example(self) -> None:
        self.mass_edit.setText("600000")
        self.stiff_edit.setText("65797362.6")
        self.zeta_edit.setText("1")
        self.dt_edit.setText("0.002")
        self.duration_edit.setText("6")
        self.rise_edit.setText("1")
        self.decay_edit.setText("3")
        self.amp_edit.setText("400000")
        self.manual_check.setChecked(False)
        self.compute()

    def _load_pulse(self) -> tuple[np.ndarray, np.ndarray]:
        dt = read_float(self.dt_edit, "گام زمانی")
        if self.manual_check.isChecked():
            t, p = self._parse_table(self.manual_edit.toPlainText())
            return t, p
        duration = read_float(self.duration_edit, "مدت")
        amplitude = read_float(self.amp_edit, "دامنه")
        rise = read_float(self.rise_edit, "زمان اوج")
        decay = read_float(self.decay_edit, "زمان پایان")
        kind = ("triangular", "rectangular", "half_sine", "ramp")[
            self.kind_combo.currentIndex()
        ]
        return pulses(
            duration,
            dt,
            kind=kind,
            amplitude=amplitude,
            t_rise=rise if rise > 0 else None,
            t_decay=decay if decay > 0 else None,
        )

    @staticmethod
    def _parse_table(text: str) -> tuple[np.ndarray, np.ndarray]:
        times: list[float] = []
        values: list[float] = []
        for line_no, raw in enumerate(text.splitlines(), start=1):
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            parts = [
                part
                for part in line.replace("؛", ",").replace("،", ",").replace(";", ",").split(",")
                if part.strip()
            ]
            if len(parts) != 2:
                raise ValueError(f"سطر {line_no}: هر خط باید «زمان، نیرو» باشد.")
            times.append(parse_number(parts[0]))
            values.append(parse_number(parts[1]))
        if len(times) < 2:
            raise ValueError("جدول باید حداقل دو نقطه داشته باشد.")
        t = np.asarray(times)
        if not np.all(np.diff(t) > 0):
            raise ValueError("زمان‌های جدول باید اکیداً صعودی باشند.")
        p = np.asarray(values)
        if t[0] > 1e-12:
            # every method starts from rest at t = 0 (the exact solver would
            # otherwise start at t[0] while Duhamel starts at 0 with p[0])
            t = np.concatenate([[0.0], t])
            p = np.concatenate([[0.0], p])
        return t, p

    def compute(self) -> None:
        try:
            mass = read_float(self.mass_edit, "جرم")
            stiffness = read_float(self.stiff_edit, "سختی")
            zeta = read_float(self.zeta_edit, "میرایی") / 100.0
            dt = read_float(self.dt_edit, "گام زمانی")
            t, p = self._load_pulse()
            if not (mass > 0 and stiffness > 0 and dt > 0):
                raise ValueError("جرم، سختی و گام زمانی باید مثبت باشند.")
            if not (0 <= zeta < 1):
                raise ValueError("میرایی باید بین ۰ و ۱۰۰ درصد باشد.")

            uniform_t = np.arange(0.0, t[-1] + dt / 2, dt)
            uniform_p = np.interp(uniform_t, t, p, left=p[0], right=p[-1])
            method = "trapezoid" if self.method_combo.currentIndex() == 0 else "simpson"
            duh = duhamel_response(
                uniform_p, dt, mass, stiffness, zeta, method=method
            )
            # The load is linear between table points, so refining the table to
            # the comparison grid does not change the exact solution; it only
            # makes the solver report it between the nodes too.  Solving at the
            # table nodes alone and joining them by straight lines would show the
            # (convex) response as a polyline and fake an error of several percent.
            fine_t = np.unique(np.round(np.concatenate([uniform_t, t]), 12))
            fine_p = np.interp(fine_t, t, p, left=p[0], right=p[-1])
            exact = piecewise_linear_response(fine_t, fine_p, mass, stiffness, zeta)
        except ValueError as exc:
            QMessageBox.warning(self, "ورودی نامعتبر", str(exc))
            return

        self._duhamel = duh
        self._exact = exact
        self._force_uniform = uniform_p
        exact_uniform = np.interp(uniform_t, exact.time, exact.u)
        peak_duh = duh.peak_u
        peak_exact = exact.peak_u
        error = float(np.max(np.abs(duh.u - exact_uniform)))
        # Relative difference against the exact peak: easier to read than metres.
        error_percent = 100.0 * error / peak_exact if peak_exact > 0 else float("inf")

        self.cards["peak"].set_value(f"{peak_duh:.4g}")
        self.cards["exact"].set_value(f"{peak_exact:.4g}")
        self.cards["error"].set_value(f"{error_percent:.3g}")
        self.cards["time"].set_value(f"{uniform_t[int(np.argmax(np.abs(duh.u)))]:.3f}")

        self._draw(duh, exact)
        self._fill_table(duh, uniform_p)
        envelope_note = self._compute_envelope(t, p, mass)
        self.status_message.emit(
            f"دوهامل ({method}): بیشینه {peak_duh:.4g} m | حل دقیق: {peak_exact:.4g} m "
            f"| اختلاف {error_percent:.2f}٪" + envelope_note
        )

    def _compute_envelope(self, t: np.ndarray, p: np.ndarray, mass: float) -> str:
        """Peak-vs-period curves (three envelopes); never aborts the main run."""
        for panel in self.env_panels.values():
            panel.canvas.clear_axes()
        try:
            dampings = [
                parse_number(part) / 100.0
                for part in self.env_zeta_edit.text().replace("،", ",").split(",")
                if part.strip()
            ]
            t_min = read_float(self.env_tmin_edit, "دورهٔ کمینه")
            t_max = read_float(self.env_tmax_edit, "دورهٔ بیشینه")
            count = int(read_float(self.env_n_edit, "تعداد دوره‌ها"))
            if not (0 < t_min < t_max) or not (2 <= count <= 2000):
                raise ValueError("بازهٔ دوره‌ها یا تعداد آن معتبر نیست.")
            tail = read_float(self.env_tail_edit, "ارتعاش آزاد")
            periods = np.linspace(t_min, t_max, count)
            env = envelope_spectra(t, p, mass, dampings, periods, tail=tail)
        except ValueError as exc:
            for panel in self.env_panels.values():
                panel.canvas.set_labels("", "", "")
                panel.canvas.finalize(legend=False)
            return f" | پوش محاسبه نشد: {exc}"
        labels = {"disp": "بیشینهٔ |u| (m)", "vel": "بیشینهٔ |u̇| (m/s)", "acc": "بیشینهٔ شتاب (m/s²)"}
        colors = [PALETTE["accent"], PALETTE["warning"], PALETTE["success"], PALETTE["navy_soft"]]
        for key, panel in self.env_panels.items():
            canvas = panel.canvas
            canvas.set_labels("", "دورهٔ T (s)", labels[key])
            for j, z in enumerate(env.dampings):
                canvas.add_series(
                    env.periods,
                    env.curve(key, j),
                    label=f"ζ = {100 * z:g}٪",
                    color=colors[j % len(colors)],
                    linewidth=1.6,
                )
            canvas.finalize(legend=True)
        return ""

    def _draw(self, duh, exact) -> None:  # noqa: ANN001
        canvas = self.u_panel.canvas
        canvas.clear_axes()
        canvas.set_labels("", "زمان (s)", "u (m)")
        canvas.add_series(
            exact.time, exact.u, label="دقیق (پله‌به‌پله)",
            color=PALETTE["warning"], linewidth=1.6,
        )
        canvas.add_series(
            duh.time, duh.u, label="انتگرال دوهامل",
            color=PALETTE["accent"], linewidth=1.2, linestyle="--",
        )
        canvas.finalize(legend=True)

        canvas_ab = self.ab_panel.canvas
        canvas_ab.clear_axes()
        canvas_ab.set_labels("", "زمان (s)", "مقدار")
        canvas_ab.add_series(duh.time, duh.a_integral, label="A(t)", color=PALETTE["accent"])
        canvas_ab.add_series(duh.time, duh.b_integral, label="B(t)", color=PALETTE["warning"])
        canvas_ab.finalize(legend=True)

    def _fill_table(self, duh, force) -> None:  # noqa: ANN001
        mass = read_float(self.mass_edit, "جرم")
        stiffness = read_float(self.stiff_edit, "سختی")
        zeta = read_float(self.zeta_edit, "میرایی") / 100.0
        w = math.sqrt(stiffness / mass)
        wd = w * math.sqrt(max(1.0 - zeta * zeta, 0.0))
        limit = min(400, duh.time.size)
        rows = []
        for i in range(limit):
            ti = float(duh.time[i])
            pi = float(force[i])
            s = math.sin(wd * ti)
            c = math.cos(wd * ti)
            rows.append(
                (ti, pi, s, c, pi * s, pi * c, duh.a_integral[i], duh.b_integral[i], duh.u[i])
            )
        fill_table(
            self.table,
            rows,
            formats=(".3f", ".4g", ".3f", ".3f", ".4g", ".4g", ".4g", ".4g", ".4g"),
        )

    def export_csv(self) -> None:
        if self._duhamel is None:
            QMessageBox.information(self, "خروجی", "ابتدا محاسبه را اجرا کنید.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "ذخیرهٔ جدول", "duhamel.csv", "CSV (*.csv)"
        )
        if not path:
            return
        if not path.lower().endswith(".csv"):
            path += ".csv"
        try:
            with Path(path).open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(
                    ["time_s", "force_N", "A_m", "B_m", "u_duhamel_m", "u_exact_m"]
                )
                exact_uniform = np.interp(
                    self._duhamel.time, self._exact.time, self._exact.u
                )
                for i in range(self._duhamel.time.size):
                    writer.writerow(
                        [
                            f"{self._duhamel.time[i]:.6f}",
                            f"{self._force_uniform[i]:.6f}",
                            f"{self._duhamel.a_integral[i]:.9g}",
                            f"{self._duhamel.b_integral[i]:.9g}",
                            f"{self._duhamel.u[i]:.9g}",
                            f"{exact_uniform[i]:.9g}",
                        ]
                    )
        except Exception as exc:  # pragma: no cover - file system errors
            QMessageBox.critical(self, "خطا در ذخیره", str(exc))
            return
        self.status_message.emit(f"جدول ذخیره شد: {path}")
