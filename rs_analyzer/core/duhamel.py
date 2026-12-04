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
    ab_overflow: bool = False

    @property
    def peak_u(self) -> float:
        return float(np.max(np.abs(self.u)))


# The textbook A(t), B(t) carry the growing factor e^(+zeta w tau); for large
# zeta*w*t they overflow (u itself is fine because it is multiplied by
# e^(-zeta w t)).  The integrals are therefore accumulated in the *decayed*
# frame  D(t) = e^(-zeta w t) * integral(...)  with the recursion below, which
# is algebraically identical to the same quadrature rule applied to the growing
# integrand but never leaves the range of a float.
_EXP_LIMIT = 700.0  # exp() overflows a float64 at about 709


def _decayed_trapezoid(f: np.ndarray, dt: float, a: float) -> np.ndarray:
    """D_n = e^(-zeta w t_n) * trapezoid(f(tau) e^(zeta w tau)) on 0..t_n."""
    n = f.size
    out = np.zeros(n, dtype=float)
    r = math.exp(-a)
    half = 0.5 * dt
    acc = 0.0
    for i in range(1, n):
        acc = r * acc + half * (r * f[i - 1] + f[i])
        out[i] = acc
    return out


def _decayed_simpson(f: np.ndarray, dt: float, a: float) -> np.ndarray:
    """Composite Simpson on completed pairs, trapezoid on an odd last interval.

    Same layout as before: at an even index the Simpson total of the completed
    panels; at an odd index that total plus one trapezoid interval (the
    interval is not folded into the Simpson total, so it is never counted twice).
    """
    n = f.size
    out = np.zeros(n, dtype=float)
    r1 = math.exp(-a)
    r2 = math.exp(-2.0 * a)
    simpson = 0.0
    for i in range(1, n):
        if i % 2 == 1:
            out[i] = r1 * simpson + 0.5 * dt * (r1 * f[i - 1] + f[i])
        else:
            simpson = r2 * simpson + dt / 3.0 * (
                r2 * f[i - 2] + 4.0 * r1 * f[i - 1] + f[i]
            )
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
    """Response ``u(t)`` to a force history sampled at a constant ``dt``.

    ``a_integral``/``b_integral`` are the textbook ``A(t)`` and ``B(t)``; where
    ``zeta*w*t`` is so large that they cannot be represented (> e^700) they are
    ``NaN`` and ``ab_overflow`` is ``True``.  ``u`` is unaffected.
    """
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
    a = zeta * w * dt

    integrator = _decayed_trapezoid if method == "trapezoid" else _decayed_simpson
    dc = integrator(p * np.cos(wd * t), dt, a) / (mass * wd)
    ds = integrator(p * np.sin(wd * t), dt, a) / (mass * wd)

    # u = e^(-zeta w t) [A sin(wd t) - B cos(wd t)] = Dc sin(wd t) - Ds cos(wd t)
    u = dc * np.sin(wd * t) - ds * np.cos(wd * t)
    decay = np.exp(-zeta * w * t)
    u = u + decay * (
        u0 * np.cos(wd * t) + (v0 + zeta * w * u0) / wd * np.sin(wd * t)
    )

    growth_arg = zeta * w * t
    safe = growth_arg <= _EXP_LIMIT
    a_int = np.full(p.size, np.nan)
    b_int = np.full(p.size, np.nan)
    growth = np.exp(np.where(safe, growth_arg, 0.0))
    a_int[safe] = (dc * growth)[safe]
    b_int[safe] = (ds * growth)[safe]
    return DuhamelResult(
        time=t,
        u=u,
        a_integral=a_int,
        b_integral=b_int,
        method=method,
        dt=dt,
        ab_overflow=bool(np.any(~safe)),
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
