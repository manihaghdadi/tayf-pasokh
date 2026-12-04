"""Command line interface for batch work without the graphical window.

Examples
--------
    python -m rs_analyzer spectrum records/*.csv --zeta 5,10 --out results
    python -m rs_analyzer design --ss 0.35 --s1 0.15 --soil II --importance 3
    python -m rs_analyzer nonlinear records/*.csv --uy 20 --alpha 0.05
    python -m rs_analyzer validate
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np

from . import __version__
from .core.design_spectrum import build_2800_spectrum, load_coefficients
from .core.engine import AnalysisSettings, MotionData, run_analysis
from .core.export import export_csv
from .core.mdof import (
    assemble_shear_frame,
    mdof_newmark,
    mdof_response_spectrum,
    modal_analysis,
    parse_series,
    spectrum_peaks,
)
from .core.motion import read_csv_motion
from .core.nonlinear import bilinear_spectrum
from .core.record_tools import read_at2
from .core.validation import run_validation, summarize


def load_motion(path: str | Path) -> MotionData:
    """Read a record from ``.AT2`` or CSV/TXT (acceleration in g)."""
    path = Path(path)
    if path.suffix.lower() in (".at2", ".txt") and _looks_like_at2(path):
        return read_at2(path)
    return read_csv_motion(path)


def _looks_like_at2(path: Path) -> bool:
    try:
        head = path.read_text(encoding="utf-8", errors="ignore")[:400].upper()
    except OSError:
        return False
    return "NPTS" in head and "DT" in head


def _periods(t_min: float, t_max: float, points: int, spacing: str) -> np.ndarray:
    if spacing == "log":
        return np.geomspace(t_min, t_max, points)
    return np.linspace(t_min, t_max, points)


def _write_summary(path: Path, rows: list[list[str]], header: list[str]) -> None:
    lines = [",".join(header)]
    lines.extend(",".join(row) for row in rows)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def cmd_spectrum(args: argparse.Namespace) -> int:
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    summary: list[list[str]] = []
    failures = 0
    for name in args.files:
        started = time.perf_counter()
        try:
            motion = load_motion(name)
            settings = AnalysisSettings(
                dt=motion.dt,
                damping_percent=tuple(args.zeta),
                t_min=args.tmin,
                t_max=args.tmax,
                n_points=args.points,
                spacing=args.spacing,
                method=args.method,
            )
            result = run_analysis(motion, settings)
        except Exception as exc:
            failures += 1
            print(f"[خطا] {name}: {exc}", file=sys.stderr)
            continue
        target = out_dir / f"{Path(name).stem}_spectrum.csv"
        export_csv(result, target)
        elapsed = time.perf_counter() - started
        peak = result.peaks()[0]
        summary.append(
            [
                Path(name).name,
                str(int(result.metrics["n"])),
                f"{result.metrics['dt']:.6g}",
                f"{result.metrics['pga_g']:.6f}",
                f"{peak.damping:g}",
                f"{peak.max_psa_g:.6f}",
                f"{peak.t_at_max_psa:.4f}",
                f"{peak.max_psv:.6f}",
                f"{peak.max_sd:.6f}",
                f"{elapsed:.3f}",
            ]
        )
        print(
            f"[انجام شد] {Path(name).name}: PGA = {result.metrics['pga_g']:.4f} g، "
            f"بیشینه PSA = {peak.max_psa_g:.4f} g، {elapsed:.2f} ثانیه → {target.name}"
        )
    if summary:
        _write_summary(
            out_dir / "summary.csv",
            summary,
            [
                "file", "n", "dt", "pga_g", "zeta_percent", "max_psa_g",
                "t_at_max_psa", "max_psv", "max_sd", "elapsed_s",
            ],
        )
        print(f"خلاصه در {out_dir / 'summary.csv'} نوشته شد.")
    return 1 if failures else 0


def cmd_design(args: argparse.Namespace) -> int:
    coefficients = load_coefficients(args.coefficients)
    key = str(args.importance).strip()
    table = coefficients.get("importance", {})
    if key in table:
        importance = float(table[key])
    else:
        try:
            importance = float(key)
        except ValueError:
            importance = 0.0
    if importance <= 0:
        print(f"[خطا] گروه اهمیت «{args.importance}» شناخته نشد.", file=sys.stderr)
        return 1
    periods = _periods(args.tmin, args.tmax, args.points, args.spacing)
    try:
        design = build_2800_spectrum(
            periods, args.ss, args.s1, args.soil, importance, coefficients
        )
    except ValueError as exc:
        print(f"[خطا] {exc}", file=sys.stderr)
        return 1
    rows = np.column_stack([design.periods, design.sa_g])
    target = Path(args.out)
    np.savetxt(
        target, rows, delimiter=",", header="T_s,Sa_g", comments="", fmt="%.8g"
    )
    print(
        f"SDS = {design.sds:.4f} g، SD1 = {design.sd1:.4f} g·s، "
        f"T0 = {design.t0:.4f} s، Ts = {design.ts:.4f} s، "
        f"PGA سطح زمین = {design.meta.get('pga_site_g', 0.0):.4f} g"
    )
    print(
        f"(طیف برای Ie = 1 است؛ Ie = {importance:g} فقط در C = Sa·Ie/Ru و جدول ۶-۲: "
        f"Ie·SDS = {design.meta['sds_ie']:.4f}، Ie·SD1 = {design.meta['sd1_ie']:.4f})"
    )
    print(f"طیف در {target} نوشته شد.")
    return 0


def cmd_nonlinear(args: argparse.Namespace) -> int:
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    periods = _periods(args.tmin, args.tmax, args.points, args.spacing)
    failures = 0
    for name in args.files:
        try:
            motion = load_motion(name)
            result = bilinear_spectrum(
                motion.acc_ms2(),
                motion.dt,
                periods,
                args.zeta / 100.0,
                args.uy / 1000.0,
                args.alpha,
            )
        except Exception as exc:
            failures += 1
            print(f"[خطا] {name}: {exc}", file=sys.stderr)
            continue
        target = out_dir / f"{Path(name).stem}_nonlinear.csv"
        np.savetxt(
            target,
            np.asarray(result.to_rows()),
            delimiter=",",
            header="T_s,peak_u_m,ductility,peak_force_per_mass,hysteretic_energy",
            comments="",
            fmt="%.8g",
        )
        print(
            f"[انجام شد] {Path(name).name}: بیشینه جابه‌جایی "
            f"{result.peak_u.max():.4f} m، بیشینه شکل‌پذیری "
            f"{result.ductility.max():.2f} → {target.name}"
        )
    return 1 if failures else 0


def cmd_mdof(args: argparse.Namespace) -> int:
    try:
        masses = parse_series(args.masses, "جرم طبقه‌ها") * 1000.0
        stiffnesses = parse_series(args.stiffness, "سختی طبقه‌ها") * 1000.0
        mass, spring = assemble_shear_frame(masses, stiffnesses)
        zeta = args.zeta / 100.0
        modal = modal_analysis(mass, spring, zeta)
        motion = load_motion(args.record)
        sd, sa_g = spectrum_peaks(motion.acc_ms2(), motion.dt, modal.periods, zeta)
        order = np.argsort(modal.periods)

        def sa_fn(period: float) -> float:
            return float(np.interp(period, modal.periods[order], sa_g[order]))

        spectrum = mdof_response_spectrum(mass, spring, zeta, sa_fn, modes=modal)
        response = mdof_newmark(
            motion.acc_ms2(), motion.dt, mass, spring, zeta, modes=modal
        )
    except Exception as exc:
        print(f"[خطا] {exc}", file=sys.stderr)
        return 1

    print("مود  دوره(s)    Γ        جرم مؤثر(٪)")
    for index in range(modal.n_modes):
        print(
            f"{index + 1:>3}  {modal.periods[index]:8.4f}  "
            f"{modal.participation[index]:8.3f}  "
            f"{100 * modal.effective_mass_ratio[index]:8.2f}"
        )
    peaks = response.peaks()
    print(
        f"جابه‌جایی بام: تاریخچه {peaks['disp'][-1] * 1000:.2f} mm، "
        f"CQC {abs(spectrum.cqc_disp[-1]) * 1000:.2f} mm"
    )
    print(
        f"برش پایه: تاریخچه {np.max(np.abs(response.base_shear)) / 1000:.1f} kN، "
        f"SRSS {spectrum.srss_base_shear / 1000:.1f} kN، "
        f"CQC {spectrum.cqc_base_shear / 1000:.1f} kN"
    )
    out = Path(args.out)
    rows = np.column_stack(
        [
            np.arange(1, response.n_dof + 1),
            peaks["disp"] * 1000.0,
            np.abs(spectrum.cqc_disp) * 1000.0,
            peaks["drift"] * 1000.0,
            peaks["shear"] / 1000.0,
        ]
    )
    np.savetxt(
        out,
        rows,
        delimiter=",",
        header="story,peak_disp_mm,cqc_disp_mm,peak_drift_mm,peak_shear_kN",
        comments="",
        fmt="%.6g",
    )
    print(f"نتایج طبقه‌ها در {out} نوشته شد.")
    return 0


def cmd_validate(_args: argparse.Namespace) -> int:
    checks = run_validation()
    passed, total = summarize(checks)
    for check in checks:
        mark = "قبول" if check.passed else "رد"
        print(f"[{mark}] {check.name}: خطا {check.error_pct:.3g} (تلورانس {check.tolerance_pct:g})")
    print(f"{passed} از {total} سنجه قبول شد.")
    return 0 if passed == total else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rs_analyzer",
        description="طیف‌پاسخ — تحلیل طیف پاسخ زلزله از خط فرمان",
    )
    parser.add_argument("--version", action="version", version=f"طیف‌پاسخ {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    spectrum = sub.add_parser("spectrum", help="تحلیل دسته‌ای طیف پاسخ روی چند رکورد")
    spectrum.add_argument("files", nargs="+", help="فایل‌های AT2 / CSV / TXT")
    spectrum.add_argument("--zeta", default="5", help="میرایی‌ها به درصد، با کاما (مثلاً 2,5,10)")
    spectrum.add_argument("--tmin", type=float, default=0.02)
    spectrum.add_argument("--tmax", type=float, default=4.0)
    spectrum.add_argument("--points", type=int, default=200)
    spectrum.add_argument("--spacing", choices=("log", "linear"), default="log")
    spectrum.add_argument("--method", choices=("exact", "newmark"), default="exact")
    spectrum.add_argument("--out", default="cli_output")
    spectrum.set_defaults(func=cmd_spectrum)

    design = sub.add_parser("design", help="طیف طرح استاندارد ۲۸۰۰ (ویرایش پنجم)")
    design.add_argument("--ss", type=float, required=True, help="شتاب طیفی سنگ بستر در دورهٔ کوتاه (g)")
    design.add_argument("--s1", type=float, required=True, help="شتاب طیفی سنگ بستر در ۱ ثانیه (g)")
    design.add_argument("--soil", default="II", help="نوع زمین I تا V")
    design.add_argument("--importance", default="3", help="گروه اهمیت ۱ تا ۴ (یا مقدار Ie)")
    design.add_argument("--tmin", type=float, default=0.01)
    design.add_argument("--tmax", type=float, default=6.0)
    design.add_argument("--points", type=int, default=200)
    design.add_argument("--spacing", choices=("log", "linear"), default="log")
    design.add_argument("--coefficients", default=None, help="فایل ضرایب جایگزین (JSON)")
    design.add_argument("--out", default="design_spectrum.csv")
    design.set_defaults(func=cmd_design)

    nonlinear = sub.add_parser("nonlinear", help="طیف غیرخطی نوسانگر دوخطی")
    nonlinear.add_argument("files", nargs="+")
    nonlinear.add_argument("--uy", type=float, required=True, help="جابه‌جایی تسلیم (میلی‌متر)")
    nonlinear.add_argument("--alpha", type=float, default=0.0, help="نسبت سختی پس از تسلیم")
    nonlinear.add_argument("--zeta", type=float, default=5.0)
    nonlinear.add_argument("--tmin", type=float, default=0.05)
    nonlinear.add_argument("--tmax", type=float, default=3.0)
    nonlinear.add_argument("--points", type=int, default=60)
    nonlinear.add_argument("--spacing", choices=("log", "linear"), default="log")
    nonlinear.add_argument("--out", default="cli_output")
    nonlinear.set_defaults(func=cmd_nonlinear)

    mdof = sub.add_parser("mdof", help="سازهٔ چنددرجهٔ آزادی (ساختمان برشی) روی یک رکورد")
    mdof.add_argument("record", help="فایل رکورد AT2 / CSV / TXT")
    mdof.add_argument("--masses", default="40,40,30", help="جرم طبقه‌ها به تن، از پایین")
    mdof.add_argument("--stiffness", default="20000,18000,15000", help="سختی طبقه‌ها به kN/m")
    mdof.add_argument("--zeta", type=float, default=5.0, help="نسبت میرایی به درصد")
    mdof.add_argument("--out", default="mdof_stories.csv")
    mdof.set_defaults(func=cmd_mdof)

    validate = sub.add_parser("validate", help="اجرای سنجه‌های اعتبارسنجی")
    validate.set_defaults(func=cmd_validate)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "spectrum":
        try:
            args.zeta = [float(value) for value in str(args.zeta).replace("،", ",").split(",")]
        except ValueError:
            parser.error("فهرست میرایی نامعتبر است.")
        if not args.zeta:
            parser.error("حداقل یک میرایی لازم است.")
    return int(args.func(args))


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
