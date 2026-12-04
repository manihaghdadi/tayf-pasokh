"""Harmonic (sinusoidal) excitation of a linear SDOF system — closed form.

    m u'' + c u' + k u = p0 sin(Omega t)

with   w = sqrt(k/m),  beta = Omega/w,  zeta = c/(2 m w),
       w_D = w sqrt(1 - zeta^2),  u_st = p0/k.

The total response is the particular solution plus the homogeneous part that
satisfies the initial conditions; the steady-state response is the particular
solution alone.  Reference: Chopra, *Dynamics of Structures*, ch. 3, and
Humar, *Dynamics of Structures*, ch. 3.  The ``beta = 1, zeta = 0`` case is
handled with its limit (linear growth in time), never by dividing by zero.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


@dataclass
class HarmonicResult:
    """Response of one SDOF system to ``p0 sin(Omega t)``."""

    time: np.ndarray
    u_total: np.ndarray
    u_steady: np.ndarray
    u_transient: np.ndarray
    omega: float
    omega_d: float
    omega_exc: float
    beta: float
    zeta: float
    static_deflection: float
    amplitude: float           # steady-state amplitude rho
    dynamic_factor: float      # R_d
    phase_deg: float           # theta, 0..180
    resonant: bool

    @property
    def peak_u(self) -> float:
        return float(np.max(np.abs(self.u_total)))

    @property
    def steady_amplitude(self) -> float:
        return float(self.amplitude)

    @property
    def peak_dynamic_factor(self) -> float:
        if self.static_deflection == 0:
            return 0.0
        return self.peak_u / abs(self.static_deflection)


def _parameters(mass: float, stiffness: float, zeta: float) -> float:
    if not (mass > 0):
        raise ValueError("جرم باید مثبت باشد.")
    if not (stiffness > 0):
        raise ValueError("سختی باید مثبت باشد.")
    if not (0.0 <= zeta < 1.0):
        raise ValueError("نسبت میرایی باید در بازه ۰ تا ۱ باشد.")
    return math.sqrt(stiffness / mass)


def dynamic_factor(beta: np.ndarray | float, zeta: float) -> np.ndarray:
    """Steady-state amplification ``R_d = 1/sqrt((1-b^2)^2 + (2 zeta b)^2)``.

    At ``beta = 1, zeta = 0`` the factor is infinite (undamped resonance).
    """
    b = np.asarray(beta, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        return 1.0 / np.sqrt((1.0 - b * b) ** 2 + (2.0 * zeta * b) ** 2)


def phase_angle(beta: np.ndarray | float, zeta: float) -> np.ndarray:
    """Phase lag ``theta = atan2(2 zeta b, 1 - b^2)`` in radians (0..pi)."""
    b = np.asarray(beta, dtype=float)
    return np.arctan2(2.0 * zeta * b, 1.0 - b * b)


def resonance_peak(zeta: float) -> tuple[float, float]:
    """``(beta_peak, R_d,max)`` of the steady-state amplification curve.

    For ``zeta >= 1/sqrt(2)`` the curve has no interior maximum and the peak
    is the static value at ``beta = 0``.
    """
    if not (0.0 <= zeta < 1.0):
        raise ValueError("نسبت میرایی باید در بازه ۰ تا ۱ باشد.")
    if zeta >= 1.0 / math.sqrt(2.0):
        return 0.0, 1.0
    beta_peak = math.sqrt(max(1.0 - 2.0 * zeta * zeta, 0.0))
    peak = 1.0 / (2.0 * zeta * math.sqrt(max(1.0 - zeta * zeta, 1e-15)))
    return beta_peak, peak


def solve_harmonic(
    mass: float,
    stiffness: float,
    zeta: float,
    p0: float,
    omega_exc: float,
    duration: float | None = None,
    dt: float | None = None,
    u0: float = 0.0,
    v0: float = 0.0,
    n_cycles: float = 10.0,
) -> HarmonicResult:
    """Closed-form response to ``p0 sin(omega_exc t)`` with initial conditions.

    ``duration`` defaults to ``n_cycles`` periods of the excitation.  ``dt``
    defaults to that duration divided into 4000 steps.
    """
    w = _parameters(mass, stiffness, zeta)
    if not (omega_exc > 0):
        raise ValueError("فرکانس بار هارمونیک باید مثبت باشد.")
    if not (p0 > 0):
        raise ValueError("دامنه بار باید مثبت باشد.")

    beta = omega_exc / w
    wd = w * math.sqrt(max(1.0 - zeta * zeta, 0.0))
    static = p0 / stiffness

    if duration is None:
        duration = float(n_cycles) * 2.0 * math.pi / omega_exc
    if not (duration > 0):
        raise ValueError("مدت تحلیل باید مثبت باشد.")
    if dt is None:
        dt = duration / 4000.0

    t = np.arange(int(round(duration / dt)) + 1, dtype=float) * dt

    resonant = zeta < 1e-9 and abs(1.0 - beta * beta) < 1e-9
    if zeta < 1e-12:
        if resonant:
            u = 0.5 * static * (np.sin(w * t) - w * t * np.cos(w * t))
        else:
            u = static / (1.0 - beta * beta) * (
                np.sin(omega_exc * t) - beta * np.sin(w * t)
            )
        if u0 != 0.0 or v0 != 0.0:
            u = u + u0 * np.cos(w * t) + (v0 / w) * np.sin(w * t)
        if resonant:
            steady = 0.5 * static * (np.sin(w * t) - w * t * np.cos(w * t))
        else:
            steady = static * dynamic_factor(beta, 0.0) * np.sin(
                omega_exc * t - phase_angle(beta, 0.0)
            )
    else:
        den = (1.0 - beta * beta) ** 2 + (2.0 * zeta * beta) ** 2
        c_p = static * (1.0 - beta * beta) / den
        d_p = -static * (2.0 * zeta * beta) / den
        a_h = u0 - d_p
        b_h = (v0 + zeta * w * a_h - omega_exc * c_p) / wd
        u = (
            c_p * np.sin(omega_exc * t)
            + d_p * np.cos(omega_exc * t)
            + np.exp(-zeta * w * t) * (a_h * np.cos(wd * t) + b_h * np.sin(wd * t))
        )
        steady = static * dynamic_factor(beta, zeta) * np.sin(
            omega_exc * t - phase_angle(beta, zeta)
        )

    amplitude = float(static * dynamic_factor(beta, zeta))
    phase = float(math.degrees(phase_angle(beta, zeta)))
    return HarmonicResult(
        time=t,
        u_total=u,
        u_steady=steady,
        u_transient=u - steady,
        omega=w,
        omega_d=wd,
        omega_exc=omega_exc,
        beta=beta,
        zeta=zeta,
        static_deflection=static,
        amplitude=amplitude,
        dynamic_factor=float(dynamic_factor(beta, zeta)),
        phase_deg=phase,
        resonant=resonant,
    )


def solve_base_excitation(
    mass: float,
    stiffness: float,
    zeta: float,
    base_amplitude: float,
    omega_exc: float,
    **kwargs,
) -> HarmonicResult:
    """Relative displacement ``u`` for a harmonic base acceleration.

    ``a_g(t) = a0 sin(Omega t)`` gives ``u'' + 2 zeta w u' + w^2 u = -a_g``,
    i.e. the force problem with ``p(t) = -m a0 sin(Omega t)``.  The solution is
    therefore **minus** the one for ``+m a0 sin(Omega t)``: every displacement
    array is negated (initial conditions ``u0``/``v0`` are given for ``u`` and
    are negated before the call so they come out unchanged).

    ``amplitude``, ``dynamic_factor``, ``peak_u`` and ``static_deflection``
    (= ``m a0 / k`` as a magnitude) are not affected by the sign.
    ``phase_deg`` is the lag of ``u`` behind the effective force
    ``-m a_g(t)``; relative to ``a_g`` itself ``u`` is shifted by a further 180
    degrees.
    """
    if not (base_amplitude > 0):
        raise ValueError("دامنه شتاب پایه باید مثبت باشد.")
    kwargs = dict(kwargs)
    for key in ("u0", "v0"):
        if key in kwargs:
            kwargs[key] = -float(kwargs[key])
    forced = solve_harmonic(
        mass,
        stiffness,
        zeta,
        p0=mass * base_amplitude,
        omega_exc=omega_exc,
        **kwargs,
    )
    forced.u_total = -forced.u_total
    forced.u_steady = -forced.u_steady
    forced.u_transient = -forced.u_transient
    return forced


def frequency_response_table(
    betas: np.ndarray | list[float], zetas: list[float]
) -> dict[float, tuple[np.ndarray, np.ndarray]]:
    """``R_d(beta)`` and ``theta(beta)`` for each damping ratio (for plots)."""
    b = np.asarray(betas, dtype=float)
    table: dict[float, tuple[np.ndarray, np.ndarray]] = {}
    for z in zetas:
        table[float(z)] = (dynamic_factor(b, z), np.degrees(phase_angle(b, z)))
    return table
