"""Numerical core: linear SDOF response history and response spectra.

Method
------
Newmark-beta time integration of the equation of motion

    u'' + 2*zeta*w*u' + w^2*u = -a_g(t)        (unit mass)

with constant average acceleration (beta = 1/4, gamma = 1/2), which is
unconditionally stable for linear systems.  All quantities are relative
displacements/velocities unless stated otherwise; the absolute acceleration
is a_rel + a_g.

Units: acceleration input in m/s^2, dt in s, period in s, displacement in m,
velocity in m/s.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Callable, Iterable, Sequence

import numpy as np

G = 9.80665                 # standard gravity, m/s^2
BETA = 0.25                 # Newmark average-acceleration coefficient
GAMMA = 0.5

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

    @property
    def psa_g(self) -> np.ndarray:
        return self.psa / G

    @property
    def damping_percent(self) -> float:
        return self.damping * 100.0

    def peak_psa_index(self) -> int:
        return int(np.argmax(self.psa_g))


def response_spectrum(
    acc_ms2: np.ndarray,
    dt: float,
    periods: Sequence[float],
    damping: float,
    progress: Callable[[int, int], None] | None = None,
    cancel: CancelFn | None = None,
) -> SpectrumResult:
    """Compute Sd / PSV / PSA for every period in ``periods``."""
    per = np.asarray(periods, dtype=float).ravel()
    m = per.size
    if m == 0:
        raise ValueError("فهرست دوره‌های تناوب خالی است.")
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
    )


def ground_motion_metrics(motion: MotionData) -> dict[str, float]:
    """Peak ground parameters and Arias intensity of the record.

    PGV and PGD are obtained by numerical integration of the raw acceleration
    record.  They are therefore *not* baseline-corrected; see the report.
    """
    ag = motion.acc_ms2()
    dt = motion.dt
    t = motion.time()

    pga_ms2 = float(np.max(np.abs(ag)))
    pga_g = pga_ms2 / G

    vel = np.concatenate(([0.0], np.cumsum(0.5 * (ag[1:] + ag[:-1]) * dt)))
    pgv = float(np.max(np.abs(vel)))
    dis = np.concatenate(([0.0], np.cumsum(0.5 * (vel[1:] + vel[:-1]) * dt)))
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

        warnings: list[str] = []
        if self.t_min < 10.0 * self.dt:
            warnings.append(
                "حداقل دوره تناوب کمتر از ۱۰ برابر گام زمانی است؛ "
                "نتایج در نزدیکی این دوره به گام زمانی حساس است."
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
    done_steps = 0

    for z_percent in zetas:
        z = z_percent / 100.0

        def _cb(_done: int, _total: int, start: int = done_steps) -> None:
            nonlocal done_steps
            done_steps = start + _done
            if progress is not None:
                pct = int(100.0 * done_steps / max(total_steps, 1))
                index = min(max(_done, 1), periods.size) - 1
                progress(pct, f"ζ = {z_percent:g}%  |  T = {periods[index]:.3f} s")

        spectra.append(
            response_spectrum(
                motion.acc_ms2(),
                motion.dt,
                periods,
                z,
                progress=_cb,
                cancel=cancel,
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
