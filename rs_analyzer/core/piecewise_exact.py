"""Exact response for a force that is piecewise linear between table points.

Each interval is solved in closed form (Nigam & Jennings, 1969); the final
displacement and velocity of one interval are the initial conditions of the
next, so the solution is exact for the interpolated load and independent of
the step size (the step only sets where the answer is reported).

Unlike :func:`rs_analyzer.core.engine.exact_sdof_response`, the time grid may
be non-uniform and the load is a *force*, not a ground acceleration.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

import numpy as np

from .engine import _exact_matrices


@dataclass
class PiecewiseResult:
    time: np.ndarray
    u: np.ndarray
    v: np.ndarray
    a_rel: np.ndarray
    peak_u: float
    peak_v: float


def _coefficients(dt: float, w: float, zeta: float) -> tuple[float, ...]:
    """A and B coefficients for one interval.

    The recurrence is shared with the ground-motion solver; this wrapper only
    turns its vectorised result into plain floats for the scalar loop below.
    """
    values = _exact_matrices(dt, np.asarray(w), np.asarray(zeta))
    return tuple(float(value) for value in values)


def piecewise_linear_response(
    time: Sequence[float],
    force: Sequence[float],
    mass: float,
    stiffness: float,
    zeta: float,
    u0: float = 0.0,
    v0: float = 0.0,
) -> PiecewiseResult:
    """Exact response to a piecewise-linear force table ``(time, force)``."""
    t = np.asarray(time, dtype=float).ravel()
    p = np.asarray(force, dtype=float).ravel()
    if t.size != p.size:
        raise ValueError("زمان و نیرو باید هم‌اندازه باشند.")
    if t.size < 2:
        raise ValueError("جدول بار باید حداقل دو نقطه داشته باشد.")
    if not np.all(np.diff(t) > 0):
        raise ValueError("زمان‌های جدول باید اکیداً صعودی باشند.")
    if not (mass > 0 and stiffness > 0):
        raise ValueError("جرم و سختی باید مثبت باشند.")
    if not (0.0 <= zeta < 1.0):
        raise ValueError("نسبت میرایی باید در بازه ۰ تا ۱ باشد.")

    w = math.sqrt(stiffness / mass)
    q = p / mass
    u = np.empty(t.size)
    v = np.empty(t.size)
    a_rel = np.empty(t.size)
    u[0] = float(u0)
    v[0] = float(v0)
    a_rel[0] = q[0] - 2.0 * zeta * w * v[0] - w * w * u[0]

    # The comparison grid of the Duhamel page repeats one table step thousands of
    # times, so the coefficients (which only depend on dt for this oscillator) are
    # computed once per distinct step instead of once per interval.
    coeffs: dict[float, tuple[float, ...]] = {}
    for i in range(t.size - 1):
        dt = float(t[i + 1] - t[i])
        matrix = coeffs.get(dt)
        if matrix is None:
            matrix = _coefficients(dt, w, zeta)
            coeffs[dt] = matrix
        a11, a12, a21, a22, b11, b12, b21, b22 = matrix
        u_new = a11 * u[i] + a12 * v[i] + b11 * q[i] + b12 * q[i + 1]
        v_new = a21 * u[i] + a22 * v[i] + b21 * q[i] + b22 * q[i + 1]
        u[i + 1] = u_new
        v[i + 1] = v_new
        a_rel[i + 1] = q[i + 1] - 2.0 * zeta * w * v_new - w * w * u_new

    return PiecewiseResult(
        time=t,
        u=u,
        v=v,
        a_rel=a_rel,
        peak_u=float(np.max(np.abs(u))),
        peak_v=float(np.max(np.abs(v))),
    )


def triangular_pulse_response(
    mass: float,
    stiffness: float,
    zeta: float,
    p0: float,
    t_rise: float,
    t_decay: float,
    duration: float,
    dt: float,
) -> PiecewiseResult:
    """Convenience: ramp ``0 -> p0`` at ``t_rise`` then back to zero."""
    t = np.arange(int(round(duration / dt)) + 1, dtype=float) * dt
    p = np.interp(t, [0.0, t_rise, t_decay], [0.0, p0, 0.0], left=0.0, right=0.0)
    return piecewise_linear_response(t, p, mass, stiffness, zeta)
