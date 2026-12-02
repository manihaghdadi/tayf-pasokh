"""Matplotlib canvas with Persian labels, zoom toolbar and a value readout."""

from __future__ import annotations

import io
from typing import Callable, Sequence

import numpy as np

import matplotlib

matplotlib.use("QtAgg")

from matplotlib.backends.backend_qtagg import (  # noqa: E402
    FigureCanvasQTAgg,
    NavigationToolbar2QT,
)
from matplotlib.figure import Figure  # noqa: E402
from PySide6.QtCore import QSize, Qt, Signal  # noqa: E402
from PySide6.QtGui import QColor, QIcon, QPainter  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..fa import setup_matplotlib  # noqa: E402

GRID_COLOR = "#edf2f8"
AXIS_COLOR = "#d3dee9"
TICK_COLOR = "#5b6b80"
TITLE_COLOR = "#66768b"

setup_matplotlib()


def _tinted_icon(icon: QIcon, color: str) -> QIcon:
    """Recolour a toolbar icon; matplotlib 3.11 ships white ones only."""
    pixmap = icon.pixmap(24, 24)
    painter = QPainter(pixmap)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(pixmap.rect(), QColor(color))
    painter.end()
    return QIcon(pixmap)


class ChartCanvas(FigureCanvasQTAgg):
    """A single-axis chart with crosshair readout."""

    hovered = Signal(str)
    clicked = Signal(float, float)

    def __init__(self, parent: QWidget | None = None, min_height: int = 180) -> None:
        self.fig = Figure(figsize=(5.0, 3.2), dpi=100)
        self.fig.set_facecolor("#ffffff")
        self.ax = self.fig.add_subplot(111)
        super().__init__(self.fig)
        if parent is not None:
            self.setParent(parent)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(min_height)

        try:
            self.fig.set_layout_engine("constrained")
        except Exception:  # pragma: no cover - older matplotlib
            self.fig.subplots_adjust(left=0.14, right=0.97, top=0.9, bottom=0.2)

        self._series: list[tuple[np.ndarray, np.ndarray, str]] = []
        self._title = ""
        self._xlabel = ""
        self._ylabel = ""
        self._cursor = None
        self.formatter: Callable[[str, float, float], str] | None = None

        self.mpl_connect("motion_notify_event", self._on_move)
        self.mpl_connect("axes_leave_event", self._on_leave)
        self.mpl_connect("button_press_event", self._on_click)
        self.clear_axes()

    # ------------------------------------------------------------------
    def clear_axes(self) -> None:
        self.ax.clear()
        self._series.clear()
        self._cursor = None
        self.ax.set_facecolor("#ffffff")
        self.ax.grid(True, color=GRID_COLOR, linewidth=0.8, linestyle="-")
        self.ax.set_axisbelow(True)
        for side in ("top", "right"):
            self.ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            self.ax.spines[side].set_color(AXIS_COLOR)
        self.ax.tick_params(colors=TICK_COLOR, labelsize=8.5, length=3)
        self.draw_idle()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        # A figure that was first drawn at zero size loses its constrained
        # layout, and afterwards the axis labels are clipped at the canvas
        # edge.  Re-arm the engine whenever the widget gets a real size.
        if event.size().width() > 0 and event.size().height() > 0:
            try:
                self.fig.set_layout_engine("constrained")
            except Exception:  # pragma: no cover - older matplotlib
                pass

    def set_labels(self, title: str, xlabel: str, ylabel: str) -> None:
        """Set the axis labels; Persian text is shaped by matplotlib itself.

        matplotlib 3.11 lays out Arabic-script text (joining and right-to-left
        order) natively, so the raw Persian string can be passed here.  The
        heading above each chart is still a QLabel so it inherits the app font
        and theme.
        """
        self._title = title
        self._xlabel = xlabel
        self._ylabel = ylabel
        if title:
            self.ax.set_title(title, fontsize=9.5, color="#6b7a90", pad=8)
        self.ax.set_xlabel(xlabel, fontsize=9, color=TICK_COLOR)
        self.ax.set_ylabel(ylabel, fontsize=9, color=TICK_COLOR)

    def add_series(
        self,
        x: Sequence[float],
        y: Sequence[float],
        label: str = "",
        color: str = "#0e7490",
        linewidth: float = 1.8,
        linestyle: str = "-",
    ) -> None:
        xa = np.asarray(x, dtype=float)
        ya = np.asarray(y, dtype=float)
        if xa.size == 0:
            return
        self.ax.plot(
            xa,
            ya,
            label=label or None,
            color=color,
            linewidth=linewidth,
            linestyle=linestyle,
        )
        self._series.append((xa, ya, label))

    def finalize(self, legend: bool = True, log_x: bool = False) -> None:
        if log_x:
            self.ax.set_xscale("log")
        else:
            self.ax.set_xscale("linear")
        self.ax.margins(x=0.01)
        if legend and len(self._series) > 1:
            legend_obj = self.ax.legend(
                fontsize=8.5,
                frameon=True,
                facecolor="#ffffff",
                edgecolor="#e6ecf4",
                framealpha=1.0,
                loc="best",
                handlelength=1.7,
                borderpad=0.6,
                labelspacing=0.5,
            )
            if legend_obj is not None:
                legend_obj.set_draggable(True)
        self.draw_idle()

    def empty_message(self, text: str) -> None:
        self.clear_axes()
        self.ax.text(
            0.5,
            0.5,
            text,
            ha="center",
            va="center",
            transform=self.ax.transAxes,
            color="#90a0b2",
            fontsize=10,
        )
        self.ax.set_xticks([])
        self.ax.set_yticks([])
        self.draw_idle()

    # ------------------------------------------------------------------
    def _on_click(self, event) -> None:  # noqa: ANN001 - matplotlib event
        """Emit the data coordinates of a left click inside the axes."""
        if getattr(event, "button", None) != 1 or event.inaxes is not self.ax:
            return
        if event.xdata is None or event.ydata is None:
            return
        self.clicked.emit(float(event.xdata), float(event.ydata))

    def _on_move(self, event) -> None:  # noqa: ANN001 - matplotlib event
        if not self._series or event.inaxes is not self.ax or event.xdata is None:
            return
        best: tuple[float, str, float, float] | None = None
        x_span = max(abs(self.ax.get_xlim()[1] - self.ax.get_xlim()[0]), 1e-12)
        y_span = max(abs(self.ax.get_ylim()[1] - self.ax.get_ylim()[0]), 1e-12)
        for x, y, label in self._series:
            if x.size == 0:
                continue
            idx = int(np.searchsorted(x, event.xdata))
            idx = min(max(idx, 0), x.size - 1)
            if idx > 0 and abs(x[idx - 1] - event.xdata) < abs(x[idx] - event.xdata):
                idx -= 1
            dist = (
                abs(x[idx] - event.xdata) / x_span
                + abs(y[idx] - (event.ydata or 0.0)) / y_span
            )
            if best is None or dist < best[0]:
                best = (dist, label, float(x[idx]), float(y[idx]))
        if best is None:
            return
        _, label, xv, yv = best
        if self.formatter is not None:
            text = self.formatter(label, xv, yv)
        else:
            text = f"x = {xv:.4g}   |   y = {yv:.4g}"
            if label:
                text = f"{label}   |   {text}"

        if self._cursor is not None:
            try:
                self._cursor.remove()
            except Exception:
                pass
        self._cursor = self.ax.axvline(xv, color="#94a3b8", linewidth=0.9, linestyle=":")
        self.draw_idle()
        self.hovered.emit(text)

    def _on_leave(self, _event) -> None:  # noqa: ANN001
        if self._cursor is not None:
            try:
                self._cursor.remove()
            except Exception:
                pass
            self._cursor = None
            self.draw_idle()
        self.hovered.emit("")

    # ------------------------------------------------------------------
    def png_bytes(self, dpi: int = 150) -> bytes:
        buf = io.BytesIO()
        self.fig.savefig(buf, format="png", dpi=dpi, facecolor="#ffffff")
        return buf.getvalue()

    def save_png(self, path: str, dpi: int = 200) -> None:
        self.fig.savefig(path, format="png", dpi=dpi, facecolor="#ffffff")


class ChartPanel(QWidget):
    """A chart canvas plus its native zoom/pan/save toolbar."""

    clicked = Signal(float, float)

    def __init__(self, parent: QWidget | None = None, min_height: int = 240) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        self.title_label = QLabel("", self)
        self.title_label.setObjectName("SectionTitle")
        self.title_label.setVisible(False)

        self.canvas = ChartCanvas(self, min_height=min_height)
        self.canvas.clicked.connect(self._forward_click)
        self.toolbar = NavigationToolbar2QT(self.canvas, self, coordinates=False)
        self.toolbar.setIconSize(QSize(16, 16))
        self.toolbar.setStyleSheet(
            "QToolBar{background:transparent;border:none;padding:0px;}"
            "QToolButton{background:transparent;border:none;border-radius:5px;padding:3px;}"
            "QToolButton:hover{background:#eef4f9;border-radius:6px;}"
        )
        # matplotlib's toolbar icons are white; tint them to the light theme or
        # they vanish on the white card.
        for action in self.toolbar.actions():
            if not action.icon().isNull():
                action.setIcon(_tinted_icon(action.icon(), "#607089"))

        layout.addWidget(self.title_label)
        layout.addWidget(self.toolbar)
        layout.addWidget(self.canvas, 1)
        self.setMinimumHeight(min_height + 30)

    def set_title_fa(self, text: str) -> None:
        self.title_label.setText(text)
        self.title_label.setVisible(bool(text))

    def reset_zoom(self) -> None:
        self.toolbar.home()

    def _forward_click(self, x: float, y: float) -> None:
        """Re-emit canvas clicks, except while the toolbar is zooming/panning."""
        if str(getattr(self.toolbar, "mode", "") or "").strip():
            return
        self.clicked.emit(x, y)
