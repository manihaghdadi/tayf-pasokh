"""Cross-check of the solver against OpenSeesPy (the industrial reference).

OpenSees is the open-source structural-analysis code used in research and
practice.  This script builds the same linear SDOF oscillator in OpenSees — a
``zeroLength`` elastic spring, a parallel ``Viscous`` damper, a lumped mass and
a uniform excitation — runs OpenSees' Newmark integrator with the same
``beta``/``gamma`` and the same time step, and compares the peak relative
displacement with

* ``newmark_beta`` — the same integrator implemented here.  This compares the
  *implementation* against an independent program, so the two must agree to
  round-off/hand-over differences;
* ``exact_sdof_response`` — the refined exact solution, which resolves the peak
  between record samples and is therefore slightly larger at short periods.

Install the optional tool first::

    pip install openseespy

Run::

    python tools/compare_opensees.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rs_analyzer.core.engine import (  # noqa: E402
    G,
    exact_sdof_response,
    newmark_beta,
)
from rs_analyzer.core.motion import read_csv_motion  # noqa: E402

PERIODS = (0.1, 0.35, 0.8, 1.5, 3.0)
DAMPING = 0.05
SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "el_centro_1940_ns.csv"


def opensees_peak(
    acc_ms2: np.ndarray, dt: float, period: float, damping: float
) -> float:
    """Peak |u| of the same oscillator integrated by OpenSees."""
    import openseespy.opensees as ops

    omega = 2.0 * np.pi / period
    stiffness = omega * omega
    c = 2.0 * damping * omega
    values = np.asarray(acc_ms2, dtype=float).tolist()

    ops.wipe()
    ops.model("basic", "-ndm", 1, "-ndf", 1)
    ops.node(1, 0.0)
    ops.fix(1, 1)
    ops.node(2, 0.0)
    ops.uniaxialMaterial("Elastic", 1, stiffness)
    ops.element("zeroLength", 1, 1, 2, "-mat", 1, "-dir", 1)
    if damping > 0:
        # Rayleigh damping is ignored by this build for a one-DOF zeroLength
        # model, so the dashpot is added as an explicit viscous element.
        ops.uniaxialMaterial("Viscous", 2, c, 1.0)
        ops.element("zeroLength", 2, 1, 2, "-mat", 2, "-dir", 1)
    ops.mass(2, 1.0)
    ops.timeSeries("Path", 1, "-dt", dt, "-values", *values)
    ops.pattern("UniformExcitation", 1, 1, "-accel", 1)
    ops.constraints("Plain")
    ops.numberer("Plain")
    ops.system("FullGeneral")
    ops.test("NormDispIncr", 1e-12, 20)
    ops.algorithm("Linear")
    ops.integrator("Newmark", 0.5, 0.25)
    ops.analysis("Transient")

    peak = 0.0
    for _ in range(len(values) - 1):
        ops.analyze(1, dt)
        peak = max(peak, abs(float(ops.nodeDisp(2, 1))))
    ops.wipe()
    return peak


def main() -> int:
    try:
        import openseespy.opensees  # noqa: F401
    except Exception as exc:  # pragma: no cover - optional tool
        print(f"OpenSeesPy در دسترس نیست ({exc})؛ نصب: pip install openseespy")
        return 2

    motion = read_csv_motion(SAMPLE)
    ag = motion.acc_ms2()
    print(f"رکورد: {motion.source} | {motion.n} نمونه | dt = {motion.dt:g} s | PGA = {motion.pga_g:.4f} g")
    print(f"{'T (s)':>8} {'OpenSees':>12} {'Newmark':>12} {'اختلاف':>9} "
          f"{'دقیق':>12} {'اختلاف':>9}")

    worst_same = 0.0
    worst_exact = 0.0
    for period in PERIODS:
        reference = opensees_peak(ag, motion.dt, period, DAMPING)
        same = float(np.max(np.abs(newmark_beta(ag, motion.dt, period, DAMPING).u)))
        exact = float(
            np.max(np.abs(exact_sdof_response(ag, motion.dt, period, DAMPING).u))
        )
        same_pct = 100.0 * abs(same - reference) / reference
        exact_pct = 100.0 * abs(exact - reference) / reference
        worst_same = max(worst_same, same_pct)
        worst_exact = max(worst_exact, exact_pct)
        print(
            f"{period:8.2f} {reference:12.6f} {same:12.6f} {same_pct:8.4f}% "
            f"{exact:12.6f} {exact_pct:8.4f}%"
        )

    print(
        f"\nبیشینهٔ اختلاف با OpenSees: همان انتگرال‌گیر {worst_same:.4f}%، "
        f"حل دقیق {worst_exact:.4f}%"
    )
    print(
        "حل دقیق کمی بزرگ‌تر است چون بیشینهٔ بین نمونه‌های رکورد را هم پیدا می‌کند "
        "(اختلاف در دوره‌های کوتاه بیشتر است)."
    )
    print(f"شتاب گرانش به‌کاررفته: {G:g} m/s²")
    return 0 if worst_same < 0.1 else 1


if __name__ == "__main__":
    raise SystemExit(main())
