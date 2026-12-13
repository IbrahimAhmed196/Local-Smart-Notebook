"""Pictures on slides (IMG-02): load a stored image, check it, and draw it with python-pptx.

This module does not generate, search or store anything. It is handed an ImageResolver (asset_id -> file path or bytes;
IMG-06 will provide the real one) and draws whatever comes back. A missing, unreadable or unsupported file never stops
the deck: the slide is drawn without the picture, at the layout's full width, and a warning is added to the slide.

Placement is written for a left-to-right deck; a right-to-left deck is mirrored like every other layout (the picture goes
to the opposite side, so the text keeps the reading-order start).
"""

import io
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional, Union

from PIL import Image, ImageOps, UnidentifiedImageError
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn
from pptx.util import Inches

from app.presentations.schemas.images import ImageSpec
from app.presentations.schemas.layouts import find_layout

from . import textfit
from .constants import LABELS, MARGIN, SLIDE_H, SLIDE_W
from .helpers import _mx, _para, _rgb, _textbox

logger = logging.getLogger(__name__)

ImageSource = Union[Path, bytes]
ImageResolver = Callable[[str], Optional[ImageSource]]  # asset_id -> file path or bytes; None = no such asset

MAX_IMAGE_BYTES = 20 * 1024 * 1024  # a bigger file is refused, so one picture cannot bloat the deck
MAX_IMAGE_PIXELS = 40_000_000
CAPTION_SIZE = 11
MAX_CAPTION_LINES = 2
SIDE_W = 4.3  # picture width for placement right / left
SIDE_GAP = 0.4
TOP_H = 2.3  # picture height for placement top
SCRIM_ALPHA = 0.72  # how much of the slide colour covers a background picture, so text stays readable
_PPTX_FORMATS = ("PNG", "JPEG")


class FolderResolver:
    """Resolve asset ids to files inside ONE folder. An id that points outside the folder resolves to nothing, because a
    slide's JSON can be edited by the user and must never be a way to read other files on the server."""

    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()

    def __call__(self, asset_id: str) -> Optional[Path]:
        try:
            path = (self.root / asset_id).resolve()
        except (OSError, ValueError):
            return None
        if self.root not in path.parents or not path.is_file():
            return None
        return path


@dataclass
class LoadedImage:
    """A checked picture, ready for python-pptx: PNG or JPEG bytes plus its size and the placement chosen for it."""

    spec: ImageSpec
    data: bytes
    width: int
    height: int
    placement: str

    @property
    def fit(self) -> str:
        """A figure taken from a document is shown whole (letterboxed); every other picture fills its box (cropped)."""
        return "contain" if self.spec.origin == "document_figure" else "cover"


class ImageProblem(Exception):
    """The picture can not be used; the message goes into the slide's warning."""


def _read(spec: ImageSpec, resolver: Optional[ImageResolver]) -> bytes:
    if not spec.asset_id:
        raise ImageProblem("the image has no file yet (no asset id)")
    if resolver is None:
        raise ImageProblem("no image store is available to this renderer")
    try:
        source = resolver(spec.asset_id)
    except Exception as exc:  # a resolver is somebody else's code
        logger.warning("image resolver failed for %s: %s", spec.asset_id, exc)
        raise ImageProblem(f"image '{spec.asset_id}' could not be read") from exc
    if source is None:
        raise ImageProblem(f"image '{spec.asset_id}' was not found")
    try:
        data = source if isinstance(source, (bytes, bytearray)) else Path(source).read_bytes()
    except OSError as exc:
        raise ImageProblem(f"image '{spec.asset_id}' could not be read") from exc
    if not data:
        raise ImageProblem(f"image '{spec.asset_id}' is empty")
    if len(data) > MAX_IMAGE_BYTES:
        raise ImageProblem(f"image '{spec.asset_id}' is larger than {MAX_IMAGE_BYTES // (1024 * 1024)} MB")
    return bytes(data)


def _decode(data: bytes, asset_id: str) -> tuple[bytes, int, int]:
    """Decode fully (so a truncated file is caught here and not by PowerPoint), straighten it by its EXIF rotation, and
    return PNG or JPEG bytes: python-pptx cannot embed WebP, CMYK or palette images as they are."""
    try:
        with Image.open(io.BytesIO(data)) as image:
            fmt = image.format
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise ImageProblem(f"image '{asset_id}' has too many pixels")
            image.load()
            turned = image.getexif().get(0x0112, 1) != 1  # the camera's rotation flag
            if turned:
                image = ImageOps.exif_transpose(image)
            if fmt in _PPTX_FORMATS and image.mode in ("RGB", "L", "RGBA") and not turned:
                return data, image.width, image.height
            has_alpha = image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info)
            out = io.BytesIO()
            if has_alpha:
                image.convert("RGBA").save(out, "PNG")
            elif fmt in ("JPEG", "MPO"):
                image.convert("RGB").save(out, "JPEG", quality=92)
            else:
                image.convert("RGB").save(out, "PNG")
            return out.getvalue(), image.width, image.height
    except ImageProblem:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise ImageProblem(f"image '{asset_id}' is not a readable PNG, JPEG, GIF, BMP, TIFF or WebP file") from exc


def load_image(spec: ImageSpec, resolver: Optional[ImageResolver], placement: str) -> LoadedImage:
    """Read and check the picture. Raises ImageProblem with a reason that is safe to show the user."""
    data = _read(spec, resolver)
    data, width, height = _decode(data, spec.asset_id or "")
    if width < 1 or height < 1:
        raise ImageProblem(f"image '{spec.asset_id}' has no size")
    return LoadedImage(spec, data, width, height, placement)


def prepare_image(p, resolver: Optional[ImageResolver]) -> None:
    """Attach the checked picture to the planned slide `p` (p.image), or leave it None and add a warning to the slide.

    Decides the placement too: the slide's own, else the layout's default; a placement the layout cannot draw falls
    back to the default; 'full' on a slide that also has bullets falls back to 'right' because a full picture would
    hide the text."""
    spec = p.slide.image
    p.image = None
    if spec is None or not spec.wanted:
        return
    layout = find_layout(p.kind)
    if layout is None or not layout.supports_image:
        p.warn(f"the '{p.kind}' layout can not show a picture - the image was left out")
        return
    placement = spec.placement or layout.default_image_placement
    if placement not in layout.image_placements:
        p.warn(f"the '{p.kind}' layout can not place a picture '{placement}' - using '{layout.default_image_placement}'")
        placement = layout.default_image_placement
    if placement == "full" and p.slide.bullets:
        p.warn("a full-slide picture would hide the bullets - the picture was placed on the right instead")
        placement = "right"
    try:
        p.image = load_image(spec, resolver, placement)
    except ImageProblem as problem:
        p.warn(f"{problem} - the slide was drawn without its picture")


# ----------------------------------------------------------------------------------------------- text under a picture


def provenance_line(spec: ImageSpec, lang: str) -> str:
    """Where the picture comes from. A generated picture always says so, whatever caption or attribution it has, so it
    can not be mistaken for evidence."""
    labels = LABELS[lang]
    credit = f" ({spec.attribution})" if spec.attribution else ""
    if spec.origin == "generated":
        return ""  # the deck owner chose not to print an "AI-generated" line under generated pictures
    if spec.origin == "document_figure":
        return f"{labels['figure_from']} {spec.attribution}" if spec.attribution else labels["figure_from_doc"]
    if spec.origin == "user_upload":
        return labels["user_image"] + credit
    return spec.attribution or ""


def _clamp(text: str, width_in: float) -> str:
    """`text` cut with an ellipsis so that it needs at most MAX_CAPTION_LINES lines in a text area `width_in` wide."""
    words = text.split()
    while words and textfit.wrapped_lines(" ".join(words), CAPTION_SIZE, width_in) > MAX_CAPTION_LINES:
        words.pop()
        text = " ".join(words) + "..."
        if textfit.wrapped_lines(text, CAPTION_SIZE, width_in) <= MAX_CAPTION_LINES:
            return text
    return text if words else "..."


def caption_lines(image: LoadedImage, lang: str, width_in: float) -> list[str]:
    """The caption (if any) and the provenance line for a text box `width_in` wide, in the order they are drawn."""
    area, _ = textfit.available(width_in, 0)
    lines = []
    if image.spec.caption:
        lines.append(_clamp(image.spec.caption, area))
    provenance = provenance_line(image.spec, lang)
    if provenance:
        lines.append(_clamp(provenance, area))
    return lines


def caption_height(image: LoadedImage, width_in: float, lang: str) -> float:
    """Height reserved under a picture for its caption and provenance (0 when it has neither)."""
    lines = caption_lines(image, lang, width_in)
    if not lines:
        return 0.0
    area, _ = textfit.available(width_in, 0)
    count = sum(textfit.wrapped_lines(t, CAPTION_SIZE, area) for t in lines)
    return round(count * textfit.line_height_in(CAPTION_SIZE) + 2 * textfit.INSET_Y + 0.05, 3)


# --------------------------------------------------------------------------------------------------------- drawing


def _alt_text(image: LoadedImage, title: str) -> str:
    spec = image.spec
    return spec.alt_text or spec.caption or f"Illustration for the slide '{title}'"


def add_picture(slide, image: LoadedImage, x: float, y: float, w: float, h: float, rtl: bool, title: str):
    """Draw the picture in the box x, y, w, h (inches, left-to-right coordinates) keeping its aspect ratio: it fills the
    box and is cropped ('cover'), or it is shown whole inside the box ('contain'). Returns the picture; its bottom edge is
    where a caption goes."""
    ratio, box = image.width / image.height, w / h
    crop = (0.0, 0.0)
    if image.fit == "contain":
        pw = min(w, h * ratio)
        ph = pw / ratio
        x, w, h = x + (w - pw) / 2, pw, ph  # centred sideways, level with the top of the box (like the text beside it)
    elif ratio > box:  # wider than the box: cut the sides
        crop = ((1 - box / ratio) / 2, 0.0)
    else:  # taller than the box: cut the top and bottom
        crop = (0.0, (1 - ratio / box) / 2)
    pic = slide.shapes.add_picture(io.BytesIO(image.data), Inches(_mx(x, w, rtl)), Inches(y), Inches(w), Inches(h))
    pic.crop_left = pic.crop_right = crop[0]
    pic.crop_top = pic.crop_bottom = crop[1]
    cnv = pic._element.nvPicPr.cNvPr
    cnv.set("descr", _alt_text(image, title))
    cnv.set("name", "Picture")
    return pic


def bottom_in(pic) -> float:
    """Where the picture ends, in inches: a caption is drawn from here, so it stays under a picture that did not fill its box."""
    return (pic.top + pic.height) / 914400


def add_caption(slide, image: LoadedImage, x: float, y: float, w: float, rtl: bool, th, lang: str, color: str | None = None):
    """The caption and the provenance line under a picture: small, italic, muted (`color` for a dark slide)."""
    lines = caption_lines(image, lang, w)
    if not lines:
        return None
    _, tf = _textbox(slide, x, y, w, caption_height(image, w, lang), rtl)
    for i, text in enumerate(lines):
        _para(tf, i == 0, text, CAPTION_SIZE, color or th.muted, th.font_body, rtl, italic=True, space_after=0)
    return tf


def send_to_back(slide, *shapes) -> None:
    """Put shapes at the bottom of the slide's z-order (first one lowest), below the title and the text."""
    tree = slide.shapes._spTree
    for offset, shape in enumerate(shapes):
        tree.remove(shape._element)
        tree.insert(2 + offset, shape._element)  # 0 = nvGrpSpPr, 1 = grpSpPr


def add_scrim(slide, color: str, alpha: float = SCRIM_ALPHA):
    """A translucent full-slide rectangle over a background picture."""
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(SLIDE_W), Inches(SLIDE_H))
    shape.fill.solid()
    shape.fill.fore_color.rgb = RGBColor.from_string(color)
    shape.line.fill.background()
    shape.shadow.inherit = False
    srgb = shape._element.spPr.find(qn("a:solidFill")).find(qn("a:srgbClr"))
    alpha_el = srgb.makeelement(qn("a:alpha"), {"val": str(int(alpha * 100_000))})
    srgb.append(alpha_el)
    return shape


def draw_background(
    slide, image: LoadedImage, scrim_color: str, rtl: bool, title: str, th, lang: str, caption_color: str | None = None
) -> None:
    """Placement 'background': the picture covers the slide, below a scrim in the slide's own colour. Its provenance
    line sits just above the footer."""
    pic = add_picture(slide, image, 0, 0, SLIDE_W, SLIDE_H, rtl, title)
    scrim = add_scrim(slide, scrim_color)
    send_to_back(slide, pic, scrim)
    add_caption(slide, image, MARGIN, 6.55, SLIDE_W - 2 * MARGIN, rtl, th, lang, caption_color)


def side_geometry(image: LoadedImage, left: float, width: float) -> tuple[float, float, float]:
    """For placement right / left inside the horizontal band `left` .. `left + width` (left-to-right coordinates):
    (picture x, text x, text width). The picture is SIDE_W wide and the text takes the rest."""
    text_w = width - SIDE_W - SIDE_GAP
    if image.placement == "left":
        return left, left + SIDE_W + SIDE_GAP, text_w
    return left + text_w + SIDE_GAP, left, text_w

