"""Design spectrum (three-branch shape) and multi-record statistics.

The three-branch shape is the generic one used by the Iranian seismic code
(Standard 2800) and by UBC/ASCE:

    0 <= T <= T0 :  Sa = 0.6 (SDS/T0) T + 0.4 SDS
    T0 <= T <= Ts:  Sa = SDS
    T >= Ts      :  Sa = SD1 / T
    T0 = 0.2 SD1/SDS ,  Ts = SD1/SDS

The numeric *coefficients* of Standard 2800 (region, soil type, importance
factor, ...) are **not** hardcoded here: they live in a user-editable JSON
file (see :func:`load_coefficients`) because the official values must be
taken from the code text, not from memory.  Without a coefficient file the
page stays inactive and only SDS/SD1 entered by the user are used.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import numpy as np


@dataclass
class DesignSpectrum:
    periods: np.ndarray
    sa_g: np.ndarray
    sds: float
    sd1: float
    t0: float
    ts: float


def design_spectrum_2800(
    periods: Sequence[float], sds: float, sd1: float
) -> DesignSpectrum:
    """Three-branch design spectrum from ``SDS`` and ``SD1`` (units of g)."""
    if not (sds > 0):
        raise ValueError("SDS باید مثبت باشد.")
    if not (sd1 > 0):
        raise ValueError("SD1 باید مثبت باشد.")
    per = np.asarray(periods, dtype=float).ravel()
    if per.size == 0:
        raise ValueError("فهرست دوره‌ها خالی است.")
    if np.any(per < 0):
        raise ValueError("دوره تناوب نمی‌تواند منفی باشد.")

    t0 = 0.2 * sd1 / sds
    ts = sd1 / sds
    sa = np.empty_like(per)
    zone1 = per <= t0
    zone2 = (per > t0) & (per <= ts)
    zone3 = per > ts
    sa[zone1] = 0.6 * (sds / t0) * per[zone1] + 0.4 * sds
    sa[zone2] = sds
    sa[zone3] = sd1 / per[zone3]
    return DesignSpectrum(
        periods=per, sa_g=sa, sds=float(sds), sd1=float(sd1), t0=t0, ts=ts
    )


def normalize_to_pga(sa_g: np.ndarray, pga_g: float) -> np.ndarray:
    """``Sa/PGA`` normalisation used to compare records of different amplitude."""
    if not (pga_g > 0):
        raise ValueError("PGA باید مثبت باشد.")
    return np.asarray(sa_g, dtype=float) / float(pga_g)


def mean_std_spectra(
    curves: Sequence[np.ndarray],
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Mean, standard deviation and ``mean + 1 std`` of same-length spectra."""
    if not curves:
        raise ValueError("حداقل یک طیف لازم است.")
    array = np.vstack([np.asarray(c, dtype=float).ravel() for c in curves])
    lengths = {row.size for row in array}
    if len(lengths) != 1:
        raise ValueError("همه طیف‌ها باید روی شبکه دوره یکسان باشند.")
    mean = np.mean(array, axis=0)
    std = np.std(array, axis=0, ddof=1) if array.shape[0] > 1 else np.zeros_like(mean)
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


def load_coefficients(path: str | Path) -> dict:
    """Read a user-editable Standard 2800 coefficient file.

    Expected (minimal) schema::

        {
          "note": "...",
          "regions": {"1": {"A": 0.35, "B": 0.30}},
          "soil": {"1": {...}},
          "importance": {"1": 1.0}
        }

    The file shipped with the project is a template with empty mappings; the
    page shows them as "not entered" until the user fills in the official
    values from the code.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"فایل ضرایب پیدا نشد: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    for key in ("regions", "soil", "importance"):
        if key in data and not isinstance(data[key], dict):
            raise ValueError(f"کلید «{key}» باید یک دیکشنری باشد.")
    return data


def available_soil_types(coefficients: dict) -> list[str]:
    """Soil keys present in a coefficient file (empty if not entered)."""
    soil = coefficients.get("soil", {})
    return [str(key) for key in soil if isinstance(soil[key], dict)]
