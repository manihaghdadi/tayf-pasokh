"""Design spectrum (Standard 2800, 5th edition), record statistics and
component combination.

Two shapes are implemented.

*Standard 2800, 5th edition* (chapter 2, clauses 2-3 to 2-5)
------------------------------------------------------------
    SMS = Fs * Ss            SM1 = F1 * S1          (2-1-a, 2-1-b)
    SDS = 2/3 * SMS          SD1 = 2/3 * SM1        (2-2-a, 2-2-b)

    T < T0        : Sa = SDS (0.4 + 0.6 T / T0)     (2-3-a)
    T0 <= T <= Ts : Sa = SDS                        (2-3-b)
    Ts < T <= TL  : Sa = SD1 / T                    (2-3-c)
    T > TL        : Sa = SD1 TL / T^2               (2-3-d)

    T0 = 0.2 SD1/SDS ,  Ts = SD1/SDS ,  TL = 6.0 s

``Fs`` depends on the short-period rock acceleration ``Ss``, ``F1`` on the
1-second rock acceleration ``S1`` (tables 2-1 and 2-2).  The values of those
tables are **not** compiled into the code: they live in
``data/iran_2800_coefficients.json``, transcribed from the code text, and can
be edited in the program.  Cells whose transcription from the PDF text layer
was ambiguous are listed under ``"unverified"`` in that file and the page
warns before using them.

*Generic three-branch shape* (kept for the simple SDS/SD1 entry and for the
existing validation anchors) is the same relation with ``TL = +inf``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Sequence

import numpy as np

DEFAULT_TL = 6.0
"""Corner period of the descending branch of the 2800 design spectrum (s)."""

DESIGN_FACTOR = 2.0 / 3.0
"""Design earthquake is two thirds of the maximum-considered earthquake."""

PGA_ROCK_RATIO = 0.4
"""PGA on rock = 0.4 * Ss (clause 2-3-1 of the code)."""

IMPORTANCE_LABELS: dict[str, str] = {
    "1": "گروه ۱ — اهمیت خیلی زیاد",
    "2": "گروه ۲ — اهمیت زیاد",
    "3": "گروه ۳ — اهمیت متوسط",
    "4": "گروه ۴ — اهمیت کم",
}

SOIL_LABELS: dict[str, str] = {
    "I": "نوع I — سنگ و شبه‌سنگ",
    "II": "نوع II — خاک بسیار متراکم / سنگ سست",
    "III": "نوع III — خاک متراکم تا نسبتاً متراکم",
    "IV": "نوع IV — خاک متوسط تا نرم",
    "V": "نوع V — آبرفت ۵ تا ۲۰ متر روی لایهٔ سخت",
    "VI": "نوع VI — رس نرم ضخیم (نیازمند طیف ویژهٔ ساختگاه)",
}

DEFAULT_COEFFICIENTS_PATH = (
    Path(__file__).resolve().parent.parent / "data" / "iran_2800_coefficients.json"
)


@dataclass
class DesignSpectrum:
    """A design spectrum sampled on ``periods`` (units of g)."""

    periods: np.ndarray
    sa_g: np.ndarray
    sds: float
    sd1: float
    t0: float
    ts: float
    tl: float = DEFAULT_TL
    meta: dict = field(default_factory=dict)

    def peaks(self) -> tuple[float, float]:
        return float(np.max(self.sa_g)), float(self.periods[int(np.argmax(self.sa_g))])


def design_spectrum_sds_sd1(
    periods: Sequence[float],
    sds: float,
    sd1: float,
    tl: float = DEFAULT_TL,
    *,
    meta: Mapping | None = None,
) -> DesignSpectrum:
    """Design spectrum from ``SDS``/``SD1`` with the four branches of 2800.

    ``tl=inf`` reproduces the classic three-branch shape.
    """
    if not (sds > 0):
        raise ValueError("SDS باید مثبت باشد.")
    if not (sd1 > 0):
        raise ValueError("SD1 باید مثبت باشد.")
    if not (tl > 0):
        raise ValueError("TL باید مثبت باشد.")
    per = np.asarray(periods, dtype=float).ravel()
    if per.size == 0:
        raise ValueError("فهرست دوره‌ها خالی است.")
    if np.any(per < 0):
        raise ValueError("دوره تناوب نمی‌تواند منفی باشد.")

    t0 = 0.2 * sd1 / sds
    ts = sd1 / sds
    sa = np.empty_like(per)
    zone1 = per < t0
    zone2 = (per >= t0) & (per <= ts)
    zone3 = (per > ts) & (per <= tl)
    zone4 = per > tl
    sa[zone1] = sds * (0.4 + 0.6 * per[zone1] / t0)
    sa[zone2] = sds
    sa[zone3] = sd1 / per[zone3]
    sa[zone4] = sd1 * tl / (per[zone4] ** 2)
    if per.size and 0.0 in per:
        # T = 0 belongs to the first branch: Sa(0) = 0.4 SDS.
        sa[np.isclose(per, 0.0)] = 0.4 * sds
    return DesignSpectrum(
        periods=per,
        sa_g=sa,
        sds=float(sds),
        sd1=float(sd1),
        t0=float(t0),
        ts=float(ts),
        tl=float(tl),
        meta=dict(meta or {}),
    )


def design_spectrum_2800(
    periods: Sequence[float], sds: float, sd1: float
) -> DesignSpectrum:
    """Backward-compatible entry point used by the validation suite."""
    return design_spectrum_sds_sd1(periods, sds, sd1)


# ---------------------------------------------------------------------------
# Coefficient tables of Standard 2800 (Fs, F1, FPGA)
# ---------------------------------------------------------------------------
def _row(table: Mapping, soil: str) -> list[float] | None:
    rows = table.get("rows", {})
    values = rows.get(soil)
    if values is None:
        return None
    return [float(v) for v in values]


def table_value(table: Mapping, soil: str, x: float) -> float:
    """Linear interpolation of one soil row, clamped to the tabulated range."""
    values = _row(table, soil)
    if values is None:
        raise ValueError(
            f"ضریب «{table.get('name', '')}» برای خاک نوع {soil} در فایل ضرایب "
            "موجود نیست؛ برای این زمین باید طیف ویژهٔ ساختگاه تهیه شود."
        )
    xs = [float(v) for v in table.get("x", [])]
    if len(xs) != len(values):
        raise ValueError("ستون x و سطرهای جدول ضرایب هم‌اندازه نیستند.")
    return float(np.interp(float(x), xs, values))


def is_unverified(coefficients: Mapping, name: str, soil: str) -> bool:
    """True when a table cell is listed as ambiguous in the coefficient file."""
    marks = coefficients.get("unverified", [])
    key = f"{name}:{soil}"
    return key in marks


def build_2800_spectrum(
    periods: Sequence[float],
    ss: float,
    s1: float,
    soil: str,
    importance: float,
    coefficients: Mapping,
) -> DesignSpectrum:
    """Full Standard 2800 design spectrum from the rock accelerations.

    ``ss`` and ``s1`` are the 5 %-damped spectral accelerations on rock at the
    short period and at 1 s (units of g).

    The spectrum is the standard one (Ie = 1): the importance factor ``Ie``
    does **not** change Sa, SDS or SD1.  In Standard 2800 ``Ie`` enters only
    in ``C = Sa*Ie/Ru`` and in the seismic design group (table 6-2, from
    ``Ie*SDS`` and ``Ie*SD1``).  The argument is therefore only stored in
    ``meta`` (``ie``, ``sds_ie``, ``sd1_ie``) for those later uses.
    """
    if not (ss > 0) or not (s1 > 0):
        raise ValueError("Ss و S1 باید مثبت باشند.")
    if not (importance > 0):
        raise ValueError("ضریب اهمیت باید مثبت باشد.")
    soil = str(soil).strip().upper()
    tables = coefficients.get("soil_tables", {})
    if soil not in tables.get("fs", {}).get("rows", {}):
        raise ValueError(
            f"خاک نوع {soil} در جدول‌های ضرایب نیست؛ برای این زمین باید طیف "
            "ویژهٔ ساختگاه تهیه شود."
        )
    fs = table_value(tables["fs"], soil, ss)
    f1 = table_value(tables["f1"], soil, s1)
    sms = fs * ss
    sm1 = f1 * s1
    sds = DESIGN_FACTOR * sms
    sd1 = DESIGN_FACTOR * sm1
    tl = float(coefficients.get("tl", DEFAULT_TL))
    return design_spectrum_sds_sd1(
        periods,
        sds,
        sd1,
        tl,
        meta={
            "ss": float(ss),
            "s1": float(s1),
            "soil": soil,
            "importance": float(importance),
            "ie": float(importance),
            "sds_ie": float(sds * importance),
            "sd1_ie": float(sd1 * importance),
            "fs": fs,
            "f1": f1,
            "sms": sms,
            "sm1": sm1,
            "pga_site_g": site_pga(ss, soil, coefficients),
            "unverified": [
                name
                for name in ("fs", "f1")
                if is_unverified(coefficients, name, soil)
            ],
        },
    )


def site_pga(ss: float, soil: str, coefficients: Mapping) -> float:
    """PGA on the site surface: ``PGA = 0.4 Ss`` on rock times ``FPGA``."""
    table = coefficients.get("soil_tables", {}).get("fpga")
    if not table:
        return PGA_ROCK_RATIO * float(ss)
    pga_rock = PGA_ROCK_RATIO * float(ss)
    return pga_rock * table_value(table, str(soil).strip().upper(), pga_rock)


# ---------------------------------------------------------------------------
# Multi-record statistics
# ---------------------------------------------------------------------------
@dataclass
class SpectrumStats:
    """Summary statistics of a set of spectra on a common period grid."""

    periods: np.ndarray
    mean: np.ndarray
    median: np.ndarray
    p16: np.ndarray
    p84: np.ndarray
    mean_plus_std: np.ndarray
    log_median: np.ndarray
    log_sigma: np.ndarray
    count: int


def _stack(curves: Sequence[np.ndarray]) -> np.ndarray:
    if not curves:
        raise ValueError("حداقل یک طیف لازم است.")
    array = np.vstack([np.asarray(c, dtype=float).ravel() for c in curves])
    if len({row.size for row in array}) != 1:
        raise ValueError("همه طیف‌ها باید روی شبکه دوره یکسان باشند.")
    if np.any(array < 0):
        raise ValueError("مقادیر طیفی نمی‌توانند منفی باشند.")
    return array


def spectrum_statistics(
    curves: Sequence[np.ndarray], periods: Sequence[float]
) -> SpectrumStats:
    """Mean, median, 16/84 percentiles and lognormal spread of several spectra."""
    array = _stack(curves)
    n = array.shape[0]
    per = np.asarray(periods, dtype=float).ravel()
    if per.size != array.shape[1]:
        raise ValueError("طول شبکهٔ دوره با طول طیف‌ها برابر نیست.")
    mean = array.mean(axis=0)
    std = array.std(axis=0, ddof=1) if n > 1 else np.zeros_like(mean)
    median = np.median(array, axis=0)
    p16 = np.percentile(array, 16, axis=0)
    p84 = np.percentile(array, 84, axis=0)
    # Lognormal fit: the geometric mean and the standard deviation of ln(Sa).
    safe = np.maximum(array, 1e-12)
    logs = np.log(safe)
    log_median = np.exp(logs.mean(axis=0))
    log_sigma = logs.std(axis=0, ddof=1) if n > 1 else np.zeros(logs.shape[1])
    return SpectrumStats(
        periods=per,
        mean=mean,
        median=median,
        p16=p16,
        p84=p84,
        mean_plus_std=mean + std,
        log_median=log_median,
        log_sigma=log_sigma,
        count=n,
    )


def mean_std_spectra(
    curves: Sequence[np.ndarray],
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Mean, standard deviation and ``mean + 1 std`` (legacy helper)."""
    array = _stack(curves)
    mean = array.mean(axis=0)
    std = array.std(axis=0, ddof=1) if array.shape[0] > 1 else np.zeros_like(mean)
    return mean, std, mean + std


@dataclass
class SoilGroup:
    name: str
    curves: list[np.ndarray]

    @property
    def count(self) -> int:
        return len(self.curves)

    @property
    def warning(self) -> str:
        if self.count < 3:
            return (
                f"گروه «{self.name}» فقط {self.count} رکورد دارد؛ میانگین و "
                "انحراف معیار با کمتر از ۳ رکورد معنادار نیست."
            )
        return ""


def group_by_soil(
    records: Sequence[tuple[str, np.ndarray]],
) -> dict[str, SoilGroup]:
    """Group normalised spectra by the user-entered soil description."""
    groups: dict[str, SoilGroup] = {}
    for soil, curve in records:
        key = (soil or "نامشخص").strip() or "نامشخص"
        groups.setdefault(key, SoilGroup(key, [])).curves.append(
            np.asarray(curve, dtype=float)
        )
    return groups


# ---------------------------------------------------------------------------
# Component combination
# ---------------------------------------------------------------------------
COMBINATION_RULES = ("srss", "percent30")


def combine_spectra(
    first: Sequence[float],
    second: Sequence[float],
    rule: str = "srss",
    percent: float = 30.0,
) -> np.ndarray:
    """Combine two horizontal components on a common period grid.

    ``srss``   : ``sqrt(a^2 + b^2)`` (square root of the sum of squares).
    ``percent30``: envelope of ``a + 0.3 b`` and ``b + 0.3 a`` (100/30 rule).
    """
    a = np.asarray(first, dtype=float).ravel()
    b = np.asarray(second, dtype=float).ravel()
    if a.size != b.size:
        raise ValueError("دو مؤلفه باید روی شبکه دوره یکسان باشند.")
    if not (0.0 < percent <= 100.0):
        raise ValueError("درصد قاعده باید بین ۰ و ۱۰۰ باشد.")
    if rule == "srss":
        return np.sqrt(a * a + b * b)
    if rule == "percent30":
        share = percent / 100.0
        return np.maximum(a + share * b, b + share * a)
    raise ValueError(f"قاعدهٔ ترکیب نامعتبر است: {rule}")


# ---------------------------------------------------------------------------
# Coefficient file
# ---------------------------------------------------------------------------
def load_coefficients(path: str | Path | None = None) -> dict:
    """Read the Standard 2800 coefficient file (built-in file by default)."""
    path = Path(path) if path is not None else DEFAULT_COEFFICIENTS_PATH
    if not path.exists():
        raise FileNotFoundError(f"فایل ضرایب پیدا نشد: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    for key in ("regions", "soil", "importance", "soil_tables"):
        if key in data and not isinstance(data[key], dict):
            raise ValueError(f"کلید «{key}» باید یک دیکشنری باشد.")
    return data


def save_coefficients(coefficients: Mapping, path: str | Path) -> Path:
    """Write a coefficient file (UTF-8, readable Persian, sorted keys off)."""
    path = Path(path)
    path.write_text(
        json.dumps(dict(coefficients), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return path


def available_soil_types(coefficients: Mapping) -> list[str]:
    """Soil keys present in a coefficient file (empty if not entered)."""
    found: list[str] = []
    legacy = coefficients.get("soil", {})
    if isinstance(legacy, dict):
        found.extend(str(key) for key, value in legacy.items() if isinstance(value, dict))
    tables = coefficients.get("soil_tables", {})
    rows = tables.get("fs", {}).get("rows", {})
    if isinstance(rows, dict):
        for key in rows:
            if str(key) not in found:
                found.append(str(key))
    return found


def importance_factor(coefficients: Mapping, group: str) -> float:
    """``Ie`` of building importance group ``1``..``4``."""
    table = coefficients.get("importance", {})
    key = str(group)
    if key not in table:
        raise ValueError(f"گروه اهمیت «{group}» در فایل ضرایب نیست.")
    return float(table[key])


def normalize_to_pga(sa_g: np.ndarray, pga_g: float) -> np.ndarray:
    """``Sa/PGA`` normalisation used to compare records of different amplitude."""
    if not (pga_g > 0):
        raise ValueError("PGA باید مثبت باشد.")
    return np.asarray(sa_g, dtype=float) / float(pga_g)
