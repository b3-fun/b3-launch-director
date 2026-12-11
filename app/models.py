"""Pydantic request and response schemas for B3IQ Launch Director."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator

KNOWN_BRAND_CAPITALIZATION: dict[str, str] = {
    "b3iq": "B3IQ",
    "b3os": "B3OS",
    "b3": "B3",
    "duckdb": "DuckDB",
    "openai": "OpenAI",
    "fastapi": "FastAPI",
    "github": "GitHub",
    "gitlab": "GitLab",
    "graphql": "GraphQL",
    "postgresql": "PostgreSQL",
    "postgres": "Postgres",
    "sqlite": "SQLite",
    "typescript": "TypeScript",
    "javascript": "JavaScript",
    "cloudflare": "Cloudflare",
    "youtube": "YouTube",
    "linkedin": "LinkedIn",
    "nextjs": "Next.js",
    "nodejs": "Node.js",
    "macos": "macOS",
    "ios": "iOS",
}

EXACT_TECH_ACRONYMS = frozenset(
    {
        "IQ", "AI", "API", "DB", "OS", "UI", "ML", "LLM", "SQL", "CLI", "SDK",
        "HQ", "UX", "GPU", "CPU", "DNS", "HTTP", "HTTPS", "JSON", "YAML", "SSH",
        "B3IQ", "B3OS", "HTML", "CSS", "XML", "CSV", "SVG", "PDF", "MP4", "GIF",
        "PNG", "MCP", "RAG", "IDE", "ORM", "RPC", "SSE", "AWS", "GCP", "CDN",
        "VPC", "IAM", "JWT", "TLS", "SSL", "TCP", "UDP", "URL", "URI", "WASM",
        "GRPC", "IO", "CI", "CD", "QA", "VM", "IP", "PR", "TOML",
    }
)

COMPOUND_SUFFIX_ACRONYMS: tuple[str, ...] = (
    "HTTPS", "HTTP", "JSON", "YAML", "WASM", "GRPC", "HTML", "TOML",
    "API", "LLM", "SQL", "CLI", "SDK", "GPU", "CPU", "DNS", "SSH", "MCP",
    "CDN", "RPC", "ORM", "IDE", "RAG",
    "IQ", "AI", "DB", "OS", "UI", "ML", "HQ", "UX",
)

COMPOUND_SUFFIX_EXCLUSIONS = frozenset(
    {
        "chaos", "cosmos", "demos", "repos", "videos", "logos", "photos", "macros",
        "kudos", "ethos", "pathos", "todos", "zeros", "autos", "micros", "sonos",
        "axios", "chronos", "helios", "minos", "studios", "audios", "radios",
        "chai", "bonsai", "samurai", "shanghai", "dubai", "hawaii", "kauai", "maui", "thai",
        "linux", "flux", "redux", "crux", "tmux", "influx", "ennui",
    }
)


def _format_brand_token(token: str) -> str:
    clean = token.strip()
    if not clean:
        return ""
    lower = clean.lower()
    if lower in KNOWN_BRAND_CAPITALIZATION:
        return KNOWN_BRAND_CAPITALIZATION[lower]
    upper = clean.upper()
    if upper in EXACT_TECH_ACRONYMS:
        return upper
    if any(c.isupper() for c in clean) and any(c.islower() for c in clean):
        return clean
    if lower not in COMPOUND_SUFFIX_EXCLUSIONS:
        for suffix in COMPOUND_SUFFIX_ACRONYMS:
            suf_lower = suffix.lower()
            if lower.endswith(suf_lower) and len(lower) > len(suf_lower) + 1:
                prefix = lower[: -len(suf_lower)]
                if any(ch.isalpha() for ch in prefix):
                    prefix_fmt = KNOWN_BRAND_CAPITALIZATION.get(prefix)
                    if not prefix_fmt:
                        prefix_upper = prefix.upper()
                        prefix_fmt = (
                            prefix_upper
                            if prefix_upper in EXACT_TECH_ACRONYMS
                            else (prefix[0].upper() + prefix[1:])
                        )
                    return f"{prefix_fmt}{suffix}"
    return lower[0].upper() + lower[1:]


def format_brand_stem(stem: str) -> str:
    """Format a hostname stem into a clean product name while preserving tech acronyms."""
    parts = [p for p in re.split(r"[-_\s]+", (stem or "").strip()) if p]
    if not parts:
        return "Product"
    return " ".join(_format_brand_token(p) for p in parts)[:80]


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
