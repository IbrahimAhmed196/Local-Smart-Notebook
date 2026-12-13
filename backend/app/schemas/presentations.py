"""API schemas for generating and reading presentations."""

from datetime import datetime
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, computed_field, field_validator

from app.core.config import settings
from app.database.models import PresentationStatus
from app.presentations.data import limits
from app.presentations.pptx import THEMES
from app.presentations.pptx.constants import LABELS
from app.presentations.schemas.layouts import SLIDE_LAYOUTS, get_layout
from app.presentations.schemas.slide_content import ChartType

Direction = Literal["auto", "ltr", "rtl"]
# IMG: the modes the job can run today. ("library" and "upload" exist in the deck schema but have no job yet.)
CreateImageMode = Literal["none", "generate"]
ImagePlacement = Literal["right", "left", "top", "full", "background"]
MAX_DOCUMENT_IDS = 50


class PresentationCreate(BaseModel):
    topic: str = Field(min_length=3, max_length=300)
    title: str | None = Field(default=None, max_length=150)
    min_slides: int | None = Field(default=None, description="Lower bound for automatic slide count")
    max_slides: int | None = Field(default=None, description="Upper bound for automatic slide count")
    num_slides: int | Literal["auto"] | None = Field(
        default_factory=lambda: settings.presentation_slide_default,
        validate_default=True,
        description="Fixed slide count. Send null or 'auto' to let the model choose within bounds.",
    )
    audience: str = Field(default="general audience", max_length=100)
    style: str = Field(default="professional", max_length=100)
    theme: str = "classic"
    direction: Direction = "auto"  # auto: Arabic/Hebrew decks are mirrored
    include_sources_slide: bool = True
    document_ids: list[int] | None = Field(default=None, min_length=1, max_length=MAX_DOCUMENT_IDS)
    conversation_id: int | None = Field(
        default=None,
        description="Optional chat conversation ID to persist user and assistant presentation messages.",
    )

    # --- images (IMG-11) ---
    image_mode: CreateImageMode = Field(
        default="none", description="none = no pictures (default). generate = AI pictures on suitable slides."
    )
    max_images: int = Field(default=6, ge=1, le=12, description="Most pictures in one deck (only used with generate)")
    image_prompt_llm: bool = Field(
        default=True, description="true = the text model writes each picture prompt; false = simple template prompts"
    )

    @field_validator("min_slides", "max_slides", "num_slides")
    @classmethod
    def _validate_slide_count(cls, value, info: ValidationInfo):
        if isinstance(value, int):
            minimum = settings.min_presentation_slides
            maximum = settings.max_presentation_slides
            if not minimum <= value <= maximum:
                raise ValueError(f"{info.field_name} must be between {minimum} and {maximum}")
            if info.field_name == "max_slides" and value < (info.data.get("min_slides") or minimum):
                raise ValueError("max_slides must be greater than or equal to min_slides")
        if info.field_name == "num_slides" and isinstance(value, int) and (
            info.data.get("min_slides") is not None or info.data.get("max_slides") is not None
        ):
            raise ValueError("min_slides and max_slides require num_slides to be null or 'auto'")
        return value

    @field_validator("theme")
    @classmethod
    def _known_theme(cls, value: str) -> str:
        if value not in THEMES:
            raise ValueError(f"theme must be one of: {', '.join(THEMES)}")
        return value


class SlideImageControls(BaseModel):
    """Body of POST /presentations/{id}/slides/{n}/image/regenerate. Every field is optional."""

    new_variation: bool = Field(default=True, description="true = a different picture, false = redraw the same one")
    prompt: str | None = Field(default=None, min_length=4, max_length=400, description="Your own picture prompt")
    enabled: bool | None = Field(default=None, description="false = remove the picture, true = make sure there is one")
    placement: ImagePlacement | None = None


class PresentationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    notebook_id: int
    title: str
    status: str
    stage: str | None = None
    error: str | None = None
    options: dict
    created_at: datetime
    updated_at: datetime | None = None
    deck: dict | None = Field(default=None, exclude=True)  # read only to build `warnings`
    context: dict | None = Field(default=None, exclude=True)  # read only to build `warnings`; never returned

    @field_validator("options")
    @classmethod
    def _hide_internal_state(cls, value: dict) -> dict:
        """Keys that start with "_" (the job's saved outline and progress) are for the server only."""
        return {key: item for key, item in value.items() if not key.startswith("_")}

    @computed_field
    @property
    def download_url(self) -> str | None:
        if self.status != PresentationStatus.COMPLETED:
            return None
        return f"{settings.api_prefix}/presentations/{self.id}/download"

    @computed_field
    @property
    def warnings(self) -> list[str]:
        """What the context step skipped or dropped, then what the slide writer had to repair or drop."""
        deck = self.deck or {}
        return [
            *(self.context or {}).get("warnings", []),
            *deck.get("warnings", []),
            *(w for slide in deck.get("slides", []) for w in slide.get("warnings", [])),
        ]


class PresentationOptionsOut(BaseModel):
    themes: list[str]
    directions: list[str]
    layouts: list[str]
    chart_types: list[ChartType]
    image_modes: list[CreateImageMode]
    languages: list[str]
    supports_auto_slide_count: bool
    default_slides: int
    max_slides: int
    min_slides: int
    max_document_ids: int
    chart_limits: dict[str, int]
    table_limits: dict[str, int]

    @classmethod
    def current(cls) -> "PresentationOptionsOut":
        return cls(
            themes=list(THEMES),
            directions=list(get_args(Direction)),
            layouts=list(SLIDE_LAYOUTS),
            chart_types=list(get_args(ChartType)),
            image_modes=list(get_args(CreateImageMode)),
            languages=list(LABELS),
            supports_auto_slide_count=True,
            default_slides=settings.presentation_slide_default,
            max_slides=settings.max_presentation_slides,
            min_slides=settings.min_presentation_slides,
            max_document_ids=MAX_DOCUMENT_IDS,
            chart_limits=get_layout("chart").chart_limits,
            table_limits={"max_rows": limits.MAX_TABLE_ROWS, "max_columns": limits.MAX_TABLE_COLUMNS},
        )
