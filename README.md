# TayfPasokh — Earthquake Response Spectrum Analyzer

Windows desktop application for linear response analysis of single-degree-of-freedom
(SDOF) systems: response spectra from the **exact Nigam–Jennings solution** of a
piecewise-linear ground motion, plus harmonic loading, Duhamel integral, piecewise-exact
loading, Fourier and tripartite spectra, the **Standard 2800 (5th edition) design
spectrum**, multi-record statistics, SRSS / 100-30 component combination and a
**bilinear nonlinear SDOF** analysis. The Newmark-β integrator is kept as an
independent reference and for the system explorer. Reports are exported to CSV,
Excel, HTML and **PDF**, and the same engine runs from a **command line** for batch work.
The user interface is Persian and right-to-left; every plot and result is displayed
inside the application itself.

**Version:** 2.4.3

[English](README.md) | [فارسی](README_FA.md)

## Download (ready to run, no Python required)

Get the 64-bit Windows build from the [Releases page](https://github.com/manihaghdadi/tayf-pasokh/releases/latest).
Each release ships two files: `tayf-pasokh-<version>-setup.exe` (installer, per-user,
no administrator rights needed) and `tayf-pasokh-<version>-win64.zip` (portable —
extract the whole archive and run `TayfPasokh.exe`; the exe must stay next to its
`_internal` folder).

## Screenshots

| Dashboard | Data & settings |
|---|---|
| ![Dashboard](docs/screenshots/01-dashboard.png) | ![Data and settings](docs/screenshots/02-data.png) |

| System explorer | Response spectrum |
|---|---|
| ![System explorer](docs/screenshots/03-explore.png) | ![Response spectrum](docs/screenshots/04-charts-spectrum.png) |

| Results table | Help & theory |
|---|---|
| ![Results table](docs/screenshots/05-results.png) | ![Help and theory](docs/screenshots/06-help.png) |

| Record tools: baseline correction, taper, filters |
|---|
| ![Record tools](docs/screenshots/07-record.png) |

> Screenshots were captured with the synthetic sample record that ships with the app.

## Features

**Dashboard** — summary cards (PGA, peak PSA, the period at peak PSA, sample count),
record properties (PGV, PGD, duration, time step, damping ratios, period range), and
quick plots of the input and analysed acceleration plus the PSA spectrum.

**Data & settings** — paste an accelerogram by hand (one value per line in g, Persian
digits accepted), or load CSV/TXT with one acceleration column or two columns
(time, acceleration). The time step is detected from the time column and checked for
uniformity. Data are validated with explicit error messages (line number, allowed
range) before the run.

**System explorer** — choose the angular frequency ω (rad/s) or the period T (s) and the
app converts between them, computing the time-history response of that oscillator
immediately. The PSA spectrum is drawn at the same damping ratio with a marker on the
selected period; clicking anywhere on the spectrum selects that period and plots its
response, and clicking the response shows u, v and a at that instant.

**Analysis** — exact SDOF response for a piecewise-linear ground motion (Nigam–Jennings),
computing Sd, PSV = ωSd, PSA = ω²Sd, the true peak relative velocity SV and true peak
absolute acceleration SA, plus PGA, PGV, PGD, Arias intensity and 5–95 % significant
duration. Each period is resampled to at least 64 points per period so short periods are
not limited by the record step; several damping ratios run in one vectorised sweep on a
worker thread with a progress bar and cancellation.

**Record tools** — read PEER NGA AT2 files (header `NPTS`, `DT`, unit line, glued
E-format numbers) or CSV, choose the acceleration unit (g, m/s², cm/s²), remove the mean,
remove a linear trend, apply a zero-phase Butterworth-magnitude band-pass (FFT domain),
crop in time and scale to a target PGA, with a before/after table and three plots.

**Harmonic loading** — closed-form response to `p₀ sin(Ωt)` and to harmonic base
acceleration: total/steady/transient response, dynamic factor `R_D(β)`, phase angle, the
resonance peak `β = √(1−2ζ²)` and the `β = 1, ζ = 0` limit (linear growth, no division by
zero).

**Duhamel and piecewise-exact** — the Duhamel integral by trapezoidal or Simpson
quadrature with the running integrals `A(t)`, `B(t)`, and the exact piecewise-linear
solution (independent of the step size), compared side by side with a step table.

**Response envelopes** — on the same page every period is solved exactly for the
piecewise-linear load and only its peak is kept: three tabs draw peak `|u|`, peak
`|u̇|` and peak `|2ζω·u̇ + ω²·u|` against period, one curve per damping ratio. The
table must be equally spaced in time (0.02 s, say); a table that starts after
t = 0 gets a zero lead point. Peaks are searched inside the table by default, and
the *free vibration after the table (s)* field (default 0) appends that much zero
load for a record that ends near zero; if the last load is not zero it ramps to
zero over one step, which adds an impulse of `p_last·dt/2`. Enter a
ground-acceleration table with `mass = 1`. The exact comparison is evaluated on
the page grid as well as the table nodes, so a 0.02 s table no longer shows a fake
~9 % error (it reads 0.2 %).

**Earthquake time history and spectra** — response of one period to the record with
`Sd/PSV/PSA`, peak marker and three-period comparison; PSA vs SA and PSV vs SV charts.

**Fourier and tripartite** — one-sided amplitude spectrum with Hann/rectangular/Hamming/
Tukey windows and smoothing, dominant frequency and period, plus the D–V–A chart with
constant-PSA and constant-Sd guide lines.

**Design and multi-record** — the three-branch design spectrum from `SDS`/`SD1`
(`T₀ = 0.2 SD1/SDS`, `Ts = SD1/SDS`) overlaid on the computed spectra, and the mean and
mean + 1σ of PGA-normalised spectra grouped by a user-entered soil description.

**Charts** — input acceleration, PSA, PSV and Sd, with matplotlib zoom/pan, value readout
under the cursor, linear or logarithmic period axis, filtering by damping ratio and PNG
export of each figure.

**Results table** — sortable columns (numeric sorting), search across all columns, filter
by damping ratio, and export to CSV, Excel (formatted, multi-sheet) or an HTML report that
embeds the charts.

## Install and run from source

Requires Python 3.10 or newer on Windows.

```bat
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python main.py
```

Run directly with a record file:

```bat
python main.py samples\sample_synthetic.csv
```

## Input file format

Two columns (recommended):

```csv
time,acceleration
0.00,0.0000
0.01,0.0152
0.02,-0.0331
```

Single column:

```csv
0.0000
0.0152
-0.0331
```

- Acceleration is in **g**.
- A header row is allowed and ignored.
- The separator may be a comma, semicolon, tab or space.
- In single-column mode the time step comes from the `dt` field in the UI.
- A non-uniform time column stops the run with an error message.

`samples/sample_synthetic.csv` is a **synthetic** 20-second record with a 0.01 s step,
intended for trying the program out; it is not a real earthquake record.

## Method

Equation of motion of a linear oscillator with unit mass:

```
ü + 2ζω u̇ + ω² u = −a_g(t)
```

For the response spectrum the load is taken as linear between record samples and the
equation is solved **exactly** on every interval (Nigam & Jennings, 1969):

```
u(i+1) = A11 u(i) + A12 v(i) + B11 p(i) + B12 p(i+1)
v(i+1) = A21 u(i) + A22 v(i) + B21 p(i) + B22 p(i+1)
```

with `p = −a_g`, `A` built from `exp(−ζωΔt)`, `cos(ω_DΔt)`, `sin(ω_DΔt)` and `B` from the
ramp term of the load. Each period is evaluated on a grid of at least 64 points per
period (linear interpolation of a piecewise-linear record reproduces the same function),
so the peak is resolved even when the period is close to the record step. Initial
conditions: `u₀ = v₀ = 0`. Newmark-β with average acceleration (`β = 1/4`, `γ = 1/2`) is
kept as an independent integrator and for the system-explorer response.

Spectral quantities:

| Quantity | Relation | Unit |
|---|---|---|
| Sd | peak \|u(t)\| | m |
| PSV | ω · Sd | m/s |
| PSA | ω² · Sd | m/s² and g |

PSA and PSV are **pseudo-spectral** values; the `Vmax` and `Amax` columns are the actual
peaks taken from the time history and are not the same quantities.

## Validation

```bat
python -m unittest discover -s tests -v
```

The suite compares a damped and an undamped free vibration against the analytical
solution, checks the ground-acceleration step response against the closed form
`PSA = 2A` (undamped), compares Sd with an independent fourth-order Runge–Kutta
integrator, verifies `PSV = ωSd`, `PSA = ω²Sd` and the `PSA → PGA` short-period limit,
checks that the spectrum amplitude drops as damping grows, validates settings parsing,
CSV reading, Persian digits and the CSV/Excel/HTML exports, and runs a headless GUI smoke
test that builds the window, runs an analysis, fills the table and renders the plots.

The earthquake modules add: exact spectrum vs a 50× refined Newmark reference at
dt = 0.02 s for T = 0.04–1.0 s (error < 1 %), unit-consistent AT2/CSV reading, mean and
trend removal, band-pass attenuation, harmonic response vs RK4 for six `β/ζ` combinations
(error < 10⁻³), the resonance limit, Duhamel quadrature vs the closed-form ramp, the
step-size independence of the piecewise-exact solver, Parseval's theorem for the Fourier
amplitude, and the three-branch design spectrum.

Version 2.2.0 adds a self-contained accuracy suite (`rs_analyzer/core/validation.py`,
run from the Help page or with `python tools/run_validation.py`): nine checks, each
against an independent reference (closed-form free vibration and harmonic amplitude, the
`PSA → 2·PGA` step limit, Parseval, Duhamel vs the piecewise-exact solution, design
spectrum anchors, an independent Newmark integrator). On the real El Centro 1940 (N-S)
record the spectrum agrees with the open-source `gmspy` package to within 0.19 % (median
0.015 %); see `docs/VALIDATION.md`. It also fixes a Simpson-quadrature bug in the Duhamel
page that overestimated peaks by up to 50 %, and adds per-page GUI tests plus the real
record in `samples/`.

Version 2.3.0 closes the remaining record-processing and distribution gaps: polynomial
baseline correction (degrees 0–2, optionally on displacement) and a 5 % cosine taper in
the record tools, a per-user Windows installer built with Inno Setup, nine new dialog and
file-export tests, and a benchmark with `docs/PERFORMANCE.md`.

Run `python -m unittest discover -s tests -v` (the GUI tests need PySide6; the El Centro tests need `samples/el_centro_1940_ns.csv`). The test count changes between releases, so no fixed number is quoted here.

## Build the Windows executable

```bat
build_exe.bat
```

Output: `dist\TayfPasokh\TayfPasokh.exe` — no Python installation is needed on the
target machine. PyInstaller runs in `--onedir` mode (faster start-up than `--onefile`).
The same build runs automatically on CI: pushing a `v*` tag runs the workflow in
`.github/workflows/release.yml`, which runs the tests, builds the exe on `windows-latest`
and attaches the resulting zip to that tag's release.

## Project structure

```
spectrum_app/
├── main.py                     application entry point
├── requirements.txt
├── build_exe.bat               PyInstaller build
├── samples/sample_synthetic.csv
├── rs_analyzer/
│   ├── core/                   numerical layer (no UI dependency)
│   │   ├── engine.py           exact Nigam-Jennings + Newmark, spectra, settings
│   │   ├── motion.py           CSV reading, validation, sample record generation
│   │   ├── record_tools.py     AT2 reader, units, mean/detrend, zero-phase filter
│   │   ├── harmonic.py         closed-form harmonic response and R_D(β)
│   │   ├── duhamel.py          Duhamel integral (trapezoid / Simpson)
│   │   ├── piecewise_exact.py  exact response for a piecewise-linear force
│   │   ├── fourier.py          amplitude spectrum and tripartite values
│   │   ├── design_spectrum.py  three-branch design spectrum, multi-record stats
│   │   └── export.py           CSV / Excel / HTML report export
│   ├── data/
│   │   └── iran_2800_coefficients.json   empty, user-editable template
│   └── ui/
│       ├── theme.py            central QSS style and colour palette
│       ├── fa.py               Persian text shaping for charts
│       ├── main_window.py      menu, sidebar, header and worker thread
│       ├── widgets/            stat cards and interactive charts
│       └── pages/              dashboard, data, record tools, harmonic, Duhamel,
│                               time history, Fourier, design, explorer, charts,
│                               results, help
└── tests/
    ├── test_engine.py          numerical validation and exports
    ├── test_modules.py         record tools, harmonic, Duhamel, Fourier, design
    └── test_gui_smoke.py       headless GUI smoke test
```

## Explicit limitations

- Structural **time-history analysis is linear**. Inelastic behaviour exists only for a
  single-degree-of-freedom bilinear oscillator (the *Nonlinear analysis* page); a
  multi-degree-of-freedom structure is analysed elastically.
- PGV and PGD integrate the piecewise-linear record **exactly** (trapezoidal velocity plus
  the `dt^2 (a_i - a_i+1) / 12` displacement term), so they carry no discretisation error of
  their own. A record whose baseline drifts still drifts: use the iterative PEER-style
  baseline correction (polynomial passes plus a zero-phase high-pass) on the record page.
  **No baseline correction or filter is applied automatically**, and a displacement
  integrated from a raw record (PGD) is not a reliable number; report PGD only after
  the correction, and treat it as highly sensitive to the record's drift.
- The band-pass filter has **two zero-phase implementations of the same filter**: the
  frequency-domain path multiplies the spectrum by the **squared** Butterworth magnitude
  (`|H|^2`, the gain of a forward-backward pass) and `filtfilt` runs that forward and
  backward pass in the time domain. Both therefore give 0.5 (-6 dB) at the corner
  frequency with the same 2n roll-off, and they agree to ~0.03 % in the interior of a
  record and at the corner itself (validation check 18 probes a sine at the corner, which
  a single-pass magnitude would fail at 0.707). Both still inherit whatever edge the
  record itself has, and the first and last samples of a filtered record are the least
  trustworthy.
- In both filter paths `low` and `high` are the **half-amplitude (-6 dB) corners of
  the filter that is actually applied** (gain 0.5 at the corner, not 0.707): that is
  SciPy's `filtfilt` contract, so a corner means the same frequency in both paths.
  The -3 dB point of the combined response is `(sqrt(2)-1)^(1/2n)` times the corner —
  0.90x a low-pass corner and 1.12x a high-pass corner at order 4 (order 2: 0.80x
  and 1.25x) — which is why a low-pass here keeps slightly less than the half-power
  band a single-pass Butterworth would keep.
- The executable and the installer carry **no code signature**; Windows may show SmartScreen.
- **No comparison against a reference program (e.g. SeismoSignal) has been performed yet.**
  Validation is against closed-form solutions, `gmspy` and OpenSees.
- Standard-2800 coefficients (Fs, F1, FPGA, Ie) ship in
  `rs_analyzer/data/iran_2800_coefficients.json`, extracted from the official fifth-edition
  text with `tools/extract_2800_tables.py` and verified against the PDF column coordinates.
- One horizontal component per record; the two horizontal components can be combined with
  SRSS or 30 % rule, but torsion, the vertical component and multi-component structural
  analysis are not modelled.
- The bundled sample data are synthetic, not a real earthquake record.
- This is an educational tool; it is not a substitute for code-based analysis and design.

## Documentation

Full Persian guide: [README_FA.md](README_FA.md)

## License

Released under the [MIT](LICENSE) license — © 2026 Mani Haghdadi (manihaghdadi).
You may use, modify and redistribute the software freely as long as the author's name and
the license text are preserved. The software is provided "as is", without warranty.
