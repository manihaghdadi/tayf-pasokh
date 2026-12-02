"""PDF report of an analysis.

The report is laid out with matplotlib and written with
:class:`matplotlib.backends.backend_pdf.PdfPages`.  matplotlib is already the
chart engine of the program, and it is the one text engine here that shapes
Persian correctly (joining and right-to-left order); the rich-text engine of
Qt, tried first, rendered the tables as isolated glyphs, so it is not used.

Pages
-----
1. Summary: title, the four headline numbers, the analysis/record table and
   the warnings.
2. Peaks and the two charts that were captured with the report (input
   accelerogram and the PSA spectrum).
3. … Full results table, paginated.
"""

from __future__ import annotations

import datetime as _dt
import io
import textwrap
from pathlib import Path
from typing import Mapping

import matplotlib

from ..core.engine import AnalysisResult
from ..core.export import SHORT_HEADERS, _metric_rows
from .fa import setup_matplotlib

setup_matplotlib()

from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

LEFT, RIGHT = 0.06, 0.94
NAVY = "#12263f"
ACCENT = "#0e7490"
MUTED = "#5b6b80"
GRID = "#dfe7ef"

ROWS_PER_PAGE = 34


def _page() -> tuple[object, object]:
    """A blank A4 page with unit coordinates and a right-to-left frame."""
    figure = plt.figure(figsize=(8.27, 11.69))
    axes = figure.add_axes([0, 0, 1, 1])
    axes.set_axis_off()
    axes.set_xlim(0, 1)
    axes.set_ylim(0, 1)
    return figure, axes


def _heading(figure, axes, title: str, subtitle: str = "") -> None:
    axes.plot([LEFT, RIGHT], [0.945, 0.945], color=ACCENT, lw=1.1)
    figure.text(RIGHT, 0.962, title, ha="right", va="bottom", fontsize=15, color=ACCENT)
    if subtitle:
        figure.text(RIGHT, 0.925, subtitle, ha="right", va="bottom", fontsize=8.5, color=MUTED)


def _footer(figure, page_no: int, total: int) -> None:
    figure.text(LEFT, 0.028, "طیف‌پاسخ — گزارش تحلیل", ha="left", fontsize=7, color=MUTED)
    figure.text(RIGHT, 0.028, f"صفحهٔ {page_no} از {total}", ha="right", fontsize=7, color=MUTED)


def _section(figure, axes, y: float, title: str) -> float:
    axes.plot([RIGHT - 0.004, RIGHT], [y, y], color=ACCENT, lw=2.4)
    figure.text(RIGHT - 0.012, y, title, ha="right", va="center", fontsize=11, color=NAVY)
    return y - 0.022


def _draw_table(
    figure,
    axes,
    top: float,
    headers: list[str],
    rows: list[list[str]],
    widths: list[float],
    fontsize: float = 7.4,
    row_h: float = 0.023,
) -> float:
    """Draw a right-to-left table; the first column sits at the right edge."""
    span = RIGHT - LEFT
    total = sum(widths)
    edges = [RIGHT]
    for width in widths:
        edges.append(edges[-1] - width * span / total)

    axes.add_patch(
        Rectangle((LEFT, top - row_h), span, row_h, facecolor="#eef4f9", edgecolor="none")
    )
    for index, header in enumerate(headers):
        figure.text(
            (edges[index] + edges[index + 1]) / 2,
            top - row_h / 2,
            header,
            ha="center",
            va="center",
            fontsize=fontsize,
            color=NAVY,
        )
    y = top - row_h
    for row in rows:
        for index, value in enumerate(row):
            figure.text(
                (edges[index] + edges[index + 1]) / 2,
                y - row_h / 2,
                str(value),
                ha="center",
                va="center",
                fontsize=fontsize,
                color="#26364a",
            )
        axes.plot([LEFT, RIGHT], [y, y], color=GRID, lw=0.4)
        y -= row_h
    axes.plot([LEFT, RIGHT], [y, y], color="#c3cfdd", lw=0.8)
    return y


def _draw_charts(figure, top: float, images: Mapping[str, bytes]) -> float:
    blocks = (
        ("شتاب‌نگاشت ورودی", "motion", 0.30),
        ("طیف شتاب شبه‌طیفی PSA", "psa", 0.34),
    )
    y = top
    for caption, key, height in blocks:
        blob = images.get(key)
        if not blob:
            continue
        figure.text(0.5, y - 0.008, caption, ha="center", va="bottom", fontsize=8, color=MUTED)
        axes = figure.add_axes([LEFT, y - 0.022 - height, RIGHT - LEFT, height])
        axes.imshow(plt.imread(io.BytesIO(blob)), aspect="auto")
        axes.set_axis_off()
        y -= height + 0.062
    return y


def _summary_boxes(figure, axes, y: float, values: list[tuple[str, str]]) -> float:
    width = (RIGHT - LEFT) / len(values)
    for index, (label, value) in enumerate(values):
        # The boxes run right to left, like the rest of the page.
        x = RIGHT - (index + 1) * width
        axes.add_patch(
            Rectangle(
                (x + 0.006, y - 0.075),
                width - 0.012,
                0.075,
                facecolor="#f4f8fb",
                edgecolor="#e2eaf1",
                lw=0.7,
            )
        )
        figure.text(
            x + width / 2, y - 0.052, value, ha="center", va="center",
            fontsize=13, color=NAVY,
        )
        figure.text(
            x + width / 2, y - 0.022, label, ha="center", va="center",
            fontsize=7.4, color=MUTED,
        )
    return y - 0.095


def _warnings_box(figure, axes, y: float, warnings: list[str]) -> float:
    lines: list[str] = []
    for item in warnings:
        lines.extend(textwrap.wrap(f"• {item}", 105) or [""])
    height = 0.021 * (len(lines) + 1) + 0.012
    axes.add_patch(
        Rectangle(
            (LEFT, y - height), RIGHT - LEFT, height,
            facecolor="#fff8e6", edgecolor="#f0d9a8", lw=0.7,
        )
    )
    figure.text(RIGHT - 0.012, y - 0.018, "هشدارها", ha="right", va="center",
                fontsize=8.4, color="#92400e")
    for index, line in enumerate(lines):
        figure.text(
            RIGHT - 0.012, y - 0.038 - 0.021 * index, line,
            ha="right", va="center", fontsize=7.4, color="#92400e",
        )
    return y - height - 0.02


def build_pdf(
    result: AnalysisResult,
    path: str | Path,
    images: Mapping[str, bytes] | None = None,
) -> Path:
    """Write the paginated Persian report and return its path."""
    path = Path(path)
    images = images or {}
    metrics = result.metrics
    peaks = result.peaks()
    now = _dt.datetime.now().strftime("%Y-%m-%d %H:%M")

    rows = result.rows()
    pages = 2 + max(1, (len(rows) + ROWS_PER_PAGE - 1) // ROWS_PER_PAGE)
    page_no = 0

    with PdfPages(str(path)) as pdf:
        # --- page 1: summary ------------------------------------------
        page_no += 1
        figure, axes = _page()
        _heading(
            figure, axes,
            "گزارش تحلیل طیف پاسخ زلزله",
            f"سیستم یک‌درجه‌آزادی خطی | حل دقیق Nigam–Jennings | {now}",
        )
        y = _summary_boxes(
            figure, axes, 0.895,
            [
                ("PGA (g)", f"{metrics['pga_g']:.4f}"),
                ("بیشینه PSA (g)", f"{peaks[0].max_psa_g:.4f}"),
                ("دورهٔ PSA بیشینه (s)", f"{peaks[0].t_at_max_psa:.3f}"),
                ("مدت رکورد (s)", f"{metrics['duration']:.2f}"),
            ],
        )
        if result.warnings:
            y = _warnings_box(figure, axes, y, result.warnings)
        y = _section(figure, axes, y, "مشخصات تحلیل و رکورد")
        y = _draw_table(
            figure, axes, y, ["مقدار", "کمیت"],
            [[value, key] for key, value in _metric_rows(result)],
            [3.2, 1.6],
            row_h=0.0225,
        )
        y -= 0.02
        _section(figure, axes, y, "یادداشت روش")
        note = (
            "تحلیل خطی نوسانگر یک‌درجه‌آزادی با حل دقیق Nigam–Jennings برای بار خطی "
            "بین نمونه‌ها و ۶۴ نقطهٔ ارزیابی در هر دوره انجام شده است. "
            "PSA و PSV شبه‌طیفی هستند (ω²Sd و ωSd) و ستون‌های SV و SA از تاریخچهٔ "
            "زمانی استخراج شده‌اند. رکورد ورودی تصحیح خط مبنا نشده است، پس PGV و PGD "
            "تقریبی‌اند."
        )
        for index, line in enumerate(textwrap.wrap(note, 100)):
            figure.text(
                RIGHT, y - 0.045 - 0.021 * index, line,
                ha="right", va="top", fontsize=7.6, color=MUTED,
            )
        _footer(figure, page_no, pages)
        pdf.savefig(figure)
        plt.close(figure)

        # --- page 2: peaks and charts ---------------------------------
        page_no += 1
        figure, axes = _page()
        _heading(figure, axes, "بیشینه‌های طیفی و نمودارها", result.motion.source)
        y = _section(figure, axes, 0.90, "بیشینهٔ مقادیر طیفی")
        y = _draw_table(
            figure, axes, y,
            ["ζ (%)", "PSA بیشینه (g)", "T (s)", "PSV بیشینه (m/s)", "Sd بیشینه (m)"],
            [
                [
                    f"{peak.damping:g}",
                    f"{peak.max_psa_g:.4f}",
                    f"{peak.t_at_max_psa:.3f}",
                    f"{peak.max_psv:.4f}",
                    f"{peak.max_sd:.5f}",
                ]
                for peak in peaks
            ],
            [1.0, 1.4, 1.0, 1.5, 1.4],
        )
        _draw_charts(figure, y - 0.03, images)
        _footer(figure, page_no, pages)
        pdf.savefig(figure)
        plt.close(figure)

        # --- pages 3..: full results table ----------------------------
        # The Excel number formats in COLUMNS are not Python format specs, so the
        # decimals are fixed here instead of reusing them.
        decimals = (4, 1, 5, 6, 6, 6, 6, 6)
        for start in range(0, max(len(rows), 1), ROWS_PER_PAGE):
            page_no += 1
            figure, axes = _page()
            _heading(
                figure, axes, "جدول کامل نتایج",
                f"سطرهای {start + 1} تا {min(start + ROWS_PER_PAGE, len(rows))} از {len(rows)}",
            )
            chunk = rows[start : start + ROWS_PER_PAGE]
            _draw_table(
                figure, axes, 0.90, list(SHORT_HEADERS),
                [
                    [f"{value:.{digits}f}" for value, digits in zip(row, decimals)]
                    for row in chunk
                ],
                [1.2, 1.0, 1.2, 1.3, 1.35, 1.2, 1.2, 1.35],
                fontsize=6.8,
                row_h=0.0215,
            )
            _footer(figure, page_no, pages)
            pdf.savefig(figure)
            plt.close(figure)

    return path


# The page module imports this name.
export_report_pdf = build_pdf
