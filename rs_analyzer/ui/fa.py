"""Persian text helpers for the UI and for matplotlib labels.

Matplotlib does not perform Arabic/Persian glyph shaping or the bidi
reordering on its own, so chart text goes through arabic_reshaper + bidi.
"""

from __future__ import annotations

import re

# Arabic-script block: text without these characters is drawn as-is, which
# keeps later Latin axis labels ("T (s)", "PSA (g)") free of bracket mirroring.
_ARABIC = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")

try:  # optional at runtime, required for correct chart labels
    import arabic_reshaper
    from bidi.algorithm import get_display

    _HAS_SHAPER = True
except Exception:  # pragma: no cover - fallback when packages are missing
    arabic_reshaper = None  # type: ignore
    get_display = None  # type: ignore
    _HAS_SHAPER = False


def fa(text: str) -> str:
    """Shape and reorder a Persian string for drawing."""
    if not text:
        return ""
    if not _ARABIC.search(text):
        return text
    if _HAS_SHAPER:
        try:
            return get_display(arabic_reshaper.reshape(text))
        except Exception:
            return text
    return text


_MATPLOTLIB_READY = False


def setup_matplotlib() -> None:
    """Pick an installed font that actually has Persian glyphs."""
    global _MATPLOTLIB_READY
    if _MATPLOTLIB_READY:
        return
    from matplotlib import font_manager, rcParams

    preferred = (
        "Vazirmatn",
        "IRANSans",
        "IRANYekan",
        "Tahoma",
        "Segoe UI",
        "Arial",
        "DejaVu Sans",
    )
    try:
        available = {f.name for f in font_manager.fontManager.ttflist}
    except Exception:
        available = set()
    chosen = [name for name in preferred if name in available]
    if not chosen:
        chosen = ["DejaVu Sans"]
    rcParams["font.family"] = chosen[:3]
    rcParams["axes.unicode_minus"] = False
    rcParams["figure.autolayout"] = False
    _MATPLOTLIB_READY = True
