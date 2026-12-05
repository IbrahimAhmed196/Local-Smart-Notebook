"""Image slot schema (IMG-01): ONE ImageSpec used by the outline (image_intent) and by finished slides (image).

Schema only: nothing here needs the RAG, an image generator or a file on disk. Later tasks fill the fields in:
IMG-03 writes `prompt`, IMG-05 generates the file and sets `asset_id`, IMG-06 stores assets, IMG-07 / IMG-08 add
uploaded and document images, IMG-02 draws the picture.

Every field has a default, so a deck or outline stored before this schema existed still loads.
"""

from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

ImageMode = Literal["none", "generate", "library", "upload"]
ImageOrigin = Literal["generated", "document_figure", "user_upload"]
ImagePlacement = Literal["right", "left", "top", "full", "background"]

IMAGE_MODES: tuple[str, ...] = ("none", "generate", "library", "upload")
IMAGE_ORIGINS: tuple[str, ...] = ("generated", "document_figure", "user_upload")
IMAGE_PLACEMENTS: tuple[str, ...] = ("right", "left", "top", "full", "background")

_BLANK = ("", "none", "null", "n/a", "-")


def _blank_to_none(value):
    """A 7B model often writes \"\" or \"none\" for a field it leaves out."""
    if value is None:
        return None
    text = str(value).strip()
    return None if text.lower() in _BLANK else text


class ImageSpec(BaseModel):
    """Where a picture on a slide comes from and how it is shown.

    mode        none = no picture | generate = an image generator draws it | library = an image already stored for the
                notebook (a figure from a document, an earlier upload) | upload = the user supplies it.
    prompt      generate: the text for the image generator. In an OUTLINE it is a short plain-language description of
                the picture that is wanted (IMG-03 turns it into the real generator prompt).
    asset_id    the stored image (IMG-06). Empty until the image exists.
    origin      where the pixels came from. It decides the provenance line under the picture, so a generated image is
                never presented as evidence: generated | document_figure | user_upload.
    attribution who or what to credit: the model name, a photographer, or "report.pdf, p.4" for a document figure.
    placement   right | left | top | full | background, written for a left-to-right deck (a right-to-left deck is
                mirrored like every other layout). Empty = the layout's own default (see the layout registry).
    """

    mode: ImageMode = "none"
    prompt: Optional[str] = Field(None, description="Generator prompt, or in an outline a short description of the picture")
    negative_prompt: Optional[str] = Field(None, description="What the generator must not draw")
    alt_text: Optional[str] = Field(None, description="Text for screen readers: what the picture shows")
    caption: Optional[str] = Field(None, description="Short caption shown under the picture")
    asset_id: Optional[str] = Field(None, description="Id of the stored image file; empty until the image exists")
    origin: Optional[ImageOrigin] = Field(None, description="generated | document_figure | user_upload")
    attribution: Optional[str] = Field(None, description="Credit line, for example the model or the source file and page")
    placement: Optional[ImagePlacement] = Field(None, description="right | left | top | full | background")

    @model_validator(mode="before")
    @classmethod
    def _old_image_intent(cls, data):
        """The outline used to have a placeholder ImageIntent {wanted, description}; keep stored outlines loading.

        wanted=true meant "a picture is wanted here", which is mode 'generate' with the description as its prompt."""
        if isinstance(data, dict) and ("wanted" in data or "description" in data) and "mode" not in data:
            data = dict(data)
            wanted = data.pop("wanted", False)
            description = data.pop("description", None)
            data["mode"] = "generate" if wanted else "none"
            if wanted and not data.get("prompt"):
                data["prompt"] = description
        return data

    @field_validator("mode", mode="before")
    @classmethod
    def _mode(cls, value):
        text = _blank_to_none(value)
        return "none" if text is None else text.lower().replace(" ", "_")

    @field_validator("origin", "placement", mode="before")
    @classmethod
    def _choice(cls, value):
        text = _blank_to_none(value)
        return None if text is None else text.lower().replace(" ", "_").replace("-", "_")

    @field_validator(
        "prompt", "negative_prompt", "alt_text", "caption", "asset_id", "attribution", mode="before"
    )
    @classmethod
    def _text(cls, value):
        return _blank_to_none(value)

    @model_validator(mode="after")
    def _consistent(self):
        # The provenance line is chosen from `origin`, so it must agree with the mode.
        if self.mode == "generate":
            if self.origin not in (None, "generated"):
                raise ValueError("an image with mode 'generate' has origin 'generated'")
            self.origin = "generated"
        elif self.mode == "upload":
            if self.origin not in (None, "user_upload"):
                raise ValueError("an image with mode 'upload' has origin 'user_upload'")
            self.origin = "user_upload"
        return self

    @property
    def wanted(self) -> bool:
        """True when the slide is meant to carry a picture (it may not exist yet)."""
        return self.mode != "none"
