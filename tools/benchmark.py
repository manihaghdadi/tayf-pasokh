"""Time the analysis paths on the real El Centro record.

Run from ``spectrum_app``::

    ../.venv/Scripts/python.exe tools/benchmark.py          # print the table
    ../.venv/Scripts/python.exe tools/benchmark.py --doc    # rewrite docs/PERFORMANCE.md

Numbers are wall-clock seconds, best of three runs, on the machine that ran the
script; they are a regression baseline, not a hardware-independent promise.
"""

from __future__ import annotations

import argparse
import platform
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rs_analyzer.core.engine import AnalysisSettings, run_analysis  # noqa: E402
from rs_analyzer.core.fourier import amplitude_spectrum  # noqa: E402
from rs_analyzer.core.motion import read_csv_motion  # noqa: E402
from rs_analyzer.core.validation import CHECKS, run_validation  # noqa: E402

RECORD = ROOT / "samples" / "el_centro_1940_ns.csv"


def best_of(runs: int, func) -> float:
    times = []
    for _ in range(runs):
        start = time.perf_counter()
        func()
        times.append(time.perf_counter() - start)
    return min(times)


def main() -> int:
    motion = read_csv_motion(RECORD)
    print(f"record: {motion.source} — {motion.n} samples, dt = {motion.dt:g} s")

    def spectrum(dampings, method, points):
        settings = AnalysisSettings(
            dt=motion.dt,
            damping_percent=dampings,
            t_min=0.02,
            t_max=4.0,
            n_points=points,
            method=method,
        )
        return lambda: run_analysis(motion, settings)

    cases = [
        ("طیف، ۱ میرایی، ۲۰۰ نقطه، نیگام–جنینگز", spectrum((5.0,), "exact", 200)),
        ("طیف، ۳ میرایی، ۲۰۰ نقطه، نیگام–جنینگز", spectrum((2.0, 5.0, 10.0), "exact", 200)),
        ("طیف، ۳ میرایی، ۵۰۰ نقطه، نیگام–جنینگز", spectrum((2.0, 5.0, 10.0), "exact", 500)),
        ("طیف، ۳ میرایی، ۲۰۰ نقطه، نیومارک β", spectrum((2.0, 5.0, 10.0), "newmark", 200)),
        ("طیف دامنهٔ فوریه (FFT)", lambda: amplitude_spectrum(motion.acc_g, motion.dt)),
        ("مجموعهٔ اعتبارسنجی (%d سنجه)" % len(CHECKS), run_validation),
    ]

    rows = []
    for label, func in cases:
        seconds = best_of(3, func)
        rows.append((label, seconds))
        print(f"  {seconds * 1000:8.1f} ms  {label}")

    if "--doc" in sys.argv:
        lines = [
            "# سرعت اجرا",
            "",
            "زمان‌های اندازه‌گیری‌شده روی `samples/el_centro_1940_ns.csv`",
            f"({motion.n} نمونه، dt = {motion.dt:g} ثانیه)، بهترینِ سه اجرا،",
            "با پایتون خالص و numpy (بدون موازی‌سازی).",
            "",
            f"- پردازنده/سیستم: {platform.processor() or platform.machine()} — {platform.system()}",
            f"- پایتون: {platform.python_version()} · numpy: {np.__version__}",
            "",
            "| مسیر محاسبه | زمان (میلی‌ثانیه) |",
            "| --- | ---: |",
        ]
        for label, seconds in rows:
            lines.append(f"| {label} | {seconds * 1000:.0f} |")
        lines += [
            "",
            "اجرای دوباره:",
            "",
            "```bash",
            "cd spectrum_app",
            "../.venv/Scripts/python.exe tools/benchmark.py --doc",
            "```",
            "",
            "این اعداد مبنای مقایسهٔ رگرسیون‌اند؛ روی سخت‌افزار دیگر عدد مطلق",
            "تغییر می‌کند، پس فقط نسبت‌ها را با هم بسنجید.",
            "",
        ]
        out = ROOT / "docs" / "PERFORMANCE.md"
        out.write_text("\n".join(lines), encoding="utf-8")
        print(f"wrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
