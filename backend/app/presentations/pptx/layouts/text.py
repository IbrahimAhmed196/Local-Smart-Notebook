from .. import images
from ..constants import BODY_H, BODY_TOP, MARGIN, SLIDE_W
from ..frames import _content_slide
from ..helpers import _fit, _para, _rect, _textbox
from ..registry import register_renderer

FULL_W = SLIDE_W - 2 * MARGIN


def _place_image(slide, p, th, rtl):
    """Draw the slide's picture (IMG-02) and return the box left for the text: (x, y, width, height).

    No picture: the whole body. 'full': no room is left for text, so the height is 0."""
    x, y, w, h = MARGIN + 0.1, BODY_TOP, FULL_W - 0.2, BODY_H
    image = p.image
    if image is None:
        return x, y, w, h
    title = p.slide.title
    where = image.placement
    if where == "background":
        images.draw_background(slide, image, th.background, rtl, title, th, p.lang, th.text)  # the scrim is pale: dark caption
    elif where in ("right", "left"):
        pic_x, text_x, text_w = images.side_geometry(image, MARGIN, FULL_W)
        cap_h = images.caption_height(image, images.SIDE_W, p.lang)
        pic = images.add_picture(slide, image, pic_x, BODY_TOP, images.SIDE_W, BODY_H - cap_h, rtl, title)
        images.add_caption(slide, image, pic_x, images.bottom_in(pic), images.SIDE_W, rtl, th, p.lang)
        x, w = text_x + 0.1, text_w - 0.1
    elif where == "top":
        cap_h = images.caption_height(image, FULL_W, p.lang)
        pic = images.add_picture(slide, image, MARGIN, BODY_TOP, FULL_W, images.TOP_H, rtl, title)
        images.add_caption(slide, image, MARGIN, images.bottom_in(pic), FULL_W, rtl, th, p.lang)
        used = images.TOP_H + cap_h + 0.15
        y, h = BODY_TOP + used, BODY_H - used
    elif where == "full":
        cap_h = images.caption_height(image, FULL_W, p.lang)
        pic = images.add_picture(slide, image, MARGIN, BODY_TOP, FULL_W, BODY_H - cap_h, rtl, title)
        images.add_caption(slide, image, MARGIN, images.bottom_in(pic), FULL_W, rtl, th, p.lang)
        h = 0
    return x, y, w, h


@register_renderer("bullet_points")
def _render_bullets(prs, p, th, rtl, number):
    s = p.slide
    slide = _content_slide(prs, p, th, rtl, number)
    texts = [b.text for b in s.bullets]
    x, y, w, h = _place_image(slide, p, th, rtl)
    if not texts or h <= 0:
        return
    _, tf = _textbox(slide, x, y, w, h, rtl)
    size = _fit(p, "The bullets", texts, w, h, font=th.font_body, base=24, minimum=14, space_after=14, bullet=True)
    for i, text in enumerate(texts):
        _para(tf, i == 0, text, size, th.text, th.font_body, rtl, bullet=True, space_after=14)


@register_renderer("two_columns")
def _render_two_columns(prs, p, th, rtl, number):
    s = p.slide
    slide = _content_slide(prs, p, th, rtl, number)
    gap, col_w = 0.4, (SLIDE_W - 2 * MARGIN - 0.4) / 2
    columns = [[b.text for b in s.bullets], [b.text for b in s.right_bullets]]
    names = ("The left column", "The right column")
    text_w, text_h = col_w - 0.6, BODY_H - 0.6
    # One size for both columns, so they look alike.
    size = min(
        (
            _fit(p, name, texts, text_w, text_h, font=th.font_body, base=22, minimum=14, space_after=12, bullet=True)
            for name, texts in zip(names, columns)
            if texts
        ),
        default=22,
    )
    for i, texts in enumerate(columns):
        x = MARGIN + i * (col_w + gap)
        _rect(slide, x, BODY_TOP, col_w, BODY_H, th.card, rtl)
        _rect(slide, x, BODY_TOP, col_w, 0.1, th.accent if i == 0 else th.accent2, rtl)
        _, tf = _textbox(slide, x + 0.3, BODY_TOP + 0.35, text_w, text_h, rtl)
        for j, text in enumerate(texts):
            _para(tf, j == 0, text, size, th.text, th.font_body, rtl, bullet=True, space_after=12)
