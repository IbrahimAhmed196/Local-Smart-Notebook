"""Comparison layout (REN-02): two cards, each with its own title, and aligned bullets."""

from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN

from ..constants import BODY_H, BODY_TOP, LABELS, MARGIN, SLIDE_W
from ..frames import _content_slide
from ..helpers import _fit, _para, _rect, _textbox
from ..registry import register_renderer

GAP = 0.4  # between the two cards
HEADER_H = 0.75  # the title of a side
PAD = 0.3
BADGE = 0.8  # diameter of the "VS" circle between the cards


@register_renderer("comparison")
def _render_comparison(prs, p, th, rtl, number):
    s = p.slide
    slide = _content_slide(prs, p, th, rtl, number)
    col_w = (SLIDE_W - 2 * MARGIN - GAP) / 2
    text_w = col_w - 2 * PAD
    list_top = BODY_TOP + 0.2 + HEADER_H + 0.2  # below the title and its rule
    list_h = BODY_TOP + BODY_H - 0.25 - list_top
    sides = [
        (s.left_title or "", [b.text for b in s.bullets], th.accent),
        (s.right_title or "", [b.text for b in s.right_bullets], th.accent2),
    ]
    # Both sides use the smaller of the two sizes, so the aligned bullets look alike.
    size = min(
        _fit(p, f"The {name} bullets", texts, text_w, list_h, font=th.font_body, base=22, minimum=12, space_after=12, bullet=True)
        for name, (_, texts, _) in zip(("left", "right"), sides)
    )
    title_size = min(
        _fit(p, f"The {name} title", [title], text_w, HEADER_H, font=th.font_heading, base=26, minimum=16, space_after=0, bold=True)
        for name, (title, _, _) in zip(("left", "right"), sides)
    )
    for i, (title, texts, accent) in enumerate(sides):
        x = MARGIN + i * (col_w + GAP)
        _rect(slide, x, BODY_TOP, col_w, BODY_H, th.card, rtl)
        _rect(slide, x, BODY_TOP, col_w, 0.1, accent, rtl)
        _, hf = _textbox(slide, x + PAD, BODY_TOP + 0.2, text_w, HEADER_H, rtl, anchor=MSO_ANCHOR.MIDDLE)
        _para(hf, True, title, title_size, th.heading, th.font_heading, rtl, bold=True, space_after=0)
        _rect(slide, x + PAD, BODY_TOP + 0.2 + HEADER_H + 0.05, text_w, 0.03, accent, rtl)
        _, tf = _textbox(slide, x + PAD, list_top, text_w, list_h, rtl)
        for j, text in enumerate(texts):
            _para(tf, j == 0, text, size, th.text, th.font_body, rtl, bullet=True, space_after=12)

    # The circle that tells the eye the two cards belong together. The title slide colours are a designed pair.
    badge = _rect(
        slide, (SLIDE_W - BADGE) / 2, BODY_TOP + 0.2 + (HEADER_H - BADGE) / 2, BADGE, BADGE, th.title_background, rtl,
        shape=MSO_SHAPE.OVAL,
    )
    tf = badge.text_frame
    tf.word_wrap = False
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    _para(tf, True, LABELS[p.lang]["vs"], 14, th.title_text, th.font_heading, rtl, bold=True, align=PP_ALIGN.CENTER, space_after=0)
