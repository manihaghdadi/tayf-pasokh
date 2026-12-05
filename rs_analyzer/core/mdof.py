"""Linear multi-degree-of-freedom structures (shear frame).

The package started as a single-degree-of-freedom tool.  This module adds the
standard classroom MDOF model: a **shear building** with one horizontal degree
of freedom per floor, floor masses ``m_i`` and story stiffnesses ``k_i``
(story ``i`` between floor ``i-1`` and floor ``i``, the ground being fixed).

What is here
------------
* :func:`assemble_shear_frame` - the ``M`` and ``K`` matrices.
* :func:`modal_analysis` - the symmetric eigenproblem ``K phi = omega^2 M phi``,
  giving periods, mass-normalised mode shapes, participation factors and
  effective modal masses.
* :func:`mdof_newmark` - Newmark constant-average-acceleration time history
  (``beta = 1/4``, ``gamma = 1/2``) with a **modal** damping matrix
  ``C = (M phi) diag(2 zeta_i omega_i) (M phi)^T``, so each mode has exactly
  the damping ratio the user asked for.  Returns floor displacements,
  velocities, absolute accelerations, story drifts and story shears.
* :func:`mdof_response_spectrum` - response-spectrum analysis: modal maxima are
  combined with **SRSS** and with the **CQC** rule (Der Kiureghian), whose
  correlation coefficient for equal modal damping is

      rho_ij = 8 zeta^2 (1 + r) r^(3/2) / ((1 - r^2)^2 + 4 zeta^2 r (1 + r)^2)

  with ``r = omega_i / omega_j``; it equals 1 for ``r = 1`` and tends to 0 for
  well separated modes, which is the behaviour SRSS assumes.

Sign convention: ``u`` is the floor displacement relative to the ground,
positive to the right, and the ground acceleration enters as ``-M 1 a_g``.
Units are SI: kg, N/m, m, s.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Sequence

import numpy as np

from .engine import BETA, G, GAMMA

__all__ = [
    "ModalAnalysis",
    "MDOFResponse",
    "RSAResult",
    "assemble_shear_frame",
    "modal_analysis",
    "mdof_newmark",
    "mdof_response_spectrum",
    "cqc_coefficient",
    "parse_series",
]

STEPS_PER_PERIOD = 20  # Newmark steps on the shortest period


# ---------------------------------------------------------------------------
# Input helpers
# ---------------------------------------------------------------------------
def parse_series(text: str, name: str) -> np.ndarray:
    """Read a comma/space separated list of numbers (Persian digits too)."""
    from .motion import parse_number

    tokens = [t for t in text.replace("،", ",").replace(";", ",").split(",")]
    values: list[float] = []
    for token in tokens:
        token = token.strip()
        if not token:
            continue
        try:
            values.append(parse_number(token))
        except ValueError:
            raise ValueError(f"مقدار «{token}» در {name} عدد معتبر نیست.") from None
    if not values:
        raise ValueError(f"فهرست {name} خالی است.")
    return np.asarray(values, dtype=float)


# ---------------------------------------------------------------------------
# Assembly and modes
# ---------------------------------------------------------------------------
def assemble_shear_frame(
    masses: Sequence[float], stiffnesses: Sequence[float]
) -> tuple[np.ndarray, np.ndarray]:
    """Build ``M`` and ``K`` of a shear frame (kg, N/m).

    ``stiffnesses[i]`` is the stiffness of the story between floor ``i-1``
    and floor ``i``; the first story connects to the fixed ground.
    """
    m = np.asarray(masses, dtype=float).ravel()
    k = np.asarray(stiffnesses, dtype=float).ravel()
    if m.size != k.size:
        raise ValueError(
            f"تعداد جرم‌ها ({m.size}) با تعداد سختی‌ها ({k.size}) برابر نیست."
        )
    if m.size < 1:
        raise ValueError("سازه باید حداقل یک طبقه داشته باشد.")
    if np.any(m <= 0):
        raise ValueError("جرم هر طبقه باید مثبت باشد.")
    if np.any(k <= 0):
        raise ValueError("سختی هر طبقه باید مثبت باشد.")

    n = m.size
    mass = np.diag(m)
    stiff = np.zeros((n, n), dtype=float)
    for story in range(n):
        kk = float(k[story])
        stiff[story, story] += kk
        if story > 0:
            stiff[story - 1, story - 1] += kk
            stiff[story - 1, story] -= kk
            stiff[story, story - 1] -= kk
    return mass, stiff


@dataclass
class ModalAnalysis:
    """Eigen-solution of one shear frame."""

    omega: np.ndarray          # circular frequencies, rad/s (ascending)
    periods: np.ndarray        # 2*pi/omega, s
    shapes: np.ndarray         # (n_dof, n_modes), mass-normalised columns
    participation: np.ndarray  # modal participation factors
    effective_mass: np.ndarray # participation^2 (unit total mass)
    total_mass: float
    damping: np.ndarray        # damping ratio of each mode

    @property
    def n_modes(self) -> int:
        return int(self.omega.size)

    @property
    def effective_mass_ratio(self) -> np.ndarray:
        return self.effective_mass / self.total_mass

    def damping_matrix(self, M: np.ndarray) -> np.ndarray:
        """``C = (M phi) diag(2 zeta omega) (M phi)^T`` for mass-normalised modes.

        With ``phi^T M phi = I`` this gives ``phi^T C phi = 2 zeta omega``, so
        every mode carries exactly its own damping ratio.
        """
        p = M @ self.shapes
        modal = 2.0 * self.damping * self.omega
        return (p * modal) @ p.T

    def describe(self) -> list[tuple[float, float, float]]:
        """``(period, participation, effective mass ratio)`` per mode."""
        return [
            (
                float(self.periods[i]),
                float(self.participation[i]),
                float(self.effective_mass_ratio[i]),
            )
            for i in range(self.n_modes)
        ]


def _generalised_eigh(
    stiff: np.ndarray, mass: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Eigenvalues/vectors of ``K phi = w^2 M phi`` (SciPy, else Cholesky)."""
    try:
        from scipy.linalg import eigh as _sp_eigh

        return _sp_eigh(stiff, mass)
    except ImportError:  # pragma: no cover - SciPy is an optional accelerator
        pass
    try:
        lower = np.linalg.cholesky(mass)
        inv = np.linalg.inv(lower)
        reduced = inv @ stiff @ inv.T
        w2, vectors = np.linalg.eigh(reduced)
        return w2, inv.T @ vectors
    except np.linalg.LinAlgError as exc:
        raise ValueError(f"حل مسألهٔ ویژه همگرا نشد: {exc}") from None


def modal_analysis(
    M: np.ndarray,
    K: np.ndarray,
    damping: float | Sequence[float] = 0.05,
) -> ModalAnalysis:
    """Solve the generalised symmetric eigenproblem and normalise the modes."""
    mass = np.asarray(M, dtype=float)
    stiff = np.asarray(K, dtype=float)
    if mass.shape[0] != mass.shape[1] or stiff.shape != mass.shape:
        raise ValueError("ماتریس جرم و سختی باید مربعی و هم‌اندازه باشند.")
    n = mass.shape[0]

    zeta = np.asarray(damping, dtype=float).ravel()
    if zeta.size == 1:
        zeta = np.repeat(zeta, n)
    if zeta.size != n:
        raise ValueError("تعداد نسبت‌های میرایی باید یک یا برابر تعداد مودها باشد.")
    if np.any(zeta < 0) or np.any(zeta >= 1):
        raise ValueError("نسبت میرایی باید در بازهٔ ۰ تا ۱ باشد.")

    w2, phi = _generalised_eigh(stiff, mass)
    w2 = np.maximum(np.asarray(w2, dtype=float), 1e-30)

    # Mass-normalise every column explicitly; the LAPACK convention is not
    # guaranteed to give phi^T M phi = 1 for all drivers.
    for j in range(phi.shape[1]):
        scale = float(phi[:, j] @ mass @ phi[:, j])
        if scale <= 0:
            raise ValueError("مود منفی یا صفر به دست آمد؛ ماتریس جرم معتبر نیست.")
        phi[:, j] /= math.sqrt(scale)

    # Deterministic sign: the first non-zero component of a mode is positive.
    for j in range(phi.shape[1]):
        column = phi[:, j]
        index = int(np.flatnonzero(np.abs(column) > 1e-12)[0])
        if column[index] < 0:
            phi[:, j] = -column

    omega = np.sqrt(w2)
    periods = 2.0 * math.pi / omega
    ones = np.ones(n)
    participation = phi.T @ mass @ ones
    effective = participation**2

    return ModalAnalysis(
        omega=omega,
        periods=periods,
        shapes=phi,
        participation=participation,
        effective_mass=effective,
        total_mass=float(np.sum(np.diag(mass))),
        damping=zeta,
    )


# ---------------------------------------------------------------------------
# Time history
# ---------------------------------------------------------------------------
@dataclass
class MDOFResponse:
    """Response history of a linear MDOF shear frame."""

    time: np.ndarray
    u: np.ndarray            # (n_dof, n_steps) floor displacement, m
    v: np.ndarray            # relative velocity, m/s
    a_rel: np.ndarray        # relative acceleration, m/s^2
    a_abs: np.ndarray        # absolute acceleration, m/s^2
    drift: np.ndarray        # story drift, m
    story_shear: np.ndarray  # story shear force, N
    base_shear: np.ndarray   # first-story shear, N
    modes: ModalAnalysis
    damping: float

    @property
    def n_dof(self) -> int:
        return int(self.u.shape[0])

    @property
    def roof_disp(self) -> np.ndarray:
        return self.u[-1]

    def peaks(self) -> dict[str, np.ndarray]:
        """Peak absolute value of every story quantity."""
        return {
            "disp": np.max(np.abs(self.u), axis=1),
            "drift": np.max(np.abs(self.drift), axis=1),
            "shear": np.max(np.abs(self.story_shear), axis=1),
            "acc": np.max(np.abs(self.a_abs), axis=1),
        }


def _story_stiffness(stiff: np.ndarray) -> np.ndarray:
    """Recover ``k_i`` from the assembled matrix (``K[i,i] = k_i + k_{i+1}``)."""
    n = stiff.shape[0]
    story_k = np.empty(n)
    for i in range(n):
        above = float(stiff[i, i + 1]) if i + 1 < n else 0.0
        story_k[i] = float(stiff[i, i] + above)
    return story_k


def _solver(matrix: np.ndarray):
    """Return a function solving ``matrix @ x = b`` with one factorisation."""
    try:  # SciPy factorises once; the loop then only does back-substitution.
        from scipy.linalg import lu_factor, lu_solve

        lu = lu_factor(matrix)
        return lambda b: lu_solve(lu, b)
    except Exception:  # pragma: no cover - SciPy is optional
        return lambda b: np.linalg.solve(matrix, b)


def mdof_newmark(
    acc_ms2: Sequence[float],
    dt: float,
    M: np.ndarray,
    K: np.ndarray,
    damping: float = 0.05,
    modes: ModalAnalysis | None = None,
) -> MDOFResponse:
    """Integrate a linear shear frame under a ground acceleration record."""
    ag = np.asarray(acc_ms2, dtype=float).ravel()
    if ag.size < 2:
        raise ValueError("برای تحلیل حداقل دو نمونه لازم است.")
    if not (dt > 0):
        raise ValueError("گام زمانی باید بزرگ‌تر از صفر باشد.")
    mass = np.asarray(M, dtype=float)
    stiff = np.asarray(K, dtype=float)
    n = mass.shape[0]

    modal = modes if modes is not None else modal_analysis(mass, stiff, damping)
    if modal.n_modes != n:
        raise ValueError("تعداد مودها با تعداد درجات آزادی برابر نیست.")
    # Newmark (average acceleration) is stable for any step but its period
    # elongation grows like (dt/T)^2/12 *(2 pi)^2; at the raw record step the
    # higher modes of a frame are far from resolved.  The record is therefore
    # refined by linear interpolation (the same assumption as the exact
    # solver) so that the shortest period gets at least STEPS_PER_PERIOD
    # steps; results are reported on the original time grid.
    shortest = float(np.min(modal.periods))
    factor = max(1, int(math.ceil(dt * STEPS_PER_PERIOD / shortest)))
    if factor > 1:
        fine_dt = dt / factor
        fine_t = np.arange((ag.size - 1) * factor + 1) * fine_dt
        fine_ag = np.interp(fine_t, np.arange(ag.size) * dt, ag)
        fine = mdof_newmark(fine_ag, fine_dt, M, K, damping, modes=modal)
        keep = slice(0, None, factor)
        u_, v_, a_ = fine.u[:, keep], fine.v[:, keep], fine.a_rel[:, keep]
        drift_ = fine.drift[:, keep]
        shear_ = fine.story_shear[:, keep]
        return MDOFResponse(
            time=np.arange(ag.size, dtype=float) * dt,
            u=u_,
            v=v_,
            a_rel=a_,
            a_abs=a_ + ag[None, :],
            drift=drift_,
            story_shear=shear_,
            base_shear=shear_[0],
            modes=modal,
            damping=float(modal.damping[0]),
        )

    c_mat = modal.damping_matrix(mass)
    if not np.allclose(c_mat, c_mat.T, atol=1e-9):
        raise ValueError("ماتریس میرایی باید متقارن باشد.")  # pragma: no cover

    c0 = 1.0 / (BETA * dt * dt)
    c1 = GAMMA / (BETA * dt)
    c2 = 1.0 / (BETA * dt)
    c3 = 1.0 / (2.0 * BETA) - 1.0
    c4 = GAMMA / BETA - 1.0
    c5 = dt * (GAMMA / (2.0 * BETA) - 1.0)

    k_eff = stiff + c0 * mass + c1 * c_mat
    solve = _solver(k_eff)

    influence = mass @ np.ones(n)
    steps = ag.size
    u = np.zeros((n, steps))
    v = np.zeros((n, steps))
    a = np.zeros((n, steps))
    a[:, 0] = -ag[0]

    for i in range(steps - 1):
        p_eff = (
            -influence * ag[i + 1]
            + mass @ (c0 * u[:, i] + c2 * v[:, i] + c3 * a[:, i])
            + c_mat @ (c1 * u[:, i] + c4 * v[:, i] + c5 * a[:, i])
        )
        u_new = solve(p_eff)
        a_new = c0 * (u_new - u[:, i]) - c2 * v[:, i] - c3 * a[:, i]
        v_new = v[:, i] + dt * ((1.0 - GAMMA) * a[:, i] + GAMMA * a_new)
        u[:, i + 1] = u_new
        v[:, i + 1] = v_new
        a[:, i + 1] = a_new

    drift = np.diff(np.vstack([np.zeros((1, steps)), u]), axis=0)
    story_shear = _story_stiffness(stiff)[:, None] * drift

    return MDOFResponse(
        time=np.arange(steps, dtype=float) * dt,
        u=u,
        v=v,
        a_rel=a,
        a_abs=a + ag[None, :],
        drift=drift,
        story_shear=story_shear,
        base_shear=story_shear[0],
        modes=modal,
        damping=float(modal.damping[0]),
    )


# ---------------------------------------------------------------------------
# Response-spectrum analysis
# ---------------------------------------------------------------------------
def cqc_coefficient(omega_i: float, omega_j: float, damping: float) -> float:
    """CQC cross-modal correlation coefficient for equal modal damping.

    Der Kiureghian's white-noise approximation with
    ``r = omega_i / omega_j``: 1 when the frequencies coincide and 0 when they
    are far apart (which is the assumption behind SRSS).
    """
    if omega_i <= 0 or omega_j <= 0:
        raise ValueError("فرکانس مودها باید مثبت باشد.")
    z = float(damping)
    r = float(omega_i) / float(omega_j)
    numerator = 8.0 * z * z * (1.0 + r) * r**1.5
    denominator = (1.0 - r * r) ** 2 + 4.0 * z * z * r * (1.0 + r) ** 2
    if denominator <= 0:  # pragma: no cover - only for zero damping and r = 1
        return 1.0
    return float(np.clip(numerator / denominator, 0.0, 1.0))


def _combine_srss(values: np.ndarray) -> np.ndarray:
    """Square root of the sum of squares along the mode axis."""
    return np.sqrt(np.sum(np.asarray(values, dtype=float) ** 2, axis=-1))


def _combine_cqc(values: np.ndarray, omega: np.ndarray, damping: float) -> np.ndarray:
    """CQC combination along the mode axis, keeping the sign of each modal peak."""
    vals = np.asarray(values, dtype=float)
    n_modes = vals.shape[-1]
    rho = np.ones((n_modes, n_modes))
    for i in range(n_modes):
        for j in range(n_modes):
            rho[i, j] = 1.0 if i == j else cqc_coefficient(omega[i], omega[j], damping)
    quadratic = np.einsum("ij,...i,...j->...", rho, vals, vals)
    return np.sqrt(np.maximum(quadratic, 0.0))


@dataclass
class RSAResult:
    """Modal maxima and their SRSS/CQC combinations."""

    modes: ModalAnalysis
    sa_g: np.ndarray          # spectral acceleration of each mode, g
    sd: np.ndarray            # spectral displacement of each mode, m
    modal_disp: np.ndarray    # (n_dof, n_modes) peak modal floor displacement
    modal_drift: np.ndarray   # (n_stories, n_modes)
    modal_shear: np.ndarray   # (n_stories, n_modes)
    srss_disp: np.ndarray
    cqc_disp: np.ndarray
    srss_drift: np.ndarray
    cqc_drift: np.ndarray
    srss_shear: np.ndarray
    cqc_shear: np.ndarray

    @property
    def srss_base_shear(self) -> float:
        return float(abs(self.srss_shear[0]))

    @property
    def cqc_base_shear(self) -> float:
        return float(abs(self.cqc_shear[0]))

    def rows(self) -> list[tuple[float, ...]]:
        """``(story, disp, drift, shear)`` from the CQC combination."""
        out = []
        for i in range(self.cqc_disp.size):
            out.append(
                (
                    float(i + 1),
                    float(self.cqc_disp[i]),
                    float(self.cqc_drift[i]),
                    float(self.cqc_shear[i]),
                )
            )
        return out


def mdof_response_spectrum(
    M: np.ndarray,
    K: np.ndarray,
    damping: float,
    sa_g_fn: Callable[[float], float],
    modes: ModalAnalysis | None = None,
) -> RSAResult:
    """Response-spectrum analysis of a shear frame.

    ``sa_g_fn(period)`` returns the design spectral acceleration in g for a
    period in seconds (for example :func:`rs_analyzer.core.design_spectrum.
    build_2800_spectrum` interpolated on the record, or a computed spectrum).
    """
    mass = np.asarray(M, dtype=float)
    stiff = np.asarray(K, dtype=float)
    n = mass.shape[0]
    modal = modes if modes is not None else modal_analysis(mass, stiff, damping)

    sa = np.array([float(sa_g_fn(float(t))) for t in modal.periods], dtype=float)
    if np.any(sa < 0):
        raise ValueError("شتاب طیفی نمی‌تواند منفی باشد.")
    sd = sa * G / (modal.omega**2)

    modal_disp = modal.shapes * modal.participation[None, :] * sd[None, :]
    drift = np.diff(np.vstack([np.zeros((1, modal.n_modes)), modal_disp]), axis=0)
    shear = _story_stiffness(stiff)[:, None] * drift

    zeta = float(np.mean(modal.damping))
    return RSAResult(
        modes=modal,
        sa_g=sa,
        sd=sd,
        modal_disp=modal_disp,
        modal_drift=drift,
        modal_shear=shear,
        srss_disp=_combine_srss(modal_disp),
        cqc_disp=_combine_cqc(modal_disp, modal.omega, zeta),
        srss_drift=_combine_srss(drift),
        cqc_drift=_combine_cqc(drift, modal.omega, zeta),
        srss_shear=_combine_srss(shear),
        cqc_shear=_combine_cqc(shear, modal.omega, zeta),
    )


def spectrum_peaks(
    acc_ms2: Sequence[float],
    dt: float,
    periods: Sequence[float],
    damping: float,
) -> tuple[np.ndarray, np.ndarray]:
    """``(Sd, Sa_g)`` of the record at the given periods (exact solver)."""
    from .engine import exact_spectrum

    per = np.asarray(periods, dtype=float).ravel()
    sd, _v, _a = exact_spectrum(acc_ms2, dt, per, damping)
    sa_g = (2.0 * math.pi / per) ** 2 * sd / G
    return sd, sa_g
