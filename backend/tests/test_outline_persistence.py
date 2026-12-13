"""OUT-07: the outline is stored on the Presentation row as soon as it exists."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import database
from app.database.models import Notebook, Presentation, PresentationStatus, User
from app.presentations import runner
from app.presentations.schemas.images import ImageSpec
from app.presentations.schemas.outline import PresentationOutlineResponse, SlideOutlineItem

OPTIONS = {"topic": "Solar", "audience": "students", "style": "plain", "image_mode": "generate"}


def make_outline():
    slides = [
        SlideOutlineItem(slide_number=1, title="Solar", purpose="Introduce", layout_type="title",
                         image_intent=ImageSpec(mode="generate", prompt="solar panels on a hill", placement="right")),
        SlideOutlineItem(slide_number=2, title="Cost", purpose="Explain cost", layout_type="bullet_points",
                         key_points=["price falls"], source_hints=["doc1"]),
    ]
    return PresentationOutlineResponse(presentation_title="Solar", target_audience="students", slides=slides,
                                       warnings=["Outline repair: x"])


class FakeGenerator:
    def __init__(self, fail_in_slides=False):
        self.fail_in_slides = fail_in_slides

    def prepare(self, **kwargs):
        pass

    def read_context(self, documents, **kwargs):
        return object()

    def outline(self, options, sources, **kwargs):
        return make_outline()

    def write_slides(self, options, sources, outline, **kwargs):
        if self.fail_in_slides:
            raise RuntimeError("model died on slide 2")
        raise AssertionError("not needed here")


@pytest.fixture
def session_factory(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    database.Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(database, "SessionLocal", factory)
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


def test_the_outline_is_stored_when_it_is_made(session_factory, row):
    with session_factory() as db:
        p = db.get(Presentation, row)
        outline = runner._outline(db, p, FakeGenerator(), sources=object())
    with session_factory() as db:
        stored = db.get(Presentation, row)
        assert stored.stage == "outline"
        assert PresentationOutlineResponse.model_validate(stored.outline) == outline
        assert stored.outline["slides"][0]["image_intent"]["prompt"] == "solar panels on a hill"


def test_a_failure_while_writing_slides_keeps_the_outline(session_factory, row, monkeypatch):
    monkeypatch.setattr(runner.deck_generation, "get_generator", lambda: FakeGenerator(fail_in_slides=True), raising=False)
    runner.run_generation(row)
    with session_factory() as db:
        stored = db.get(Presentation, row)
        assert stored.status == PresentationStatus.FAILED
        assert "slide 2" in stored.error
        assert saved(stored).slides[1].title == "Cost"


def saved(p):
    return runner.saved_outline(p)


def test_saved_outline_is_none_when_missing_or_unreadable(session_factory, row):
    with session_factory() as db:
        p = db.get(Presentation, row)
        assert runner.saved_outline(p) is None
        p.outline = {"slides": "garbage"}
        assert runner.saved_outline(p) is None


def test_an_outline_stored_before_the_image_fields_still_loads(session_factory, row):
    old = make_outline().model_dump(mode="json")
    old["slides"][0]["image_intent"] = {"wanted": True, "description": "a calm lake"}
    with session_factory() as db:
        p = db.get(Presentation, row)
        p.outline = old
        outline = runner.saved_outline(p)
    assert outline.slides[0].image_intent.mode == "generate"
    assert outline.slides[0].image_intent.prompt == "a calm lake"
