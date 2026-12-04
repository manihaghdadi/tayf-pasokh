"""Numerical core: linear SDOF response history and response spectra.

Method
------
The spectrum solver uses the **exact** solution of the equation of motion for
a load that varies linearly between the record samples (Nigam & Jennings,
1969, *Earthquake Engineering and Structural Dynamics*; also Chopra, "Dynamics
of Structures", ch. 5).  For each period the record is resampled so that at
least ``points_per_period`` samples fall inside one period; resampling a
piecewise-linear record reproduces exactly the same load function, so the
extra samples only refine where the peak of the response is located.

    u'' + 2*zeta*w*u' + w^2*u = -a_g(t)        (unit mass)

``newmark_beta`` is kept as an independent integrator (constant average
acceleration, beta = 1/4, gamma = 1/2) for the comparison pages and as the
reference used by the test suite.  All quantities are relative
displacements/velocities unless stated otherwise; the absolute acceleration
is a_rel + a_g.

Units: acceleration input in m/s^2, dt in s, period in s, displacement in m,
velocity in m/s.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Callable, Sequence

import numpy as np

try:  # SciPy is used only for the C-speed recursion of the exact solver.
    from scipy.signal import lfilter as _lfilter
except Exception:  # pragma: no cover - SciPy is an optional accelerator
    _lfilter = None

G = 9.80665                 # standard gravity, m/s^2
BETA = 0.25                 # Newmark average-acceleration coefficient
GAMMA = 0.5

POINTS_PER_PERIOD = 64      # exact-solver resampling target
MAX_REFINEMENT = 64         # upper bound of the sub-sampling factor

ProgressFn = Callable[[int, str], None]
CancelFn = Callable[[], bool]


class AnalysisCancelled(RuntimeError):
    """Raised when the user cancels a running analysis."""


@dataclass
class MotionData:
    """A ground acceleration record sampled at a constant time step."""

    acc_g: np.ndarray
    dt: float
    source: str = "داده نمونه (مصنوعی)"
    note: str = ""

    def __post_init__(self) -> None:
        self.acc_g = np.asarray(self.acc_g, dtype=float).ravel()
        if self.acc_g.size < 3:
            raise ValueError("رکورد شتاب باید حداقل ۳ نمونه داشته باشد.")
        if not np.all(np.isfinite(self.acc_g)):
            raise ValueError("رکورد شتاب شامل مقدار نامعتبر (NaN یا بی‌نهایت) است.")
        if not (self.dt > 0):
            raise ValueError("گام زمانی باید بزرگ‌تر از صفر باشد.")

    @property
    def n(self) -> int:
        return int(self.acc_g.size)

    @property
    def duration(self) -> float:
        return (self.n - 1) * self.dt

    def time(self) -> np.ndarray:
        return np.arange(self.n, dtype=float) * self.dt

    def acc_ms2(self) -> np.ndarray:
        return self.acc_g * G

    @property
    def pga_g(self) -> float:
        return float(np.max(np.abs(self.acc_g)))


@dataclass
class SdofResponse:
    """Full response history of one SDOF oscillator."""

    period: float
    damping: float
    time: np.ndarray
    u: np.ndarray          # relative displacement, m
    v: np.ndarray          # relative velocity, m/s
    a_rel: np.ndarray      # relative acceleration, m/s^2
    a_abs: np.ndarray      # absolute acceleration, m/s^2


# ---------------------------------------------------------------------------
# Newmark-beta (independent reference integrator)
# ---------------------------------------------------------------------------
def newmark_beta(
    acc_ms2: np.ndarray,
    dt: float,
    period: float,
    damping: float,
    u0: float = 0.0,
    v0: float = 0.0,
) -> SdofResponse:
    """Integrate one linear SDOF oscillator with the Newmark-beta method.

    ``damping`` is the damping ratio (0.05 for 5 %), not a percentage.
    """
    ag = np.asarray(acc_ms2, dtype=float).ravel()
    n = ag.size
    if n < 2:
        raise ValueError("برای تحلیل حداقل دو نمونه لازم است.")
    if not (period > 0):
        raise ValueError("دوره تناوب باید مثبت باشد.")
    if not (0.0 <= damping < 1.0):
        raise ValueError("نسبت میرایی باید در بازه ۰ تا ۱ باشد.")
    if not (dt > 0):
        raise ValueError("گام زمانی باید بزرگ‌تر از صفر باشد.")

    w = 2.0 * math.pi / period
    k = w * w                     # stiffness for unit mass
    c = 2.0 * damping * w         # damping coefficient for unit mass

    c0 = 1.0 / (BETA * dt * dt)
    c1 = GAMMA / (BETA * dt)
    c2 = 1.0 / (BETA * dt)
    c3 = 1.0 / (2.0 * BETA) - 1.0
    c4 = GAMMA / BETA - 1.0
    c5 = dt * (GAMMA / (2.0 * BETA) - 1.0)
    k_eff = k + c0 + c1 * c

    u = [0.0] * n
    v = [0.0] * n
    a = [0.0] * n

    u_prev = float(u0)
    v_prev = float(v0)
    a_prev = -ag[0] - c * v_prev - k * u_prev
    u[0] = u_prev
    v[0] = v_prev
    a[0] = a_prev

    ag_list = ag.tolist()
    for i in range(n - 1):
        p_eff = (
            -ag_list[i + 1]
            + c0 * u_prev
            + c2 * v_prev
            + c3 * a_prev
            + c * (c1 * u_prev + c4 * v_prev + c5 * a_prev)
        )
        u_new = p_eff / k_eff
        a_new = c0 * (u_new - u_prev) - c2 * v_prev - c3 * a_prev
        v_new = v_prev + dt * ((1.0 - GAMMA) * a_prev + GAMMA * a_new)
        u[i + 1] = u_new
        v[i + 1] = v_new
        a[i + 1] = a_new
        u_prev, v_prev, a_prev = u_new, v_new, a_new

    u_arr = np.asarray(u)
    v_arr = np.asarray(v)
    a_arr = np.asarray(a)
    return SdofResponse(
        period=period,
        damping=damping,
        time=np.arange(n, dtype=float) * dt,
        u=u_arr,
        v=v_arr,
        a_rel=a_arr,
        a_abs=a_arr + ag,
    )


# ---------------------------------------------------------------------------
# Exact (Nigam-Jennings) solver, vectorised over many oscillators
# ---------------------------------------------------------------------------
def _exact_matrices(
    dt: float, omega: np.ndarray, damping: np.ndarray
) -> tuple[np.ndarray, ...]:
    """State-transition and load coefficients for a linear load per step.

    For ``u'' + 2*zeta*w*u' + w^2*u = p`` with ``p`` linear on one step::

        u_{i+1} = A11 u_i + A12 v_i + B11 p_i + B12 p_{i+1}
        v_{i+1} = A21 u_i + A22 v_i + B21 p_i + B22 p_{i+1}

    ``omega`` and ``damping`` are arrays broadcast against each other.
    """
    a = damping * omega
    root = np.sqrt(np.maximum(1.0 - damping * damping, 1e-14))
    b = omega * root
    angle = b * dt
    eb = np.exp(-a * dt)
    cos_a = np.cos(angle)
    sin_a = np.sin(angle)

    small = angle < 1e-7
    safe_b = np.where(small, 1.0, b)
    sin_over_b = np.where(small, dt - angle * angle * dt / 6.0, sin_a / safe_b)
    a_over_b_sin = np.where(small, a * dt, (a / safe_b) * sin_a)
    w2_over_b_sin = np.where(
        small, omega * omega * dt, (omega * omega / safe_b) * sin_a
    )

    a11 = eb * (cos_a + a_over_b_sin)
    a12 = eb * sin_over_b
    a21 = -eb * w2_over_b_sin
    a22 = eb * (cos_a - a_over_b_sin)

    w2 = omega * omega
    c2 = 1.0 / w2
    c3 = -2.0 * damping / (w2 * omega)

    term_u = ((1.0 - a11) * c3 - a12 * c2) / dt
    b11 = -a11 * c2 - term_u
    b12 = c2 + term_u

    term_v = (c2 - a21 * c3 - a22 * c2) / dt
    b21 = -a21 * c2 - term_v
    b22 = term_v
    return a11, a12, a21, a22, b11, b12, b21, b22


def exact_sdof_response(
    acc_ms2: np.ndarray,
    dt: float,
    period: float,
    damping: float,
    u0: float = 0.0,
    v0: float = 0.0,
    points_per_period: int = POINTS_PER_PERIOD,
) -> SdofResponse:
    """Exact response history of one oscillator (piecewise-linear ground motion).

    The returned history is sampled on the refined grid used internally
    (``dt / factor``), so the peak values are resolved even for periods close
    to the record step.
    """
    if not (period > 0):
        raise ValueError("دوره تناوب باید مثبت باشد.")
    if not (0.0 <= damping < 1.0):
        raise ValueError("نسبت میرایی باید در بازه ۰ تا ۱ باشد.")
    if not (dt > 0):
        raise ValueError("گام زمانی باید بزرگ‌تر از صفر باشد.")
    ag = np.asarray(acc_ms2, dtype=float).ravel()
    if ag.size < 2:
        raise ValueError("برای تحلیل حداقل دو نمونه لازم است.")
    points = max(1, int(points_per_period))
    factor = max(1, min(MAX_REFINEMENT, int(np.ceil(points * dt / period))))
    load = _refine_load(ag, dt, factor)
    dt_eff = dt / factor

    w = 2.0 * math.pi / period
    mats = _exact_matrices(
        dt_eff, np.asarray([[w]]), np.asarray([[float(damping)]])
    )
    a11, a12, a21, a22, b11, b12, b21, b22 = (
        float(np.ravel(m)[0]) for m in mats
    )
    n = load.size
    p = -load
    u = np.empty(n)
    v = np.empty(n)
    a_abs = np.empty(n)
    w2 = w * w
    c = 2.0 * damping * w
    u[0] = float(u0)
    v[0] = float(v0)
    a_abs[0] = -(w2 * u[0] + c * v[0])
    p_list = p.tolist()
    for i in range(n - 1):
        pi = p_list[i]
        pn = p_list[i + 1]
        u_new = a11 * u[i] + a12 * v[i] + b11 * pi + b12 * pn
        v_new = a21 * u[i] + a22 * v[i] + b21 * pi + b22 * pn
        u[i + 1] = u_new
        v[i + 1] = v_new
        a_abs[i + 1] = -(w2 * u_new + c * v_new)
    return SdofResponse(
        period=float(period),
        damping=float(damping),
        time=np.arange(n, dtype=float) * dt_eff,
        u=u,
        v=v,
        a_rel=a_abs - load,
        a_abs=a_abs,
    )


def _refine_load(ag: np.ndarray, dt: float, factor: int) -> np.ndarray:
    """Sample the piecewise-linear record on a grid ``dt / factor``.

    Linear interpolation of a piecewise-linear function reproduces the same
    function exactly; it only adds evaluation points.
    """
    if factor <= 1:
        return ag
    n = ag.size
    t_old = np.arange(n, dtype=float) * dt
    count = (n - 1) * factor + 1
    t_new = np.arange(count, dtype=float) * (dt / factor)
    return np.interp(t_new, t_old, ag)


def _exact_peaks(
    load: np.ndarray,
    dt_eff: float,
    omega: np.ndarray,
    zeta: np.ndarray,
    cancel: CancelFn | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Peak |u|, |v| and |a_abs| of many oscillators sharing one load grid.

    ``omega`` and ``zeta`` broadcast against each other, so a block of periods
    times a block of damping ratios is integrated in a single numpy pass.
    """
    mats = _exact_matrices(dt_eff, omega, zeta)
    a11, a12, a21, a22, b11, b12, b21, b22 = mats
    p = -np.asarray(load, dtype=float)
    n = p.size
    shape = a11.shape
    u = np.zeros(shape, dtype=float)
    v = np.zeros(shape, dtype=float)
    w2 = omega * omega
    c = 2.0 * zeta * omega

    peak_u2 = np.zeros(shape, dtype=float)
    peak_v2 = np.zeros(shape, dtype=float)
    peak_a2 = np.zeros(shape, dtype=float)
    p_list = p.tolist()
    for i in range(n - 1):
        if cancel is not None and (i & 255) == 0 and cancel():
            raise AnalysisCancelled("تحلیل توسط کاربر لغو شد.")
        pi = p_list[i]
        pn = p_list[i + 1]
        u_new = a11 * u
        u_new += a12 * v
        u_new += b11 * pi
        u_new += b12 * pn
        v_new = a21 * u
        v_new += a22 * v
        v_new += b21 * pi
        v_new += b22 * pn
        u, v = u_new, v_new
        np.maximum(peak_u2, u * u, out=peak_u2)
        np.maximum(peak_v2, v * v, out=peak_v2)
        acc = -(w2 * u + c * v)
        np.maximum(peak_a2, acc * acc, out=peak_a2)
    return np.sqrt(peak_u2), np.sqrt(peak_v2), np.sqrt(peak_a2)


def _subsample_factors(
    periods: np.ndarray,
    dt: float,
    points_per_period: int = POINTS_PER_PERIOD,
) -> np.ndarray:
    """Smallest power-of-two refinement that gives >= points per period."""
    need = np.ceil(points_per_period * dt / periods)
    need = np.clip(need, 1.0, float(MAX_REFINEMENT))
    power = np.ceil(np.log2(need))
    return (2.0 ** power).astype(int)


@dataclass
class SpectrumResult:
    """Response spectrum for a single damping ratio."""

    damping: float                 # damping ratio (0.05)
    periods: np.ndarray
    sd: np.ndarray                 # spectral displacement, m
    psv: np.ndarray                # pseudo spectral velocity, m/s   (= w * Sd)
    psa: np.ndarray                # pseudo spectral acceleration, m/s^2 (= w^2 * Sd)
    v_rel_peak: np.ndarray         # peak relative velocity from the time history, m/s
    a_abs_peak: np.ndarray         # peak absolute acceleration from the time history, m/s^2
    method: str = "exact"

    @property
    def psa_g(self) -> np.ndarray:
        return self.psa / G

    @property
    def sv(self) -> np.ndarray:
        """True (non-pseudo) spectral velocity: max |u_dot|."""
        return self.v_rel_peak

    @property
    def sa(self) -> np.ndarray:
        """True (non-pseudo) spectral acceleration: max |u_ddot + a_g|, m/s^2."""
        return self.a_abs_peak

    @property
    def sa_g(self) -> np.ndarray:
        return self.a_abs_peak / G

    @property
    def damping_percent(self) -> float:
        return self.damping * 100.0

    def peak_psa_index(self) -> int:
        return int(np.argmax(self.psa_g))


def _peaks_iir(
    p: np.ndarray, dt_eff: float, omega: float, zeta: float
) -> tuple[float, float, float]:
    """Peaks of one oscillator from the state recursion run as an IIR filter.

The recurrence of :func:`_exact_peaks` is a second-order linear difference
    equation in ``u``, so the whole history can be produced by one C-level
    :func:`scipy.signal.lfilter` call instead of a Python loop (about an order
    of magnitude faster).  The homogeneous part is restored explicitly, so the
    result agrees with the loop to round-off (measured 2e-13 relative).
    """
    a11, a12, a21, a22, b11, b12, b21, b22 = (
        float(np.ravel(m)[0])
        for m in _exact_matrices(
            dt_eff, np.asarray([omega]), np.asarray([zeta])
        )
    )
    q = b11 * p[:-1] + b12 * p[1:]
    r = b21 * p[:-1] + b22 * p[1:]
    w = q[1:] - a22 * q[:-1] + a12 * r[:-1]
    a1 = a11 + a22
    a2 = a12 * a21 - a11 * a22

    u1 = q[0]
    u2 = a11 * u1 + a12 * r[0] + q[1]
    u3 = a1 * u2 + a2 * u1 + w[1]

    particular = _lfilter([1.0], [1.0, -a1, -a2], w)
    root = np.sqrt(np.complex128(a1 * a1 + 4.0 * a2))
    root1 = (a1 + root) / 2.0
    root2 = (a1 - root) / 2.0
    e0 = complex(u2 - particular[0])
    e1 = complex(u3 - particular[1])
    alpha = (e1 - e0 * root2) / (root1 - root2)
    beta = e0 - alpha
    n = np.arange(w.size)
    homogeneous = alpha * np.power(root1, n) + beta * np.power(root2, n)
    u = np.concatenate(([0.0, u1], particular + homogeneous.real))

    v = (u[1:] - a11 * u[:-1] - q) / a12
    v = np.concatenate((v, [a21 * u[-2] + a22 * v[-1] + r[-1]]))
    acc = -(omega * omega * u + 2.0 * zeta * omega * v)
    return (
        float(np.max(np.abs(u))),
        float(np.max(np.abs(v))),
        float(np.max(np.abs(acc))),
    )


def exact_spectrum_multi(
    acc_ms2: np.ndarray,
    dt: float,
    periods: Sequence[float],
    dampings: Sequence[float],
    points_per_period: int = POINTS_PER_PERIOD,
    progress: Callable[[int, int], None] | None = None,
    cancel: CancelFn | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Peak response for every (period, damping) pair in one exact sweep.

    Returns arrays of shape ``(len(periods), len(dampings))`` for Sd, peak
    relative velocity and peak absolute acceleration.  When SciPy is available
    the state recursion is evaluated as an IIR filter (see :func:`_peaks_iir`);
    otherwise the explicit Python loop gives the same numbers.
    """
    per = np.asarray(periods, dtype=float).ravel()
    zetas = np.asarray(dampings, dtype=float).ravel()
    ag = np.asarray(acc_ms2, dtype=float).ravel()
    if zetas.size == 0:
        raise ValueError("حداقل یک نسبت میرایی لازم است.")
    factors = _subsample_factors(per, dt, points_per_period)

    sd = np.empty((per.size, zetas.size))
    vpk = np.empty((per.size, zetas.size))
    apk = np.empty((per.size, zetas.size))

    unique = np.unique(factors)

    if _lfilter is not None:
        done = 0
        for factor in unique:
            if cancel is not None and cancel():
                raise AnalysisCancelled("تحلیل توسط کاربر لغو شد.")
            indices = np.flatnonzero(factors == factor)
            load = _refine_load(ag, dt, int(factor))
            p = -load
            dt_eff = dt / int(factor)
            for row in indices:
                omega = 2.0 * math.pi / float(per[row])
                for index, zeta in enumerate(zetas):
                    u_peak, v_peak, a_peak = _peaks_iir(
                        p, dt_eff, omega, float(zeta)
                    )
                    sd[row, index] = u_peak
                    vpk[row, index] = v_peak
                    apk[row, index] = a_peak
                done += 1
                if progress is not None:
                    progress(done, per.size)
        return sd, vpk, apk

    done = 0
    for factor in unique:
        if cancel is not None and cancel():
            raise AnalysisCancelled("تحلیل توسط کاربر لغو شد.")
        mask = factors == factor
        subset = per[mask]
        load = _refine_load(ag, dt, int(factor))
        omega = (2.0 * np.pi / subset).reshape(-1, 1)
        zeta = zetas.reshape(1, -1)
        u_peak, v_peak, a_peak = _exact_peaks(
            load, dt / factor, omega, zeta, cancel=cancel
        )
        sd[mask, :] = u_peak
        vpk[mask, :] = v_peak
        apk[mask, :] = a_peak
        done += int(mask.sum())
        if progress is not None:
            progress(done, per.size)
    return sd, vpk, apk


def exact_spectrum(
    acc_ms2: np.ndarray,
    dt: float,
    periods: Sequence[float],
    damping: float,
    points_per_period: int = POINTS_PER_PERIOD,
    progress: Callable[[int, int], None] | None = None,
    cancel: CancelFn | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Peak response of many periods for a single damping ratio."""
    sd, vpk, apk = exact_spectrum_multi(
        acc_ms2,
        dt,
        periods,
        [damping],
        points_per_period=points_per_period,
        progress=progress,
        cancel=cancel,
    )
    return sd[:, 0], vpk[:, 0], apk[:, 0]


def response_spectrum(
    acc_ms2: np.ndarray,
    dt: float,
    periods: Sequence[float],
    damping: float,
    progress: Callable[[int, int], None] | None = None,
    cancel: CancelFn | None = None,
    method: str = "exact",
    points_per_period: int = POINTS_PER_PERIOD,
) -> SpectrumResult:
    """Compute Sd / PSV / PSA for every period in ``periods``."""
    per = np.asarray(periods, dtype=float).ravel()
    m = per.size
    if m == 0:
        raise ValueError("فهرست دوره‌های تناوب خالی است.")
    if method not in ("exact", "newmark"):
        raise ValueError("روش محاسبه باید «exact» یا «newmark» باشد.")

    if method == "exact":
        sd, v_rel, a_abs = exact_spectrum(
            acc_ms2,
            dt,
            per,
            damping,
            points_per_period=points_per_period,
            progress=progress,
            cancel=cancel,
        )
    else:
        sd = np.empty(m)
        v_rel = np.empty(m)
        a_abs = np.empty(m)
        for j in range(m):
            if cancel is not None and cancel():
                raise AnalysisCancelled("تحلیل توسط کاربر لغو شد.")
            res = newmark_beta(acc_ms2, dt, float(per[j]), damping)
            sd[j] = float(np.max(np.abs(res.u)))
            v_rel[j] = float(np.max(np.abs(res.v)))
            a_abs[j] = float(np.max(np.abs(res.a_abs)))
            if progress is not None:
                progress(j + 1, m)

    w = 2.0 * np.pi / per
    return SpectrumResult(
        damping=damping,
        periods=per,
        sd=sd,
        psv=w * sd,
        psa=w * w * sd,
        v_rel_peak=v_rel,
        a_abs_peak=a_abs,
        method=method,
    )


def integrate_ground(
    acc_ms2: Sequence[float], dt: float
) -> tuple[np.ndarray, np.ndarray]:
    """Exact velocity and displacement of a piecewise-linear acceleration.

    The record is a linear interpolation between samples, so the velocity is
    piecewise *quadratic* and the trapezoidal rule is exact for it.  The
    displacement is then the integral of a quadratic, where plain trapezoids
    lose a ``dt^2 (a_i - a_{i+1}) / 12`` term per step; that term is added
    here, so PGD carries no discretisation error of its own.
    """
    ag = np.asarray(acc_ms2, dtype=float).ravel()
    if not (dt > 0):
        raise ValueError("گام زمانی باید بزرگ‌تر از صفر باشد.")
    vel = np.concatenate(([0.0], np.cumsum(0.5 * (ag[1:] + ag[:-1]) * dt)))
    if ag.size < 2:  # pragma: no cover - guarded by MotionData
        return vel, vel.copy()
    dy = 0.5 * (vel[1:] + vel[:-1]) * dt + dt * dt * (ag[:-1] - ag[1:]) / 12.0
    return vel, np.concatenate(([0.0], np.cumsum(dy)))


def ground_motion_metrics(motion: MotionData) -> dict[str, float]:
    """Peak ground parameters and Arias intensity of the record.

    PGV and PGD integrate the piecewise-linear record *exactly* (see
    :func:`integrate_ground`), so they hold no integration error of their own.
    They are still computed on the record as given: a record with a drifting
    baseline still drifts, which is what the record tools are for.
    """
    ag = motion.acc_ms2()
    dt = motion.dt
    t = motion.time()

    pga_ms2 = float(np.max(np.abs(ag)))
    pga_g = pga_ms2 / G

    vel, dis = integrate_ground(ag, dt)
    pgv = float(np.max(np.abs(vel)))
    pgd = float(np.max(np.abs(dis)))

    incr = 0.5 * (ag[1:] ** 2 + ag[:-1] ** 2) * dt
    cum = np.concatenate(([0.0], np.cumsum(incr)))
    total = float(cum[-1])
    arias = math.pi / (2.0 * G) * total
    if total > 0:
        t5 = float(np.interp(0.05 * total, cum, t))
        t95 = float(np.interp(0.95 * total, cum, t))
    else:
        t5 = t95 = 0.0

    return {
        "n": float(motion.n),
        "dt": float(dt),
        "duration": float(motion.duration),
        "pga_g": pga_g,
        "pga_ms2": pga_ms2,
        "pgv": pgv,
        "pgd": pgd,
        "arias": arias,
        "t5": t5,
        "t95": t95,
        "duration_595": t95 - t5,
    }


@dataclass
class AnalysisSettings:
    """User settings of one spectrum analysis."""

    dt: float
    damping_percent: tuple[float, ...] = (5.0,)
    t_min: float = 0.02
    t_max: float = 4.0
    n_points: int = 200
    spacing: str = "linear"          # "linear" or "log"
    method: str = "exact"            # "exact" (Nigam-Jennings) or "newmark"
    points_per_period: int = POINTS_PER_PERIOD

    def periods(self) -> np.ndarray:
        if self.spacing == "log":
            return np.geomspace(self.t_min, self.t_max, int(self.n_points))
        return np.linspace(self.t_min, self.t_max, int(self.n_points))

    def validate(self) -> list[str]:
        """Raise ValueError on invalid settings, return a list of warnings."""
        if not (self.dt > 0):
            raise ValueError("گام زمانی باید بزرگ‌تر از صفر باشد.")
        if not self.damping_percent:
            raise ValueError("حداقل یک نسبت میرایی وارد کنید.")
        for z in self.damping_percent:
            if not (0.0 <= z <= 100.0):
                raise ValueError("نسبت میرایی باید بین ۰ و ۱۰۰ درصد باشد.")
        if not (self.t_min > 0):
            raise ValueError("حداقل دوره تناوب باید بزرگ‌تر از صفر باشد.")
        if not (self.t_max > self.t_min):
            raise ValueError("حداکثر دوره تناوب باید بزرگ‌تر از حداقل آن باشد.")
        if int(self.n_points) < 5:
            raise ValueError("تعداد نقاط طیف باید حداقل ۵ باشد.")
        if self.spacing not in ("linear", "log"):
            raise ValueError("نوع توزیع دوره‌های تناوب نامعتبر است.")
        if self.method not in ("exact", "newmark"):
            raise ValueError("روش محاسبه باید «exact» یا «newmark» باشد.")
        if not (1 <= int(self.points_per_period) <= 256):
            raise ValueError("تعداد نمونه در هر دوره باید بین ۱ و ۲۵۶ باشد.")

        warnings: list[str] = []
        if self.t_min < 4.0 * self.dt:
            warnings.append(
                "حداقل دوره تناوب کمتر از چهار برابر گام زمانی رکورد است؛ "
                "محتوای زمین‌لرزه در این دوره‌ها با نمونه‌برداری رکورد "
                "قابل تفکیک نیست و بیشینهٔ پاسخ به درون‌یابی وابسته می‌شود."
            )
        if self.method == "exact" and int(self.points_per_period) < 16:
            warnings.append(
                "تعداد نمونه در هر دوره کمتر از ۱۶ است؛ برای دوره‌های کوتاه "
                "دقت بیشینهٔ پاسخ کاهش می‌یابد (پیش‌فرض ۶۴)."
            )
        if max(self.damping_percent) > 30.0:
            warnings.append(
                "میرایی بیش از ۳۰ درصد خارج از محدوده متعارف سازه‌ها است."
            )
        if int(self.n_points) > 2000:
            warnings.append("تعداد زیاد نقاط طیف، زمان محاسبه را به‌شدت افزایش می‌دهد.")
        return warnings


@dataclass
class PeakValues:
    damping: float
    max_psa_g: float
    t_at_max_psa: float
    max_psv: float
    t_at_max_psv: float
    max_sd: float
    t_at_max_sd: float


@dataclass
class AnalysisResult:
    motion: MotionData
    settings: AnalysisSettings
    spectra: list[SpectrumResult]
    metrics: dict[str, float]
    elapsed: float = 0.0
    warnings: list[str] = field(default_factory=list)

    # ---- derived helpers -------------------------------------------------
    def spectrum_for(self, damping_percent: float) -> SpectrumResult | None:
        for s in self.spectra:
            if abs(s.damping_percent - damping_percent) < 1e-9:
                return s
        return None

    def peaks(self) -> list[PeakValues]:
        out: list[PeakValues] = []
        for s in self.spectra:
            i_sa = int(np.argmax(s.psa_g))
            i_sv = int(np.argmax(s.psv))
            i_sd = int(np.argmax(s.sd))
            out.append(
                PeakValues(
                    damping=s.damping_percent,
                    max_psa_g=float(s.psa_g[i_sa]),
                    t_at_max_psa=float(s.periods[i_sa]),
                    max_psv=float(s.psv[i_sv]),
                    t_at_max_psv=float(s.periods[i_sv]),
                    max_sd=float(s.sd[i_sd]),
                    t_at_max_sd=float(s.periods[i_sd]),
                )
            )
        return out

    def rows(self) -> list[tuple[float, ...]]:
        out: list[tuple[float, ...]] = []
        for s in self.spectra:
            for i in range(s.periods.size):
                out.append(
                    (
                        float(s.periods[i]),
                        s.damping_percent,
                        float(s.sd[i]),
                        float(s.psv[i]),
                        float(s.psa[i]),
                        float(s.psa_g[i]),
                        float(s.v_rel_peak[i]),
                        float(s.a_abs_peak[i]),
                    )
                )
        return out

    def total_points(self) -> int:
        return sum(int(s.periods.size) for s in self.spectra)

    @property
    def method(self) -> str:
        return self.settings.method


def run_analysis(
    motion: MotionData,
    settings: AnalysisSettings,
    progress: ProgressFn | None = None,
    cancel: CancelFn | None = None,
) -> AnalysisResult:
    """Run a full multi-damping spectrum analysis."""
    warnings = settings.validate()
    periods = settings.periods()
    zetas = tuple(settings.damping_percent)
    started = time.perf_counter()

    spectra: list[SpectrumResult] = []
    total_steps = len(zetas) * periods.size
    w = 2.0 * np.pi / periods

    def _make_spectrum(
        z_percent: float, sd: np.ndarray, v_rel: np.ndarray, a_abs: np.ndarray
    ) -> SpectrumResult:
        return SpectrumResult(
            damping=z_percent / 100.0,
            periods=periods,
            sd=sd,
            psv=w * sd,
            psa=w * w * sd,
            v_rel_peak=v_rel,
            a_abs_peak=a_abs,
            method=settings.method,
        )

    if settings.method == "exact":
        def _cb_all(done: int, total: int) -> None:
            if progress is not None:
                pct = int(100.0 * done / max(total, 1))
                progress(pct, f"{done}/{total} دوره × میرایی")

        sd_all, v_all, a_all = exact_spectrum_multi(
            motion.acc_ms2(),
            motion.dt,
            periods,
            [z / 100.0 for z in zetas],
            points_per_period=settings.points_per_period,
            progress=_cb_all,
            cancel=cancel,
        )
        for j, z_percent in enumerate(zetas):
            spectra.append(
                _make_spectrum(
                    z_percent, sd_all[:, j], v_all[:, j], a_all[:, j]
                )
            )
    else:
        done_steps = 0
        for z_percent in zetas:
            z = z_percent / 100.0

            def _cb(
                _done: int,
                _total: int,
                start: int = done_steps,
                zeta: float = z_percent,
            ) -> None:
                nonlocal done_steps
                done_steps = start + _done
                if progress is not None:
                    pct = int(100.0 * done_steps / max(total_steps, 1))
                    progress(pct, f"ζ = {zeta:g}%  |  {_done}/{_total} دوره")

            spectra.append(
                response_spectrum(
                    motion.acc_ms2(),
                    motion.dt,
                    periods,
                    z,
                    progress=_cb,
                    cancel=cancel,
                    method="newmark",
                )
            )

    if progress is not None:
        progress(100, "پایان محاسبه")

    return AnalysisResult(
        motion=motion,
        settings=settings,
        spectra=spectra,
        metrics=ground_motion_metrics(motion),
        elapsed=time.perf_counter() - started,
        warnings=warnings,
    )
