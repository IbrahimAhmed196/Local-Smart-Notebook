"""JOB-03: the deck is stored after every slide, and a later run keeps what is finished."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import database
from app.database.models import Notebook, Presentation, PresentationStatus, User
from app.presentations import image_prompts, runner
from app.presentations import slide_content_agent as agent
from app.presentations.schemas.images import ImageSpec
from app.presentations.schemas.outline import PresentationOutlineResponse, SlideOutlineItem
from app.presentations.schemas.slide_content import Bullet, PresentationContent, SlideContent

OPTIONS = {"topic": "Solar", "audience": "students", "style": "plain"}


def make_outline(count=4):
    layouts = ["title"] + ["bullet_points"] * (count - 2) + ["conclusion"]
    items = [
        SlideOutlineItem(slide_number=n, title=f"Slide {n}", purpose=f"Purpose {n}", layout_type=layouts[n - 1])
        for n in range(1, count + 1)
    ]
    return PresentationOutlineResponse(
        presentation_title="Solar", target_audience="students", slides=items, warnings=["Outline repair: x"]
    )


def make_slide(item, **extra):
    return SlideContent(
        slide_number=item.slide_number, title=item.title, layout_type=item.layout_type, bullets=[Bullet(text="x")], **extra
    )


# ------------------------------------------------------------------------------------------ the slide writer


@pytest.fixture
def written(monkeypatch):
    calls = []

    def fake(item, **kwargs):
        calls.append(item.slide_number)
        if item.slide_number == getattr(fake, "fail_on", None):
            raise RuntimeError("model died")
        return make_slide(item)

    monkeypatch.setattr(agent, "generate_slide_content", fake)
    fake.calls = calls
    return fake


def numbers(slides):
    return [s.slide_number for s in slides]


def test_every_new_slide_is_reported_with_the_deck_so_far(written):
    snapshots = []
    deck = agent.generate_presentation_content(
        make_outline(), client=object(), on_slide=lambda slide, so_far: snapshots.append(numbers(so_far))
    )
    assert snapshots == [[1], [1, 2], [1, 2, 3], [1, 2, 3, 4]]
    assert numbers(deck.slides) == [1, 2, 3, 4]


def test_finished_slides_are_kept_and_not_written_again(written):
    outline = make_outline()
    earlier = [make_slide(outline.slides[i]) for i in (0, 1, 3)]
    snapshots, progress = [], []
    deck = agent.generate_presentation_content(
        outline, client=object(), previous=earlier,
        on_slide=lambda slide, so_far: snapshots.append(numbers(so_far)),
        on_progress=lambda done, count: progress.append((done, count)),
    )
    assert written.calls == [3]  # only the missing slide was written
    assert snapshots == [[1, 2, 3, 4]]  # slide 4 is in the stored deck while slide 3 is written
    assert progress == [(1, 4), (2, 4), (3, 4), (4, 4)]
    assert deck.slides[0] is earlier[0] and deck.slides[3] is earlier[2]


def test_a_failure_leaves_everything_reported_before_it(written):
    written.fail_on = 3
    snapshots = []
    with pytest.raises(RuntimeError):
        agent.generate_presentation_content(
            make_outline(), client=object(), on_slide=lambda slide, so_far: snapshots.append(numbers(so_far))
        )
    assert snapshots == [[1], [1, 2]]


# ------------------------------------------------------------------------------------------------ saved_slides


class Row:
    def __init__(self, deck=None, row_id=1):
        self.deck = deck
        self.id = row_id


def deck_json(*slides):
    return PresentationContent(presentation_title="Solar", target_audience="students", slides=list(slides)).model_dump(mode="json")


def test_saved_slides_keeps_only_real_slides_that_match_the_outline():
    outline = make_outline()
    good = make_slide(outline.slides[0])
    placeholder = make_slide(outline.slides[1], is_placeholder=True)
    renamed = make_slide(outline.slides[2]).model_copy(update={"title": "Something else"})
    unknown = make_slide(outline.slides[3]).model_copy(update={"slide_number": 9})
    kept = runner.saved_slides(Row(deck_json(good, placeholder, renamed, unknown)), outline)
    assert numbers(kept) == [1]


def test_saved_slides_is_empty_without_a_deck_or_with_a_broken_one():
    outline = make_outline()
    assert runner.saved_slides(Row(None), outline) == []
    assert runner.saved_slides(Row({"slides": "garbage"}), outline) == []


# ---------------------------------------------------------------------------------------------- the runner


class FakeGenerator:
    def __init__(self, fail_after=None):
        self.fail_after = fail_after
        self.outline_calls = 0
        self.previous_seen = None

    def prepare(self, **kwargs):
        pass

    def read_context(self, documents, **kwargs):
        return object()

    def outline(self, options, sources, **kwargs):
        self.outline_calls += 1
        return make_outline(3)

    def write_slides(self, options, sources, outline, *, progress, previous=(), on_slide=None, **kwargs):
        self.previous_seen = numbers(previous)
        slides = list(previous)
        for item in outline.slides:
            if item.slide_number in self.previous_seen:
                continue
            if self.fail_after is not None and item.slide_number > self.fail_after:
                raise RuntimeError("model died")
            slide = make_slide(item)
            slides = sorted([*slides, slide], key=lambda s: s.slide_number)
            on_slide(slide, list(slides))
        return PresentationContent(
            presentation_title=outline.presentation_title, target_audience=outline.target_audience,
            slides=slides, warnings=outline.warnings,
        )


@pytest.fixture
def session_factory(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    database.Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(database, "SessionLocal", factory)
    monkeypatch.setattr(runner, "render_deck", lambda p, deck: "out.pptx")
    return factory


@pytest.fixture
def row(session_factory):
    with session_factory() as db:
        user = User(email="a@b.c", hashed_password="x")
        notebook = Notebook(title="n", owner=user)
        db.add_all([user, notebook])
        db.flush()
        presentation = Presentation(notebook_id=notebook.id, title="Solar", options=OPTIONS)
        db.add(presentation)
        db.commit()
        return presentation.id


def use(monkeypatch, generator):
    monkeypatch.setattr(runner.deck_generation, "get_generator", lambda: generator, raising=False)


def test_a_failure_at_slide_three_keeps_slides_one_and_two(session_factory, row, monkeypatch):
    use(monkeypatch, FakeGenerator(fail_after=2))
    runner.run_generation(row)
    with session_factory() as db:
        stored = db.get(Presentation, row)
        assert stored.status == PresentationStatus.FAILED
        assert numbers(PresentationContent.model_validate(stored.deck).slides) == [1, 2]
        assert PresentationContent.model_validate(stored.deck).warnings == ["Outline repair: x"]
        assert stored.outline is not None


def test_a_second_run_continues_from_the_checkpoints(session_factory, row, monkeypatch):
    use(monkeypatch, FakeGenerator(fail_after=2))
    runner.run_generation(row)

    again = FakeGenerator()
    use(monkeypatch, again)
    with session_factory() as db:  # what a retry (JOB-05) will do: the row goes back to PENDING
        p = db.get(Presentation, row)
        p.status, p.error = PresentationStatus.PENDING, None
        db.commit()
    runner.run_generation(row)

    assert again.outline_calls == 0  # the plan was not made again
    assert again.previous_seen == [1, 2]  # and neither were the finished slides
    with session_factory() as db:
        stored = db.get(Presentation, row)
        assert stored.status == PresentationStatus.COMPLETED and stored.file_path == "out.pptx"
        assert numbers(PresentationContent.model_validate(stored.deck).slides) == [1, 2, 3]


def test_a_fresh_row_starts_from_nothing(session_factory, row, monkeypatch):
    generator = FakeGenerator()
    use(monkeypatch, generator)
    runner.run_generation(row)
    assert generator.outline_calls == 1 and generator.previous_seen == []


# ----------------------------------------------------------------------------- pictures on a resumed deck


def test_a_deck_that_already_has_its_pictures_gets_no_fallback_picture():
    outline = make_outline(3)
    picture = ImageSpec(mode="generate", prompt="a hill, clean modern illustration")
    deck = PresentationContent(
        presentation_title="Solar", target_audience="students",
        slides=[make_slide(outline.slides[0]), make_slide(outline.slides[1], image=picture), make_slide(outline.slides[2])],
    )
    assert image_prompts.pick_image_slides(deck, {}) == []
