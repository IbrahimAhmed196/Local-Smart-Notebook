import logging
from pathlib import Path

from pptx import Presentation
from pptx.util import Inches

from app.presentations.schemas.slide_content import PresentationContent

from .constants import SLIDE_H, SLIDE_W
from .images import ImageResolver, prepare_image
from .language import detect_language, detect_rtl
from .layouts import _RENDERERS
from .planning import plan_slides
from .themes import Theme, get_theme

logger = logging.getLogger(__name__)


def build_pptx(
    deck: PresentationContent,
    out_path: str | Path,
    theme: str | Theme = "classic",
    rtl: bool | None = None,
    include_sources_slide: bool = True,
    image_resolver: ImageResolver | None = None,
    warnings: list[str] | None = None,
) -> Path:
    """Render `deck` to `out_path` (a .pptx file) and return the path.

    rtl=None means "decide from the text": Arabic or Hebrew decks are mirrored.
    image_resolver turns a slide's image asset id into a file path or bytes (IMG-02); without one, slides that ask for a
    picture are drawn without it. warnings, when given, receives one line per problem the renderer worked around
    ('Slide 4: ...'): text that did not fit its box at the smallest size, or a picture that could not be used.
    """
    th = get_theme(theme) if isinstance(theme, str) else theme
    rtl = detect_rtl(deck) if rtl is None else rtl
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(SLIDE_W), Inches(SLIDE_H)
    prs.core_properties.title = deck.presentation_title
    lang = detect_language(deck)
    for number, planned in enumerate(plan_slides(deck, include_sources_slide, lang), start=1):
        prepare_image(planned, image_resolver)
        _RENDERERS[planned.kind](prs, planned, th, rtl, number)
        for message in planned.warnings:
            logger.warning("slide %d: %s", number, message)
            if warnings is not None:
                warnings.append(f"Slide {number}: {message}")
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(out_path)
    return out_path
