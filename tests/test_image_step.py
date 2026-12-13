"""Tests for the image step (IMG-03, IMG-05, IMG-11, JOB-03, JOB-06, JOB-08, OUT-07).

They use the real deck schema, the real renderer and the real runner. Only the database, the text model and the
image model are replaced by small fakes, so no GPU, Ollama or SQL server is needed.
"""

import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from pptx import Presentation as PptxFile
from pptx.enum.shapes import MSO_SHAPE_TYPE

from app.database.models import PresentationStatus
from app.images.generator import PlaceholderGenerator
from app.presentations import image_service, image_step, rendering, runner
from app.presentations.pptx import build_pptx
from app.presentations.schemas.outline import PresentationOutlineResponse, SlideOutlineItem
from app.presentations.schemas.slide_content import PresentationContent, SlideContent


def bullets(*texts):
    return [{"text": t, "source_ids": []} for t in texts]


def make_deck() -> PresentationContent:
    return PresentationContent(
        presentation_title="City Transportation",
        target_audience="Planners",
        slides=[
            SlideContent(slide_number=1, title="City Transportation", layout_type="title", subtitle="For planners"),
            SlideContent(slide_number=2, title="Traffic Problems", layout_type="bullet_points",
                         bullets=bullets("Roads are crowded at rush hour", "Buses are slow", "Parking is hard")),
            SlideContent(slide_number=3, title="Key Numbers", layout_type="stat_highlight"),
            SlideContent(slide_number=4, title="Better Transit", layout_type="bullet_points",
                         bullets=bullets("Add bus lanes", "Build a metro line", "Share bikes")),
            SlideContent(slide_number=5, title="Takeaways", layout_type="conclusion",
                         bullets=bullets("Invest in transit", "Measure results")),
        ],
    )


def pictures_in(path) -> int:
    count = 0
    for slide in PptxFile(str(path)).slides:
        count += sum(1 for s in slide.shapes if s.shape_type == MSO_SHAPE_TYPE.PICTURE)
    return count


# ------------------------------------------------------------------------------------------ choosing and prompts


def test_only_suitable_slides_are_chosen():
    chosen = [s.slide_number for s in image_step.choose_slides(make_deck())]
    assert chosen == [1, 2, 4, 5]  # not the stat card


def test_max_images_and_switched_off_slides():
    deck = make_deck()
    from app.presentations.schemas.images import ImageSpec

    deck.slides[1].image = ImageSpec(mode="none")  # the user switched this slide's picture off
    assert [s.slide_number for s in image_step.choose_slides(deck, max_images=2)] == [1, 4]


def test_prompts_have_style_alt_text_and_alternating_sides():
    deck = make_deck()
    count = image_step.plan_images(deck, "city transport", use_llm=False)
    assert count == 4
    for slide in deck.slides:
        if slide.slide_number == 3:
            assert slide.image is None
            continue
        spec = slide.image
        assert spec.mode == "generate" and spec.origin == "generated"
        assert "no text" in spec.prompt and spec.alt_text
        assert len(spec.prompt.split()) < 70  # CLIP reads about 77 tokens
    placements = {s.slide_number: s.image.placement for s in deck.slides if s.image}
    assert placements == {1: "right", 2: "left", 4: "right", 5: "background"}


def test_llm_prompt_is_used_and_user_prompt_is_kept():
    deck = make_deck()
    ask = lambda messages: json.dumps({"prompt": "busy street with buses and bicycles at sunset", "alt_text": "A busy city street."})
    image_step.plan_images(deck, "city", use_llm=True, ask=ask)
    assert deck.slides[1].image.prompt.startswith("busy street with buses")

    from app.presentations.schemas.images import ImageSpec

    deck2 = make_deck()
    deck2.slides[1].image = ImageSpec(mode="generate", prompt="my own prompt about trams", alt_text="Trams.")
    image_step.plan_images(deck2, "city", use_llm=False)
    assert deck2.slides[1].image.prompt == "my own prompt about trams"  # never overwritten


# ------------------------------------------------------------------------------------------ files and rendering


def test_generate_images_makes_files_and_skips_finished_ones(tmp_path):
    deck = make_deck()
    image_step.plan_images(deck, "city", use_llm=False)
    calls = []

    class Counting(PlaceholderGenerator):
        def generate(self, prompt, seed, size):
            calls.append(seed)
            return super().generate(prompt, seed, size)

    progress = []
    failures = image_step.generate_images(deck, tmp_path, Counting(), 7, on_image=lambda d, t: progress.append((d, t)))
    assert failures == [] and len(calls) == 4 and progress[-1] == (4, 4)
    assert all((tmp_path / s.image.asset_id).is_file() for s in deck.slides if s.image)

    image_step.generate_images(deck, tmp_path, Counting(), 7)  # resume: nothing is drawn again
    assert len(calls) == 4


def test_seed_is_stable_and_variation_changes_it():
    assert image_step.seed_for(1, 2, 0) == image_step.seed_for(1, 2, 0)
    assert image_step.seed_for(1, 2, 0) != image_step.seed_for(1, 2, 1)
    assert image_step.variation_of("slide_02_v3.png") == 3 and image_step.variation_of(None) == 0


def test_a_failed_picture_does_not_stop_the_deck(tmp_path):
    deck = make_deck()
    image_step.plan_images(deck, "city", use_llm=False)

    class Broken:
        def generate(self, prompt, seed, size):
            raise RuntimeError("out of memory")

    failures = image_step.generate_images(deck, tmp_path, Broken(), 1)
    assert len(failures) == 4 and "out of memory" in failures[0]
    out = tmp_path / "deck.pptx"
    build_pptx(deck, out, image_resolver=image_step.resolver_for(out))  # still renders, text only
    assert pictures_in(out) == 0


def test_pptx_contains_the_pictures(tmp_path):
    deck = make_deck()
    image_step.plan_images(deck, "city", use_llm=False)
    out = tmp_path / "presentation_1.pptx"
    image_step.generate_images(deck, image_step.images_dir_for(out), PlaceholderGenerator(), 1)
    warnings: list[str] = []
    build_pptx(deck, out, image_resolver=image_step.resolver_for(out), warnings=warnings)
    assert pictures_in(out) == 4  # title, two bullet slides, conclusion background
    assert not [w for w in warnings if "picture" in w.lower() and "without" in w.lower()]


def test_busy_guard():
    with image_step.deck_job(5):
        with pytest.raises(image_step.BusyError):
            with image_step.deck_job(5):
                pass
    with image_step.deck_job(5):  # free again afterwards
        pass


# ------------------------------------------------------------------------------------------ the job (runner)


class FakeDb:
    def __init__(self, p):
        self.p = p

    def get(self, _model, _id):
        return self.p

    def commit(self): ...
    def rollback(self): ...
    def close(self): ...


class FakeGenerator:
    """Stands in for LocalLlmDeckGenerator and counts how often the text steps run."""

    def __init__(self):
        self.calls = {"outline": 0, "write": 0}
        self.client = SimpleNamespace(model_name="fake-model")
        self.context_provider = SimpleNamespace(for_slide=lambda context, item: [])

    def prepare(self, **kw): ...

    def read_context(self, documents, **kw):
        return SimpleNamespace(context=None, data_files=[])

    def outline(self, options, sources, **kw):
        self.calls["outline"] += 1
        return PresentationOutlineResponse(
            presentation_title="City Transportation", target_audience="Planners",
            slides=[SlideOutlineItem(slide_number=i + 1, title=s.title, purpose="x", layout_type=s.layout_type)
                    for i, s in enumerate(make_deck().slides) if s.layout_type != "stat_highlight"],
        )

    def write_slides(self, options, sources, outline, **kw):
        self.calls["write"] += 1
        return make_deck()


@pytest.fixture
def job(tmp_path, monkeypatch):
    fake_artifacts = SimpleNamespace(
        presentation_file=lambda nb, pid: f"nb_{nb}/presentation_{pid}.pptx", resolve=lambda rel: tmp_path / rel
    )
    for module in (runner, rendering, image_service):
        monkeypatch.setattr(module, "artifacts", fake_artifacts)
    generator = FakeGenerator()
    monkeypatch.setattr(runner.deck_generation, "get_generator", lambda: generator)
    monkeypatch.setattr(runner.image_generation, "get_image_generator", lambda: PlaceholderGenerator())
    monkeypatch.setattr(runner.image_step, "release_llm", lambda model: None)
    monkeypatch.setattr(runner, "selected_documents", lambda db, nb, ids: [])
    monkeypatch.setattr(image_service, "selected_documents", lambda db, nb, ids: [])
    p = SimpleNamespace(
        id=1, notebook_id=1, notebook=object(), status=PresentationStatus.PENDING, stage="", error=None, file_path=None,
        context=None, deck=None, updated_at=datetime.utcnow(),
        options={"topic": "city transport", "style": "formal", "image_mode": "generate", "image_prompt_llm": False},
    )
    monkeypatch.setattr(runner.database, "SessionLocal", lambda: FakeDb(p))
    return p, generator, tmp_path


def test_full_job_makes_a_deck_with_pictures_and_saves_the_outline(job):
    p, generator, root = job
    runner.run_generation(1)
    assert p.status == PresentationStatus.COMPLETED, p.error
    assert pictures_in(root / p.file_path) == 4
    assert runner._saved_outline(p) is not None  # OUT-07
    assert all(s["image"]["asset_id"] for s in p.deck["slides"] if s.get("image"))  # JOB-03: ids saved in the deck


def test_image_mode_none_keeps_the_old_behaviour(job):
    p, generator, root = job
    p.options["image_mode"] = "none"
    runner.run_generation(1)
    assert p.status == PresentationStatus.COMPLETED and pictures_in(root / p.file_path) == 0
    assert not (root / "nb_1" / "presentation_1_images").exists()


def test_resume_skips_finished_text_steps_and_finished_pictures(job):
    p, generator, root = job
    # first run: crash while drawing pictures (after the slides were saved)
    class Crash(PlaceholderGenerator):
        n = 0
        def generate(self, prompt, seed, size):
            Crash.n += 1
            if Crash.n == 3:
                raise KeyboardInterrupt  # not an Exception: the whole job dies, like a power cut
            return super().generate(prompt, seed, size)

    runner.image_generation.get_image_generator = lambda: Crash()
    with pytest.raises(KeyboardInterrupt):
        runner.run_generation(1)
    assert generator.calls == {"outline": 1, "write": 1}
    assert runner._state(p)["phase"] == "images"

    p.status = PresentationStatus.PENDING  # the server restarts and the job is queued again
    redo = []
    class Counting(PlaceholderGenerator):
        def generate(self, prompt, seed, size):
            redo.append(1)
            return super().generate(prompt, seed, size)

    runner.image_generation.get_image_generator = lambda: Counting()
    runner.run_generation(1)
    assert p.status == PresentationStatus.COMPLETED
    assert generator.calls == {"outline": 1, "write": 1}  # text steps were NOT repeated
    assert len(redo) == 2  # only the two missing pictures were drawn
    assert pictures_in(root / p.file_path) == 4


# ------------------------------------------------------------------------------------------ one slide (IMG-11, JOB-06)


@pytest.fixture
def finished(job):
    p, generator, root = job
    runner.run_generation(1)
    assert p.status == PresentationStatus.COMPLETED
    return p, generator, root


def test_regenerate_one_picture_changes_only_that_slide(finished):
    p, generator, root = finished
    before = {s["slide_number"]: s["image"]["asset_id"] for s in p.deck["slides"] if s.get("image")}
    image_service.regenerate_slide_image(FakeDb(p), p, 2, new_variation=True, use_llm=False,
                                         generator=PlaceholderGenerator())
    after = {s["slide_number"]: s["image"]["asset_id"] for s in p.deck["slides"] if s.get("image")}
    assert after[2] != before[2] and after[2].endswith("_v1.png")
    assert {k: v for k, v in after.items() if k != 2} == {k: v for k, v in before.items() if k != 2}
    assert pictures_in(root / p.file_path) == 4
    assert image_service.deck_version(p) == 1


def test_switch_a_picture_off_and_on_with_own_prompt(finished):
    p, generator, root = finished
    db = FakeDb(p)
    image_service.regenerate_slide_image(db, p, 4, enabled=False)
    assert pictures_in(root / p.file_path) == 3
    image_service.regenerate_slide_image(db, p, 4, enabled=True, prompt="a modern tram on a green street",
                                         use_llm=False, generator=PlaceholderGenerator())
    assert pictures_in(root / p.file_path) == 4
    assert [s for s in p.deck["slides"] if s["slide_number"] == 4][0]["image"]["prompt"] == "a modern tram on a green street"


def test_a_stat_slide_cannot_get_a_picture(finished):
    p, generator, root = finished
    with pytest.raises(ValueError):
        image_service.regenerate_slide_image(FakeDb(p), p, 3, generator=PlaceholderGenerator())


def test_changes_are_refused_while_the_job_runs_or_the_deck_is_stale(finished):
    p, generator, root = finished
    p.status = PresentationStatus.RUNNING
    with pytest.raises(image_step.BusyError):
        image_service.regenerate_slide_image(FakeDb(p), p, 2, generator=PlaceholderGenerator())
    p.status = PresentationStatus.COMPLETED
    with pytest.raises(image_step.BusyError):
        image_service.check_version(p, client_version=99)
    image_service.check_version(p, client_version=0)


def test_regenerate_one_slide_text_keeps_other_slides_and_the_picture(finished, monkeypatch):
    p, generator, root = finished
    old = {s["slide_number"]: s for s in p.deck["slides"]}

    def fake_writer(item, **kw):
        return SlideContent(slide_number=item.slide_number, title="Better Transit (new)", layout_type="bullet_points",
                            bullets=bullets("New point one", "New point two", "New point three"))

    monkeypatch.setattr(image_service, "generate_slide_content", fake_writer)
    image_service.regenerate_slide(FakeDb(p), p, 4, generator=generator)
    new = {s["slide_number"]: s for s in p.deck["slides"]}
    assert new[4]["title"] == "Better Transit (new)"
    assert new[4]["image"]["asset_id"] == old[4]["image"]["asset_id"]  # picture kept
    assert {k: v for k, v in new.items() if k != 4} == {k: v for k, v in old.items() if k != 4}
    assert pictures_in(root / p.file_path) == 4
