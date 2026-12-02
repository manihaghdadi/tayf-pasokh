"""Duhamel integral for an arbitrary force history, by numerical quadrature.

    u(t) = 1/(m w_D) * integral_0^t p(tau) e^(-zeta w (t-tau))
                                            sin(w_D (t-tau)) dtau

Using ``sin(w_D(t-tau)) = sin(w_D t) cos(w_D tau) - cos(w_D t) sin(w_D tau)``
the integral splits into two running integrals

    A(t) = 1/(m w_D) * integral p e^(zeta w tau) cos(w_D tau) dtau
    B(t) = 1/(m w_D) * integral p e^(zeta w tau) sin(w_D tau) dtau
    u(t) = e^(-zeta w t) [ A(t) sin(w_D t) - B(t) cos(w_D t) ]

which are evaluated with the trapezoidal rule or composite Simpson's rule.
Reference: Chopra, *Dynamics of Structures*, ch. 4 (Duhamel integral).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

import numpy as np

METHODS = ("trapezoid", "simpson")


@dataclass
class DuhamelResult:
    time: np.ndarray
    u: np.ndarray
    a_integral: np.ndarray
    b_integral: np.ndarray
    method: str
    dt: float

    @property
    def peak_u(self) -> float:
        return float(np.max(np.abs(self.u)))


def _cumulative_trapezoid(y: np.ndarray, dt: float) -> np.ndarray:
    out = np.zeros(y.size, dtype=float)
    if y.size > 1:
        out[1:] = np.cumsum(0.5 * (y[1:] + y[:-1]) * dt)
    return out


def _cumulative_simpson(y: np.ndarray, dt: float) -> np.ndarray:
    """Composite Simpson on completed pairs of intervals, trapezoid on the tail.

    For an even number of intervals Simpson's rule is used; when the running
    count is odd the last interval is added with the trapezoidal rule so the
    result stays continuous (the documented behaviour of the page).
    """
    n = y.size
    out = np.zeros(n, dtype=float)
    simpson = 0.0
    for i in range(1, n):
        if i % 2 == 1:
            # The last interval of an odd run is not part of a Simpson panel;
            # add it to the Simpson total without folding it back in, or the
            # interval would be counted twice.
            out[i] = simpson + 0.5 * dt * (y[i - 1] + y[i])
        else:
            simpson += dt / 3.0 * (y[i - 2] + 4.0 * y[i - 1] + y[i])
            out[i] = simpson
    return out


def duhamel_response(
    force: Sequence[float],
    dt: float,
    mass: float,
    stiffness: float,
    zeta: float,
    u0: float = 0.0,
    v0: float = 0.0,
    method: str = "trapezoid",
) -> DuhamelResult:
    """Response ``u(t)`` to a force history sampled at a constant ``dt``."""
    if not (mass > 0 and stiffness > 0):
        raise ValueError("جرم و سختی باید مثبت باشند.")
    if not (0.0 <= zeta < 1.0):
        raise ValueError("نسبت میرایی باید در بازه ۰ تا ۱ باشد.")
    if not (dt > 0):
        raise ValueError("گام زمانی باید بزرگ‌تر از صفر باشد.")
    if method not in METHODS:
        raise ValueError("روش انتگرال‌گیری باید «trapezoid» یا «simpson» باشد.")

    p = np.asarray(force, dtype=float).ravel()
    if p.size < 2:
        raise ValueError("تاریخچه بار باید حداقل دو نمونه داشته باشد.")

    w = math.sqrt(stiffness / mass)
    wd = w * math.sqrt(max(1.0 - zeta * zeta, 0.0))
    t = np.arange(p.size, dtype=float) * dt

    integrand_a = p * np.exp(zeta * w * t) * np.cos(wd * t)
    integrand_b = p * np.exp(zeta * w * t) * np.sin(wd * t)
    integrator = _cumulative_trapezoid if method == "trapezoid" else _cumulative_simpson
    a_int = integrator(integrand_a, dt) / (mass * wd)
    b_int = integrator(integrand_b, dt) / (mass * wd)

    decay = np.exp(-zeta * w * t)
    u = decay * (a_int * np.sin(wd * t) - b_int * np.cos(wd * t))
    u = u + decay * (
        u0 * np.cos(wd * t) + (v0 + zeta * w * u0) / wd * np.sin(wd * t)
    )
    return DuhamelResult(
        time=t, u=u, a_integral=a_int, b_integral=b_int, method=method, dt=dt
    )


def pulses(
    duration: float,
    dt: float,
    kind: str = "triangular",
    amplitude: float = 1.0,
    t_rise: float | None = None,
    t_decay: float | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Build a simple force pulse ``(time, force)`` for demos and tests.

    Kinds: ``rectangular``, ``triangular`` (ramp up, back to zero),
    ``half_sine`` and ``ramp`` (ramp to the amplitude and hold).
    """
    if not (duration > 0 and dt > 0):
        raise ValueError("مدت و گام زمانی باید مثبت باشند.")
    t = np.arange(int(round(duration / dt)) + 1, dtype=float) * dt
    if kind == "rectangular":
        p = np.where(t < duration, amplitude, 0.0)
    elif kind == "triangular":
        rise = t_rise if t_rise is not None else duration / 3.0
        decay = t_decay if t_decay is not None else duration
        if not (0 < rise <= decay <= duration):
            raise ValueError("زمان‌های بالا و پایین مثلثی معتبر نیستند.")
        p = np.where(
            t <= rise,
            amplitude * t / rise,
            np.where(t <= decay, amplitude * (decay - t) / (decay - rise), 0.0),
        )
    elif kind == "half_sine":
        p = np.where(t <= duration, amplitude * np.sin(math.pi * t / duration), 0.0)
    elif kind == "ramp":
        rise = t_rise if t_rise is not None else duration
        p = np.where(t <= rise, amplitude * t / rise, amplitude)
    else:
        raise ValueError("نوع پالس ناشناخته است.")
    return t, np.asarray(p, dtype=float)
