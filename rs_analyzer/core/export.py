"""CSV / Excel / HTML report exporters for analysis results."""

from __future__ import annotations

import base64
import datetime as _dt
from pathlib import Path
from typing import Mapping, Sequence

import numpy as np

from .engine import AnalysisResult

COLUMNS: list[tuple[str, str, str]] = [
    ("T", "دوره تناوب T (s)", "0.0000"),
    ("zeta", "میرایی ζ (%)", "0.0"),
    ("Sd", "جابه‌جایی طیفی Sd (m)", "0.000000"),
    ("PSV", "سرعت شبه‌طیفی PSV (m/s)", "0.000000"),
    ("PSA", "شتاب شبه‌طیفی PSA (m/s²)", "0.000000"),
    ("PSA_g", "شتاب شبه‌طیفی PSA (g)", "0.000000"),
    ("vrel", "SV — بیشینه سرعت نسبی واقعی (m/s)", "0.000000"),
    ("aabs", "SA — بیشینه شتاب مطلق واقعی (m/s²)", "0.000000"),
]

SHORT_HEADERS = [
    "T (s)",
    "ζ (%)",
    "Sd (m)",
    "PSV (m/s)",
    "PSA (m/s²)",
    "PSA (g)",
    "SV (m/s)",
    "SA (m/s²)",
]

CSV_HEADER = (
    "T_s,zeta_percent,Sd_m,PSV_m_s,PSA_m_s2,PSA_g,"
    "Peak_relative_velocity_m_s,Peak_absolute_acceleration_m_s2"
)


def results_array(result: AnalysisResult) -> np.ndarray:
    return np.asarray(result.rows(), dtype=float)


def export_csv(result: AnalysisResult, path: str | Path) -> Path:
    path = Path(path)
    data = results_array(result)
    np.savetxt(path, data, delimiter=",", header=CSV_HEADER, comments="", fmt="%.9g")
    return path


def export_motion_csv(result: AnalysisResult, path: str | Path) -> Path:
    path = Path(path)
    motion = result.motion
    data = np.column_stack([motion.time(), motion.acc_g])
    np.savetxt(
        path,
        data,
        delimiter=",",
        header="time_s,acceleration_g",
        comments="",
        fmt="%.9g",
    )
    return path


def _metric_rows(result: AnalysisResult) -> list[tuple[str, str]]:
    m = result.metrics
    s = result.settings
    zetas = "، ".join(f"{z:g}" for z in s.damping_percent)
    rows = [
        ("منبع رکورد", result.motion.source),
        ("تعداد نمونه", f"{int(m['n'])}"),
        ("گام زمانی", f"{m['dt']:.6g} s"),
        ("مدت رکورد", f"{m['duration']:.4f} s"),
        ("PGA", f"{m['pga_g']:.5f} g  ({m['pga_ms2']:.4f} m/s²)"),
        ("PGV (ادغام ساده)", f"{m['pgv']:.5f} m/s"),
        ("PGD (ادغام ساده)", f"{m['pgd']:.6f} m"),
        ("شدت آریاس", f"{m['arias']:.4f} m/s"),
        ("مدت دوام ۵–۹۵٪", f"{m['duration_595']:.3f} s"),
        ("میرایی‌های تحلیل", f"{zetas} ٪"),
        ("بازه دوره تناوب", f"{s.t_min:g} تا {s.t_max:g} s"),
        ("تعداد نقاط هر طیف", f"{s.n_points}"),
        ("روش انتگرال‌گیری", "حل دقیق Nigam–Jennings (بار خطی بین نمونه‌ها، ۶۴ نقطه در دوره)"),
    ]
    return rows


def export_excel(result: AnalysisResult, path: str | Path) -> Path:
    """Write a formatted workbook: results, peaks, record and method sheets."""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter
    except ImportError as exc:  # pragma: no cover - dependency guard
        raise RuntimeError("برای خروجی Excel بسته openpyxl لازم است.") from exc

    path = Path(path)
    wb = Workbook()

    header_fill = PatternFill("solid", fgColor="0E7490")
    header_font = Font(color="FFFFFF", bold=True, size=11)
    thin = Side(style="thin", color="D5DEE8")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    title_font = Font(bold=True, size=13, color="12263F")

    def style_header(ws, row: int, ncols: int) -> None:
        for c in range(1, ncols + 1):
            cell = ws.cell(row=row, column=c)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = border

    # --- results sheet ----------------------------------------------------
    ws = wb.active
    ws.title = "نتایج طیف"
    ws.sheet_view.rightToLeft = True
    ws.append([c[1] for c in COLUMNS])
    style_header(ws, 1, len(COLUMNS))
    fmt = {i + 1: c[2] for i, c in enumerate(COLUMNS)}
    for row in result.rows():
        ws.append(list(row))
    for r in range(2, ws.max_row + 1):
        for c in range(1, len(COLUMNS) + 1):
            cell = ws.cell(row=r, column=c)
            cell.number_format = fmt[c]
            cell.alignment = Alignment(horizontal="center")
            cell.border = border
    widths = [14, 12, 20, 22, 24, 22, 24, 26]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    # --- peaks sheet ------------------------------------------------------
    ws2 = wb.create_sheet("بیشینه‌ها")
    ws2.sheet_view.rightToLeft = True
    ws2["A1"] = "بیشینه مقادیر طیفی"
    ws2["A1"].font = title_font
    ws2.append([])
    ws2.append(["میرایی ζ (%)", "PSA بیشینه (g)", "T در PSA بیشینه (s)",
                "PSV بیشینه (m/s)", "T در PSV بیشینه (s)",
                "Sd بیشینه (m)", "T در Sd بیشینه (s)"])
    style_header(ws2, 3, 7)
    for p in result.peaks():
        ws2.append([p.damping, p.max_psa_g, p.t_at_max_psa, p.max_psv,
                    p.t_at_max_psv, p.max_sd, p.t_at_max_sd])
    for r in range(4, ws2.max_row + 1):
        for c in range(1, 8):
            cell = ws2.cell(row=r, column=c)
            cell.number_format = "0.000000"
            cell.alignment = Alignment(horizontal="center")
            cell.border = border
    for i, w in enumerate([16, 18, 20, 18, 20, 16, 18], start=1):
        ws2.column_dimensions[get_column_letter(i)].width = w

    # --- record sheet -----------------------------------------------------
    ws3 = wb.create_sheet("رکورد شتاب")
    ws3.sheet_view.rightToLeft = True
    ws3.append(["زمان t (s)", "شتاب a (g)"])
    style_header(ws3, 1, 2)
    t = result.motion.time()
    for ti, ai in zip(t, result.motion.acc_g):
        ws3.append([float(ti), float(ai)])
    for r in range(2, ws3.max_row + 1):
        ws3.cell(row=r, column=1).number_format = "0.0000"
        ws3.cell(row=r, column=2).number_format = "0.000000"
    ws3.column_dimensions["A"].width = 16
    ws3.column_dimensions["B"].width = 16
    ws3.freeze_panes = "A2"

    # --- info sheet -------------------------------------------------------
    ws4 = wb.create_sheet("مشخصات تحلیل")
    ws4.sheet_view.rightToLeft = True
    ws4["A1"] = "مشخصات تحلیل و رکورد"
    ws4["A1"].font = title_font
    r = 3
    for key, val in _metric_rows(result):
        ws4.cell(row=r, column=1, value=key).font = Font(bold=True, color="12263F")
        ws4.cell(row=r, column=2, value=val)
        ws4.cell(row=r, column=1).alignment = Alignment(horizontal="right")
        r += 1
    r += 1
    ws4.cell(row=r, column=1, value="یادداشت روش").font = Font(bold=True)
    ws4.cell(row=r, column=2, value=(
        "تحلیل خطی سیستم یک‌درجه‌آزادی با حل دقیق Nigam–Jennings انجام شده است. "
        "PSA و PSV شبه‌طیفی هستند (ω²Sd و ωSd). رکورد تصحیح خط مبنا نشده است."
    )).alignment = Alignment(wrap_text=True, vertical="top")
    ws4.column_dimensions["A"].width = 26
    ws4.column_dimensions["B"].width = 70

    wb.save(path)
    return path


def export_report_html(
    result: AnalysisResult,
    path: str | Path,
    images: Mapping[str, bytes] | None = None,
) -> Path:
    """A standalone Persian (RTL) HTML report with optional embedded charts."""
    path = Path(path)
    images = images or {}
    m = result.metrics
    peaks = result.peaks()
    now = _dt.datetime.now().strftime("%Y-%m-%d %H:%M")

    rows_html = "".join(
        f"<tr><td>{k}</td><td>{v}</td></tr>" for k, v in _metric_rows(result)
    )
    peak_html = "".join(
        f"<tr><td>{p.damping:g}</td><td>{p.max_psa_g:.4f}</td>"
        f"<td>{p.t_at_max_psa:.3f}</td><td>{p.max_psv:.4f}</td>"
        f"<td>{p.max_sd:.5f}</td></tr>"
        for p in peaks
    )
    warn_html = ""
    if result.warnings:
        items = "".join(f"<li>{w}</li>" for w in result.warnings)
        warn_html = f"<div class='warn'><b>هشدارها</b><ul>{items}</ul></div>"

    charts_html = ""
    for title, key in (
        ("شتاب‌نگاشت ورودی", "motion"),
        ("طیف شتاب شبه‌طیفی PSA", "psa"),
        ("طیف سرعت شبه‌طیفی PSV", "psv"),
        ("طیف جابه‌جایی Sd", "sd"),
    ):
        blob = images.get(key)
        if not blob:
            continue
        b64 = base64.b64encode(blob).decode("ascii")
        charts_html += (
            f"<figure><figcaption>{title}</figcaption>"
            f"<img alt='{title}' src='data:image/png;base64,{b64}'></figure>"
        )

    table_rows = ""
    for row in result.rows():
        table_rows += "<tr>" + "".join(
            f"<td>{row[i]:.6g}</td>" for i in range(len(row))
        ) + "</tr>"

    html = f"""<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8">
<title>گزارش تحلیل طیف پاسخ</title>
<style>
  :root {{ color-scheme: light; }}
  body {{ font-family: Tahoma, "Segoe UI", sans-serif; background:#f4f7fa; color:#152238;
         margin:0; padding:32px; line-height:1.8; }}
  .wrap {{ max-width: 1000px; margin:0 auto; background:#fff; border-radius:14px;
           padding:36px 40px; box-shadow:0 2px 18px rgba(16,42,67,.08); }}
  h1 {{ font-size:23px; margin:0 0 4px; color:#0e7490; }}
  .sub {{ color:#6b7a90; font-size:13px; margin-bottom:26px; }}
  h2 {{ font-size:16px; border-right:4px solid #0e7490; padding-right:10px; margin-top:30px; }}
  table {{ border-collapse:collapse; width:100%; font-size:13px; margin-top:10px; }}
  th, td {{ border:1px solid #e2e8f0; padding:7px 10px; text-align:center; }}
  th {{ background:#eef4f8; font-weight:600; }}
  tr:nth-child(even) td {{ background:#fbfcfd; }}
  table.meta td:first-child {{ text-align:right; color:#44556b; width:36%; background:#fafcfe; }}
  .warn {{ background:#fff8e6; border:1px solid #f0d9a8; border-radius:10px; padding:12px 16px; font-size:13px; }}
  .warn ul {{ margin:6px 0 0 0; padding-right:18px; }}
  figure {{ margin:22px 0; text-align:center; }}
  figcaption {{ font-size:13px; color:#44556b; margin-bottom:8px; }}
  img {{ max-width:100%; border:1px solid #e6ecf2; border-radius:8px; }}
  .note {{ font-size:12px; color:#6b7a90; border-top:1px solid #e6ecf2; margin-top:26px; padding-top:14px; }}
  .big {{ font-size:19px; font-weight:700; }}
</style>
</head>
<body><div class="wrap">
  <h1>گزارش تحلیل طیف پاسخ زلزله</h1>
  <div class="sub">سیستم یک‌درجه‌آزادی خطی | حل دقیق Nigam–Jennings | تاریخ تولید: {now}</div>

  <h2>خلاصه نتایج</h2>
  <table>
    <tr><th>PGA</th><th>بیشینه PSA (g)</th><th>دوره در PSA بیشینه (s)</th><th>مدت رکورد (s)</th></tr>
    <tr>
      <td class="big">{m['pga_g']:.4f} g</td>
      <td class="big">{peaks[0].max_psa_g:.4f}</td>
      <td class="big">{peaks[0].t_at_max_psa:.3f}</td>
      <td class="big">{m['duration']:.2f}</td>
    </tr>
  </table>
  {warn_html}

  <h2>مشخصات تحلیل و رکورد</h2>
  <table class="meta">{rows_html}</table>

  <h2>بیشینه مقادیر طیفی</h2>
  <table>
    <tr><th>ζ (%)</th><th>PSA بیشینه (g)</th><th>T (s)</th><th>PSV بیشینه (m/s)</th><th>Sd بیشینه (m)</th></tr>
    {peak_html}
  </table>

  {charts_html}

  <h2>جدول کامل نتایج</h2>
  <table>
    <tr><th>T (s)</th><th>ζ (%)</th><th>Sd (m)</th><th>PSV (m/s)</th><th>PSA (m/s²)</th>
        <th>PSA (g)</th><th>SV (m/s)</th><th>SA (m/s²)</th></tr>
    {table_rows}
  </table>

  <div class="note">
    <b>یادداشت روش و محدودیت‌ها:</b> تحلیل بر پایه پاسخ خطی نوسانگر یک‌درجه‌آزادی با
    حل دقیق Nigam–Jennings برای بار خطی بین نمونه‌ها انجام شده است (۶۴ نقطه در هر دوره).
    PSA و PSV مقادیر شبه‌طیفی (ω²Sd و ωSd) هستند و با بیشینه شتاب/سرعت مطلق تفاوت دارند؛
    ستون‌های SA و SV از تاریخچه زمانی استخراج شده‌اند. رکورد ورودی تصحیح خط مبنا یا
    فیلتر نشده است، بنابراین PGV و PGD فقط تقریبی‌اند. مقایسه با نرم‌افزار مرجعی
    (مانند SeismoSignal) هنوز انجام نشده است. داده نمونه، مصنوعی و صرفاً برای آزمون است و
    رکورد واقعی زلزله نیست. این نرم‌افزار آموزشی جایگزین تحلیل آیین‌نامه‌ای نیست.
  </div>
</div></body></html>"""
    path.write_text(html, encoding="utf-8")
    return path
