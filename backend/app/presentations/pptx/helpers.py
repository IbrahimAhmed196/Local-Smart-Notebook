from lxml import etree
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

from . import textfit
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


# --- text fit (REN-05) ---
# python-pptx does not shrink text, so every layout measures its text (pptx/textfit.py) and picks the largest font that
# fits the box. The helpers below are the thin layer the layouts use; a layout that cannot fit even at its minimum size
# gets a warning on its slide (Planned.warnings) instead of silently drawing text outside the box.


def _text_width_in(text: str, size: float, bold: bool = False, font: str = "Calibri") -> float:
    """Width in inches of `text` on one line at `size` pt."""
    return textfit.text_width_in(text, size, font, bold)


def _wrapped_lines(text: str, size: float, width_in: float, bold: bool = False, font: str = "Calibri") -> int:
    """Number of lines `text` needs in a line `width_in` inches wide (breaking at spaces)."""
    return textfit.wrapped_lines(text, size, width_in, font, bold)


def _fit_size(
    texts: list[str],
    width_in: float,
    height_in: float,
    base: int = 24,
    minimum: int = 12,
    space_after: float = 12,
    bold: bool = False,
    font: str = "Calibri",
    bullet: bool = False,
) -> int:
    """The largest font size (from `base` down to `minimum`) at which the paragraphs fit a `width_in` x `height_in` shape."""
    return textfit.fit_text(
        texts, width_in, height_in, font=font, base=base, minimum=minimum, space_after=space_after, bold=bold, bullet=bullet
    ).size


def _fit_number_size(value: str, width_in: float, base: int = 54, minimum: int = 14, font: str = "Calibri") -> int:
    """The largest size at which a big number fits on ONE line `width_in` inches wide (it is never wrapped)."""
    return textfit.fit_number_size(value, width_in, font=font, base=base, minimum=minimum).size


def _fit(
    p,
    what: str,
    texts: list[str],
    width_in: float,
    height_in: float,
    *,
    font: str,
    base: int = 24,
    minimum: int = 14,
    space_after: float = 12,
    bold: bool = False,
    bullet: bool = False,
    inset: bool = True,
) -> int:
    """Pick the font size for a block of paragraphs and warn on the slide `p` when even `minimum` overflows its box."""
    result = textfit.fit_text(
        texts,
        width_in,
        height_in,
        font=font,
        base=base,
        minimum=minimum,
        space_after=space_after,
        bold=bold,
        bullet=bullet,
        inset=inset,
    )
    if not result.fits:
        p.warn(f"{what} does not fit its box even at {minimum} pt - shorten the text")
    return result.size


def _fit_number(
    p, what: str, value: str, width_in: float, *, font: str, base: int, minimum: int, inset: bool = True
) -> int:
    """Like _fit_number_size, and warns on the slide `p` when even `minimum` is too wide for the card."""
    result = textfit.fit_number_size(value, width_in, font=font, base=base, minimum=minimum, inset=inset)
    if not result.fits:
        p.warn(f"{what} '{value}' is too wide for its card even at {minimum} pt - shorten it")
    return result.size


def _fit_one_line(text: str, width_in: float, *, font: str, base: int, minimum: int) -> tuple[str, int]:
    """(text, size) for a line that must not wrap: the size shrinks to `minimum`, then the text is cut with an ellipsis."""
    area, _ = textfit.available(width_in, 0)
    size = base
    while size > minimum and textfit.text_width_in(text, size, font) * textfit.SAFETY_WIDTH > area:
        size -= 1
    return textfit.truncate_to_width(text, size, width_in, font=font), size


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
