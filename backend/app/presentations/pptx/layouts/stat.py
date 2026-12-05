"""Stat-highlight layout (REN-04): 1 to 4 big numbers in cards, each with a label and an optional note."""

from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN

from ..constants import BODY_H, BODY_TOP, MARGIN, SLIDE_W
from ..frames import _content_slide
from ..helpers import _fit, _fit_number, _para, _rect, _textbox
from ..registry import register_renderer

GAP = 0.35
MAX_CARD_W = 5.2  # a single figure does not need the whole width
CARD_H = 3.6
PAD = 0.2
VALUE_PAD = 0.05
NOTE_H = 0.65  # room for three lines of the smallest note size (the registry allows a 90 character note)
NUMBER_BASE = {1: 72, 2: 64, 3: 54, 4: 48}  # points, by number of cards; each number then shrinks to fit its card
NUMBER_MIN = 14


@register_renderer("stat_highlight")
def _render_stat_highlight(prs, p, th, rtl, number):
    s = p.slide
    slide = _content_slide(prs, p, th, rtl, number)
    stats = s.stats[:4]
    n = max(len(stats), 1)
    full_w = SLIDE_W - 2 * MARGIN
    card_w = min((full_w - GAP * (n - 1)) / n, MAX_CARD_W)
    x0 = MARGIN + (full_w - (n * card_w + (n - 1) * GAP)) / 2  # the row is centred
    top = BODY_TOP + (BODY_H - CARD_H) / 2
    inner_w = card_w - 2 * PAD
    for i, stat in enumerate(stats):
        x = x0 + i * (card_w + GAP)
        _rect(slide, x, top, card_w, CARD_H, th.card, rtl)
        _rect(slide, x, top, card_w, 0.1, th.accent if i % 2 == 0 else th.accent2, rtl)

        # The number is one line that is never wrapped, so its size is chosen from its width.
        # The number box has no side insets and nearly the whole card: a long value is the thing most likely to run out of room.
        value_w = card_w - 2 * VALUE_PAD
        value_size = _fit_number(
            p, "The figure", stat.value, value_w, font=th.font_heading, base=NUMBER_BASE.get(n, 48), minimum=NUMBER_MIN, inset=False
        )
        _, vf = _textbox(slide, x + VALUE_PAD, top + 0.45, value_w, 1.3, rtl, anchor=MSO_ANCHOR.MIDDLE)
        vf.margin_left = vf.margin_right = 0
        vf.word_wrap = False
        vf.auto_size = MSO_AUTO_SIZE.NONE
        _para(vf, True, stat.value, value_size, th.primary, th.font_heading, rtl, bold=True, align=PP_ALIGN.CENTER, space_after=0)

        _rect(slide, x + (card_w - 0.8) / 2, top + 1.85, 0.8, 0.04, th.accent2, rtl)

        label_size = _fit(
            p, "A figure's label", [stat.label], inner_w, 0.9, font=th.font_body, base=20, minimum=12, space_after=0, bold=True
        )
        _, lf = _textbox(slide, x + PAD, top + 2.0, inner_w, 0.9, rtl, anchor=MSO_ANCHOR.TOP)
        _para(lf, True, stat.label, label_size, th.text, th.font_body, rtl, bold=True, align=PP_ALIGN.CENTER, space_after=0)

        if stat.note:
            note_size = _fit(
                p, "A figure's note", [stat.note], inner_w, NOTE_H, font=th.font_body, base=14, minimum=10, space_after=0
            )
            _, nf = _textbox(slide, x + PAD, top + 2.9, inner_w, NOTE_H, rtl, anchor=MSO_ANCHOR.TOP)
            _para(nf, True, stat.note, note_size, th.muted, th.font_body, rtl, italic=True, align=PP_ALIGN.CENTER, space_after=0)
