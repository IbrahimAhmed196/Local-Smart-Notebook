"""Conclusion layout (REN-03): takeaway cards and, when there are any, a panel with the next steps."""

from pptx.enum.text import MSO_ANCHOR

from .. import images
from ..constants import BODY_H, BODY_TOP, LABELS, MARGIN, SLIDE_W
from ..frames import _content_slide
from ..helpers import _fit, _para, _rect, _textbox
from ..registry import register_renderer

GAP = 0.2  # between two takeaway cards
MAX_CARD_H = 2.0  # two takeaways must not become two huge blocks
PANEL_GAP = 0.35


@register_renderer("conclusion")
def _render_conclusion(prs, p, th, rtl, number):
    s = p.slide
    slide = _content_slide(prs, p, th, rtl, number)
    full_w = SLIDE_W - 2 * MARGIN
    body_h = BODY_H
    if p.image is not None:
        images.draw_background(slide, p.image, th.background, rtl, s.title, th, p.lang, th.text)
        if images.caption_height(p.image, full_w, p.lang):
            body_h -= 0.15  # Leave room below the last card for the background caption.
    takeaways = [b.text for b in s.bullets]
    steps = [b.text for b in s.next_steps]
    cards_w = full_w * 0.62 if steps else full_w

    n = max(len(takeaways), 1)
    card_h = min((body_h - GAP * (n - 1)) / n, MAX_CARD_H)
    stack_h = n * card_h + (n - 1) * GAP
    top = BODY_TOP + (body_h - stack_h) / 2  # a short stack is centred in the body

    text_w, text_h = cards_w - 0.65, card_h - 0.2
    size = min(
        (
            _fit(p, "A takeaway", [t], text_w, text_h, font=th.font_body, base=26, minimum=14, space_after=0)
            for t in takeaways
        ),
        default=24,
    )  # one size for every card
    for i, text in enumerate(takeaways):
        y = top + i * (card_h + GAP)
        _rect(slide, MARGIN, y, cards_w, card_h, th.card, rtl)
        _rect(slide, MARGIN, y, 0.12, card_h, th.accent2, rtl)
        _, tf = _textbox(slide, MARGIN + 0.4, y + 0.1, text_w, text_h, rtl, anchor=MSO_ANCHOR.MIDDLE)
        _para(tf, True, text, size, th.text, th.font_body, rtl, space_after=0)

    if steps:
        x = MARGIN + cards_w + PANEL_GAP
        w = full_w - cards_w - PANEL_GAP
        _rect(slide, x, top, w, stack_h, th.title_background, rtl)  # the title slide colours are a designed pair
        _rect(slide, x, top, w, 0.1, th.accent2, rtl)
        _, hf = _textbox(slide, x + 0.3, top + 0.25, w - 0.6, 0.5, rtl, anchor=MSO_ANCHOR.MIDDLE)
        _para(hf, True, LABELS[p.lang]["next_steps"], 20, th.title_text, th.font_heading, rtl, bold=True, space_after=0)
        _rect(slide, x + 0.3, top + 0.8, 0.9, 0.04, th.accent2, rtl)
        list_h = stack_h - 1.1
        step_size = _fit(
            p, "The next steps", steps, w - 0.6, list_h, font=th.font_body, base=20, minimum=12, space_after=10, bullet=True
        )
        _, sf = _textbox(slide, x + 0.3, top + 1.0, w - 0.6, list_h, rtl)
        for i, text in enumerate(steps):
            _para(sf, i == 0, text, step_size, th.title_text, th.font_body, rtl, bullet=True, space_after=10)
