from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches

from app.presentations.data.cleaning import _named_column_format

from .. import textfit
from ..constants import BODY_H, BODY_TOP, MARGIN, SLIDE_W
from ..frames import _content_slide
from ..helpers import _fit, _fmt_cell, _is_number, _mx, _para, _rgb, _textbox
from ..registry import register_renderer

MIN_TABLE_SIZE = 10
CELL_MARGIN_X, CELL_MARGIN_Y = 0.1, 0.03  # inches: python-pptx's default left / right, and the 0.03 set below
MAX_ROW_H = 0.55
MIN_BULLETS_H = 0.7  # the least room kept for the bullets under a table


def _fit_table(shown: list[list[str]], width_in: float, avail_h: float, n_cols: int, font: str):
    """(font size, row heights in inches, fits) for a table of equal-width columns.

    A cell that wraps makes its row taller, and PowerPoint then grows the table past its frame, so the rows are measured:
    the size is the largest (16 / 14 / 12 by column count, down to MIN_TABLE_SIZE) at which the table fits `avail_h`."""
    base = 16 if n_cols <= 3 else 14 if n_cols <= 5 else 12
    area = width_in / n_cols - 2 * CELL_MARGIN_X
    n_rows = len(shown)
    row_min = min(MAX_ROW_H, avail_h / n_rows)  # the roomy row height used when the text is short
    size = base
    while True:
        heights = []
        for r, row in enumerate(shown):
            lines = max(textfit.wrapped_lines(text, size, area, font, bold=r == 0) for text in row)
            needed = lines * textfit.line_height_in(size, font, " ".join(row)) + 2 * CELL_MARGIN_Y
            heights.append(max(row_min, round(needed, 3)))
        if sum(heights) <= avail_h or size <= MIN_TABLE_SIZE:
            return size, heights, sum(heights) <= avail_h
        size -= 1


@register_renderer("table")
def _render_table(prs, p, th, rtl, number):
    s = p.slide
    slide = _content_slide(prs, p, th, rtl, number)
    t = s.table
    formats = t.column_formats if t.column_formats is not None else [_named_column_format(name) for name in t.columns]
    w = SLIDE_W - 2 * MARGIN
    top = BODY_TOP
    if t.title:  # a small caption above the table
        caption_size = _fit(p, "The table title", [t.title], w, 0.4, font=th.font_body, base=14, minimum=11, space_after=0)
        _, cf = _textbox(slide, MARGIN, top - 0.05, w, 0.4, rtl)
        _para(cf, True, t.title, caption_size, th.muted, th.font_body, rtl, italic=True, space_after=0)
        top += 0.45
    texts = [s_.text for s_ in s.bullets]
    bullets_h = 1.2 if texts else 0
    n_rows, n_cols = len(t.rows) + 1, len(t.columns)
    shown = [list(t.columns)] + [
        [_fmt_cell(value, formats[c]) for c, value in enumerate(row)] for row in t.rows
    ]  # the text of every cell, as it is drawn
    avail_h = BODY_TOP + BODY_H - top - bullets_h
    size, row_heights, fits = _fit_table(shown, w, avail_h, n_cols, th.font_body)
    if not fits:
        p.warn(f"The table does not fit its box even at {MIN_TABLE_SIZE} pt - use fewer rows or shorter cell text")
    table_h = sum(row_heights)
    frame = slide.shapes.add_table(
        n_rows,
        n_cols,
        Inches(_mx(MARGIN, w, rtl)),
        Inches(top),
        Inches(w),
        Inches(table_h),
    )
    table = frame.table
    if rtl:
        frame._element.graphic.graphicData.tbl.tblPr.set("rtl", "1")
    for c in range(n_cols):
        table.columns[c].width = Inches(w / n_cols)
    for r in range(n_rows):
        table.rows[r].height = Inches(row_heights[r])
        for c in range(n_cols):
            cell = table.cell(r, c)
            header = r == 0
            cell.fill.solid()
            cell.fill.fore_color.rgb = _rgb(th.primary if header else (th.card if r % 2 else th.background))
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_top = cell.margin_bottom = Inches(0.03)
            value = t.columns[c] if header else t.rows[r - 1][c]
            numeric = not header and _is_number(value) and formats[c] not in ("id", "text", "date")
            align = PP_ALIGN.LEFT if (numeric and rtl) else PP_ALIGN.RIGHT if numeric else None
            _para(
                cell.text_frame,
                True,
                shown[r][c],
                size,
                "FFFFFF" if header else th.text,
                th.font_body,
                rtl,
                bold=header,
                align=align,
                space_after=0,
            )
    if texts:
        y = top + table_h + 0.2
        y = min(y, BODY_TOP + BODY_H - MIN_BULLETS_H)  # an overflowing table must not push the bullets off the slide
        bullets_w, bullets_box_h = w - 0.2, BODY_TOP + BODY_H - y
        bullets_size = _fit(
            p, "The bullets under the table", texts, bullets_w, bullets_box_h, font=th.font_body, base=18, minimum=12, space_after=6, bullet=True
        )
        _, tf = _textbox(slide, MARGIN + 0.1, y, bullets_w, bullets_box_h, rtl)
        for i, text in enumerate(texts):
            _para(tf, i == 0, text, bullets_size, th.text, th.font_body, rtl, bullet=True, space_after=6)
