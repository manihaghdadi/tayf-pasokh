"""Reproducible accuracy checks of the calculation core.

Every check compares a computed number with an *independent* reference:
a closed-form solution, an analytic limit, a conservation law, or a second
integrator written for testing.  Nothing here re-uses the value it checks.

The suite is deliberately fast (well under two seconds) so the same code can
run from the GUI, from the test suite and from ``tools/run_validation.py``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .design_spectrum import (
    build_2800_spectrum,
    design_spectrum_2800,
    load_coefficients,
)
from .duhamel import duhamel_response
from .engine import (
    G,
    MotionData,
    exact_sdof_response,
    exact_spectrum,
    ground_motion_metrics,
    integrate_ground,
    newmark_beta,
)
from .fourier import amplitude_spectrum
from .harmonic import solve_harmonic
from .mdof import assemble_shear_frame, mdof_newmark, modal_analysis
from .motion import parse_acc_text, synthetic_motion
from .nonlinear import bilinear_response
from .piecewise_exact import piecewise_linear_response
from .record_tools import baseline_correction_iterative, filter_motion


@dataclass(frozen=True)
class Check:
    """One comparison: a computed value against an independent reference."""

    name: str
    reference: str
    computed: float
    expected: float
    tolerance_pct: float
    unit: str = ""
    absolute: bool = False

    @property
    def error(self) -> float:
        return abs(self.computed - self.expected)

    @property
    def error_pct(self) -> float:
        """Relative error in percent, or the absolute error for zero anchors."""
        if self.absolute:
            return self.error
        return 100.0 * self.error / max(abs(self.expected), 1e-12)

    @property
    def passed(self) -> bool:
        return self.error_pct <= self.tolerance_pct


def _free_vibration() -> Check:
    """Exact integrator against the closed-form damped oscillator."""
    period, zeta, dt = 0.9, 0.08, 0.002
    n = 1500
    zero = np.zeros(n)
    response = exact_sdof_response(zero, dt, period, zeta, u0=0.01, v0=0.05)
    t = response.time[-1]
    w = 2.0 * math.pi / period
    wd = w * math.sqrt(1.0 - zeta * zeta)
    decay = math.exp(-zeta * w * t)
    a = 0.01
    b = (0.05 + zeta * w * 0.01) / wd
    expected = decay * (a * math.cos(wd * t) + b * math.sin(wd * t))
    return Check(
        "ارتعاش آزاد میرا",
        "u(t) = e^(−ζωt)(A cos ω_d t + B sin ω_d t)",
        float(response.u[-1]),
        expected,
        0.01,
        "m",
    )


def _harmonic_amplitude() -> Check:
    """Closed-form harmonic solver against the textbook dynamic factor."""
    mass, stiffness, zeta = 200.0, 400000.0, 0.05
    p0, omega = 4000.0, 0.5
    result = solve_harmonic(mass, stiffness, zeta, p0, omega, duration=60.0, dt=0.002)
    w = math.sqrt(stiffness / mass)
    beta = omega / w
    factor = 1.0 / math.sqrt((1.0 - beta**2) ** 2 + (2.0 * zeta * beta) ** 2)
    expected = p0 / stiffness * factor
    # Last excitation cycle only: the initial transient must have died out.
    last = result.u_total[result.time > result.time[-1] - 2.0 * math.pi / omega]
    return Check(
        "دامنهٔ ماندگار هارمونیک",
        "ρ = p₀/k · 1/√((1−β²)² + (2ζβ)²)",
        float(np.max(np.abs(last))),
        expected,
        0.5,
        "m",
    )


def _step_limits() -> Check:
    """A constant ground acceleration of 1g must give PSA→2g at long T."""
    dt = 0.01
    ag = np.ones(int(10.0 / dt)) * G
    psd, _v, _a = exact_spectrum(ag, dt, np.array([8.0]), 0.0)
    psa = (2.0 * np.pi / 8.0) ** 2 * psd[0] / G
    return Check(
        "حد دورهٔ بلند برای پلهٔ شتاب",
        "پلهٔ ۱g: PSA(T=8s) → 2·PGA",
        float(psa),
        2.0,
        2.0,
        "g",
    )


def _convergence() -> Check:
    """Peak PSA must not depend on the internal refinement grid."""
    motion = synthetic_motion(duration=12.0, dt=0.01, seed=7)
    periods = np.array([0.35])
    coarse, _v, _a = exact_spectrum(
        motion.acc_ms2(), motion.dt, periods, 0.05, points_per_period=16
    )
    fine, _v2, _a2 = exact_spectrum(
        motion.acc_ms2(), motion.dt, periods, 0.05, points_per_period=128
    )
    w = 2.0 * np.pi / periods
    coarse_psa = float((w**2 * coarse / G)[0])
    fine_psa = float((w**2 * fine / G)[0])
    return Check(
        "استقلال از شبکهٔ درونی",
        "PSA(T=0.35) با ۱۶ و ۱۲۸ نقطه در هر دوره",
        coarse_psa,
        fine_psa,
        1.0,
        "g",
    )


def _newmark_crosscheck() -> Check:
    """Exact piecewise solution against the independent Newmark integrator."""
    motion = synthetic_motion(duration=8.0, dt=0.005, seed=11)
    period = 0.6
    exact = exact_sdof_response(motion.acc_ms2(), motion.dt, period, 0.05)
    newmark = newmark_beta(motion.acc_ms2(), motion.dt, period, 0.05)
    return Check(
        "مقایسه با انتگرال‌گیر مستقل",
        "بیشینه |u| از Newmark-β (β=0.25, γ=0.5)",
        float(np.max(np.abs(exact.u))),
        float(np.max(np.abs(newmark.u))),
        0.5,
        "m",
    )


def _parseval() -> Check:
    """Energy of the Fourier amplitude spectrum against the time-domain energy."""
    motion = synthetic_motion(duration=10.0, dt=0.01, seed=3)
    spectrum = amplitude_spectrum(motion.acc_g, motion.dt, window="none")
    energy_freq = float(np.sum(spectrum.amplitude[1:] ** 2) / 2.0)
    energy_time = float(np.mean(motion.acc_g**2))
    return Check(
        "قضیهٔ پارسوال",
        "Σ(A²/2) = mean(a²) روی کل رکورد",
        energy_freq,
        energy_time,
        1.0,
        "g²",
    )


def _duhamel_crosscheck() -> Check:
    """Numerical Duhamel integral against the exact piecewise-linear solution."""
    dt = 0.002
    duration = 1.5
    t = np.arange(int(round(duration / dt)) + 1, dtype=float) * dt
    force = np.interp(t, [0.0, 0.6, duration], [0.0, 4000.0, 0.0])
    pulse = piecewise_linear_response(t, force, 200.0, 400000.0, 0.05)
    duh = duhamel_response(force, dt, 200.0, 400000.0, 0.05, method="simpson")
    return Check(
        "انتگرال دوهامل در برابر حل دقیق",
        "بیشینه |u| از حل دقیق پله‌به‌پله",
        float(np.max(np.abs(duh.u))),
        float(np.max(np.abs(pulse.u))),
        2.0,
        "m",
    )


def _design_anchors() -> Check:
    """The three-branch design spectrum must hit its own definition points."""
    sds, sd1 = 1.2, 0.75
    t0 = 0.2 * sd1 / sds
    ts = sd1 / sds
    points = design_spectrum_2800([0.0, t0, ts, 2.0 * ts], sds, sd1)
    expected = np.array([0.4 * sds, sds, sds, sd1 / (2.0 * ts)])
    error = float(np.max(np.abs(points.sa_g - expected)))
    # The anchors are exact by construction, so the reported number is the
    # worst absolute deviation from the four definition points (in g).
    return Check(
        "نقاط لنگر طیف طرح",
        "Sa(0)=0.4SDS، Sa(T₀)=Sa(Ts)=SDS، Sa(2Ts)=SD1/2Ts",
        error,
        0.0,
        1e-9,
        "g",
        absolute=True,
    )


def _design_2800_anchors() -> Check:
    """The 2800 spectrum must hit its own definition points and its TL branch."""
    coefficients = load_coefficients()
    ss, s1, importance = 0.35, 0.15, 1.2
    probe = build_2800_spectrum([0.2, 0.3], ss, s1, "II", importance, coefficients)
    sds, sd1, tl = probe.sds, probe.sd1, probe.tl
    t0, ts = 0.2 * sd1 / sds, sd1 / sds
    spectrum = build_2800_spectrum(
        [t0, ts, tl, 2.0 * tl], ss, s1, "II", importance, coefficients
    )
    expected = np.array([sds, sds, sd1 / tl, sd1 * tl / (2.0 * tl) ** 2])
    error = float(np.max(np.abs(spectrum.sa_g - expected)))
    return Check(
        "نقاط لنگر طیف طرح ۲۸۰۰ (ویرایش پنجم)",
        "Sa(T₀)=Sa(Ts)=SDS، Sa(TL)=SD1/TL، Sa(2TL)=SD1·TL/(2TL)²",
        error,
        0.0,
        1e-9,
        "g",
        absolute=True,
    )


def _nonlinear_energy_balance() -> Check:
    """Step-by-step energy of the bilinear solver must close its own budget."""
    motion = synthetic_motion(duration=10.0, dt=0.005, seed=5)
    response = bilinear_response(
        motion.acc_ms2(), motion.dt, 0.8, 0.05, 0.01, 0.05
    )
    return Check(
        "توازن انرژی سیستم غیرخطی",
        "E_k + ∫f_s du + E_damping = −∫a_g du",
        100.0 * response.energy_error,
        0.0,
        1.0,
        "٪",
        absolute=True,
    )


def _nonlinear_elastic_limit() -> Check:
    """A yield displacement above the demand must reproduce the linear solution."""
    motion = synthetic_motion(duration=10.0, dt=0.005, seed=9)
    period = 0.7
    nonlinear = bilinear_response(
        motion.acc_ms2(), motion.dt, period, 0.05, 5.0, 0.0
    )
    linear = exact_sdof_response(motion.acc_ms2(), motion.dt, period, 0.05)
    return Check(
        "حد ارتجاعی حل غیرخطی",
        "بیشینه |u| از حل دقیق خطی Nigam–Jennings",
        nonlinear.peak_u,
        float(np.max(np.abs(linear.u))),
        1.0,
        "m",
    )


def _hysteretic_cycle_area() -> Check:
    """Energy per steady cycle of a bilinear oscillator against the closed form.

    For a symmetric steady cycle of the bilinear model the hysteresis loop is a
    parallelogram whose area is ``4 k u_y (1 - alpha) (u_max - u_y)``; the
    check integrates ``∫ f_s du`` over the last cycle of a quasi-static
    harmonic excitation (where the response is certainly periodic) and compares
    it with that expression.
    """
    period, zeta, uy, alpha = 0.5, 0.05, 0.01, 0.05
    k = (2.0 * np.pi / period) ** 2
    te, dt, cycles = 20.0, 0.01, 6
    t = np.arange(int(round(cycles * te / dt)) + 1) * dt
    amplitude = k * (alpha * 4.0 * uy + (1.0 - alpha) * uy)
    ag = amplitude * np.sin(2.0 * np.pi * t / te)
    response = bilinear_response(ag, dt, period, zeta, uy, alpha)

    start = int(round((cycles - 1) * te / dt))
    window = slice(start, response.time.size)
    u = response.u[window]
    f = response.f_s[window]
    z = response.z[window]
    work = float(np.sum(0.5 * (f[:-1] + f[1:]) * np.diff(u)))
    strain_end = 0.5 * alpha * k * u[-1] ** 2 + 0.5 * (1.0 - alpha) * k * z[-1] ** 2
    strain_start = 0.5 * alpha * k * u[0] ** 2 + 0.5 * (1.0 - alpha) * k * z[0] ** 2
    hysteretic = work - (strain_end - strain_start)
    u_peak = float(np.max(np.abs(u)))
    expected = 4.0 * k * uy * (1.0 - alpha) * (u_peak - uy)
    return Check(
        "انرژی هیسترزیس در یک چرخهٔ پایدار",
        "A = ۴·k·uy·(۱−α)·(u_max − uy) برای چرخهٔ متقارن دوخطی",
        hysteretic,
        expected,
        2.0,
        "J/kg",
    )


def _parser_arabic_digits() -> Check:
    """Persian digits and separators must give the same record as Latin text."""
    latin = "0.05\n-0.12\n0.33"
    persian = "۰٫۰۵\n−۰٫۱۲\n۰٫۳۳"
    a = parse_acc_text(latin)
    b = parse_acc_text(persian)
    return Check(
        "خواندن ارقام فارسی",
        "مقایسهٔ متن فارسی با متن لاتین معادل",
        float(np.max(np.abs(b))),
        float(np.max(np.abs(a))),
        1e-9,
        "g",
    )


def _mdof_periods() -> Check:
    """Two equal stories: the eigenvalues of a 2-DOF shear frame are analytic."""
    mass, spring = assemble_shear_frame([1.0, 1.0], [1.0, 1.0])
    modal = modal_analysis(mass, spring, 0.05)
    omega2 = (3.0 - math.sqrt(5.0)) / 2.0       # k/m = 1
    expected = 2.0 * math.pi / math.sqrt(omega2)
    return Check(
        "مودهای سازهٔ دو درجه‌آزادی",
        "T₁ = ۲π/√((۳−√۵)/۲ · k/m) برای دو طبقهٔ یکسان",
        float(modal.periods[0]),
        expected,
        0.001,
        "s",
    )


def _mdof_modal_superposition() -> Check:
    """MDOF Newmark against the sum of independent SDOF modal responses."""
    motion = synthetic_motion(duration=10.0, dt=0.01, seed=17)
    mass, spring = assemble_shear_frame(
        [40000.0, 40000.0, 40000.0], [2.0e7, 1.6e7, 1.2e7]
    )
    modal = modal_analysis(mass, spring, 0.05)
    response = mdof_newmark(
        motion.acc_ms2(), motion.dt, mass, spring, 0.05, modes=modal
    )
    # Independent reference: every mode by the EXACT piecewise-linear solver
    # (a Newmark reference at the same step would share the step error and the
    # check could not see it).
    t = np.arange(motion.n) * motion.dt
    roof = np.zeros(motion.n)
    for i in range(modal.n_modes):
        q = exact_sdof_response(
            modal.participation[i] * motion.acc_ms2(),
            motion.dt,
            float(modal.periods[i]),
            0.05,
        )
        roof = roof + modal.shapes[-1, i] * np.interp(t, q.time, q.u)
    return Check(
        "برهم‌نهی مودال سازهٔ سه‌طبقه",
        "Σ φ_i q_i(t) با q_i از حل دقیق (پاره‌خطی) یک‌درجه‌آزادی",
        float(np.max(np.abs(response.roof_disp))),
        float(np.max(np.abs(roof))),
        0.5,
        "m",
    )


def _pgd_exact_integration() -> Check:
    """PGD of a piecewise-linear pulse against its closed-form integral."""
    amplitude, ramp, dt = 3.0, 1.0, 0.01
    t = np.arange(0.0, 2.0 * ramp + dt, dt)
    acc = np.where(t <= ramp, amplitude * t / ramp, amplitude * (2.0 - t / ramp))
    _vel, dis = integrate_ground(acc * G, dt)
    index = int(round(ramp / dt))
    expected = amplitude * G * ramp**3 / 6.0
    return Check(
        "انتگرال دقیق PGD روی رکورد خطی‌شده",
        "u = A·g·T³/۶ در قلهٔ پالس مثلثی (بدون خطای گسسته‌سازی)",
        float(dis[index]),
        expected,
        0.001,
        "m",
    )


def _baseline_correction_drift() -> Check:
    """The iterative correction must remove the drift PGD measures."""
    motion = synthetic_motion(duration=30.0, dt=0.01, seed=4)
    t = motion.time()
    drifting = MotionData(
        acc_g=motion.acc_g + 0.03 * np.sin(2.0 * np.pi * 0.04 * t),
        dt=motion.dt,
    )
    corrected = baseline_correction_iterative(drifting)
    before = ground_motion_metrics(drifting)["pgd"]
    after = ground_motion_metrics(corrected)["pgd"]
    return Check(
        "حذف دریفت با تصحیح خط مبنای تکرارشونده",
        "PGD پس از تصحیح نسبت به PGD رکورد دریفت‌دار (٪)",
        100.0 * after / max(before, 1e-12),
        0.0,
        5.0,
        "٪",
        absolute=True,
    )


def _filter_methods_agree() -> Check:
    """The filtfilt and FFT paths must agree away from the ends and at the corner."""
    motion = synthetic_motion(duration=30.0, dt=0.01, seed=6)
    filtfilt = filter_motion(motion, low=0.5, high=20.0, order=4, method="filtfilt")
    spectrum = filter_motion(motion, low=0.5, high=20.0, order=4)
    inner = slice(int(0.1 * motion.n), int(0.9 * motion.n))
    # corner-frequency probe: a sine AT the corner shows the gain (0.5 for
    # filtfilt); a single-pass magnitude would give 0.707 and fail here.
    t = np.arange(4000) * 0.01
    tone = MotionData(acc_g=np.sin(2 * np.pi * 0.5 * t), dt=0.01)
    g_ff = float(np.max(np.abs(filter_motion(tone, low=0.5, order=4, method="filtfilt").acc_g[1500:2500])))
    g_fft = float(np.max(np.abs(filter_motion(tone, low=0.5, order=4).acc_g[1500:2500])))
    corner_gap = 100.0 * abs(g_ff - g_fft) / max(g_ff, 1e-12)
    numerator = float(np.sqrt(np.mean((filtfilt.acc_g[inner] - spectrum.acc_g[inner]) ** 2)))
    denominator = float(np.sqrt(np.mean(spectrum.acc_g[inner] ** 2)))
    return Check(
        "هم‌خوانی دو روش فیلتر صفر فاز",
        "بیشینهٔ اختلاف RMS میانهٔ رکورد و بهرهٔ فرکانس گوشه میان filtfilt و FFT (٪)",
        max(100.0 * numerator / max(denominator, 1e-12), corner_gap),
        0.0,
        2.0,
        "٪",
        absolute=True,
    )


CHECKS = (
    _free_vibration,
    _harmonic_amplitude,
    _step_limits,
    _convergence,
    _newmark_crosscheck,
    _parseval,
    _duhamel_crosscheck,
    _design_anchors,
    _design_2800_anchors,
    _nonlinear_energy_balance,
    _nonlinear_elastic_limit,
    _hysteretic_cycle_area,
    _parser_arabic_digits,
    _mdof_periods,
    _mdof_modal_superposition,
    _pgd_exact_integration,
    _baseline_correction_drift,
    _filter_methods_agree,
)


def run_validation() -> list[Check]:
    """Run every benchmark and return the results in display order."""
    return [check() for check in CHECKS]


def summarize(results: list[Check]) -> tuple[int, int]:
    """``(passed, total)`` for a finished run."""
    return sum(1 for r in results if r.passed), len(results)
