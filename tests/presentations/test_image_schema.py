"""IMG-01: the image slot in the outline and slide schemas (schema only; no generator, RAG or file needed)."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.presentations.schemas.images import IMAGE_PLACEMENTS, ImageSpec
from app.presentations.schemas.layouts import LAYOUTS, find_layout, get_layout
from app.presentations.schemas.outline import PresentationOutlineResponse, SlideOutlineItem
from app.presentations.schemas.slide_content import PresentationContent, SlideContent

SAMPLES = Path(__file__).resolve().parents[2] / "docs" / "samples"


def test_an_empty_image_spec_means_no_picture():
    spec = ImageSpec()
    assert spec.mode == "none" and not spec.wanted
    assert (spec.prompt, spec.asset_id, spec.origin, spec.placement) == (None, None, None, None)


def test_every_field_of_the_contract_is_stored():
    spec = ImageSpec(
        mode="library",
        prompt="a bridge",
        negative_prompt="text, logos",
        alt_text="A suspension bridge at dusk",
        caption="The new bridge",
        asset_id="a1",
        origin="document_figure",
        attribution="report.pdf, p.4",
        placement="left",
    )
    assert spec.wanted
    assert ImageSpec.model_validate(spec.model_dump(mode="json")) == spec


@pytest.mark.parametrize("mode", ["none", "generate", "library", "upload"])
def test_the_four_modes_are_valid(mode):
    assert ImageSpec(mode=mode).mode == mode


def test_an_unknown_mode_origin_or_placement_is_refused():
    for field, value in (("mode", "draw"), ("origin", "web"), ("placement", "center")):
        with pytest.raises(ValidationError):
            ImageSpec(**{field: value})


def test_spelling_variants_and_blank_values_from_a_small_model_are_cleaned():
    spec = ImageSpec(mode=" Generate ", placement="Right", prompt="  ", caption="none", alt_text="N/A", origin="")
    assert (spec.mode, spec.placement, spec.prompt, spec.caption, spec.alt_text) == ("generate", "right", None, None, None)
    assert ImageSpec(mode=None).mode == "none" and ImageSpec(mode="").mode == "none"


def test_generate_and_upload_decide_the_origin_and_a_clash_is_refused():
    assert ImageSpec(mode="generate").origin == "generated"
    assert ImageSpec(mode="upload").origin == "user_upload"
    with pytest.raises(ValidationError, match="generated"):
        ImageSpec(mode="generate", origin="user_upload")  # a generated picture can not pass as a user's or a document's
    with pytest.raises(ValidationError, match="user_upload"):
        ImageSpec(mode="upload", origin="document_figure")
    assert ImageSpec(mode="library", origin="generated").origin == "generated"  # a stored image keeps its own origin


def test_the_old_image_intent_placeholder_still_loads():
    wanted = ImageSpec.model_validate({"wanted": True, "description": "a map of the region"})
    assert (wanted.mode, wanted.prompt, wanted.origin) == ("generate", "a map of the region", "generated")
    assert ImageSpec.model_validate({"wanted": False, "description": ""}).mode == "none"


def test_an_outline_slide_may_carry_an_image_intent_and_old_outlines_load_without_one():
    item = SlideOutlineItem(
        slide_number=2,
        title="The region",
        purpose="Show where we operate",
        layout_type="bullets",
        image_intent={"mode": "generate", "prompt": "map of the region", "placement": "right"},
    )
    assert item.image_intent.mode == "generate" and item.image_intent.placement == "right"
    assert SlideOutlineItem(slide_number=1, title="T", purpose="P", layout_type="title").image_intent is None

    old = json.loads((SAMPLES / "sample_outline.json").read_text(encoding="utf-8"))
    assert all(slide["image_intent"] is None for slide in old["slides"])
    assert PresentationOutlineResponse.model_validate(old).slides[0].image_intent is None
    old["slides"][1]["image_intent"] = {"wanted": True, "description": "a chart-like picture"}  # the pre-IMG-01 shape
    assert PresentationOutlineResponse.model_validate(old).slides[1].image_intent.mode == "generate"


def test_a_finished_slide_validates_with_and_without_an_image():
    plain = SlideContent(slide_number=2, title="T", layout_type="bullet_points")
    assert plain.image is None
    with_image = SlideContent(
        slide_number=2, title="T", layout_type="bullet_points", image={"mode": "upload", "asset_id": "u1", "caption": "Our team"}
    )
    assert with_image.image.origin == "user_upload"
    again = SlideContent.model_validate_json(with_image.model_dump_json())
    assert again == with_image


def test_a_deck_stored_before_images_existed_still_loads():
    deck = PresentationContent.model_validate_json((SAMPLES / "sample_deck.json").read_text(encoding="utf-8"))
    assert deck.slides and all(slide.image is None for slide in deck.slides)


def test_the_registry_says_which_layouts_can_show_a_picture_and_where():
    for spec in LAYOUTS:
        assert set(spec.image_placements) <= set(IMAGE_PLACEMENTS)
        if spec.supports_image:
            assert spec.default_image_placement in spec.image_placements
        else:
            assert spec.default_image_placement == ""
    assert get_layout("bullet_points").supports_image and get_layout("title").supports_image
    assert not get_layout("chart").supports_image and not get_layout("table").supports_image
    assert find_layout("bullets").image_placements == get_layout("bullet_points").image_placements
