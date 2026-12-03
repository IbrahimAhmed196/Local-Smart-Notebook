from lxml import etree
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

from .constants import SLIDE_W


def _rgb(hex_color: str) -> RGBColor:
    return RGBColor.from_string(hex_color)


def _mx(x: float, w: float, rtl: bool) -> float:
    """Mirror a horizontal position for right-to-left decks."""
    return SLIDE_W - x - w if rtl else x


def _style_run(run, size, color, font, bold=False, italic=False):
    f = run.font
    f.size, f.bold, f.italic, f.name = Pt(size), bold, italic, font
    f.color.rgb = _rgb(color)
    rpr = run._r.get_or_add_rPr()  # complex-script font, so Arabic text keeps a real font
    if rpr.find(qn("a:cs")) is None:
        cs = etree.SubElement(rpr, qn("a:cs"))
        cs.set("typeface", "Arial")
        latin = rpr.find(qn("a:latin"))
        if latin is not None:
            latin.addnext(cs)


def _para(
    tf,
    first,
    text,
    size,
    color,
    font,
    rtl,
    bold=False,
    italic=False,
    bullet=False,
    align=None,
    space_after=8,
):
    p = tf.paragraphs[0] if first else tf.add_paragraph()
    run = p.add_run()
    run.text = text
    _style_run(run, size, color, font, bold, italic)
    p.space_after = Pt(space_after)
    p.alignment = align or (PP_ALIGN.RIGHT if rtl else PP_ALIGN.LEFT)
    ppr = p._p.get_or_add_pPr()
    if rtl:
        ppr.set("rtl", "1")
    if bullet:
        indent = Inches(0.35)
        ppr.set("marR" if rtl else "marL", str(int(indent)))
        ppr.set("indent", str(-int(indent)))
        bu = etree.SubElement(ppr, qn("a:buChar"))
        bu.set("char", "\u2022")
    return p


def _textbox(slide, x, y, w, h, rtl, anchor=MSO_ANCHOR.TOP):
    box = slide.shapes.add_textbox(Inches(_mx(x, w, rtl)), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE  # safety net; sizes are chosen below
    return box, tf


def _rect(slide, x, y, w, h, fill, rtl, shape=MSO_SHAPE.RECTANGLE):
    shp = slide.shapes.add_shape(shape, Inches(_mx(x, w, rtl)), Inches(y), Inches(w), Inches(h))
    shp.fill.solid()
    shp.fill.fore_color.rgb = _rgb(fill)
    shp.line.fill.background()
    shp.shadow.inherit = False
    return shp


def _bullet_size(texts: list[str], base: int = 24) -> int:
    """Pick a font size from the amount of text, so it fits without overflowing."""
    n, total = len(texts), sum(len(t) for t in texts)
    size = base
    if n > 4 or total > 360:
        size = base - 4
    if n > 5 or total > 520:
        size = base - 6
    if total > 700:
        size = base - 8
    return max(size, 14)


# --- text fit for the OUT-02 / OUT-03 / OUT-04 layouts (REN-02, REN-03, REN-04) ---
# python-pptx does not shrink text, so each of these layouts estimates the wrapped height and picks the largest font that fits.
# The estimate uses an average glyph width (a fraction of the font size) instead of real font metrics; REN-05 can replace
# the two functions below with a measured version without touching the layouts.
_GLYPH_EM = 0.50  # Calibri-like Latin text
_GLYPH_EM_RTL = 0.56  # Arabic and Hebrew letters are wider on average
_LINE_HEIGHT = 1.2  # line height as a multiple of the font size
_BOLD = 1.06


def _text_width_in(text: str, size: float, bold: bool = False) -> float:
    """Estimated width in inches of `text` on one line at `size` pt."""
    em = _GLYPH_EM_RTL if any("\u0590" <= ch <= "\u08ff" for ch in text) else _GLYPH_EM
    return len(text) * em * size / 72 * (_BOLD if bold else 1.0)


def _wrapped_lines(text: str, size: float, width_in: float, bold: bool = False) -> int:
    """Estimated number of lines `text` needs in a box `width_in` inches wide (breaking at spaces)."""
    lines, current = 1, 0.0
    space = _text_width_in(" ", size, bold)
    for word in text.split():
        w = _text_width_in(word, size, bold)
        if current and current + space + w > width_in:
            lines, current = lines + 1, w
        else:
            current += (space if current else 0.0) + w
        while current > width_in > 0:  # a word wider than the box is broken by PowerPoint
            lines, current = lines + 1, current - width_in
    return lines


def _fit_size(
    texts: list[str],
    width_in: float,
    height_in: float,
    base: int = 24,
    minimum: int = 12,
    space_after: float = 12,
    bold: bool = False,
) -> int:
    """The largest font size (from `base` down to `minimum`) at which the paragraphs fit a `width_in` x `height_in` box."""
    size = base
    while size > minimum:
        lines = sum(_wrapped_lines(t, size, width_in, bold) for t in texts)
        needed = lines * size * _LINE_HEIGHT / 72 + len(texts) * space_after / 72
        if needed <= height_in:
            break
        size -= 1
    return max(size, minimum)


def _fit_number_size(value: str, width_in: float, base: int = 54, minimum: int = 14) -> int:
    """The largest size at which a big number fits on ONE line `width_in` inches wide (it is never wrapped)."""
    size = base
    while size > minimum and _text_width_in(value, size, bold=True) > width_in:
        size -= 1
    return size


def _fmt_cell(value, column_format=None) -> str:
    """Table cells arrive as str / int / float / None from presentations/data (table_builder.py)."""
    if value is None:
        return ""
    if not _is_number(value):
        return str(value)
    if column_format in ("text", "year", "id", "date"):
        return str(int(value)) if isinstance(value, float) and value.is_integer() else str(value)
    if column_format == "percent":
        return f"{value:,.2%}"[:-1].rstrip("0").rstrip(".") + "%"
    if column_format in ("decimal", "currency"):
        return f"{value:,.2f}"
    if isinstance(value, int):
        return f"{value:,}"
    return f"{int(value):,}" if value.is_integer() else f"{value:,.2f}"


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)
