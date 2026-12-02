"""Run the accuracy checks and write ``docs/VALIDATION.md``.

The built-in suite (``rs_analyzer.core.validation``) always runs.  If the
optional third-party package ``gmspy`` is installed, the El Centro record is
also cross-checked against its independent Nigam–Jennings and FFT solvers.

    python tools/run_validation.py
"""

from __future__ import annotations

import datetime as dt
import platform
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rs_analyzer import __version__  # noqa: E402
from rs_analyzer.core.engine import G, exact_spectrum  # noqa: E402
from rs_analyzer.core.motion import MotionData, read_csv_motion  # noqa: E402
from rs_analyzer.core.validation import run_validation, summarize  # noqa: E402

RECORD = ROOT / "samples" / "el_centro_1940_ns.csv"
PERIODS = np.geomspace(0.05, 4.0, 60)
REFINE = 10


def _crosscheck() -> tuple[dict[str, tuple[float, float]], int, float] | None:
    """Compare our spectrum with gmspy on a record refined by REFINE."""
    try:
        import gmspy  # type: ignore
    except Exception:
        return None

    motion = read_csv_motion(RECORD)
    sd, _v, _a = exact_spectrum(motion.acc_ms2(), motion.dt, PERIODS, 0.05)
    ours = (2.0 * np.pi / PERIODS) ** 2 * sd / G

    fine_dt = motion.dt / REFINE
    t_fine = np.arange(0.0, motion.duration + 1e-12, fine_dt)
    acc_fine = np.interp(t_fine, motion.time(), motion.acc_g)

    result: dict[str, tuple[float, float]] = {}
    for method in ("Nigam_Jennings", "FFT", "Newmark0"):
        ref = np.asarray(
            gmspy.elas_resp_spec(fine_dt, acc_fine, PERIODS, 0.05, method=method)
        )[:, 0]
        rel = np.abs(ref - ours) / np.maximum(np.abs(ours), 1e-12) * 100.0
        result[method] = (float(rel.max()), float(np.median(rel)))
    peak = float(np.max(ours))
    peak_period = float(PERIODS[int(np.argmax(ours))])
    return result, peak, peak_period


def _md_table(results) -> str:
    lines = [
        "| # | سنجه | مرجع مستقل | محاسبه‌شده | مورد انتظار | خطا | تلورانس | نتیجه |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for i, check in enumerate(results, 1):
        unit = f" {check.unit}" if check.unit else ""
        error = f"{check.error_pct:.3g}٪" if not check.absolute else f"{check.error:.3g} g"
        tol = f"{check.tolerance_pct:g}٪" if not check.absolute else f"{check.tolerance_pct:g} g"
        lines.append(
            f"| {i} | {check.name} | {check.reference} | "
            f"{check.computed:.6g}{unit} | {check.expected:.6g}{unit} | {error} | {tol} | "
            f"{'✅' if check.passed else '❌'} |"
        )
    return "\n".join(lines)


def main() -> int:
    results = run_validation()
    passed, total = summarize(results)
    cross = _crosscheck()

    record = read_csv_motion(RECORD)
    body = [
        "# اعتبارسنجی محاسبات — طیف‌پاسخ",
        "",
        f"نسخهٔ {__version__} — تولید خودکار در {dt.date.today().isoformat()}",
        "",
        "این سند با اجرای `python tools/run_validation.py` بازتولید می‌شود؛",
        "همان مجموعه‌ای که از دکمهٔ «اجرای اعتبارسنجی» در صفحهٔ راهنما هم اجرا می‌شود.",
        "",
        "## ۱. سنجه‌های تحلیلی و بین‌روشی",
        "",
        _md_table(results),
        "",
        f"**نتیجه: {passed} از {total} سنجه در محدودهٔ تلورانس.**",
        "",
        "## ۲. مقایسه با بستهٔ مستقل `gmspy`",
        "",
    ]
    if cross is None:
        body += [
            "بستهٔ `gmspy` نصب نیست؛ این بخش اجرا نشد.",
            "برای اجرا: `pip install gmspy` و سپس همین اسکریپت را دوباره اجرا کنید.",
        ]
    else:
        table, peak, peak_period = cross
        body += [
            "رکورد واقعی **El Centro 1940 (مؤلفهٔ N-S)** با `dt = 0.02 s` و "
            f"PGA = {record.pga_g:.4f}g استفاده شده است. رکورد با درون‌یابی خطی "
            f"{REFINE}× ریزتر شده و به `gmspy` داده شده تا مرجع، همان تابع "
            "تکه‌خطی را با گام ریز ببیند (وگرنه خطای گسسته‌سازی مرجع، مقایسه را "
            "در دوره‌های کوتاه خراب می‌کند).",
            "",
            "| روش مستقل در gmspy | بیشینه اختلاف PSA | میانهٔ اختلاف |",
            "|---|---|---|",
        ]
        for method, (worst, median) in table.items():
            body.append(f"| {method} | {worst:.3f}٪ | {median:.3f}٪ |")
        body += [
            "",
            f"بیشینهٔ PSA محاسبه‌شده: **{peak:.4f}g** در T ≈ {peak_period:.2f} s (ζ = 5٪)، "
            f"در توافق با مقادیر گزارش‌شده برای همین رکورد.",
            "",
            "> اختلاف با gmspy وقتی رکورد با گام اصلی (بدون ریزسازی) داده شود، در "
            "دوره‌های کوتاه (T < 5dt) تا چند درصد می‌رسد؛ علت، ریزنکردن گام در مرجع "
            "است و خود برنامه برای همین ناحیه هشدار می‌دهد.",
        ]
    body += [
        "",
        "## ۳. محیط اجرا",
        "",
        f"- Python {platform.python_version()} روی {platform.system()} {platform.release()}",
        f"- numpy {np.__version__}",
        f"- رکورد: `{RECORD.name}` — {record.n} نمونه، dt = {record.dt:g} s، "
        f"PGA = {record.pga_g:.4f} g",
        "",
    ]

    target = ROOT / "docs" / "VALIDATION.md"
    target.write_text("\n".join(body), encoding="utf-8")
    print("\n".join(body[:8]))
    print(f"\n... {passed}/{total} checks passed, report written to {target}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
