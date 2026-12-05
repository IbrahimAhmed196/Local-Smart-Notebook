"""Regenerate backend/app/presentations/pptx/font_metrics.json (REN-05).

The renderer wraps text with advance widths instead of the real fonts, so a deck is laid out the same on every machine
and no font has to be installed. Run `python scripts/build_font_metrics.py` only to change the font set.

Stand-ins (each metric-compatible with the font it replaces, or wider, so the estimate errs on the safe side):
  calibri  <- Carlito (metric-compatible with Calibri)
  georgia  <- DejaVu Serif (wider than Georgia)
  default  <- DejaVu Sans  (wider than Arial and most sans fonts; used for any other font name)
  arabic   <- DejaVu Sans  (the only Arabic coverage; wider than Arial's Arabic). Arabic letters change shape and width
              inside a word, so each base letter gets a weighted average of its initial / medial / final / isolated
              forms (joined_widths) and not the width of the stand-alone letter.
"""

import json
import unicodedata
from pathlib import Path

from fontTools.ttLib import TTFont

FONTS = Path("/usr/share/fonts/truetype")
SOURCES = {
    "calibri": ("crosextra/Carlito-Regular.ttf", "crosextra/Carlito-Bold.ttf"),
    "georgia": ("dejavu/DejaVuSerif.ttf", "dejavu/DejaVuSerif-Bold.ttf"),
    "default": ("dejavu/DejaVuSans.ttf", "dejavu/DejaVuSans-Bold.ttf"),
    "arabic": ("dejavu/DejaVuSans.ttf", "dejavu/DejaVuSans-Bold.ttf"),
}
RANGES = {  # code point ranges kept for each table
    "latin": [(0x20, 0x24F), (0x2010, 0x2044), (0x20AC, 0x20AC)],
    "arabic": [(0x20, 0x7E), (0x600, 0x6FF), (0x750, 0x77F), (0x2010, 0x2044)],
}
OUT = Path(__file__).resolve().parents[1] / "backend/app/presentations/pptx/font_metrics.json"


# How often a letter is seen in each form inside running text. A letter that joins on both sides is mostly medial; one that
# joins only to the right (alef, dal, ra, waw...) has just a final and an isolated form.
FORM_WEIGHTS = {
    ("initial", "medial", "final", "isolated"): (0.25, 0.45, 0.25, 0.05),
    ("final", "isolated"): (0.65, 0.35),
}


def joined_widths(font) -> dict[int, int]:
    """Average advance of each Arabic base letter over the forms it takes in a word (per 1000 em)."""
    cmap, hmtx, upm = font.getBestCmap(), font["hmtx"], font["head"].unitsPerEm
    forms: dict[int, dict[str, int]] = {}
    for code in list(range(0xFB50, 0xFDFF)) + list(range(0xFE70, 0xFEFF)):
        decomposition = unicodedata.decomposition(chr(code))  # e.g. '<initial> 0628'
        glyph = cmap.get(code)
        if not decomposition.startswith("<") or glyph is None:
            continue
        tag, _, rest = decomposition.partition("> ")
        base = [int(h, 16) for h in rest.split()]
        if len(base) == 1 and tag[1:] in ("initial", "medial", "final", "isolated"):  # ligatures have several letters
            forms.setdefault(base[0], {})[tag[1:]] = round(hmtx[glyph][0] * 1000 / upm)
    out = {}
    for base, widths in forms.items():
        for kinds, weights in FORM_WEIGHTS.items():
            if set(widths) >= set(kinds):
                out[base] = round(sum(widths[k] * w for k, w in zip(kinds, weights)) / sum(weights))
                break
    return out


def table(path: str, ranges, joined: bool = False):
    font = TTFont(FONTS / path)
    cmap, hmtx, upm = font.getBestCmap(), font["hmtx"], font["head"].unitsPerEm
    widths = {}
    for lo, hi in ranges:
        for code in range(lo, hi + 1):
            glyph = cmap.get(code)
            if glyph is not None:
                widths[str(code)] = round(hmtx[glyph][0] * 1000 / upm)
    if joined:
        widths.update({str(base): w for base, w in joined_widths(font).items() if str(base) in widths})
    hhea = font["hhea"]
    line = (hhea.ascent - hhea.descent + hhea.lineGap) / upm
    return {"widths": widths, "line_height": round(line, 4)}


def main():
    data = {}
    for name, (regular, bold) in SOURCES.items():
        ranges = RANGES["arabic" if name == "arabic" else "latin"]
        joined = name == "arabic"
        data[name] = {"regular": table(regular, ranges, joined), "bold": table(bold, ranges, joined)}
    OUT.write_text(json.dumps(data, separators=(",", ":"), sort_keys=True), encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
