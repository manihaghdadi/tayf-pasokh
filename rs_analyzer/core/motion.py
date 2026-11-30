"""Reading, validating and generating ground-motion records."""

from __future__ import annotations

import math
import os
import re
from pathlib import Path
from typing import Iterable, Sequence

import numpy as np

from .engine import G, MotionData

# Persian / Arabic digits and decimal separators that may appear in hand-typed data
_DIGIT_MAP = str.maketrans(
    "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"
)
_TOKEN_SPLIT = re.compile(r"[\s,;،؛]+")
_COMMENT_PREFIXES = ("#", "//", "%", "*")


def parse_number(token: str) -> float:
    """Parse a number that may use Persian digits or a Persian decimal mark."""
    t = token.strip().translate(_DIGIT_MAP).replace("٫", ".").replace("−", "-")
    if not t:
        raise ValueError("مقدار خالی")
    return float(t)


def parse_acc_text(text: str) -> np.ndarray:
    """Parse the manual-entry box: one acceleration value per line (unit g)."""
    values: list[float] = []
    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        for token in _TOKEN_SPLIT.split(line):
            if not token:
                continue
            try:
                values.append(parse_number(token))
            except ValueError:
                raise ValueError(
                    f"سطر {line_no}: مقدار «{token}» عدد معتبر نیست."
                ) from None
    if not values:
        raise ValueError("هیچ مقدار شتابی وارد نشده است.")
    return np.asarray(values, dtype=float)


def format_acc_text(acc: Sequence[float]) -> str:
    return "\n".join(f"{float(x):.6f}" for x in acc)


def _tokenize_line(line: str) -> list[str]:
    return [tok for tok in _TOKEN_SPLIT.split(line.strip()) if tok]


def _read_text(path: str | Path) -> str:
    data = Path(path).read_bytes()
    for enc in ("utf-8-sig", "utf-8", "cp1256", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1", errors="replace")


def read_csv_motion(path: str | Path, default_dt: float | None = None) -> MotionData:
    """Read a CSV/TXT record with either one column (a) or two columns (t, a).

    The acceleration column must be in units of g.  A header row is tolerated.
    """
    text = _read_text(path)
    numeric_rows: list[list[float]] = []
    width: int | None = None

    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(_COMMENT_PREFIXES):
            continue
        tokens = _tokenize_line(line)
        if not tokens:
            continue
        try:
            row = [parse_number(tok) for tok in tokens]
        except ValueError:
            # A header (or a stray text line) before the data: skip it.
            if numeric_rows:
                raise ValueError(
                    f"سطر داده نامعتبر است: «{line[:60]}»"
                ) from None
            continue
        if width is None:
            if len(row) not in (1, 2):
                raise ValueError(
                    "فایل باید یک ستون شتاب، یا دو ستون (زمان، شتاب) داشته باشد."
                )
            width = len(row)
        if len(row) < width:
            raise ValueError("تعداد ستون‌ها در سطرهای فایل یکسان نیست.")
        numeric_rows.append(row[:width])

    if not numeric_rows:
        raise ValueError("هیچ سطر داده عددی در فایل پیدا نشد.")
    if len(numeric_rows) < 3:
        raise ValueError("فایل باید حداقل ۳ نمونه داشته باشد.")

    arr = np.asarray(numeric_rows, dtype=float)
    name = os.path.basename(str(path))

    if width == 1:
        if default_dt is None or not (default_dt > 0):
            raise ValueError(
                "فایل فقط ستون شتاب دارد؛ گام زمانی (dt) را در تنظیمات وارد کنید."
            )
        return MotionData(
            acc_g=arr[:, 0],
            dt=float(default_dt),
            source=name,
            note="تک‌ستونی؛ گام زمانی از تنظیمات گرفته شد.",
        )

    t = arr[:, 0]
    a = arr[:, 1]
    diffs = np.diff(t)
    if np.any(diffs <= 0):
        raise ValueError("ستون زمان باید اکیداً صعودی باشد (بدون تکرار یا کاهش).")
    dt = float(np.median(diffs))
    spread = float(np.max(np.abs(diffs - dt)))
    if spread > 1e-6 * max(1.0, abs(dt)) * 5.0:
        raise ValueError(
            "گام زمانی فایل ثابت نیست (بیشترین اختلاف "
            f"{spread:.3g} ثانیه)؛ رکورد باید با گام زمانی یکنواخت باشد."
        )
    return MotionData(
        acc_g=a,
        dt=dt,
        source=name,
        note=f"ستون زمان از فایل خوانده شد (شروع {t[0]:.4g} s).",
    )


def synthetic_motion(
    duration: float = 20.0,
    dt: float = 0.01,
    seed: int = 1404,
    pga_g: float = 0.35,
    dominant_hz: float = 2.2,
) -> MotionData:
    """A deterministic, physically plausible *synthetic* accelerogram.

    White noise is shaped in the frequency domain with a Kanai-Tajimi-like
    filter and multiplied by a rise/decay envelope.  It is a demonstration
    signal only -- not a real earthquake record.
    """
    if duration <= 0 or dt <= 0:
        raise ValueError("مدت و گام زمانی باید مثبت باشند.")
    n = int(round(duration / dt)) + 1
    t = np.arange(n) * dt
    rng = np.random.default_rng(seed)

    white = rng.standard_normal(n)
    spec = np.fft.rfft(white)
    freqs = np.fft.rfftfreq(n, dt)
    ratio = np.maximum(freqs, 1e-6) / dominant_hz
    shape = ratio**2 / ((1.0 - ratio**2) ** 2 + (0.55 * ratio) ** 2)
    shape *= np.exp(-0.35 * ratio**2)
    shaped = np.fft.irfft(np.abs(spec) * shape * np.exp(1j * np.angle(spec)), n)

    if not np.any(np.isfinite(shaped)) or np.max(np.abs(shaped)) == 0:
        shaped = white

    rise = np.clip(t / 2.5, 0.0, 1.0)
    decay = np.where(t <= 2.5, 1.0, np.exp(-0.11 * (t - 2.5)))
    env = rise * decay
    acc = shaped * env
    acc /= np.max(np.abs(acc))
    acc *= pga_g

    return MotionData(
        acc_g=acc,
        dt=dt,
        source="داده نمونه (مصنوعی)",
        note="سیگنال شبیه‌سازی‌شده برای آزمون نرم‌افزار؛ رکورد واقعی زلزله نیست.",
    )


def validate_record(motion: MotionData) -> list[str]:
    """Quality checks on a record; returns warnings (never raises)."""
    warns: list[str] = []
    if motion.n < 50:
        warns.append("تعداد نمونه‌ها کم است؛ طیف پاسخ قابل اتکا نخواهد بود.")
    if motion.dt > 0.02:
        warns.append(
            "گام زمانی بزرگ‌تر از ۰٫۰۲ ثانیه است؛ برای دوره‌های کوتاه دقت کاهش می‌یابد."
        )
    if motion.dt < 0.001:
        warns.append("گام زمانی بسیار کوچک است؛ محاسبه زمان‌بر می‌شود.")
    mean = float(np.mean(motion.acc_g))
    if abs(mean) > 0.05 * max(motion.pga_g, 1e-12):
        warns.append(
            "میانگین رکورد نسبت به PGA قابل توجه است؛ احتمالاً رکورد تصحیح خط مبنا نشده است."
        )
    last = float(motion.acc_g[-1])
    if abs(last) > 0.1 * max(motion.pga_g, 1e-12):
        warns.append("رکورد در انتها صفر نیست؛ ادغام برای PGV/PGD خطا دارد.")
    return warns
