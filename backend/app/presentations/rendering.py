# """Render a presentation deck using its saved options."""

# from app.artifacts import manager as artifacts
# from app.database.models import Presentation
# from app.presentations.pptx import build_pptx
# from app.presentations.schemas.slide_content import PresentationContent


# def render_deck(p: Presentation, deck: PresentationContent) -> str:
#     """Draw the deck into data/artifacts and return the relative path."""
#     options = p.options
#     relative = artifacts.presentation_file(p.notebook_id, p.id)
#     build_pptx(
#         deck,
#         artifacts.resolve(relative),
#         theme=options.get("theme", "classic"),
#         rtl={"auto": None, "ltr": False, "rtl": True}[options.get("direction", "auto")],
#         include_sources_slide=options.get("include_sources_slide", True),
#     )
#     return relative
"""Render a presentation deck using its saved options."""

from pathlib import Path

from app.artifacts import manager as artifacts
from app.database.models import Presentation
from app.presentations.pptx import build_pptx
from app.presentations.pptx.images import FolderResolver
from app.presentations.schemas.slide_content import PresentationContent


def image_folder(p: Presentation) -> str:
    """The folder (relative to data/artifacts) with the generated pictures of this deck (IMG-05).

    It sits next to the deck file and is named after it, so it is found again from the presentation row alone."""
    return Path(artifacts.presentation_file(p.notebook_id, p.id)).with_suffix("").as_posix() + "_images"


def render_deck(p: Presentation, deck: PresentationContent) -> str:
    """Draw the deck into data/artifacts and return the relative path."""
    options = p.options
    relative = artifacts.presentation_file(p.notebook_id, p.id)
    path = artifacts.resolve(relative)
    build_pptx(
        deck,
        path,
        theme=options.get("theme", "classic"),
        rtl={"auto": None, "ltr": False, "rtl": True}[options.get("direction", "auto")],
        include_sources_slide=options.get("include_sources_slide", True),
        image_resolver=FolderResolver(artifacts.resolve(image_folder(p))),  # IMG-02: asset_id -> file in that folder
    )
    return relative
