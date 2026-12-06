"""IMG-02: pictures on slides. Everything here uses small sample images made on the fly: no generator, no RAG."""

import io
import logging
from pathlib import Path

import pytest
from PIL import Image
from pptx import Presentation as PptxPresentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from app.presentations.pptx import build_pptx, images
from app.presentations.pptx.constants import BODY_H, BODY_TOP, LABELS, MARGIN, SLIDE_H, SLIDE_W
from app.presentations.schemas.images import ImageSpec
from app.presentations.schemas.layouts import LAYOUTS, get_layout
from app.presentations.schemas.slide_content import Bullet, PresentationContent, SlideContent
from tests.presentations.test_text_fit import assert_text_fits_its_box, prose

EMU = 914400

# ------------------------------------------------------------------------------------------------ sample images


def make(path, size=(1600, 900), fmt="PNG", mode="RGB", color=(40, 90, 160), **save):
    image = Image.new(mode, size, color)
    # a corner mark, so a crop or a rotation is visible in the pixels
    image.paste(Image.new(mode, (size[0] // 8, size[1] // 8), (230, 60, 60) if mode == "RGB" else 255), (0, 0))
    image.save(path, fmt, **save)
    return path


@pytest.fixture
def assets(tmp_path):
    root = tmp_path / "assets"
    root.mkdir()
    make(root / "landscape.png", (1600, 900))
    make(root / "portrait.jpg", (600, 900), "JPEG")
    make(root / "square.webp", (800, 800), "WEBP")
    make(root / "alpha.png", (400, 300), mode="RGBA", color=(10, 200, 10, 128))
    make(root / "cmyk.jpg", (500, 300), "JPEG", mode="CMYK", color=(10, 20, 30, 40))
    (root / "truncated.png").write_bytes((root / "landscape.png").read_bytes()[:600])
    (root / "notes.png").write_bytes(b"this is not an image at all")
    (root / "empty.png").write_bytes(b"")
    (tmp_path / "secret.png").write_bytes((root / "landscape.png").read_bytes())  # outside the asset folder
    rotated = Image.new("RGB", (900, 600), (20, 120, 60))  # stored sideways with an EXIF 'rotate 90' flag
    exif = Image.Exif()
    exif[0x0112] = 6
    rotated.save(root / "rotated.jpg", "JPEG", exif=exif)
    return root


@pytest.fixture
def resolver(assets):
    return images.FolderResolver(assets)


# ------------------------------------------------------------------------------------------------- build helpers


def spec(asset="landscape.png", **extra):
    return ImageSpec(**{"mode": "library", "asset_id": asset, **extra})


def bullet_slide(image=None, n=3, chars=40, layout="bullet_points", number=2, **extra):
    bullets = [Bullet(text=prose(chars)) for _ in range(n)]
    return SlideContent(slide_number=number, title="A slide", layout_type=layout, bullets=bullets, image=image, **extra)


def title_slide(image=None):
    return SlideContent(slide_number=1, title="Deck", layout_type="title", subtitle="Sub", image=image)


def deck(*slides, title="Deck"):
    return PresentationContent(presentation_title=title, target_audience="Team", slides=list(slides))


def render(tmp_path, deck_, resolver=None, **kwargs):
    warnings = []
    path = build_pptx(deck_, tmp_path / "out.pptx", warnings=warnings, image_resolver=resolver, include_sources_slide=False, **kwargs)
    return PptxPresentation(path), warnings


def pictures(slide):
    return [s for s in slide.shapes if s.shape_type == MSO_SHAPE_TYPE.PICTURE]


def box(shape):
    return shape.left / EMU, shape.top / EMU, shape.width / EMU, shape.height / EMU


def text_boxes(slide):
    return [s for s in slide.shapes if s.has_text_frame and s.text_frame.text.strip() and s != slide.shapes.title]


def body_text(slide):
    return next(s for s in text_boxes(slide) if s.text_frame.text.startswith(prose(40)[:10]))


def overlaps(a, b):
    ax, ay, aw, ah = box(a)
    bx, by, bw, bh = box(b)
    return ax < bx + bw - 0.01 and bx < ax + aw - 0.01 and ay < by + bh - 0.01 and by < ay + ah - 0.01


# ================================================================== the layouts that can show a picture


def placements():
    return [(s.name, p) for s in LAYOUTS if s.supports_image for p in s.image_placements]


@pytest.mark.parametrize("layout,placement", placements())
def test_every_placement_a_layout_declares_draws_the_picture_inside_the_slide(tmp_path, resolver, layout, placement):
    image = spec(placement=placement)
    slide = title_slide(image) if layout == "title" else bullet_slide(image, n=0 if placement == "full" else 3, layout=layout)
    prs, warnings = render(tmp_path, deck(slide) if layout == "title" else deck(title_slide(), slide), resolver)
    drawn = prs.slides[0 if layout == "title" else 1]
    (pic,) = pictures(drawn)
    x, y, w, h = box(pic)
    assert warnings == []
    assert x >= -0.01 and y >= -0.01 and x + w <= SLIDE_W + 0.01 and y + h <= SLIDE_H + 0.01
    if placement in ("right", "left", "top"):  # the text and the picture do not overlap
        assert not any(overlaps(pic, t) for t in text_boxes(drawn) if t.text_frame.text.startswith(prose(40)[:10]))
    if placement == "background":
        assert (w, h) == (pytest.approx(SLIDE_W, abs=0.01), pytest.approx(SLIDE_H, abs=0.01))
        order = [s.shape_id for s in drawn.shapes]
        assert order.index(pic.shape_id) < order.index(drawn.shapes.title.shape_id)  # behind the title


def test_the_registry_default_is_used_when_the_image_has_no_placement(tmp_path, resolver):
    prs, _ = render(tmp_path, deck(title_slide(), bullet_slide(spec())), resolver)
    (pic,) = pictures(prs.slides[1])
    assert box(pic)[0] > SLIDE_W / 2  # 'right'


def test_a_slide_without_an_image_is_drawn_as_before(tmp_path, resolver):
    prs, warnings = render(tmp_path, deck(title_slide(), bullet_slide()), resolver)
    assert pictures(prs.slides[1]) == [] and warnings == []
    assert box(body_text(prs.slides[1]))[2] > 11  # the bullets keep the whole width


def test_mode_none_draws_nothing_and_does_not_warn(tmp_path, resolver):
    prs, warnings = render(tmp_path, deck(title_slide(), bullet_slide(ImageSpec(mode="none", asset_id="landscape.png"))), resolver)
    assert pictures(prs.slides[1]) == [] and warnings == []


@pytest.mark.parametrize("layout", [s.name for s in LAYOUTS if not s.supports_image])
def test_a_layout_that_cannot_show_a_picture_ignores_it_with_a_warning(resolver, layout):
    from app.presentations.pptx.planning import Planned

    planned = Planned(SlideContent(slide_number=2, title="T", layout_type=layout, image=spec()), layout)
    images.prepare_image(planned, resolver)
    assert planned.image is None
    assert planned.warnings == [f"the '{layout}' layout can not show a picture - the image was left out"]


def test_a_conclusion_slide_shows_its_picture_behind_the_cards(tmp_path, resolver):
    slide = bullet_slide(
        spec(caption="Our regions", origin="user_upload"), layout="conclusion", n=4, chars=60,
        next_steps=[Bullet(text=prose(40)) for _ in range(3)],
    )
    prs, warnings = render(tmp_path, deck(title_slide(), slide), resolver)
    drawn = prs.slides[1]
    (pic,) = pictures(drawn)
    assert warnings == [] and drawn.shapes[0].shape_id == pic.shape_id
    assert "Next steps" in under_text(drawn)
    caption = next(shape for shape in text_boxes(drawn) if shape.text.startswith("Our regions"))
    assert LABELS["en"]["user_image"] in caption.text
    panels = [shape for shape in drawn.shapes if shape.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE and shape.top >= BODY_TOP * EMU]
    assert max(shape.top + shape.height for shape in panels) < caption.top
    assert_text_fits_its_box(prs, skip_slides=(1,))


@pytest.mark.parametrize("placement", ["right", "left", "top", "full"])
def test_a_conclusion_slide_falls_back_to_background_with_a_warning(tmp_path, resolver, placement):
    slide = bullet_slide(spec(placement=placement), layout="conclusion", n=2)
    prs, warnings = render(tmp_path, deck(title_slide(), slide), resolver)
    (pic,) = pictures(prs.slides[1])
    assert box(pic) == pytest.approx((0, 0, SLIDE_W, SLIDE_H), abs=0.01)
    assert len(warnings) == 1 and f"'{placement}'" in warnings[0] and "'background'" in warnings[0]


def test_a_comparison_slide_with_an_image_is_built_without_it_and_warns(tmp_path, resolver):
    slide = SlideContent(
        slide_number=2, title="T", layout_type="comparison", left_title="A", right_title="B",
        bullets=[Bullet(text="x")], right_bullets=[Bullet(text="y")], image=spec(),
    )
    prs, warnings = render(tmp_path, deck(title_slide(), slide), resolver)
    assert pictures(prs.slides[1]) == [] and warnings and "'comparison' layout can not show a picture" in warnings[0]


def test_a_placement_the_layout_cannot_draw_falls_back_to_its_default_with_a_warning(tmp_path, resolver):
    prs, warnings = render(tmp_path, deck(title_slide(spec(placement="top"))), resolver)
    (pic,) = pictures(prs.slides[0])
    assert box(pic)[0] > SLIDE_W / 2 and any("'top'" in w and "'right'" in w for w in warnings)


def test_a_full_slide_picture_never_hides_bullets(tmp_path, resolver):
    prs, warnings = render(tmp_path, deck(title_slide(), bullet_slide(spec(placement="full"))), resolver)
    (pic,) = pictures(prs.slides[1])
    assert box(pic)[2] < SLIDE_W / 2 and any("hide the bullets" in w for w in warnings)
    assert body_text(prs.slides[1])  # the bullets are still there


# ======================================================================================== fit, crop, mirroring


def test_a_picture_fills_its_box_by_cropping_never_by_stretching(tmp_path, resolver):
    for asset, size in (("landscape.png", (1600, 900)), ("portrait.jpg", (600, 900)), ("square.webp", (800, 800))):
        prs, _ = render(tmp_path, deck(title_slide(), bullet_slide(spec(asset))), resolver)
        (pic,) = pictures(prs.slides[1])
        x, y, w, h = box(pic)
        visible_w = size[0] * (1 - pic.crop_left - pic.crop_right)
        visible_h = size[1] * (1 - pic.crop_top - pic.crop_bottom)
        assert visible_w / visible_h == pytest.approx(w / h, rel=0.01)  # the pixels shown have the box's shape
        assert w == pytest.approx(images.SIDE_W)


def test_a_wide_picture_loses_its_sides_and_a_tall_one_loses_top_and_bottom(tmp_path, resolver):
    prs, _ = render(tmp_path, deck(title_slide(), bullet_slide(spec("landscape.png"))), resolver)
    wide = pictures(prs.slides[1])[0]
    assert wide.crop_left > 0 and wide.crop_left == wide.crop_right and wide.crop_top == 0
    prs, _ = render(tmp_path, deck(title_slide(), bullet_slide(spec("portrait.jpg", placement="top"))), resolver)
    tall = pictures(prs.slides[1])[0]
    assert tall.crop_top > 0 and tall.crop_top == tall.crop_bottom and tall.crop_left == 0


def test_a_figure_from_a_document_is_shown_whole_and_its_caption_sits_right_under_it(tmp_path, resolver):
    figure = spec("landscape.png", origin="document_figure", attribution="report.pdf, p.4")
    prs, _ = render(tmp_path, deck(title_slide(), bullet_slide(figure)), resolver)
    (pic,) = pictures(prs.slides[1])
    assert (pic.crop_left, pic.crop_right, pic.crop_top, pic.crop_bottom) == (0, 0, 0, 0)
    x, y, w, h = box(pic)
    assert w / h == pytest.approx(1600 / 900, rel=0.01)
    assert w <= images.SIDE_W + 0.01 and y == pytest.approx(BODY_TOP, abs=0.01)  # level with the top of the text beside it
    caption = next(s for s in text_boxes(prs.slides[1]) if "Figure from" in s.text_frame.text)
    assert box(caption)[1] == pytest.approx(y + h, abs=0.01)  # no gap: the caption follows the picture, not the box


def test_in_a_right_to_left_deck_the_picture_goes_to_the_other_side(tmp_path, resolver):
    ltr, _ = render(tmp_path, deck(title_slide(), bullet_slide(spec(placement="right"))), resolver, rtl=False)
    rtl, _ = render(tmp_path, deck(title_slide(), bullet_slide(spec(placement="right"))), resolver, rtl=True)
    ltr_pic, rtl_pic = pictures(ltr.slides[1])[0], pictures(rtl.slides[1])[0]
    assert box(ltr_pic)[0] > SLIDE_W / 2 > box(rtl_pic)[0]
    assert box(rtl_pic)[0] == pytest.approx(MARGIN, abs=0.01)
    assert box(body_text(rtl.slides[1]))[0] > box(rtl_pic)[0]


def test_the_title_slide_text_makes_room_for_a_side_picture(tmp_path, resolver):
    plain, _ = render(tmp_path, deck(title_slide()), resolver)
    with_image, _ = render(tmp_path, deck(title_slide(spec(placement="left"))), resolver)
    assert box(with_image.slides[0].shapes.title)[2] < box(plain.slides[0].shapes.title)[2] - 4
    (pic,) = pictures(with_image.slides[0])
    assert not overlaps(pic, with_image.slides[0].shapes.title)


def test_text_beside_a_picture_is_fitted_to_the_narrower_box(tmp_path, resolver):
    five = dict(n=5, chars=72)
    plain, _ = render(tmp_path, deck(title_slide(), bullet_slide(**five)), resolver)
    narrow, warnings = render(tmp_path, deck(title_slide(), bullet_slide(spec(), **five)), resolver)
    size = lambda prs: body_text(prs.slides[1]).text_frame.paragraphs[0].runs[0].font.size.pt  # noqa: E731
    assert size(narrow) <= size(plain)
    assert warnings == []
    assert_text_fits_its_box(narrow)


def test_a_picture_above_the_text_leaves_the_rest_of_the_body_to_it(tmp_path, resolver):
    prs, _ = render(tmp_path, deck(title_slide(), bullet_slide(spec(placement="top"), n=3, chars=40)), resolver)
    (pic,) = pictures(prs.slides[1])
    text = body_text(prs.slides[1])
    assert box(text)[1] >= box(pic)[1] + box(pic)[3] - 0.01
    assert box(text)[1] + box(text)[3] <= BODY_TOP + BODY_H + 0.01


# ================================================================================= alt text, caption, provenance


def alt(pic):
    return pic._element.nvPicPr.cNvPr.get("descr")


def under_text(slide):
    return " | ".join(s.text_frame.text for s in text_boxes(slide))


def test_alt_text_comes_from_the_spec_then_the_caption_then_the_slide_title(tmp_path, resolver):
    for extra, expected in (
        ({"alt_text": "A blue rectangle", "caption": "Cap"}, "A blue rectangle"),
        ({"caption": "Our regions"}, "Our regions"),
        ({}, "Illustration for the slide 'A slide'"),
    ):
        prs, _ = render(tmp_path, deck(title_slide(), bullet_slide(spec(**extra))), resolver)
        assert alt(pictures(prs.slides[1])[0]) == expected


def test_a_generated_picture_always_says_it_is_ai_generated(tmp_path, resolver):
    for extra in ({}, {"caption": "Figure 3: revenue by region (source: audited accounts)"}, {"attribution": "SDXL"}):
        image = ImageSpec(mode="generate", asset_id="landscape.png", **extra)
        prs, _ = render(tmp_path, deck(title_slide(), bullet_slide(image)), resolver)
        assert LABELS["en"]["ai_image"] in under_text(prs.slides[1])
    assert "(SDXL)" in under_text(prs.slides[1])


def test_the_provenance_line_for_each_origin(tmp_path, resolver):
    cases = (
        (spec(origin="document_figure", attribution="report.pdf, p.4"), "Figure from report.pdf, p.4"),
        (spec(origin="document_figure"), "Figure from a source document"),
        (ImageSpec(mode="upload", asset_id="landscape.png"), "User image"),
        (ImageSpec(mode="upload", asset_id="landscape.png", attribution="photo: A. Smith"), "User image (photo: A. Smith)"),
    )
    for image, expected in cases:
        prs, _ = render(tmp_path, deck(title_slide(), bullet_slide(image)), resolver)
        assert expected in under_text(prs.slides[1])


def test_a_library_image_with_no_origin_and_no_credit_has_no_provenance_line(tmp_path, resolver):
    prs, _ = render(tmp_path, deck(title_slide(), bullet_slide(spec())), resolver)
    assert images.caption_lines(images.load_image(spec(), resolver, "right"), "en", images.SIDE_W) == []
    assert LABELS["en"]["user_image"] not in under_text(prs.slides[1])


def test_the_caption_and_provenance_are_drawn_below_the_picture_inside_the_body(tmp_path, resolver):
    image = spec(caption="Revenue by region", origin="document_figure", attribution="report.pdf, p.4")
    prs, _ = render(tmp_path, deck(title_slide(), bullet_slide(image)), resolver)
    (pic,) = pictures(prs.slides[1])
    caption = next(s for s in text_boxes(prs.slides[1]) if "Revenue by region" in s.text_frame.text)
    assert "report.pdf, p.4" in caption.text_frame.text
    assert box(caption)[1] >= box(pic)[1] + box(pic)[3] - 0.01
    assert box(caption)[1] + box(caption)[3] <= BODY_TOP + BODY_H + 0.01


def test_the_caption_on_the_dark_title_slide_is_readable(tmp_path, resolver):
    from app.presentations.pptx.themes import get_theme

    prs, _ = render(tmp_path, deck(title_slide(spec(caption="Our regions", placement="right"))), resolver)
    caption = next(s for s in text_boxes(prs.slides[0]) if "Our regions" in s.text_frame.text)
    colour = caption.text_frame.paragraphs[0].runs[0].font.color.rgb
    assert str(colour) == get_theme("classic").title_text  # not the muted grey that vanishes on the dark background


def test_the_caption_on_a_pale_background_slide_is_dark(tmp_path, resolver):
    from app.presentations.pptx.themes import get_theme

    prs, _ = render(tmp_path, deck(title_slide(), bullet_slide(spec(caption="Our regions", placement="background"))), resolver)
    caption = next(s for s in text_boxes(prs.slides[1]) if "Our regions" in s.text_frame.text)
    assert str(caption.text_frame.paragraphs[0].runs[0].font.color.rgb) == get_theme("classic").text


def test_a_very_long_caption_is_cut_to_two_lines(tmp_path, resolver):
    image = spec(caption=prose(600))
    loaded = images.load_image(image, resolver, "right")
    lines = images.caption_lines(loaded, "en", images.SIDE_W)
    assert lines[0].endswith("...")
    assert images.caption_height(loaded, images.SIDE_W, "en") < 1.0


def test_the_labels_exist_in_arabic_and_an_arabic_deck_uses_them(tmp_path, resolver):
    for key in ("ai_image", "figure_from", "figure_from_doc", "user_image"):
        assert LABELS["ar"][key] and LABELS["ar"][key] != LABELS["en"][key]
    slide = SlideContent(
        slide_number=2, title="عنوان", layout_type="bullet_points", bullets=[Bullet(text="نقطة")] * 3,
        image=ImageSpec(mode="generate", asset_id="landscape.png"),
    )
    title = SlideContent(slide_number=1, title="عرض", layout_type="title")
    prs, _ = render(tmp_path, deck(title, slide, title="عرض"), resolver)
    assert LABELS["ar"]["ai_image"] in under_text(prs.slides[1])


# ================================================================================================ background


def test_a_background_picture_sits_under_a_translucent_scrim_and_the_text(tmp_path, resolver):
    prs, _ = render(tmp_path, deck(title_slide(), bullet_slide(spec(placement="background"))), resolver)
    slide = prs.slides[1]
    ids = [s.shape_id for s in slide.shapes]
    (pic,) = pictures(slide)
    assert ids.index(pic.shape_id) == 0
    scrim = list(slide.shapes)[1]
    xml = scrim._element.xml
    assert "a:alpha" in xml and 'val="72000"' in xml
    assert (scrim.width, scrim.height) == (pic.width, pic.height)


# =========================================================================================== formats and safety


@pytest.mark.parametrize("asset", ["square.webp", "alpha.png", "cmyk.jpg", "rotated.jpg", "landscape.png", "portrait.jpg"])
def test_the_usual_image_formats_are_embedded_as_png_or_jpeg(tmp_path, resolver, asset):
    prs, warnings = render(tmp_path, deck(title_slide(), bullet_slide(spec(asset))), resolver)
    (pic,) = pictures(prs.slides[1])
    assert pic.image.ext in ("png", "jpg") and warnings == []
    Image.open(io.BytesIO(pic.image.blob)).load()  # and a viewer can read what was embedded


def test_an_image_stored_sideways_is_turned_upright(tmp_path, resolver):
    loaded = images.load_image(spec("rotated.jpg"), resolver, "right")
    assert (loaded.width, loaded.height) == (600, 900)


def test_a_transparent_png_keeps_its_transparency(tmp_path, resolver):
    loaded = images.load_image(spec("alpha.png"), resolver, "right")
    assert Image.open(io.BytesIO(loaded.data)).mode == "RGBA"


@pytest.mark.parametrize(
    "asset,reason",
    [
        ("missing.png", "was not found"),
        ("truncated.png", "not a readable"),
        ("notes.png", "not a readable"),
        ("empty.png", "is empty"),
        ("../secret.png", "was not found"),  # a path out of the asset folder is never read
        ("/etc/passwd", "was not found"),
        (None, "no file yet"),
    ],
)
def test_a_missing_or_broken_image_gives_a_warning_and_the_slide_is_drawn_without_it(tmp_path, resolver, asset, reason):
    prs, warnings = render(tmp_path, deck(title_slide(), bullet_slide(spec(asset) if asset else ImageSpec(mode="generate"))), resolver)
    slide = prs.slides[1]
    assert pictures(slide) == []
    assert len(warnings) == 1 and warnings[0].startswith("Slide 2:") and reason in warnings[0]
    assert "without its picture" in warnings[0]
    assert box(body_text(slide))[2] > 11  # the text took the full width back


def test_without_a_resolver_a_picture_is_skipped_with_a_warning(tmp_path):
    prs, warnings = render(tmp_path, deck(title_slide(), bullet_slide(spec())), None)
    assert pictures(prs.slides[1]) == [] and "no image store" in warnings[0]


def test_a_resolver_that_raises_does_not_stop_the_deck(tmp_path):
    def broken(asset_id):
        raise RuntimeError("disk on fire")

    prs, warnings = render(tmp_path, deck(title_slide(), bullet_slide(spec())), broken)
    assert pictures(prs.slides[1]) == [] and "could not be read" in warnings[0]
    assert "disk on fire" not in warnings[0]  # internal details do not leak into the deck warning


def test_a_resolver_may_return_bytes(tmp_path, assets):
    data = (assets / "landscape.png").read_bytes()
    prs, warnings = render(tmp_path, deck(title_slide(), bullet_slide(spec("anything"))), lambda asset_id: data)
    assert len(pictures(prs.slides[1])) == 1 and warnings == []


def test_an_image_that_is_too_big_is_refused(tmp_path, monkeypatch, resolver):
    monkeypatch.setattr(images, "MAX_IMAGE_BYTES", 1000)
    _, warnings = render(tmp_path, deck(title_slide(), bullet_slide(spec())), resolver)
    assert "larger than" in warnings[0]
    monkeypatch.setattr(images, "MAX_IMAGE_BYTES", 20 * 1024 * 1024)
    monkeypatch.setattr(images, "MAX_IMAGE_PIXELS", 1000)
    _, warnings = render(tmp_path, deck(title_slide(), bullet_slide(spec())), resolver)
    assert "too many pixels" in warnings[0]


def test_one_bad_picture_does_not_affect_the_other_slides(tmp_path, resolver):
    good, bad = bullet_slide(spec(), number=2), bullet_slide(spec("missing.png"), number=3)
    prs, warnings = render(tmp_path, deck(title_slide(), good, bad), resolver)
    assert len(pictures(prs.slides[1])) == 1 and pictures(prs.slides[2]) == []
    assert [w.split(":")[0] for w in warnings] == ["Slide 3"]


def test_render_warnings_are_logged(tmp_path, resolver, caplog):
    with caplog.at_level(logging.WARNING, logger="app.presentations.pptx.builder"):
        render(tmp_path, deck(title_slide(), bullet_slide(spec("missing.png"))), resolver)
    assert any("was not found" in r.getMessage() for r in caplog.records)


# ================================================================================================ FolderResolver


def test_the_folder_resolver_only_serves_files_inside_its_folder(tmp_path, assets):
    resolve = images.FolderResolver(assets)
    assert resolve("landscape.png") == (assets / "landscape.png").resolve()
    for bad in ("missing.png", "../secret.png", "..", "", ".", "sub/../../secret.png", str(tmp_path / "secret.png")):
        assert resolve(bad) is None


def test_the_folder_resolver_rejects_paths_resolved_outside_its_folder(tmp_path, assets, resolver, monkeypatch):
    target = (tmp_path / "secret.png").resolve(strict=True)
    link = assets / "link.png"
    link.write_bytes(target.read_bytes())
    original_resolve = Path.resolve

    # Simulate the canonical path a filesystem link would return.
    def resolve_link(path, *args, **kwargs):
        if path == link:
            return target
        return original_resolve(path, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", resolve_link)
    assert resolver(link.name) is None


def test_the_folder_resolver_rejects_a_symlink_outside_its_folder(tmp_path, assets, resolver):
    target = tmp_path / "secret.png"
    link = assets / "link.png"
    try:
        link.symlink_to(target)
    except OSError as exc:
        if getattr(exc, "winerror", None) == 1314:
            pytest.skip("Windows denied permission to create a symbolic link (WinError 1314)")
        raise
    assert link.resolve(strict=True) == target.resolve(strict=True)
    assert resolver(link.name) is None


def test_the_prepare_step_is_a_no_op_for_a_slide_with_no_image():
    from app.presentations.pptx.planning import Planned

    planned = Planned(bullet_slide(), "bullet_points")
    images.prepare_image(planned, None)
    assert planned.image is None and planned.warnings == []


def test_every_layout_that_supports_images_has_a_renderer_for_each_placement():
    # guards the registry and the renderers drifting apart: IMG-02 draws exactly what the registry promises
    drawn = {
        "title": {"right", "left", "background"},
        "bullet_points": {"right", "left", "top", "full", "background"},
        "conclusion": {"background"},
    }
    for spec_ in LAYOUTS:
        assert set(spec_.image_placements) == drawn.get(spec_.name, set())
    assert get_layout("bullet_points").default_image_placement == "right"
