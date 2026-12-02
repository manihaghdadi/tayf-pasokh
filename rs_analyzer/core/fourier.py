"""Fourier amplitude spectrum of a ground-motion record (FFT).

The amplitude is defined so that a harmonic component of amplitude ``A``
appears as ``A`` in the spectrum (one-sided, scaled by the window sum):

    |X_k| = 2 * |FFT(a * w)_k| / sum(w)

so the unit of the spectrum is the unit of the record (g).  Parseval's
theorem then reads ``sum(|X_k|^2)/2 ~= mean((a w)^2)`` and is checked by the
test suite.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


@dataclass
class FourierResult:
    freqs_hz: np.ndarray
    amplitude: np.ndarray
    period_s: np.ndarray
    dominant_hz: float
    dominant_amplitude: float
    window: str
    n_samples: int
    dt: float

    @property
    def dominant_period(self) -> float:
        return 1.0 / self.dominant_hz if self.dominant_hz > 0 else float("inf")


def _window(values: np.ndarray, kind: str) -> np.ndarray:
    n = values.size
    if kind in ("none", "rectangular", ""):
        return np.ones(n)
    if kind == "hann":
        return np.hanning(n)
    if kind == "hamming":
        return np.hamming(n)
    if kind == "tukey":
        ratio = 0.05
        edge = max(int(round(n * ratio)), 2)
        win = np.ones(n)
        ramp = 0.5 * (1.0 - np.cos(np.linspace(0.0, math.pi, edge)))
        win[:edge] = ramp
        win[-edge:] = ramp[::-1]
        return win
    raise ValueError(f"پنجره «{kind}» پشتیبانی نمی‌شود.")


def amplitude_spectrum(
    acc_g: np.ndarray,
    dt: float,
    window: str = "hann",
    smooth_points: int = 1,
    zero_pad: bool = False,
) -> FourierResult:
    """One-sided Fourier amplitude spectrum of an acceleration record."""
    if not (dt > 0):
        raise ValueError("گام زمانی باید بزرگ‌تر از صفر باشد.")
    a = np.asarray(acc_g, dtype=float).ravel()
    if a.size < 8:
        raise ValueError("برای طیف فوریه حداقل ۸ نمونه لازم است.")
    a = a - float(np.mean(a))
    win = _window(a, window)
    scaled = a * win
    n = scaled.size
    if zero_pad:
        n_fft = 1 << int(math.ceil(math.log2(n * 2)))
    else:
        n_fft = n

    spectrum = np.fft.rfft(scaled, n=n_fft)
    freqs = np.fft.rfftfreq(n_fft, dt)
    amplitude = 2.0 * np.abs(spectrum) / max(float(win.sum()), 1e-12)
    amplitude[0] *= 0.5
    if n_fft % 2 == 0:
        amplitude[-1] *= 0.5
    if smooth_points and smooth_points > 1:
        amplitude = moving_average(amplitude, int(smooth_points))

    period = np.divide(
        1.0, freqs, out=np.full_like(freqs, np.inf), where=freqs > 0
    )
    if amplitude.size > 1:
        index = int(np.argmax(amplitude[1:])) + 1
    else:  # pragma: no cover - guarded by the sample check above
        index = 0
    return FourierResult(
        freqs_hz=freqs,
        amplitude=amplitude,
        period_s=period,
        dominant_hz=float(freqs[index]),
        dominant_amplitude=float(amplitude[index]),
        window=window,
        n_samples=n,
        dt=dt,
    )


def moving_average(values: np.ndarray, points: int) -> np.ndarray:
    """Centred moving average with edge handling (window ``points``)."""
    arr = np.asarray(values, dtype=float)
    k = max(1, int(points))
    if k == 1 or arr.size < k:
        return arr
    kernel = np.ones(k) / k
    padded = np.pad(arr, (k // 2, k - 1 - k // 2), mode="edge")
    return np.convolve(padded, kernel, mode="valid")


def tripartite_values(
    periods: np.ndarray, sd: np.ndarray, psv: np.ndarray, psa_g: np.ndarray
) -> dict[str, np.ndarray]:
    """Values plotted on a D–V–A (tripartite) chart.

    Relations used: ``PSV = w Sd`` and ``PSA = w PSV`` (pseudo values).  On
    log axes these are straight lines of slope +1 and -1 against the period.
    """
    per = np.asarray(periods, dtype=float)
    omega = 2.0 * np.pi / per
    return {
        "period": per,
        "psa_g": np.asarray(psa_g, dtype=float),
        "psv": np.asarray(psv, dtype=float),
        "sd": np.asarray(sd, dtype=float),
        "psa_ms2": np.asarray(psa_g, dtype=float) * 9.80665,
        "omega": omega,
    }
