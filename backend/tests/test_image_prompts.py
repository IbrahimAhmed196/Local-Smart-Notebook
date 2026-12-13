"""IMG-03: choosing the slides that get a picture and writing their generator prompts."""

from threading import Event

import pytest
from app.core.exceptions import GenerationCancelled
from app.llm.errors import LlmInvalidOutputError, LlmUnavailableError
from app.presentations import image_prompts as ip
from app.presentations.outline import _repair_image_intents
from app.presentations.prompts.image import build_image_prompt
from app.presentations.prompts.outline import build_outline_prompt
from app.presentations.schemas.images import ImageSpec
from app.presentations.schemas.outline import PresentationOutlineResponse, SlideOutlineItem
from app.presentations.schemas.slide_content import Bullet, PresentationContent, SlideContent

GOOD = "A row of solar panels on a green hill at sunrise"


class FakeClient:
    """Returns the queued answers in order; an Exception in the queue is raised."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.prompts = []

    def generate_json(self, prompt, schema, **kwargs):
        self.prompts.append(prompt)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return schema(**answer)


def slide(number, layout="bullet_points", title="Solar energy", bullets=("Panels turn light into power",), **extra):
    return SlideContent(
        slide_number=number, title=title, layout_type=layout, bullets=[Bullet(text=t) for t in bullets], **extra
    )


def intent(prompt="solar panels", **extra):
    return ImageSpec(mode="generate", prompt=prompt, **extra)


def deck(*slides):
    return PresentationContent(presentation_title="Energy", target_audience="students", slides=list(slides))


def outline(*pairs):
    """pairs of (slide_number, layout, image_intent)"""
    items = [
        SlideOutlineItem(slide_number=n, title=f"Slide {n}", purpose=f"Purpose {n}", layout_type=layout, image_intent=i)
        for n, layout, i in pairs
    ]
    return PresentationOutlineResponse(presentation_title="Energy", target_audience="students", slides=items)


# ------------------------------------------------------------------------------------------------------ check_scene


def test_a_plain_scene_passes():
    assert ip.check_scene(GOOD) == []


@pytest.mark.parametrize(
    "scene, fragment",
    [
        ("", "empty"),
        ("لوحات شمسية على تلة خضراء", "English"),
        ("A solar farm with no clouds", "no"),
        ("A solar farm without people", "without"),
        ("A solar farm with the word SOLAR written on a sign", "word"),
        ("A bar chart of energy use", "chart"),
        ("A close-up portrait of an engineer", "portrait"),
        ("A solar farm with a gun on a table", "suitable"),
        (" ".join(["panel"] * 40), "at most"),
    ],
)
def test_a_bad_scene_is_reported(scene, fragment):
    issues = ip.check_scene(scene)
    assert issues and any(fragment in issue for issue in issues)


def test_graphic_and_context_are_not_mistaken_for_graph_and_text():
    assert ip.check_scene("A graphic designer's desk in the context of a bright studio") == []


def test_the_style_suffix_counts_toward_the_token_limit():
    scene = " ".join(["solar, panel,"] * 17)  # 34 words, but far too many tokens with the style added
    assert any("too long" in issue for issue in ip.check_scene(scene))


def test_clean_scene_removes_quotes_and_the_final_stop():
    assert ip.clean_scene('  "A quiet harbour at dawn."\n') == "A quiet harbour at dawn"


# ------------------------------------------------------------------------------------------- generate_image_spec


def run(client, current=None, wanted=None, **kw):
    return ip.generate_image_spec(
        client, current or slide(2), wanted, deck_title="Energy", language="en", **kw
    )


def test_a_good_first_answer_becomes_a_complete_spec():
    client = FakeClient({"prompt": GOOD + ".", "alt_text": "Solar panels at sunrise"})
    spec, notes = run(client, wanted=intent(placement="left"))
    assert notes == []
    assert spec.mode == "generate" and spec.origin == "generated"
    assert spec.prompt == f"{GOOD}, {ip.BASE_STYLE}"
    assert spec.alt_text == "Solar panels at sunrise"
    assert spec.placement == "left"
    assert spec.negative_prompt is None and spec.asset_id is None


def test_a_bad_answer_is_sent_back_with_the_exact_problem():
    client = FakeClient({"prompt": "A chart without any colour"}, {"prompt": GOOD})
    spec, notes = run(client)
    assert spec.prompt.startswith(GOOD) and notes == []
    assert len(client.prompts) == 2
    assert "PROMPT CORRECTION" in client.prompts[1] and "chart" in client.prompts[1]
    assert "PROMPT CORRECTION" not in client.prompts[0]


def test_invalid_json_is_retried():
    client = FakeClient(LlmInvalidOutputError("not json"), {"prompt": GOOD})
    spec, _ = run(client)
    assert spec is not None and len(client.prompts) == 2


def test_the_outline_description_is_the_fallback():
    bad = {"prompt": "no clouds at all"}
    client = FakeClient(bad, bad, bad)
    spec, notes = run(client, wanted=intent(GOOD))
    assert spec.prompt == f"{GOOD}, {ip.BASE_STYLE}"
    assert len(client.prompts) == ip.MAX_ATTEMPTS
    assert notes and "taken from the outline" in notes[0]


def test_no_usable_prompt_means_no_picture_but_no_failure():
    bad = {"prompt": "لا شيء"}
    spec, notes = run(FakeClient(bad, bad, bad), wanted=intent("صورة لوحات شمسية"))
    assert spec is None
    assert notes and "no picture" in notes[0]


def test_a_dead_model_does_not_fail_the_deck():
    spec, notes = run(FakeClient(LlmUnavailableError("down")))
    assert spec is None and "no picture" in notes[0]


def test_cancellation_stops_the_work():
    event = Event()
    event.set()
    with pytest.raises(GenerationCancelled):
        run(FakeClient({"prompt": GOOD}), cancel_event=event)


def test_the_prompt_contains_the_slide_and_the_outline_wish():
    text = build_image_prompt(
        slide(2, bullets=("Panels turn light into power",)), deck_title="Energy", intent=intent("solar farm"), language="ar"
    )
    assert "Solar energy" in text and "Panels turn light into power" in text
    assert "solar farm" in text and "Arabic" in text


# --------------------------------------------------------------------------------------------- picking the slides


def test_only_slides_the_outline_asked_for_and_the_layout_can_draw_are_picked():
    d = deck(slide(1, "title"), slide(2), slide(3, "chart"), slide(4))
    intents = {1: None, 2: intent(), 3: intent(), 4: None}
    assert ip.pick_image_slides(d, intents) == [1]  # slide 3 asked, but a chart layout cannot show a picture


def test_the_title_slide_is_the_fallback_when_nothing_was_asked_for():
    d = deck(slide(1, "title"), slide(2), slide(3))
    assert ip.pick_image_slides(d, {}) == [0]


def test_the_number_of_pictures_is_capped():
    d = deck(*[slide(n) for n in range(1, 8)])
    assert len(ip.pick_image_slides(d, {n: intent() for n in range(1, 8)}, max_images=3)) == 3


def test_a_slide_that_already_has_a_picture_is_left_alone():
    d = deck(slide(1, "title"), slide(2, image=ImageSpec(mode="upload", asset_id="mine.png")))
    assert ip.pick_image_slides(d, {2: intent()}) == [0]


# -------------------------------------------------------------------------------------------------- the whole deck


def test_add_image_specs_fills_the_chosen_slides_and_leaves_the_input_alone():
    d = deck(slide(1, "title", title="Energy"), slide(2), slide(3))
    o = outline((1, "title", None), (2, "bullet_points", intent(GOOD)), (3, "bullet_points", None))
    client = FakeClient({"prompt": GOOD, "alt_text": "Panels"})
    seen = []
    result = ip.add_image_specs(d, o, client=client, on_progress=lambda done, total: seen.append((done, total)))
    assert [s.image is not None for s in result.slides] == [False, True, False]
    assert result.slides[1].image.prompt.endswith(ip.BASE_STYLE)
    assert all(s.image is None for s in d.slides)
    assert seen == [(1, 1)]


def test_a_failed_prompt_adds_a_tagged_warning_and_keeps_the_slide():
    d = deck(slide(1, "title"), slide(2))
    o = outline((1, "title", None), (2, "bullet_points", intent("لا")))
    bad = {"prompt": "لا"}
    result = ip.add_image_specs(d, o, client=FakeClient(bad, bad, bad))
    assert result.slides[1].image is None
    assert result.slides[1].warnings[0].startswith("Slide 2 ('Solar energy'):")


def test_a_deck_without_a_candidate_is_returned_unchanged():
    d = deck(slide(1, "chart"))
    assert ip.add_image_specs(d, outline((1, "chart", None)), client=FakeClient()) is d


def test_the_alt_text_language_follows_the_deck():
    assert ip.slide_language(["الطاقة الشمسية", "Solar"]) == "ar"
    assert ip.slide_language(["Solar energy"]) == "en"


# ---------------------------------------------------------------------------------------------------- the outline


def test_the_outline_prompt_asks_for_pictures_only_when_wanted():
    from app.presentations.context.schemas import PresentationContext

    options = {"topic": "Solar", "audience": "students", "style": "plain"}
    context = PresentationContext(documents=[]) if "documents" in PresentationContext.model_fields else None
    plain = build_outline_prompt(options, "exactly 6", context, [])
    with_images = build_outline_prompt({**options, "image_mode": "generate"}, "exactly 6", context, [])
    assert "image_intent" not in plain
    assert "image_intent" in with_images and "bullet_points" in with_images


def test_outline_repair_keeps_only_drawable_generated_pictures():
    def item(n, layout, wanted):
        return SlideOutlineItem(slide_number=n, title=f"S{n}", purpose=f"P{n}", layout_type=layout, image_intent=wanted)

    slides = [
        item(1, "title", intent("a calm lake")),
        item(2, "chart", intent("a bar chart picture")),  # the layout cannot show it
        item(3, "bullet_points", ImageSpec(mode="upload")),  # not a generated picture
        item(4, "bullet_points", intent("")),  # no description
        item(5, "bullet_points", intent("a wind turbine")),
    ]
    kept = _repair_image_intents(slides, {"image_mode": "generate"})
    assert [s.image_intent is not None for s in kept] == [True, False, False, False, True]
    assert all(s.image_intent is None for s in _repair_image_intents(slides, {}))


def test_outline_repair_caps_the_number_of_pictures():
    slides = [
        SlideOutlineItem(slide_number=n, title=f"S{n}", purpose=f"P{n}", layout_type="bullet_points", image_intent=intent())
        for n in range(1, 9)
    ]
    kept = _repair_image_intents(slides, {"image_mode": "generate"})
    assert sum(s.image_intent is not None for s in kept) == 4


# ------------------------------------------------------------------------------------- the renderer (IMG-02) accepts it


def test_a_generated_spec_is_drawn_by_the_renderer_once_it_has_a_file(tmp_path):
    import io

    from PIL import Image

    from app.presentations.pptx import build_pptx

    spec, _ = run(FakeClient({"prompt": GOOD, "alt_text": "Panels"}))
    buffer = io.BytesIO()
    Image.new("RGB", (512, 512), (30, 120, 200)).save(buffer, "PNG")
    d = deck(slide(1, "title", title="Energy"), slide(2, image=spec.model_copy(update={"asset_id": "s2.png"})))
    warnings = []
    build_pptx(d, tmp_path / "deck.pptx", image_resolver=lambda asset_id: buffer.getvalue(), warnings=warnings)
    assert (tmp_path / "deck.pptx").exists()
    assert not any("picture" in w for w in warnings)


def test_without_a_file_the_renderer_draws_the_slide_and_warns():
    from app.presentations.pptx import build_pptx
    import tempfile, pathlib

    spec, _ = run(FakeClient({"prompt": GOOD}))
    d = deck(slide(1, "title", title="Energy"), slide(2, image=spec))
    warnings = []
    with tempfile.TemporaryDirectory() as folder:
        build_pptx(d, pathlib.Path(folder) / "deck.pptx", warnings=warnings)
    assert any("no file yet" in w for w in warnings)
