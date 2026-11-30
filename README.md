# TayfPasokh — Earthquake Response Spectrum Analyzer

Windows desktop application for linear response analysis of single-degree-of-freedom
(SDOF) systems and computation of acceleration, velocity and displacement response
spectra with the **Newmark-β (average acceleration)** method.
The user interface is Persian and right-to-left; every plot and result is displayed
inside the application itself.

**Version:** 2.1.2

[English](README.md) | [فارسی](README_FA.md)

## Download (ready to run, no Python required)

Get the 64-bit Windows build from the [Releases page](https://github.com/manihaghdadi/tayf-pasokh/releases/latest):
extract the whole zip archive and run `TayfPasokh.exe`
(the exe must stay next to its `_internal` folder).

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

**Analysis** — SDOF time-history response with Newmark-β (β = 0.25, γ = 0.5), computing
Sd, PSV = ωSd, PSA = ω²Sd, peak relative velocity and peak absolute acceleration, plus
PGA, PGV, PGD, Arias intensity and 5–95% significant duration. Several damping ratios run
together, on a worker thread with a progress bar and cancellation.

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

Integrated with Newmark-β assuming average acceleration:

- `β = 1/4`, `γ = 1/2` (unconditionally stable for linear systems)
- Initial conditions: `u₀ = v₀ = 0`
- Initial acceleration from the equation of motion:
  `a₀ = −a_g(0) − 2ζω v₀ − ω² u₀`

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

Current result: **23 tests, all passing** (including the system-explorer page and the
chart click logic).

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
│   │   ├── engine.py           Newmark-β, response spectra, record properties, settings
│   │   ├── motion.py           CSV reading, validation, sample record generation
│   │   └── export.py           CSV / Excel / HTML report export
│   └── ui/
│       ├── theme.py            central QSS style and colour palette
│       ├── fa.py               Persian text shaping for charts
│       ├── main_window.py      menu, sidebar, header and worker thread
│       ├── widgets/            stat cards and interactive charts
│       └── pages/              dashboard, data, explorer, charts, results, help
└── tests/
    ├── test_engine.py          numerical validation and exports
    └── test_gui_smoke.py       headless GUI smoke test
```

## Explicit limitations

- The analysis is **linear**; non-linear behaviour (yielding, stiffness degradation) is not modelled.
- **No baseline correction or filtering** is applied to the record, so PGV and PGD are approximate.
- Only one horizontal component and one degree of freedom are analysed.
- The bundled sample data are synthetic, not a real earthquake record.
- This is an educational tool; it is not a substitute for code-based analysis and design.

## Documentation

Full Persian guide: [README_FA.md](README_FA.md)

## License

Released under the [MIT](LICENSE) license — © 2026 Mani Haghdadi (manihaghdadi).
You may use, modify and redistribute the software freely as long as the author's name and
the license text are preserved. The software is provided "as is", without warranty.
