from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

CardType = Literal["general", "text_prompt", "image_prompt", "link", "image"]
CardColor = Literal["default", "coral", "peach", "sand", "mint", "sage", "fog", "storm", "dusk"]
OcrStatus = Literal["pending", "done", "failed"]
LinkStatus = Literal["pending", "done", "extraction_failed"]
LinkSource = Literal["manual", "auto"]
SortOption = Literal["updated_desc", "created_desc", "created_asc", "title_asc"]
DateField = Literal["created_at", "updated_at"]
ImportMode = Literal["merge", "replace"]


def _blank_to_none(value: str | None) -> str | None:
    if isinstance(value, str) and not value.strip():
        return None
    return value


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    db: Literal["ok"] = "ok"
    tesseract_available: bool


class MediaItem(BaseModel):
    id: str
    card_id: str | None
    filename: str
    thumb_filename: str
    url: str
    thumb_url: str
    mime_type: str
    size_bytes: int
    ocr_status: OcrStatus
    ocr_text: str
    ocr_error: str | None
    created_at: str


class CardLink(BaseModel):
    id: str
    card_id: str
    url: str
    title: str
    extracted_text: str
    fallback_notes: str
    status: LinkStatus
    error_message: str | None
    source: LinkSource
    created_at: str
    updated_at: str


class CardSummary(BaseModel):
    id: str
    title: str
    body_text: str
    body_preview: str
    card_type: CardType
    color: CardColor
    pinned: bool
    favorite: bool
    archived: bool
    categories: list[str]
    tags: list[str]
    thumb_url: str | None
    media_count: int
    link_count: int
    model: str | None
    seed: str | None
    negative_prompt: str | None
    created_at: str
    updated_at: str

    _normalize_model = field_validator("model")(_blank_to_none)
    _normalize_seed = field_validator("seed")(_blank_to_none)
    _normalize_negative_prompt = field_validator("negative_prompt")(_blank_to_none)


class CardDetail(CardSummary):
    body_html: str
    media: list[MediaItem]
    links: list[CardLink]


class CardListResponse(BaseModel):
    items: list[CardSummary]
    total: int


class CardCreate(BaseModel):
    title: str = ""
    body_html: str = ""
    card_type: CardType = "general"
    color: CardColor = "default"
    pinned: bool = False
    favorite: bool = False
    archived: bool = False
    model: str | None = None
    seed: str | None = None
    negative_prompt: str | None = None
    categories: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)

    _normalize_model = field_validator("model")(_blank_to_none)
    _normalize_seed = field_validator("seed")(_blank_to_none)
    _normalize_negative_prompt = field_validator("negative_prompt")(_blank_to_none)


class CardUpdate(BaseModel):
    title: str | None = None
    body_html: str | None = None
    card_type: CardType | None = None
    color: CardColor | None = None
    pinned: bool | None = None
    favorite: bool | None = None
    archived: bool | None = None
    model: str | None = None
    seed: str | None = None
    negative_prompt: str | None = None
    categories: list[str] | None = None
    tags: list[str] | None = None

    _normalize_model = field_validator("model")(_blank_to_none)
    _normalize_seed = field_validator("seed")(_blank_to_none)
    _normalize_negative_prompt = field_validator("negative_prompt")(_blank_to_none)


class FacetsResponse(BaseModel):
    categories: list[str]
    tags: list[str]


class LinkCreate(BaseModel):
    url: str


class LinkUpdate(BaseModel):
    title: str | None = None
    fallback_notes: str | None = None


class ImportResponse(BaseModel):
    mode: ImportMode
    cards_imported: int
    media_imported: int
    links_imported: int
