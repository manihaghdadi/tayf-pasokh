"""Record input tools: PEER NGA AT2, unit handling, correction and filtering.

Everything here works on :class:`~rs_analyzer.core.engine.MotionData` and never
mutates the input object: each helper returns a new record.

Available corrections: mean removal, linear detrending, a polynomial
baseline correction on velocity (and optionally displacement), an iterative
PEER-style correction that drives the end velocity and displacement to zero,
a cosine taper, and a zero-phase Butterworth filter in either the frequency
domain or as a forward-backward ``filtfilt`` pass.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import numpy as np

from .engine import G, MotionData
from .motion import parse_number

UNITS = ("g", "m/s2", "cm/s2")
_UNIT_FACTOR_TO_G = {
    "g": 1.0,
    "m/s2": 1.0 / G,
    "m/s²": 1.0 / G,
    "cm/s2": 1.0 / (100.0 * G),
    "cm/s²": 1.0 / (100.0 * G),
    "gal": 1.0 / (100.0 * G),
}

_NPTS_RE = re.compile(r"NPTS\s*=\s*(\d+)", re.IGNORECASE)
_DT_RE = re.compile(r"DT\s*=\s*([-+]?\d*\.?\d+(?:[eEdD][-+]?\d+)?)", re.IGNORECASE)
_FLOAT_RE = re.compile(
    r"[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eEdD][-+]?\d+)?"
)


def acceleration_to_g(values: Sequence[float], unit: str) -> np.ndarray:
    """Convert an acceleration column of ``unit`` to units of g."""
    key = (unit or "g").strip().lower().replace(" ", "")
    if key not in _UNIT_FACTOR_TO_G:
        raise ValueError(
            f"واحد شتاب «{unit}» پشتیبانی نمی‌شود؛ یکی از g، m/s² یا cm/s² را انتخاب کنید."
        )
    return np.asarray(values, dtype=float) * _UNIT_FACTOR_TO_G[key]


def acceleration_from_g(values: Sequence[float], unit: str) -> np.ndarray:
    """Convert values given in g to the requested display unit."""
    return np.asarray(values, dtype=float) / _UNIT_FACTOR_TO_G[
        (unit or "g").strip().lower().replace(" ", "")
    ]


def read_at2(path: str | Path, unit_override: str | None = None) -> MotionData:
    """Read a PEER NGA ``.AT2`` record.

    The header is parsed for ``NPTS``, ``DT`` and the unit line (``UNITS OF
    G``, ``CM/S^2`` or ``M/S^2``); numbers glued together by the old
    ``E-format`` (``-.1234E-01-.5678E-02``) are split correctly.
    """
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    if not lines:
        raise ValueError("فایل خالی است.")

    npts: int | None = None
    dt: float | None = None
    unit = "g"
    data_start: int | None = None

    for index, line in enumerate(lines):
        if npts is None:
            match = _NPTS_RE.search(line)
            if match:
                npts = int(match.group(1))
        if dt is None:
            match = _DT_RE.search(line)
            if match:
                try:
                    dt = parse_number(match.group(1).replace("D", "E").replace("d", "e"))
                except ValueError:
                    dt = None
        upper = line.upper().replace(" ", "")
        if "UNITSOF" in upper:
            if "CM/S" in upper:
                unit = "cm/s2"
            elif "M/S" in upper:
                unit = "m/s2"
            elif "G" in upper:
                unit = "g"

        if _is_data_line(line):
            data_start = index
            break

    if data_start is None:
        raise ValueError(
            "بخش داده عددی در فایل AT2 پیدا نشد. فایل باید شامل خط NPTS/DT و "
            "سپس ستون اعداد باشد."
        )
    if npts is None or dt is None:
        raise ValueError("فایل AT2 باید شامل NPTS و DT در سرصفحه باشد.")
    if not (dt > 0):
        raise ValueError("مقدار DT در فایل معتبر نیست.")

    values: list[float] = []
    for line in lines[data_start:]:
        for token in _FLOAT_RE.findall(line):
            try:
                values.append(parse_number(token.replace("D", "E").replace("d", "e")))
            except ValueError:
                continue
    if not values:
        raise ValueError("هیچ مقدار شتابی در فایل خوانده نشد.")
    if npts is not None and len(values) < npts:
        raise ValueError(
            f"فایل {npts} نمونه اعلام کرده اما فقط {len(values)} مقدار دارد."
        )
    acc = np.asarray(values[:npts] if npts else values, dtype=float)
    acc_g = acceleration_to_g(acc, unit_override or unit)

    return MotionData(
        acc_g=acc_g,
        dt=float(dt),
        source=Path(path).name,
        note=(
            f"AT2 (PEER NGA)؛ واحد فایل: {unit_override or unit}؛ "
            f"{acc.size} نمونه"
        ),
    )


def _looks_numeric(token: str) -> bool:
    try:
        parse_number(token.replace("D", "E").replace("d", "e"))
        return True
    except ValueError:
        return False


def _is_data_line(line: str) -> bool:
    """True when the line contains numbers only (E-format may be glued)."""
    compact = re.sub(r"\s+", "", line)
    if not compact:
        return False
    matches = _FLOAT_RE.findall(compact)
    return bool(matches) and "".join(matches) == compact


# ---------------------------------------------------------------------------
# Simple corrections
# ---------------------------------------------------------------------------
def remove_mean(motion: MotionData) -> MotionData:
    """Subtract the arithmetic mean of the acceleration."""
    return _copy(motion, motion.acc_g - float(np.mean(motion.acc_g)), "میانگین حذف شد")


def linear_detrend(motion: MotionData) -> MotionData:
    """Remove the least-squares straight line fitted to the acceleration."""
    t = motion.time()
    if motion.n < 2:
        return _copy(motion, motion.acc_g, "بدون تغییر")
    slope, intercept = np.polyfit(t, motion.acc_g, 1)
    return _copy(
        motion,
        motion.acc_g - (slope * t + intercept),
        "روند خطی حذف شد",
    )


def scale_to_pga(motion: MotionData, target_pga_g: float) -> MotionData:
    """Scale the record so that its PGA equals ``target_pga_g``."""
    if not (target_pga_g > 0):
        raise ValueError("PGA هدف باید مثبت باشد.")
    current = motion.pga_g
    if current <= 0:
        raise ValueError("PGA رکورد صفر است و مقیاس‌دهی ممکن نیست.")
    return _copy(
        motion,
        motion.acc_g * (target_pga_g / current),
        f"به PGA = {target_pga_g:.4f} g مقیاس شد",
    )


def crop_window(motion: MotionData, t_start: float, t_end: float) -> MotionData:
    """Keep only the samples inside ``[t_start, t_end]``."""
    t = motion.time()
    if not (0 <= t_start < t_end <= motion.duration + 1e-9):
        raise ValueError("بازه برش باید داخل مدت رکورد و آغاز کوچک‌تر از پایان باشد.")
    mask = (t >= t_start - 1e-12) & (t <= t_end + 1e-12)
    if mask.sum() < 3:
        raise ValueError("بازه انتخاب‌شده کمتر از سه نمونه دارد.")
    keep = np.flatnonzero(mask)
    first = int(keep[0])
    acc = motion.acc_g[first : int(keep[-1]) + 1]
    out = _copy(motion, acc, f"برش {t_start:g} تا {t_end:g} ثانیه")
    return out


def _cumulative_trapezoid(y: np.ndarray, dt: float) -> np.ndarray:
    out = np.zeros(y.size, dtype=float)
    if y.size > 1:
        out[1:] = np.cumsum(0.5 * (y[1:] + y[:-1]) * dt)
    return out


def _remove_integral_trend(
    acc: np.ndarray, t: np.ndarray, dt: float, order: int, twice: bool
) -> np.ndarray:
    """Fit a polynomial to the (twice) integrated record and remove it."""
    integ = _cumulative_trapezoid(acc, dt)
    derivative_order = 1
    if twice:
        integ = _cumulative_trapezoid(integ, dt)
        derivative_order = 2
    coeffs = np.polyfit(t, integ, max(order, 0))
    for _ in range(derivative_order):
        coeffs = np.polyder(coeffs)
    return acc - np.polyval(coeffs, t)


def baseline_correction(
    motion: MotionData,
    order: int = 1,
    correct_displacement: bool = False,
) -> MotionData:
    """Polynomial baseline correction in the manner of the PEER processing.

    A polynomial of degree ``order`` is fitted to the velocity obtained by
    integrating the acceleration, and its derivative is removed from the
    acceleration; with ``correct_displacement`` the same is done once more on
    the displacement (degree ``order + 1``).  This is what keeps the final
    velocity and displacement near zero, which raw trapezoidal integration of
    an uncorrected record does not.
    """
    if order < 0:
        raise ValueError("درجهٔ چندجمله‌ای تصحیح خط مبنا نمی‌تواند منفی باشد.")
    if motion.n < 4:
        raise ValueError("برای تصحیح خط مبنا حداقل چهار نمونه لازم است.")
    t = motion.time()
    acc = np.asarray(motion.acc_g, dtype=float)
    acc = _remove_integral_trend(acc, t, motion.dt, order, twice=False)
    if correct_displacement:
        acc = _remove_integral_trend(acc, t, motion.dt, order + 1, twice=True)
    label = f"تصحیح خط مبنای چندجمله‌ای درجهٔ {order}"
    if correct_displacement:
        label += " + جابه‌جایی"
    return _copy(motion, acc, label)


def baseline_correction_iterative(
    motion: MotionData,
    low_corner: float = 0.1,
    filter_order: int = 4,
    polynomial_order: int = 2,
    passes: int = 3,
) -> MotionData:
    """Iterative PEER-style baseline correction.

    The published PEER processing is not a single algorithm but a workflow; the
    one implemented here is the common iterative form:

    1. remove the mean,
    2. integrate to velocity, fit a low-order polynomial to it and remove the
       derivative of that polynomial from the acceleration,
    3. repeat step 2 (each pass removes the drift the previous one left),
    4. high-pass the result at ``low_corner`` (forward-backward, zero phase).

    The outcome is a record whose velocity and displacement start and end near
    zero and whose long-period drift is gone, which is what polynomial-only
    correction does not achieve on a record with a slow baseline wander.
    """
    if not (0 < low_corner):
        raise ValueError("فرکانس گوشهٔ بالاگذر باید مثبت باشد.")
    if not (0 <= polynomial_order <= 6):
        raise ValueError("درجهٔ چندجمله‌ای باید بین ۰ و ۶ باشد.")
    if int(passes) < 1:
        raise ValueError("حداقل یک گذر تصحیح لازم است.")
    if motion.n < 8:
        raise ValueError("برای تصحیح خط مبنا حداقل هشت نمونه لازم است.")

    t = motion.time()
    acc = np.asarray(motion.acc_g, dtype=float) - float(np.mean(motion.acc_g))
    for _ in range(int(passes)):
        vel = _cumulative_trapezoid(acc, motion.dt)
        coeffs = np.polyfit(t, vel, int(polynomial_order))
        acc = acc - np.polyval(np.polyder(coeffs), t)

    corrected = _copy(
        motion,
        acc,
        f"تصحیح خط مبنای تکرارشونده ({passes} گذر، درجهٔ {polynomial_order})",
    )
    try:
        corrected = filter_motion(
            corrected,
            low=float(low_corner),
            high=None,
            order=int(filter_order),
            method="filtfilt",
        )
    except ValueError:
        # Without SciPy fall back to the frequency-domain filter; the note
        # records which path ran, so the result is never silently different.
        corrected = filter_motion(
            corrected, low=float(low_corner), high=None, order=int(filter_order)
        )
    return corrected


def tukey_window(motion: MotionData, ratio: float = 0.05) -> MotionData:
    """Cosine-taper the first and last ``ratio`` fraction of the record."""
    if not (0.0 <= ratio < 0.5):
        raise ValueError("نسبت پنجره باید بین ۰ و ۰٫۵ باشد.")
    n = motion.n
    win = np.ones(n)
    edge = int(round(n * ratio))
    if edge > 1:
        ramp = 0.5 * (1.0 - np.cos(np.linspace(0.0, math.pi, edge)))
        win[:edge] = ramp
        win[-edge:] = ramp[::-1]
    return _copy(motion, motion.acc_g * win, f"پنجره کسینوسی {ratio:.0%}")


def _copy(motion: MotionData, acc: np.ndarray, note: str) -> MotionData:
    return MotionData(
        acc_g=np.asarray(acc, dtype=float),
        dt=motion.dt,
        source=motion.source,
        note=f"{motion.note} | {note}".strip(" |"),
    )


# ---------------------------------------------------------------------------
# Zero-phase Butterworth-magnitude filter (FFT based)
# ---------------------------------------------------------------------------
def butterworth_magnitude(
    freqs: np.ndarray,
    low: float | None,
    high: float | None,
    order: int = 4,
) -> np.ndarray:
    """Magnitude of a Butterworth band-pass (zero phase).

    ``|H(f)| = HP(f) * LP(f)`` with

        HP = 1 / sqrt(1 + (low/f)^(2n)),   LP = 1 / sqrt(1 + (f/high)^(2n))

    This is the **single-pass** magnitude: ``|H| = 1/sqrt(2)`` (half power) at
    ``low``/``high``.  :func:`filter_motion` applies it **squared**, so for the
    record those arguments are the half-amplitude corners, not the half-power
    ones (see :func:`filter_motion`).
    """
    f = np.abs(np.asarray(freqs, dtype=float))
    n = max(1, int(order))
    mag = np.ones_like(f)
    tiny = 1e-12
    if low is not None and low > 0:
        ratio = np.where(f > 0, low / np.maximum(f, tiny), np.inf)
        mag = mag / np.sqrt(1.0 + ratio ** (2 * n))
    if high is not None and high > 0:
        ratio = f / high
        mag = mag / np.sqrt(1.0 + ratio ** (2 * n))
    return mag


def filter_motion(
    motion: MotionData,
    low: float | None = None,
    high: float | None = None,
    order: int = 4,
    method: str = "fft",
) -> MotionData:
    """Apply a zero-phase Butterworth band-pass.

    ``method="fft"`` multiplies the spectrum by the squared analytic
    Butterworth magnitude |H|^2 (the forward-backward gain; non-causal, no
    phase shift).  ``method="filtfilt"`` runs a real
    Butterworth through ``scipy.signal.sosfiltfilt``, i.e. the same magnitude
    applied forward and backward in the time domain.  Both are zero phase and
    the two agree to a fraction of a percent in the interior of a record (see
    the validation check); they differ only in how each treats the two ends.
    Frequencies are in Hz; ``low``/``high`` may be ``None``.

    ``low`` and ``high`` are the **half-amplitude (-6 dB) corners of the filter
    that is actually applied**: the gain at a corner is 0.5, not 0.707.  This is
    SciPy's ``filtfilt`` contract (a forward-backward pass squares the magnitude),
    so a corner means the same frequency in both paths.  The -3 dB point of the
    combined response is where ``|H|^4 = 1/2``, i.e. ``(sqrt(2)-1)^(1/2n)`` times
    the corner: 0.896x for a low-pass and 1.12x for a high-pass at order 4
    (order 2: 0.80x and 1.25x).

    The FFT path zero-pads both sides (``1.5 * order / f_c`` seconds each, ``f_c``
    the lowest corner given) and trims afterwards, so the wrap-around ringing
    between the two ends is gone.  ``filtfilt`` extends the record by odd
    reflection instead.  Neither removes an edge the record itself has: a
    record that starts far from zero still needs a taper or a baseline
    correction, and the first and last samples of any filtered record are the
    least trustworthy ones.
    """
    nyquist = 0.5 / motion.dt
    if low is not None and not (0 < low < nyquist):
        raise ValueError(f"فرکانس پایین باید بین ۰ و {nyquist:.3g} هرتز باشد.")
    if high is not None and not (0 < high < nyquist):
        raise ValueError(f"فرکانس بالا باید بین ۰ و {nyquist:.3g} هرتز باشد.")
    if low is not None and high is not None and not (low < high):
        raise ValueError("فرکانس پایین باید کوچک‌تر از فرکانس بالا باشد.")
    if low is None and high is None:
        raise ValueError("حداقل یکی از فرکانس‌های پایین یا بالا لازم است.")
    if method not in ("fft", "filtfilt"):
        raise ValueError("روش فیلتر باید «fft» یا «filtfilt» باشد.")

    label = "فیلتر "
    if low is not None and high is not None:
        label += f"میان‌گذر {low:g}–{high:g} هرتز"
    elif low is not None:
        label += f"بالاگذر {low:g} هرتز"
    else:
        label += f"پایین‌گذر {high:g} هرتز"

    if method == "filtfilt":
        filtered = _filtfilt(motion.acc_g, motion.dt, low, high, order)
        return _copy(motion, filtered, f"{label} (مرتبه {order}، filtfilt)")

    n = motion.n
    corner = low if low is not None else high
    pad = int(np.ceil(1.5 * max(1, int(order)) / (corner * motion.dt)))
    total = n + 2 * pad
    padded = np.zeros(total)
    padded[pad : pad + n] = motion.acc_g
    spectrum = np.fft.rfft(padded)
    freqs = np.fft.rfftfreq(total, motion.dt)
    # forward + backward pass of a Butterworth filter multiplies the magnitude
    # by itself: |H|^2 (-6 dB at the corner, 2n slope), exactly what filtfilt does.
    spectrum *= butterworth_magnitude(freqs, low, high, order) ** 2
    filtered = np.fft.irfft(spectrum, n=total)[pad : pad + n]
    return _copy(motion, filtered, f"{label} (مرتبه {order}، صفر فاز)")


def _filtfilt(
    acc: np.ndarray,
    dt: float,
    low: float | None,
    high: float | None,
    order: int,
) -> np.ndarray:
    """Forward-backward Butterworth pass (SciPy required)."""
    try:
        from scipy.signal import butter, sosfiltfilt
    except ImportError:  # pragma: no cover - SciPy is optional
        raise ValueError(
            "فیلتر filtfilt به SciPy نیاز دارد؛ آن را نصب کنید یا روش «fft» را انتخاب کنید."
        ) from None
    nyquist = 0.5 / dt
    if low is not None and high is not None:
        wn = [low / nyquist, high / nyquist]
        btype = "bandpass"
    elif low is not None:
        wn = low / nyquist
        btype = "highpass"
    else:
        wn = high / nyquist
        btype = "lowpass"
    sos = butter(max(1, int(order)), wn, btype=btype, output="sos")
    return np.asarray(sosfiltfilt(sos, np.asarray(acc, dtype=float)), dtype=float)


# ---------------------------------------------------------------------------
# Summary of one record
# ---------------------------------------------------------------------------
@dataclass
class RecordSummary:
    unit: str
    pga_g: float
    pgv_ms: float
    pgd_m: float
    arias: float
    duration_595: float
    mean_g: float
    last_g: float

    @classmethod
    def of(cls, motion: MotionData, unit: str = "g") -> "RecordSummary":
        from .engine import ground_motion_metrics

        m = ground_motion_metrics(motion)
        return cls(
            unit=unit,
            pga_g=m["pga_g"],
            pgv_ms=m["pgv"],
            pgd_m=m["pgd"],
            arias=m["arias"],
            duration_595=m["duration_595"],
            mean_g=float(np.mean(motion.acc_g)),
            last_g=float(motion.acc_g[-1]),
        )
