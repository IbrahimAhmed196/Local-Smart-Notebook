"""Pydantic schemas for conversations and messages (Task 4 + RAG citations)."""
from datetime import datetime

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator, model_validator


class SourceCitation(BaseModel):
    """Exact excerpt from an indexed file that the RAG answer was generated from."""

    n: int
    chunk_id: str | None = None
    document_id: int | None = None
    filename: str
    page: int | None = None
    section: str | None = None
    score: float | None = None
    text: str


class ConversationCreate(BaseModel):
    notebook_id: int
    title: str = Field(default="New chat", min_length=1, max_length=200)

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Title must not be blank.")
        return v


class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=200)

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Title must not be blank.")
        return v


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    notebook_id: int
    created_at: datetime


class MessageCreate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    content: str = Field(min_length=1, max_length=10000)
    feature: str | None = None
    document_id: int | None = Field(
        default=None,
        validation_alias=AliasChoices("document_id", "file_id"),
        description="Optional file/document ID to restrict RAG retrieval to a single file.",
    )

    @field_validator("content")
    @classmethod
    def content_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Message must not be empty.")
        return v


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    conversation_id: int
    sender: str
    content: str
    timestamp: datetime
    feature: str | None = "chat"
    artifact_path: str | None = None
    artifact_type: str | None = None
    image_url: str | None = None
    citations: list[SourceCitation] = Field(default_factory=list)

    @field_validator("citations", mode="before")
    @classmethod
    def default_citations(cls, v):
        return [] if v is None else v

    @model_validator(mode="after")
    def compute_image_url(self) -> "MessageResponse":
        if not self.image_url and self.artifact_path and self.artifact_type in ("image/png", "infographic"):
            self.image_url = f"/artifacts/{self.artifact_path}"
        return self


class ConversationHistory(BaseModel):
    conversation: ConversationResponse
    messages: list[MessageResponse]


class AskResponse(BaseModel):
    """Result of asking the AI a question in a conversation.

    `assistant_message` is None when the model could not answer; `error` then says why.
    The user's message is stored in both cases."""

    user_message: MessageResponse
    assistant_message: MessageResponse | None = None
    error: str | None = None
    sources: list[str] = Field(default_factory=list)            # filenames used
    citations: list[SourceCitation] = Field(default_factory=list)  # exact passages from the file
    found: bool = True
    best_score: float = 0.0
