"""Nonlinear (bilinear hysteretic) SDOF response and inelastic spectra.

Model
-----
A single-degree-of-freedom oscillator of unit mass with a **bilinear
kinematic-hardening** restoring force::

    f_s = alpha * k * u + (1 - alpha) * k * z ,     k = omega^2
    z   = u - u_p ,                                 |z| <= u_y

``z`` is the elastic part of the deformation and ``u_p`` the plastic part, so
the model is exactly the classic bilinear hysteresis: initial slope ``k``,
yield displacement ``u_y``, post-yield stiffness ``alpha * k``.  ``alpha = 0``
is elastic-perfectly-plastic behaviour.

The equation of motion is integrated with Newmark's constant-average-
acceleration scheme (``beta = 1/4``, ``gamma = 1/2``) and a Newton iteration
inside each step.  The tangent stiffness is ``k`` while the step is elastic
and ``alpha * k`` while it is yielding, and the plastic part is integrated
with a closest-point (return-mapping) projection on ``|z| <= u_y``, so the
yield surface is never violated.

Every run returns the energy balance of the step-by-step solution::

    E_kinetic + integral(f_s du) + E_damping = -integral(a_g du)

which is an independent check of the integration (the validation suite uses
it).  The hysteretic part is ``integral(f_s du)`` minus the recoverable
strain energy ``0.5*alpha*k*u^2 + 0.5*(1-alpha)*k*z^2``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

import numpy as np

BETA = 0.25
GAMMA = 0.5
MAX_ITERATIONS = 30
RESIDUAL_TOL = 1e-10       # relative to the peak excitation amplitude


@dataclass
class BilinearResponse:
    """Response history of one bilinear oscillator."""

    period: float
    damping: float
    yield_disp: float
    hardening: float
    time: np.ndarray
    u: np.ndarray
    v: np.ndarray
    a_rel: np.ndarray
    a_abs: np.ndarray
    f_s: np.ndarray
    z: np.ndarray
    plastic_disp: np.ndarray
    input_energy: float
    damping_energy: float
    hysteretic_energy: float
    energy_error: float
    iterations: int
    yielded: bool

    @property
    def peak_u(self) -> float:
        return float(np.max(np.abs(self.u)))

    @property
    def ductility(self) -> float:
        return self.peak_u / self.yield_disp if self.yield_disp > 0 else float("inf")

    @property
    def peak_force(self) -> float:
        return float(np.max(np.abs(self.f_s)))


def bilinear_response(
    acc_ms2: np.ndarray,
    dt: float,
    period: float,
    damping: float,
    yield_disp: float,
    hardening: float = 0.0,
) -> BilinearResponse:
    """Integrate one bilinear oscillator under a ground acceleration record."""
    ag = np.asarray(acc_ms2, dtype=float).ravel()
    n = ag.size
    if n < 2:
        raise ValueError("برای تحلیل حداقل دو نمونه لازم است.")
    if not (period > 0):
        raise ValueError("دوره تناوب باید مثبت باشد.")
    if not (0.0 <= damping < 1.0):
        raise ValueError("نسبت میرایی باید در بازه ۰ تا ۱ باشد.")
    if not (yield_disp > 0):
        raise ValueError("جابه‌جایی تسلیم باید مثبت باشد.")
    if not (0.0 <= hardening <= 1.0):
        raise ValueError("نسبت سختی پس از تسلیم باید بین ۰ و ۱ باشد.")
    if not (dt > 0):
        raise ValueError("گام زمانی باید بزرگ‌تر از صفر باشد.")

    w = 2.0 * math.pi / period
    k = w * w
    c = 2.0 * damping * w
    alpha = float(hardening)
    uy = float(yield_disp)

    a0 = 1.0 / (BETA * dt * dt)
    a1 = GAMMA / (BETA * dt)
    a2 = 1.0 / (BETA * dt)
    a3 = 1.0 / (2.0 * BETA) - 1.0
    keff_elastic = a0 + c * a1 + k
    keff_plastic = a0 + c * a1 + alpha * k

    u = np.empty(n)
    v = np.empty(n)
    a_rel = np.empty(n)
    f_arr = np.empty(n)
    z_arr = np.empty(n)
    up_arr = np.empty(n)

    u_prev = 0.0
    v_prev = 0.0
    z_prev = 0.0
    a_prev = -float(ag[0])
    f_prev = 0.0

    u[0] = 0.0
    v[0] = 0.0
    a_rel[0] = a_prev
    f_arr[0] = 0.0
    z_arr[0] = 0.0
    up_arr[0] = 0.0

    scale = max(float(np.max(np.abs(ag))), 1.0)
    tol = RESIDUAL_TOL * scale

    input_energy = 0.0
    damping_energy = 0.0
    internal_energy = 0.0
    iterations_total = 0
    yielded = False

    ag_list = ag.tolist()
    for i in range(n - 1):
        p_prev = -ag_list[i]
        p_new = -ag_list[i + 1]

        # Predictor: constant velocity from the previous step.
        u_new = u_prev + dt * v_prev
        du = u_new - u_prev
        converged = False
        stiff_plastic = False
        for _it in range(MAX_ITERATIONS):
            z_trial = z_prev + du
            if abs(z_trial) <= uy:
                z_new = z_trial
                k_tan = k
                f_new = alpha * k * u_new + (1.0 - alpha) * k * z_new
                stiff_plastic = False
            else:
                z_new = math.copysign(uy, z_trial)
                k_tan = alpha * k
                f_new = alpha * k * u_new + (1.0 - alpha) * k * z_new
                stiff_plastic = True
                yielded = True

            acc = a0 * du - a2 * v_prev - a3 * a_prev
            vel = v_prev + dt * ((1.0 - GAMMA) * a_prev + GAMMA * acc)
            residual = acc + c * vel + f_new - p_new
            if abs(residual) <= tol:
                converged = True
                break
            keff = keff_plastic if stiff_plastic else keff_elastic
            du -= residual / keff
            u_new = u_prev + du

        if not converged:  # pragma: no cover - only for pathological input
            raise RuntimeError(
                "همگرایی نیوتن در گام تسلیم به دست نیامد؛ گام زمانی را کوچک‌تر کنید."
            )
        iterations_total += _it + 1

        # Recompute the state with the converged displacement.
        z_trial = z_prev + du
        if abs(z_trial) <= uy:
            z_new = z_trial
            f_new = alpha * k * u_new + (1.0 - alpha) * k * z_new
        else:
            z_new = math.copysign(uy, z_trial)
            f_new = alpha * k * u_new + (1.0 - alpha) * k * z_new

        acc = a0 * du - a2 * v_prev - a3 * a_prev
        vel = v_prev + dt * ((1.0 - GAMMA) * a_prev + GAMMA * acc)

        u[i + 1] = u_new
        v[i + 1] = vel
        a_rel[i + 1] = acc
        f_arr[i + 1] = f_new
        z_arr[i + 1] = z_new
        up_arr[i + 1] = u_new - z_new

        # Energy accounting (trapezoidal rule on each step).
        input_energy += 0.5 * (p_prev + p_new) * du
        damping_energy += 0.5 * (v_prev * v_prev + vel * vel) * c * dt
        internal_energy += 0.5 * (f_prev + f_new) * du

        u_prev, v_prev, a_prev, f_prev = u_new, vel, acc, f_new
        z_prev = z_new

    u_end = float(u[-1])
    z_end = float(z_arr[-1])
    strain_end = 0.5 * alpha * k * u_end * u_end + 0.5 * (1.0 - alpha) * k * z_end * z_end
    kinetic_end = 0.5 * float(v[-1]) ** 2
    balance = kinetic_end + internal_energy + damping_energy - input_energy
    denominator = max(abs(input_energy), 1e-12)

    return BilinearResponse(
        period=float(period),
        damping=float(damping),
        yield_disp=uy,
        hardening=alpha,
        time=np.arange(n, dtype=float) * dt,
        u=u,
        v=v,
        a_rel=a_rel,
        a_abs=a_rel + ag,
        f_s=f_arr,
        z=z_arr,
        plastic_disp=up_arr,
        input_energy=float(input_energy),
        damping_energy=float(damping_energy),
        hysteretic_energy=float(internal_energy - strain_end),
        energy_error=float(abs(balance) / denominator),
        iterations=iterations_total,
        yielded=yielded,
    )


@dataclass
class InelasticSpectrum:
    """Peak inelastic response for every period."""

    periods: np.ndarray
    peak_u: np.ndarray
    ductility: np.ndarray
    peak_force: np.ndarray
    hysteretic_energy: np.ndarray
    yield_disp: float
    hardening: float
    damping: float

    def to_rows(self) -> list[tuple[float, ...]]:
        return [
            (
                float(self.periods[i]),
                float(self.peak_u[i]),
                float(self.ductility[i]),
                float(self.peak_force[i]),
                float(self.hysteretic_energy[i]),
            )
            for i in range(self.periods.size)
        ]


def bilinear_spectrum(
    acc_ms2: np.ndarray,
    dt: float,
    periods: Sequence[float],
    damping: float,
    yield_disp: float,
    hardening: float = 0.0,
    progress=None,
) -> InelasticSpectrum:
    """Peak displacement and ductility demand of a bilinear oscillator."""
    per = np.asarray(periods, dtype=float).ravel()
    if per.size == 0:
        raise ValueError("فهرست دوره‌ها خالی است.")
    if np.any(per <= 0):
        raise ValueError("دوره تناوب باید مثبت باشد.")
    peak_u = np.empty(per.size)
    duct = np.empty(per.size)
    force = np.empty(per.size)
    energy = np.empty(per.size)
    for index, period in enumerate(per):
        response = bilinear_response(
            acc_ms2, dt, float(period), damping, yield_disp, hardening
        )
        peak_u[index] = response.peak_u
        duct[index] = response.ductility
        force[index] = response.peak_force
        energy[index] = response.hysteretic_energy
        if progress is not None:
            progress(index + 1, per.size)
    return InelasticSpectrum(
        periods=per,
        peak_u=peak_u,
        ductility=duct,
        peak_force=force,
        hysteretic_energy=energy,
        yield_disp=float(yield_disp),
        hardening=float(hardening),
        damping=float(damping),
    )
