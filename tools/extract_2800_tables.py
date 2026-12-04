"""Re-extract the Fs / F1 / FPGA tables of Standard 2800 (5th ed.) from the PDF.

The column order is **read from the PDF**, never assumed: every table cell is
assembled from the digit runs that share an x on its row, the cells of a column
are clustered by their x through all five soil rows, and every header number
("Ss >= 1.5", "Ss = 1.25", ...) is then bound to the column whose centre is
nearest -- outside the PDF text layer, the header and its column are only
related by that x.  Extraction fails, instead of writing a shifted table, when

* a header column is missing, repeated or too close to its neighbour,
* the header values do not decrease from left to right,
* a row does not yield exactly one cell per column,
* two cells or two headers claim the same column, or
* the left-to-right order of the headers does not follow the columns.

Rows come back in **ascending** x order, which is what
``design_spectrum.table_value`` interpolates on.

    pip install pypdf cryptography       # the file is RC4-encrypted, empty password
    python tools/extract_2800_tables.py <2800-v5.pdf> [--pages 53,54] [--write]

Without ``--write`` every value is only printed and compared with
``rs_analyzer/data/iran_2800_coefficients.json``.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

SOILS = ("I", "II", "III", "IV", "V")
# digits printed left to right in the caption "جدول n-2" -> table key
CAPTIONS = {"fs": (1, 2), "f1": (2, 2), "fpga": (3, 2)}

_ROW_TOLERANCE = 4.0        # points; tokens closer than this in y are one line
_CAPTION_REACH = 80.0       # points; the caption sits just above its table
_HEADER_RE = re.compile(r"[≥>=]\s*(\d+(?:\.\d+)?)")
_DIGIT_RE = re.compile(r"\d|/")
_SOIL_RE = re.compile(r"^(I|II|III|IV|V)\**$")
_GAP_TO_NEXT_COLUMN = 20.0  # points; a wider gap starts a new column
_ROWS_PER_TABLE = 12        # safety stop while walking down from a header


def _tokens(page) -> list[tuple[float, float, str]]:
    """(y, x, text) of every non-empty run of text on the page."""
    out: list[tuple[float, float, str]] = []

    def visit(text, cm, tm, font_dict, font_size):
        text = text.strip()
        if text:
            out.append((float(tm[5]), float(tm[4]), text))

    page.extract_text(visitor_text=visit)
    return out


def _rows(tokens: list[tuple[float, float, str]]) -> list[tuple[float, list[tuple[float, str]]]]:
    """Group tokens into (y, line) with each line sorted left to right as (x, text)."""
    lines: list[list[tuple[float, float, str]]] = []
    for token in sorted(tokens, key=lambda t: (-t[0], t[1])):
        if lines and abs(lines[-1][0][0] - token[0]) <= _ROW_TOLERANCE:
            lines[-1].append(token)
        else:
            lines.append([token])
    return [
        (line[0][0], [(x, text) for _y, x, text in sorted(line, key=lambda t: t[1])])
        for line in lines
    ]


def _header(row: list[tuple[float, str]]) -> list[tuple[float, float]] | None:
    """(x, value) of each header column, or None if this line is not a header.

    Only the shape of the line is checked here; a line of the wide layout can
    look like a header on any page, so the value order is checked after the
    caption has said which table the line belongs to.
    """
    columns: list[tuple[float, float]] = []
    for index, (x, text) in enumerate(row):
        match = _HEADER_RE.search(text)
        if match:
            columns.append((x, float(match.group(1))))
        elif text in ("≥", ">=", "=") and index + 1 < len(row):
            # the sign and the number can come out as two separate runs
            following = _HEADER_RE.search(row[index + 1][1]) or re.match(
                r"^\s*(\d+(?:\.\d+)?)", row[index + 1][1]
            )
            if following:
                columns.append((row[index + 1][0], float(following.group(1))))
    if len(columns) < 4:
        return None
    return sorted(columns)


def _check_header(key: tuple[int, int], columns: list[tuple[float, float]], row) -> None:
    for (x, a), (next_x, b) in zip(columns, columns[1:]):
        if next_x - x < _GAP_TO_NEXT_COLUMN:
            raise ValueError(f"table {key}: two header columns at x={x:g} and x={next_x:g}: {row}")
        if not b < a:
            raise ValueError(f"table {key}: header values do not decrease left to right: {columns}")


def _caption_key(row: list[tuple[float, str]]) -> tuple[int, int] | None:
    """Digits of a 'جدول n-2' caption, read in the x order the page prints them."""
    for index, (x, text) in enumerate(row):
        if "جدول" not in text:
            continue
        digits: list[str] = []
        for column_x, column_text in reversed(row[:index]):
            if x - column_x > 45:
                break
            if re.fullmatch(r"\d|-", column_text):
                digits.append(column_text)
        digits.reverse()
        numbers = re.findall(r"\d", "".join(digits))
        if len(numbers) == 2:
            return int(numbers[0]), int(numbers[1])
    return None


def _cells(row: list[tuple[float, str]], x_min: float) -> list[tuple[float, str]]:
    """Digit runs of one table row, clustered by x: (centre_x, text)."""
    runs: list[list[tuple[float, str]]] = []
    for x, text in row:
        if x < x_min or not _DIGIT_RE.search(text):
            continue
        if runs and x - runs[-1][-1][0] <= _GAP_TO_NEXT_COLUMN:
            runs[-1].append((x, text))
        else:
            runs.append([(x, text)])
    return [((run[0][0] + run[-1][0]) / 2.0, "".join(t for _x, t in run)) for run in runs]


def _num(text: str) -> float:
    # the printed decimal point comes out of the text layer as "/" (1.2 -> "1/2")
    cleaned = text.replace(" ", "").replace("/", ".").strip(".")
    if not re.fullmatch(r"\d+(?:\.\d+)?", cleaned):
        raise ValueError(f"not a table value: {text!r}")
    return float(cleaned)


def _column_centres(centres: list[float]) -> list[float]:
    """Average x of each column, found by clustering every cell centre."""
    groups: list[list[float]] = []
    for x in sorted(centres):
        if groups and x - groups[-1][-1] <= _GAP_TO_NEXT_COLUMN:
            groups[-1].append(x)
        else:
            groups.append([x])
    return [sum(group) / len(group) for group in groups]


def extract(pages) -> dict[str, dict]:
    """Read the three tables, or raise when the layout cannot be confirmed."""
    found: dict[tuple[int, int], dict] = {}
    for page in pages:
        rows = _rows(_tokens(page))
        for index, (y, row) in enumerate(rows):
            columns = _header(row)
            if columns is None:
                continue
            key = None
            for above_y, above in reversed(rows[:index]):
                if y - above_y > _CAPTION_REACH:
                    break
                key = _caption_key(above)
                if key is not None:
                    break
            if key not in CAPTIONS.values():
                continue  # a header-shaped line of some other table
            if key in found:
                raise ValueError(f"table {key} appears twice")
            _check_header(key, columns, row)

            cells: dict[str, list[tuple[float, str]]] = {}
            for _below_y, below in rows[index + 1 : index + 1 + _ROWS_PER_TABLE]:
                soil = next(
                    (text.strip("*") for _x, text in below if _SOIL_RE.match(text)), None
                )
                if soil is None or soil in cells:
                    continue
                cells[soil] = _cells(below, x_min=below[0][0] + 30.0)
            if set(cells) != set(SOILS):
                raise ValueError(f"table {key}: rows found {sorted(cells)}")

            centres = _column_centres([x for row_cells in cells.values() for x, _t in row_cells])
            if len(centres) != len(columns):
                raise ValueError(
                    f"table {key}: {len(centres)} columns of cells for {len(columns)} headers"
                )
            # header -> column: the only link between them is the x of the PDF
            bound: dict[int, float] = {}
            for header_x, value in columns:
                column = min(range(len(centres)), key=lambda i: abs(centres[i] - header_x))
                if column in bound:
                    raise ValueError(
                        f"table {key}: headers {bound[column]:g} and {value:g} share a column"
                    )
                bound[column] = value
            if not all(bound[i] < bound[i - 1] for i in range(1, len(centres))):
                raise ValueError(f"table {key}: header order does not follow the columns")

            table: dict[str, list[float]] = {}
            for soil, row_cells in cells.items():
                if len(row_cells) != len(centres):
                    raise ValueError(
                        f"table {key} row {soil}: {len(row_cells)} cells for {len(centres)} columns"
                    )
                values: dict[int, float] = {}
                for centre, text in row_cells:
                    column = min(range(len(centres)), key=lambda i: abs(centres[i] - centre))
                    if column in values:
                        raise ValueError(
                            f"table {key} row {soil}: two cells in column x={centres[column]:g}"
                        )
                    values[column] = _num(text)
                # the printed table runs Ss 1.5 -> 0.5, the file wants it ascending
                table[soil] = [
                    values[column] for column in sorted(values, key=lambda c: bound[c])
                ]

            found[key] = {
                "columns": [(centres[column], bound[column]) for column in range(len(centres))],
                "rows": table,
            }

    missing = set(CAPTIONS.values()) - set(found)
    if missing:
        raise ValueError(f"tables not found: {sorted(missing)}")
    return {name: found[caption] for name, caption in CAPTIONS.items()}


def extract_from_pdf(path: str | Path, page_numbers: list[int] | None = None):
    try:
        from pypdf import PdfReader
    except ImportError:  # pragma: no cover - message only
        raise SystemExit("pypdf is required: python -m pip install pypdf cryptography")

    reader = PdfReader(str(path))
    if reader.is_encrypted and not reader.decrypt(""):
        raise SystemExit("the PDF is encrypted and the empty password did not open it")
    pages = reader.pages
    if page_numbers:
        pages = [pages[number - 1] for number in page_numbers]
    return extract(pages)


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    pdf = sys.argv[1]
    page_numbers = None
    if "--pages" in sys.argv:
        page_numbers = [int(n) for n in sys.argv[sys.argv.index("--pages") + 1].split(",")]

    tables = extract_from_pdf(pdf, page_numbers)
    for name, table in tables.items():
        shown = ", ".join(f"{value:g}@x{x:.0f}" for x, value in table["columns"])
        print(f"{name:5s} columns left to right: {shown}")

    path = Path(__file__).resolve().parent.parent / "rs_analyzer/data/iran_2800_coefficients.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    ok = True
    for name, table in tables.items():
        old = data["soil_tables"][name]["rows"]
        for soil in SOILS:
            same = old[soil] == table["rows"][soil]
            ok = ok and same
            print(
                f"{'OK  ' if same else 'DIFF'} {name:5s} {soil:3s} "
                f"file={old[soil]} pdf={table['rows'][soil]}"
            )
        if "--write" in sys.argv:
            data["soil_tables"][name]["rows"] = {**table["rows"]}
    if "--write" in sys.argv:
        data["unverified"] = []
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("written")
    return 0 if ok or "--write" in sys.argv else 1


if __name__ == "__main__":
    raise SystemExit(main())
