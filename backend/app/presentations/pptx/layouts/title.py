from pptx.enum.text import MSO_ANCHOR
from pptx.util import Inches

from .. import images
from ..constants import MARGIN, SLIDE_W
from ..frames import _background
from ..helpers import _fit, _mx, _para, _rect
from ..registry import register_renderer

PICTURE_TOP, PICTURE_H = 0.9, 5.7  # the picture beside the title (placement right / left)


@register_renderer("title")
def _render_title(prs, p, th, rtl, number):
    s = p.slide
    slide = prs.slides.add_slide(prs.slide_layouts[0])
    _background(slide, th.title_background)
    left, w = MARGIN, SLIDE_W - 2 * MARGIN  # the band the text may use
    image = p.image
    if image is not None:
        if image.placement == "background":
            images.draw_background(slide, image, th.title_background, rtl, s.title, th, p.lang, th.title_text)
        else:  # right / left: the text keeps the rest of the slide
            pic_x, left, w = images.side_geometry(image, MARGIN, SLIDE_W - 2 * MARGIN)
            cap_h = images.caption_height(image, images.SIDE_W, p.lang)
            pic = images.add_picture(slide, image, pic_x, PICTURE_TOP, images.SIDE_W, PICTURE_H - cap_h, rtl, s.title)
            images.add_caption(slide, image, pic_x, images.bottom_in(pic), images.SIDE_W, rtl, th, p.lang, th.title_text)
    _rect(slide, left, 3.55, 1.6, 0.08, th.accent2, rtl)
    title, sub = slide.shapes.title, slide.placeholders[1]
    for shp, y, h in ((title, 1.6, 1.8), (sub, 3.85, 1.3)):
        shp.left, shp.top = Inches(_mx(left, w, rtl)), Inches(y)
        shp.width, shp.height = Inches(w), Inches(h)
        shp.text_frame.word_wrap = True
    title.text_frame.vertical_anchor = MSO_ANCHOR.BOTTOM
    size = _fit(p, "The title", [s.title], w, 1.8, font=th.font_heading, base=46, minimum=24, space_after=0, bold=True)
    _para(title.text_frame, True, s.title, size, th.title_text, th.font_heading, rtl, bold=True, space_after=0)
    subtitle = s.subtitle or ""
    sub_size = _fit(p, "The subtitle", [subtitle], w, 1.3, font=th.font_body, base=24, minimum=14, space_after=0)
    _para(sub.text_frame, True, subtitle, sub_size, th.title_text, th.font_body, rtl, space_after=0)
    if s.speaker_notes:
        slide.notes_slide.notes_text_frame.text = s.speaker_notes
