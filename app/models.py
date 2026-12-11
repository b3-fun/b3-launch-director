"""Pydantic request and response schemas for B3IQ Launch Director."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator


def normalize_target_url(raw: str) -> str:
    value = raw.strip()
    if not value:
        raise ValueError("URL is required")
    if "://" not in value:
        value = f"https://{value}"
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("Only http:// and https:// URLs are supported")
    if not parsed.netloc or "." not in parsed.netloc and parsed.hostname not in {"localhost"}:
        raise ValueError("URL must include a valid host name")
    if len(value) > 2048:
        raise ValueError("URL exceeds maximum length of 2048 characters")
    return value


class CreateKitRequest(BaseModel):
    url: str = Field(..., description="Live product URL or GitHub repository URL")
    product_name: str | None = Field(default=None, max_length=120)
    audience: str | None = Field(default=None, max_length=240)
    demo_goal: str | None = Field(default=None, max_length=480)
    record_video: bool = Field(default=True)

    @field_validator("url")
    @classmethod
    def _validate_url(cls, v: str) -> str:
        return normalize_target_url(v)

    @field_validator("product_name", "audience", "demo_goal")
    @classmethod
    def _strip_optional(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None


class ChecklistPatchRequest(BaseModel):
    item_id: str = Field(..., min_length=1, max_length=64)
    done: bool


class EvalRequest(BaseModel):
    url: str = Field(..., description="Product URL to evaluate")
    product_name: str | None = Field(default=None, max_length=120)
    audience: str | None = Field(default=None, max_length=240)
    demo_goal: str | None = Field(default=None, max_length=480)
    scraped_markdown: str | None = Field(default=None, max_length=40000)
    hn_stories: list[dict[str, Any]] | None = Field(default=None)

    @field_validator("url")
    @classmethod
    def _validate_url(cls, v: str) -> str:
        return normalize_target_url(v)
