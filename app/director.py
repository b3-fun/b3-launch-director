"""End-to-end Launch Director orchestration pipeline, SSE event hub, and copy hygiene auditor."""

from __future__ import annotations

import asyncio
import json
import re
import sqlite3
import time
from typing import Any
from urllib.parse import urlparse

from app.b3iq_client import B3IQAPIError, B3IQClient, sanitize_video_beats
from app.config import Settings
from app.db import KitStore, utc_now_iso
from app.models import format_brand_stem
from app.og_card import build_og_svg_from_kit

TERMINAL_VIDEO_STATUSES = frozenset({"succeeded", "failed", "canceled", "cancelled"})

BANNED_CLICHES = (
    "excited to announce",
    "thrilled to announce",
    "game-changer",
    "game changer",
    "revolutionize",
    "revolutionizing",
    "seamless",
    "seamlessly",
    "delve",
    "supercharge",
    "next-level",
    "next level",
    "unlock the power",
    "in today's fast-paced",
    "thread 🧵",
    "a thread 🧵",
    "1/🧵",
    "here's what i learned",
    "agree?",
    "cutting-edge",
    "best-in-class",
    "leverage the power",
)

PLAN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "product_name",
        "tagline",
        "category",
        "hn_query",
        "show_hn_query",
        "demo_goal",
        "key_claims",
    ],
    "properties": {
        "product_name": {"type": "string"},
        "tagline": {"type": "string"},
        "category": {"type": "string"},
        "hn_query": {"type": "string"},
        "show_hn_query": {"type": "string"},
        "demo_goal": {"type": "string"},
        "key_claims": {
            "type": "array",
            "maxItems": 6,
            "items": {"type": "string"},
        },
    },
}

SYNTHESIS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "product_summary",
        "positioning_angle",
        "show_hn",
        "x_thread",
        "social_blurbs",
        "competitor_matrix",
        "launch_checklist",
        "og_card",
    ],
    "properties": {
        "product_summary": {"type": "string"},
        "positioning_angle": {"type": "string"},
        "show_hn": {
            "type": "object",
            "additionalProperties": False,
            "required": ["title", "body", "first_comment_tips"],
            "properties": {
                "title": {"type": "string"},
                "body": {"type": "string"},
                "first_comment_tips": {
                    "type": "array",
                    "minItems": 2,
                    "maxItems": 5,
                    "items": {"type": "string"},
                },
            },
        },
        "x_thread": {
            "type": "array",
            "minItems": 4,
            "maxItems": 8,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["index", "text", "media_hint"],
                "properties": {
                    "index": {"type": "integer"},
                    "text": {"type": "string"},
                    "media_hint": {"type": "string"},
                },
            },
        },
        "social_blurbs": {
            "type": "object",
            "additionalProperties": False,
            "required": [
                "product_hunt_tagline",
                "product_hunt_maker_comment",
                "linkedin_post",
                "changelog_blurb",
            ],
            "properties": {
                "product_hunt_tagline": {"type": "string"},
                "product_hunt_maker_comment": {"type": "string"},
                "linkedin_post": {"type": "string"},
                "changelog_blurb": {"type": "string"},
            },
        },
        "competitor_matrix": {
            "type": "array",
            "minItems": 2,
            "maxItems": 6,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "competitor",
                    "hn_signal",
                    "strength",
                    "gap_or_pain",
                    "our_edge",
                    "hn_url",
                ],
                "properties": {
                    "competitor": {"type": "string"},
                    "hn_signal": {"type": "string"},
                    "strength": {"type": "string"},
                    "gap_or_pain": {"type": "string"},
                    "our_edge": {"type": "string"},
                    "hn_url": {"type": "string"},
                },
            },
        },
        "launch_checklist": {
            "type": "array",
            "minItems": 5,
            "maxItems": 10,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["id", "phase", "task", "detail", "done"],
                "properties": {
                    "id": {"type": "string"},
                    "phase": {"type": "string"},
                    "task": {"type": "string"},
                    "detail": {"type": "string"},
                    "done": {"type": "boolean"},
                },
            },
        },
        "og_card": {
            "type": "object",
            "additionalProperties": False,
            "required": ["eyebrow", "headline", "subline", "metrics"],
            "properties": {
                "eyebrow": {"type": "string"},
                "headline": {"type": "string"},
                "subline": {"type": "string"},
                "metrics": {
                    "type": "array",
                    "minItems": 2,
                    "maxItems": 3,
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["label", "value"],
                        "properties": {
                            "label": {"type": "string"},
                            "value": {"type": "string"},
                        },
                    },
                },
            },
        },
    },
}


HN_STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "your", "from", "into", "that", "this", "have",
        "build", "built", "building", "make", "made", "fast", "faster", "modern",
        "simple", "best", "more", "most", "just", "only", "every", "all", "our",
        "you", "are", "can", "will", "how", "why", "what", "when", "where", "who",
        "zero", "free", "open", "live", "try", "get", "use", "using", "used", "one",
        "two", "new", "now", "here", "there", "about", "docs", "pricing", "home",
        "start", "started", "quickstart", "overview", "features", "feature", "product",
        "platform", "tool", "tools", "software", "solution", "solutions", "service",
        "services", "system", "systems", "app", "apps", "web", "site", "page", "http",
        "https", "www", "com", "org", "dev", "io", "net", "example", "test",
        "without", "through", "across", "within", "under", "over", "single", "minute",
        "seconds", "minutes", "hours", "team", "teams", "users", "user", "developer",
        "developers", "engineering", "engineers", "ready", "production", "scale",
    }
)

TECH_SIGNAL_KEYWORDS = frozenset(
    {
        "agent", "agents", "sandbox", "sandboxes", "inference", "llm", "postgres",
        "postgresql", "sqlite", "mysql", "database", "databases", "docker", "kubernetes",
        "k8s", "serverless", "deploy", "deployment", "edge", "cloudflare", "workers",
        "api", "cli", "sdk", "browser", "browsers", "render", "rendering", "video",
        "screenshot", "screenshots", "analytics", "monitoring", "observability",
        "logging", "metrics", "tracing", "auth", "authentication", "oauth", "workflow",
        "workflows", "automation", "vector", "embeddings", "search", "proxy", "gateway",
        "compiler", "runtime", "framework", "typescript", "javascript", "rust", "python",
        "golang", "sql", "graphql", "grpc", "websocket", "cron", "queue", "streaming",
        "kafka", "redis", "cache", "caching", "cloud", "infrastructure", "hosting",
        "containers", "microvm", "firecracker", "wasm", "webassembly", "gpu", "mcp",
        "rag", "scraping", "crawler", "playwright", "puppeteer", "testing", "evals",
        "ci", "cd", "git", "github", "diff", "branching", "migrations", "backup", "sync",
        "email", "payments", "billing", "cms", "crm", "editor", "ide", "markdown",
        "openapi", "swagger", "mock", "security", "iam", "secrets", "vault", "vpn",
        "wireguard", "mesh", "dns", "cdn", "storage", "object", "s3", "ai", "ml",
    }
)


def _extract_site_name(meta: dict[str, Any]) -> str | None:
    for key in ("og:site_name", "ogSiteName", "site_name", "siteName"):
        val = meta.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return None


def _extract_page_title(meta: dict[str, Any]) -> str | None:
    for key in ("title", "og:title", "ogTitle"):
        val = meta.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return None


def infer_product_name(
    url: str,
    override: str | None = None,
    title: str | None = None,
    site_name: str | None = None,
) -> str:
    if override and override.strip():
        return override.strip()[:100]
    parsed = urlparse(url)
    host = (parsed.netloc or "").removeprefix("www.").lower()
    path_parts = [p for p in parsed.path.split("/") if p]
    if host in {"github.com", "gitlab.com"} and len(path_parts) >= 2:
        return path_parts[1][:80]
    stem = host.split(".")[0] if host else "product"
    if site_name:
        clean_site = " ".join(site_name.split()).strip()
        if 2 <= len(clean_site) <= 48:
            return clean_site
    if title:
        segments = [
            seg.strip()
            for seg in re.split(r"\s+[—–|\-]\s+|\s*[:|—–]\s+", title.strip())
            if seg.strip()
        ]
        norm_stem = re.sub(r"[^a-z0-9]", "", stem.lower())
        if norm_stem:
            for seg in segments:
                if 2 <= len(seg) <= 48 and re.sub(r"[^a-z0-9]", "", seg.lower()) == norm_stem:
                    return seg
        if segments and 2 <= len(segments[0]) <= 48:
            return segments[0]
    return format_brand_stem(stem)


def build_hn_fallback_queries(
    *,
    url: str,
    product_name: str,
    category: str | None = None,
    tagline: str | None = None,
    headings: list[str] | None = None,
    description: str | None = None,
    markdown: str = "",
) -> list[str]:
    """Extract broader category keywords for Algolia HN fallback when brand queries return 0 hits."""
    host = (urlparse(url).netloc or "").removeprefix("www.").lower()
    stem = host.split(".")[0] if host else ""
    brand_tokens = {
        tok
        for tok in re.findall(r"[a-z0-9]+", f"{product_name} {stem} {host}".lower())
        if tok
    }

    scores: dict[str, int] = {}

    def _score_text(text: str, weight: int) -> None:
        for tok in re.findall(r"[a-z0-9]{2,}", (text or "").lower()):
            if tok in brand_tokens or tok in HN_STOPWORDS or tok.isdigit():
                continue
            bonus = 5 if tok in TECH_SIGNAL_KEYWORDS else 0
            scores[tok] = scores.get(tok, 0) + weight + bonus

    if category and category.strip().lower() not in {"software tool", "software", "tool"}:
        _score_text(category, 6)
    if description:
        _score_text(description, 4)
    if tagline:
        _score_text(tagline, 3)
    for h in (headings or [])[:6]:
        _score_text(h, 4)
    _score_text((markdown or "")[:3000], 1)

    ranked_words = [
        word
        for word, _ in sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    ]

    candidates: list[str] = []

    def _add(q: str) -> None:
        cleaned = " ".join(q.split()).strip()
        if not cleaned:
            return
        if cleaned.lower() not in {c.lower() for c in candidates}:
            candidates.append(cleaned[:120])

    # 1. Non-brand 2-word phrase from category
    if category:
        cat_words = [
            w
            for w in re.findall(r"[a-z0-9]{2,}", category.lower())
            if w not in brand_tokens and w not in HN_STOPWORDS
        ]
        if len(cat_words) >= 2:
            _add(" ".join(cat_words[:2]))
        elif len(cat_words) == 1:
            _add(cat_words[0])

    # 2. Top 2-word keyword combinations from scraped page
    if len(ranked_words) >= 2:
        _add(f"{ranked_words[0]} {ranked_words[1]}")
    if len(ranked_words) >= 3:
        _add(f"{ranked_words[0]} {ranked_words[2]}")
    if len(ranked_words) >= 4:
        _add(f"{ranked_words[1]} {ranked_words[2]}")

    # 3. Single broad high-signal keywords
    for w in ranked_words[:3]:
        _add(w)

    # 4. Final guaranteed-broad fallback if page was extremely sparse
    _add("developer tools")
    return candidates


def build_video_beats(
    *,
    url: str,
    product_name: str,
    demo_goal: str,
    headings: list[str],
    key_claims: list[str],
) -> list[dict[str, Any]]:
    """Build B3OS OpenAPI VideoCreateRequest beats tailored to the product."""
    host = (urlparse(url).netloc or url).removeprefix("www.")
    hero_say = (
        f"Open {product_name} at {host} and frame the headline: {headings[0]}."
        if headings
        else f"Open {product_name} at {host} and frame the hero value proposition."
    )
    claim_1 = key_claims[0] if len(key_claims) >= 1 else (headings[1] if len(headings) >= 2 else demo_goal)
    claim_2 = key_claims[1] if len(key_claims) >= 2 else (headings[2] if len(headings) >= 3 else demo_goal)
    claim_3 = (
        key_claims[2]
        if len(key_claims) >= 3
        else (headings[3] if len(headings) >= 4 else f"Review docs, pricing, and getting started for {product_name}.")
    )
    raw_beats = [
        {
            "title": f"{product_name} — Hero & Value Prop"[:200],
            "say": hero_say[:2000],
            "do": [{"kind": "wait", "ms": 800}],
            "hold_ms": 1400,
        },
        {
            "title": (headings[1] if len(headings) >= 2 else "Core Capabilities")[:200],
            "say": str(claim_1)[:2000],
            "do": [
                {"kind": "scroll", "by": {"x": 0, "y": 480}, "duration_ms": 600},
                {"kind": "wait", "ms": 600},
            ],
            "hold_ms": 1400,
        },
        {
            "title": (headings[2] if len(headings) >= 3 else "Architecture & Workflow")[:200],
            "say": str(claim_2)[:2000],
            "do": [
                {"kind": "scroll", "by": {"x": 0, "y": 540}, "duration_ms": 650},
                {"kind": "wait", "ms": 600},
            ],
            "hold_ms": 1400,
        },
        {
            "title": (headings[3] if len(headings) >= 4 else "Pricing, Docs & Next Steps")[:200],
            "say": str(claim_3)[:2000],
            "do": [
                {"kind": "scroll", "by": {"x": 0, "y": 500}, "duration_ms": 650},
                {"kind": "wait", "ms": 600},
            ],
            "hold_ms": 1500,
        },
    ]
    return sanitize_video_beats(raw_beats)


def extract_headings(markdown: str, limit: int = 8) -> list[str]:
    headings: list[str] = []
    for line in (markdown or "").splitlines():
        m = re.match(r"^#{1,3}\s+(.+)$", line.strip())
        if m:
            text = re.sub(r"[`*_]", "", m.group(1)).strip()
            if text and text not in headings:
                headings.append(text[:100])
        if len(headings) >= limit:
            break
    return headings


def build_default_demo_goal(url: str, product_name: str, headings: list[str], links: list[str]) -> str:
    host = (urlparse(url).netloc or url).removeprefix("www.")
    interesting = []
    for link in links:
        lower = str(link).lower()
        for keyword in ("docs", "pricing", "demo", "playground", "examples", "features"):
            if f"/{keyword}" in lower or f"#{keyword}" in lower:
                if keyword not in interesting:
                    interesting.append(keyword)
    section_hint = ""
    if interesting:
        section_hint = f" Highlight {', '.join(interesting[:3])} sections."
    elif len(headings) >= 2:
        section_hint = f" Pause on '{headings[1][:48]}'."
    goal = (
        f"Open {product_name} at {host}, frame the hero headline and primary CTA cleanly, "
        f"scroll at a steady pace through the core workflow and architecture details.{section_hint}"
    )
    return goal[:460]


def _artifact_filename(kind: str, content_type: str) -> str:
    ct = (content_type or "").lower()
    if kind == "mp4" or "mp4" in ct:
        return "video.mp4"
    if kind == "gif" or "gif" in ct:
        return "video.gif"
    if kind == "poster":
        return "poster.svg" if "svg" in ct else "poster.png"
    if "svg" in ct:
        return "capture.svg"
    if "webp" in ct:
        return "capture.webp"
    if "jpeg" in ct or "jpg" in ct:
        return "capture.jpg"
    return "capture.png"


def _normalize_artifact(art: dict[str, Any]) -> dict[str, Any]:
    art_id = str(art.get("id") or "")
    kind = str(art.get("kind") or "image")
    content_type = str(art.get("content_type") or "application/octet-stream")
    direct_url = str(art.get("url") or "")
    filename = _artifact_filename(kind, content_type)
    proxy_url = f"./api/artifacts/{art_id}/{filename}" if art_id else None
    # Use proxy_url so Render assets auto-refresh via 307 after 24h expiry; keep inline data: URIs for DEMO_MODE.
    if direct_url.startswith("data:"):
        display_url = direct_url
    else:
        display_url = proxy_url or direct_url or None
    return {
        "id": art_id,
        "kind": kind,
        "content_type": content_type,
        "width": art.get("width"),
        "height": art.get("height"),
        "bytes": art.get("bytes"),
        "duration_ms": art.get("duration_ms"),
        "url_expires_at": art.get("url_expires_at"),
        "expires_at": art.get("expires_at"),
        "url": display_url,
        "proxy_url": proxy_url,
        "direct_url": direct_url or None,
    }


def _dedupe_hn_stories(buckets: list[list[dict[str, Any]]], limit: int = 12) -> list[dict[str, Any]]:
    seen: set[str] = set()
    merged: list[dict[str, Any]] = []
    for bucket in buckets:
        for item in bucket:
            if not isinstance(item, dict):
                continue
            sid = str(item.get("id") or "")
            title = str(item.get("title") or "").strip()
            if not title or (sid and sid in seen):
                continue
            if sid:
                seen.add(sid)
            hn_url = str(item.get("hn_url") or (f"https://news.ycombinator.com/item?id={sid}" if sid else ""))
            merged.append(
                {
                    "id": sid,
                    "title": title,
                    "url": item.get("url"),
                    "hn_url": hn_url,
                    "author": item.get("author"),
                    "points": int(item.get("points") or 0),
                    "comments": int(item.get("comments") or 0),
                    "created_at": item.get("created_at"),
                }
            )
    merged.sort(key=lambda s: (s["points"] * 2 + s["comments"]), reverse=True)
    return merged[:limit]


def _clamp_sentence(text: str, limit: int) -> str:
    clean = " ".join((text or "").split())
    if len(clean) <= limit:
        return clean
    cut = clean[: max(1, limit - 1)].rsplit(" ", 1)[0]
    if len(cut) < limit // 2:
        cut = clean[: max(1, limit - 1)]
    return cut.rstrip(" ,;:-") + "…"


def normalize_synthesized_kit(raw: dict[str, Any], product_name: str, hn_stories: list[dict[str, Any]]) -> dict[str, Any]:
    """Enforce strict platform bounds (Show HN <= 80, X <= 280, PH <= 60) and consistent structure."""
    show_hn_in = raw.get("show_hn") if isinstance(raw.get("show_hn"), dict) else {}
    raw_title = " ".join(str(show_hn_in.get("title") or f"Show HN: {product_name}").split())
    if not raw_title.lower().startswith("show hn:"):
        raw_title = f"Show HN: {raw_title}"
    else:
        raw_title = "Show HN:" + raw_title[8:]
    show_hn_title = _clamp_sentence(raw_title, 80)
    show_hn_body = str(show_hn_in.get("body") or "").strip()
    tips = [
        str(t).strip()
        for t in (show_hn_in.get("first_comment_tips") or [])
        if str(t).strip()
    ]
    if len(tips) < 2:
        tips.extend(
            [
                "Explain one concrete technical tradeoff in your first comment.",
                "Respond with direct benchmarks or source links when asked about alternatives.",
            ]
        )

    raw_posts = raw.get("x_thread") if isinstance(raw.get("x_thread"), list) else []
    x_thread: list[dict[str, Any]] = []
    for idx, p in enumerate(raw_posts[:8], start=1):
        if not isinstance(p, dict):
            continue
        txt = _clamp_sentence(str(p.get("text") or ""), 280)
        if not txt:
            continue
        x_thread.append(
            {
                "index": idx,
                "text": txt,
                "char_count": len(txt),
                "media_hint": str(p.get("media_hint") or "").strip(),
            }
        )
    while len(x_thread) < 4:
        idx = len(x_thread) + 1
        fallback_txt = _clamp_sentence(f"{product_name}: concrete workflow update {idx}.", 280)
        x_thread.append({"index": idx, "text": fallback_txt, "char_count": len(fallback_txt), "media_hint": ""})

    social_in = raw.get("social_blurbs") if isinstance(raw.get("social_blurbs"), dict) else {}
    social = {
        "product_hunt_tagline": _clamp_sentence(
            str(social_in.get("product_hunt_tagline") or f"{product_name} launch toolkit"), 60
        ),
        "product_hunt_maker_comment": str(social_in.get("product_hunt_maker_comment") or show_hn_body[:400]).strip(),
        "linkedin_post": str(social_in.get("linkedin_post") or show_hn_body[:500]).strip(),
        "changelog_blurb": str(social_in.get("changelog_blurb") or raw.get("product_summary") or "").strip(),
    }

    hn_urls = [str(s.get("hn_url") or "") for s in hn_stories if s.get("hn_url")]
    raw_matrix = raw.get("competitor_matrix") if isinstance(raw.get("competitor_matrix"), list) else []
    matrix: list[dict[str, Any]] = []
    for i, row in enumerate(raw_matrix[:6]):
        if not isinstance(row, dict):
            continue
        row_url = str(row.get("hn_url") or "").strip()
        if not row_url and i < len(hn_urls):
            row_url = hn_urls[i]
        matrix.append(
            {
                "competitor": str(row.get("competitor") or f"Alternative {i + 1}").strip(),
                "hn_signal": str(row.get("hn_signal") or "Hacker News community thread").strip(),
                "strength": str(row.get("strength") or "Established ecosystem").strip(),
                "gap_or_pain": str(row.get("gap_or_pain") or "Complex setup reported in HN threads").strip(),
                "our_edge": str(row.get("our_edge") or f"{product_name} simplifies setup").strip(),
                "hn_url": row_url,
            }
        )
    if len(matrix) < 2:
        for i in range(len(matrix), 2):
            story = hn_stories[i] if i < len(hn_stories) else {}
            matrix.append(
                {
                    "competitor": f"Incumbent workflow {i + 1}",
                    "hn_signal": str(story.get("title") or "HN category discussion"),
                    "strength": "Widely understood manual process.",
                    "gap_or_pain": "High glue-code overhead and slow onboarding.",
                    "our_edge": f"{product_name} removes manual setup steps.",
                    "hn_url": str(story.get("hn_url") or ""),
                }
            )

    raw_checklist = raw.get("launch_checklist") if isinstance(raw.get("launch_checklist"), list) else []
    checklist: list[dict[str, Any]] = []
    for i, item in enumerate(raw_checklist[:10], start=1):
        if not isinstance(item, dict):
            continue
        task = str(item.get("task") or "").strip()
        if not task:
            continue
        checklist.append(
            {
                "id": str(item.get("id") or f"chk-{i}").strip(),
                "phase": str(item.get("phase") or "Launch").strip(),
                "task": task,
                "detail": str(item.get("detail") or "").strip(),
                "done": bool(item.get("done", False)),
            }
        )
    if len(checklist) < 5:
        defaults = [
            ("chk-1", "Pre-Launch", "Check live URL without auth gate", "Ensure visitors see the product immediately."),
            ("chk-2", "Pre-Launch", "Verify demo MP4 playback", "Watch the Render MP4 start-to-finish on desktop and mobile."),
            ("chk-3", "Pre-Launch", "Test OG card unfurl", "Confirm 1200x630 social preview loads cleanly."),
            ("chk-4", "Launch", "Submit Show HN and post maker comment", "Post technical context within 60 seconds."),
            ("chk-5", "Post-Launch", "Log top HN objections", "Turn repeated questions into docs and changelog items."),
        ]
        existing_ids = {c["id"] for c in checklist}
        for cid, phase, task, detail in defaults:
            if len(checklist) >= 5:
                break
            if cid not in existing_ids:
                checklist.append({"id": cid, "phase": phase, "task": task, "detail": detail, "done": False})

    og_in = raw.get("og_card") if isinstance(raw.get("og_card"), dict) else {}
    og_metrics = []
    for m in (og_in.get("metrics") or [])[:3]:
        if isinstance(m, dict) and (m.get("label") or m.get("value")):
            og_metrics.append({"label": str(m.get("label") or "")[:22], "value": str(m.get("value") or "")[:24]})
    og_card = {
        "eyebrow": str(og_in.get("eyebrow") or "SHOW HN LAUNCH KIT").strip()[:44],
        "headline": str(og_in.get("headline") or show_hn_title.removeprefix("Show HN:").strip()).strip()[:96],
        "subline": str(og_in.get("subline") or raw.get("positioning_angle") or "").strip()[:140],
        "metrics": og_metrics,
    }

    return {
        "product_summary": str(raw.get("product_summary") or "").strip(),
        "positioning_angle": str(raw.get("positioning_angle") or "").strip(),
        "show_hn": {
            "title": show_hn_title,
            "char_count": len(show_hn_title),
            "body": show_hn_body,
            "first_comment_tips": tips[:5],
        },
        "x_thread": x_thread,
        "social_blurbs": social,
        "competitor_matrix": matrix,
        "launch_checklist": checklist,
        "og_card": og_card,
    }


def audit_copy_hygiene(
    kit: dict[str, Any],
    *,
    hn_story_count: int = 0,
    has_video: bool = False,
    has_screenshots: bool = False,
) -> dict[str, Any]:
    """Deterministic copy hygiene and launch-readiness audit."""
    show_hn = kit.get("show_hn") or {}
    title = str(show_hn.get("title") or "")
    show_hn_ok = title.startswith("Show HN:") and 12 <= len(title) <= 80

    x_posts = kit.get("x_thread") or []
    max_x_len = max((len(str(p.get("text") or "")) for p in x_posts), default=0)
    x_ok = len(x_posts) >= 4 and max_x_len <= 280

    social = kit.get("social_blurbs") or {}
    ph_tagline = str(social.get("product_hunt_tagline") or "")
    ph_ok = 6 <= len(ph_tagline) <= 60

    corpus_parts = [
        title,
        str(show_hn.get("body") or ""),
        *(str(p.get("text") or "") for p in x_posts),
        ph_tagline,
        str(social.get("product_hunt_maker_comment") or ""),
        str(social.get("linkedin_post") or ""),
        str(social.get("changelog_blurb") or ""),
    ]
    corpus_lower = "\n".join(corpus_parts).lower()
    cliche_hits = [phrase for phrase in BANNED_CLICHES if phrase in corpus_lower]

    matrix = kit.get("competitor_matrix") or []
    grounded_hn_links = sum(1 for row in matrix if str(row.get("hn_url") or "").startswith("http"))

    score = 100
    if not show_hn_ok:
        score -= 18
    if not x_ok:
        score -= 18
    if not ph_ok:
        score -= 8
    score -= min(30, len(cliche_hits) * 10)
    if hn_story_count > 0 and grounded_hn_links == 0:
        score -= 12

    return {
        "score": max(0, min(100, score)),
        "show_hn_within_limit": show_hn_ok,
        "show_hn_chars": len(title),
        "x_posts_within_limit": x_ok,
        "x_max_chars": max_x_len,
        "ph_tagline_within_limit": ph_ok,
        "ph_tagline_chars": len(ph_tagline),
        "cliche_hits": cliche_hits,
        "grounded_hn_links": grounded_hn_links,
        "hn_threads_analyzed": hn_story_count,
        "media_video_ready": has_video,
        "media_screenshots_ready": has_screenshots,
    }


class EventHub:
    """In-memory pub/sub fan-out for live SSE subscribers backed by SQLite replay."""

    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = {}

    def subscribe(self, kit_id: str) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=256)
        self._subscribers.setdefault(kit_id, set()).add(q)
        return q

    def unsubscribe(self, kit_id: str, q: asyncio.Queue[dict[str, Any]]) -> None:
        subs = self._subscribers.get(kit_id)
        if not subs:
            return
        subs.discard(q)
        if not subs:
            self._subscribers.pop(kit_id, None)

    def publish(self, kit_id: str, event: dict[str, Any]) -> None:
        for q in list(self._subscribers.get(kit_id, ())):
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                pass


class LaunchDirector:
    """Orchestrates live scraping, HN competitive recon, Render media capture, and copy synthesis."""

    def __init__(self, settings: Settings, store: KitStore, client: B3IQClient) -> None:
        self.settings = settings
        self.store = store
        self.client = client
        self.hub = EventHub()
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._screenshot_sem = client._screenshot_sem

    def _emit(
        self,
        kit_id: str,
        *,
        event_type: str,
        stage: str,
        payload: dict[str, Any],
    ) -> dict[str, Any] | None:
        try:
            ev = self.store.append_event(kit_id, event_type=event_type, stage=stage, payload=payload)
        except sqlite3.IntegrityError:
            # Kit row was deleted while a background stage was still finishing.
            return None
        self.hub.publish(kit_id, ev)
        return ev

    def start_run(
        self,
        *,
        url: str,
        product_name: str | None = None,
        audience: str | None = None,
        demo_goal: str | None = None,
        record_video: bool = True,
    ) -> dict[str, Any]:
        initial_name = infer_product_name(url, override=product_name)
        kit = self.store.create_kit(
            url=url,
            product_name=initial_name,
            audience=audience,
            demo_goal=demo_goal,
            record_video=record_video,
            demo_mode=self.settings.demo_mode,
        )
        kit_id = kit["id"]
        self._emit(
            kit_id,
            event_type="kit.queued",
            stage="queued",
            payload={
                "status": "queued",
                "progress_pct": 5,
                "message": f"Queued launch kit for {url}",
                "demo_mode": self.settings.demo_mode,
            },
        )
        task = asyncio.create_task(
            self._run_pipeline(
                kit_id=kit_id,
                url=url,
                product_name_override=product_name,
                audience=audience,
                demo_goal_override=demo_goal,
                record_video=record_video,
            ),
            name=f"launch-kit-{kit_id}",
        )
        self._tasks[kit_id] = task
        task.add_done_callback(lambda _t: self._tasks.pop(kit_id, None))
        return kit

    async def cancel_run(self, kit_id: str) -> bool:
        """Cancel and await any active background task for a kit (e.g. before DELETE)."""
        task = self._tasks.pop(kit_id, None)
        if task is None:
            return False
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        return True

    async def shutdown(self) -> None:
        tasks = list(self._tasks.values())
        for t in tasks:
            t.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._tasks.clear()

    async def _plan_research(
        self,
        *,
        url: str,
        product_name: str,
        audience: str | None,
        demo_goal_override: str | None,
        scrape_markdown: str,
        headings: list[str],
        links: list[str],
        description: str | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any] | None]:
        default_goal = demo_goal_override or build_default_demo_goal(url, product_name, headings, links)
        fallback_queries = build_hn_fallback_queries(
            url=url,
            product_name=product_name,
            headings=headings,
            description=description,
            markdown=scrape_markdown,
        )
        default_plan = {
            "product_name": product_name,
            "tagline": headings[0] if headings else product_name,
            "category": "software tool",
            "hn_query": fallback_queries[0] if fallback_queries else product_name,
            "show_hn_query": fallback_queries[1] if len(fallback_queries) > 1 else (fallback_queries[0] if fallback_queries else product_name),
            "demo_goal": default_goal,
            "key_claims": headings[:5],
        }
        system_prompt = (
            "You plan launch research and a browser demo video goal from a scraped product page. "
            "Return strict JSON matching the schema. Keep HN search queries short (2-3 broad category words, "
            "NOT the new product's own brand name or domain) so Algolia HN AND-search returns relevant "
            "competitor and Show HN threads. Keep demo_goal one concrete sentence under 360 chars."
        )
        user_prompt = (
            f"Target URL: {url}\n"
            f"Product Name: {product_name}\n"
            f"Target Audience: {audience or 'Developers and technical buyers'}\n"
            f"Headings: {json.dumps(headings)}\n"
            f"Discovered Links: {json.dumps(links[:15])}\n\n"
            f"Scraped Markdown Excerpt:\n{scrape_markdown[:2800]}"
        )
        try:
            planned, meta, elapsed_ms = await self.client.chat_json(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                schema_name="launch_research_plan",
                json_schema=PLAN_SCHEMA,
                stage="plan",
                temperature=0.2,
                max_tokens=450,
            )
            plan = {
                "product_name": str(planned.get("product_name") or product_name).strip()[:100],
                "tagline": str(planned.get("tagline") or default_plan["tagline"]).strip()[:160],
                "category": str(planned.get("category") or default_plan["category"]).strip()[:80],
                "hn_query": str(planned.get("hn_query") or default_plan["hn_query"]).strip()[:120],
                "show_hn_query": str(planned.get("show_hn_query") or default_plan["show_hn_query"]).strip()[:120],
                "demo_goal": (demo_goal_override or str(planned.get("demo_goal") or default_goal)).strip()[:480],
                "key_claims": [
                    str(c).strip() for c in (planned.get("key_claims") or []) if str(c).strip()
                ][:6],
            }
            trace_entry = {
                "stage": "plan",
                "endpoint": "POST /v1/infer/chat/completions",
                "status": "ok",
                "duration_ms": elapsed_ms,
                "model": meta.get("model"),
                "detail": f"Planned HN query '{plan['hn_query']}' and Render goal",
            }
            return plan, trace_entry
        except B3IQAPIError as exc:
            # Propagate hard auth / connectivity failures; fall back only on invalid JSON / 400
            if exc.status_code in {401, 403, 502, 503, 504}:
                raise
            trace_entry = {
                "stage": "plan",
                "endpoint": "POST /v1/infer/chat/completions",
                "status": "fallback",
                "duration_ms": 0.0,
                "detail": f"Deterministic planning fallback ({exc.code})",
            }
            return default_plan, trace_entry

    async def _synthesize_launch_kit(
        self,
        *,
        url: str,
        product_name: str,
        audience: str | None,
        demo_goal: str,
        scrape_markdown: str,
        scrape_meta: dict[str, Any],
        hn_stories: list[dict[str, Any]],
        key_claims: list[str],
    ) -> tuple[dict[str, Any], dict[str, Any], float]:
        system_prompt = (
            "You are a technical launch editor and product strategist writing launch copy for engineers. "
            "Write crisp, concrete, human prose with zero AI hype. "
            "Never use phrases like 'excited to announce', 'game-changer', 'seamless', 'revolutionize', "
            "'delve', 'supercharge', 'unlock the power', 'Thread 🧵', or one-word LinkedIn staircases. "
            "Ground every product claim in the scraped page content. Never invent benchmarks, customers, or pricing. "
            "Strict hard limits: show_hn.title MUST start with 'Show HN:' and be <= 80 characters; "
            "every x_thread post MUST be <= 280 characters; product_hunt_tagline MUST be <= 60 characters. "
            "Anchor competitor_matrix rows to the provided Hacker News stories and copy their real hn_url verbatim."
        )
        hn_context = [
            {
                "title": s.get("title"),
                "points": s.get("points"),
                "comments": s.get("comments"),
                "hn_url": s.get("hn_url"),
                "url": s.get("url"),
            }
            for s in hn_stories[:10]
        ]
        user_prompt = (
            f"Target URL: {url}\n"
            f"Product Name: {product_name}\n"
            f"Target Audience: {audience or 'Developers, founders, and technical teams'}\n"
            f"Demo Video Goal: {demo_goal}\n"
            f"Page Metadata: {json.dumps(scrape_meta, ensure_ascii=False)}\n"
            f"Key Extracted Claims: {json.dumps(key_claims, ensure_ascii=False)}\n\n"
            f"Scraped Product Content (Markdown):\n{scrape_markdown[:5200]}\n\n"
            f"Real Hacker News Competitive & Launch Threads:\n{json.dumps(hn_context, indent=2, ensure_ascii=False)}\n\n"
            "Return strict JSON matching the schema with: product_summary, positioning_angle, show_hn "
            "(title <= 80 chars starting with 'Show HN:', first-person maker body, 3 first_comment_tips), "
            "x_thread (5 to 6 posts, each <= 280 chars, concrete media_hint), social_blurbs, "
            "competitor_matrix (3 to 5 rows grounded in the HN threads above with real hn_url), "
            "launch_checklist (6 to 8 concrete items with done=false), and og_card."
        )
        raw, meta, elapsed_ms = await self.client.chat_json(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            schema_name="launch_kit_bundle",
            json_schema=SYNTHESIS_SCHEMA,
            stage="synthesize",
            temperature=0.3,
            max_tokens=3000,
        )
        normalized = normalize_synthesized_kit(raw, product_name, hn_stories)
        return normalized, meta, elapsed_ms

    async def _poll_video(
        self,
        kit_id: str,
        video_id: str,
        initial_retry_after: int | None,
        sent_beats: list[dict[str, Any]],
    ) -> tuple[dict[str, Any], int]:
        deadline = time.monotonic() + self.settings.video_poll_timeout_s
        polls = 0
        delay = float(initial_retry_after) if initial_retry_after and initial_retry_after > 0 else self.settings.video_poll_interval_s
        delay = min(delay, self.settings.video_poll_interval_s)
        latest: dict[str, Any] = {"id": video_id, "status": "queued"}

        while time.monotonic() < deadline:
            await asyncio.sleep(delay)
            polls += 1
            latest, poll_ms = await self.client.get_render_video(video_id)
            status = str(latest.get("status") or "running").lower()
            progress = latest.get("progress") or {}
            beats = latest.get("beats") if isinstance(latest.get("beats"), list) else sent_beats
            self._emit(
                kit_id,
                event_type="video.progress",
                stage="render_media",
                payload={
                    "video_id": video_id,
                    "status": status,
                    "poll": polls,
                    "duration_ms": poll_ms,
                    "progress": progress,
                    "beats_count": len(beats),
                    "message": f"Render video {video_id}: {status} (poll #{polls})",
                },
            )
            if status in TERMINAL_VIDEO_STATUSES:
                return latest, polls
            delay = min(4.0, self.settings.video_poll_interval_s * (1.2 if polls > 4 else 1.0))

        latest["status"] = "failed"
        latest["error"] = {
            "code": "video_poll_timeout",
            "detail": f"Render video {video_id} did not finish within {self.settings.video_poll_timeout_s:.0f}s",
        }
        return latest, polls

    async def _run_pipeline(
        self,
        *,
        kit_id: str,
        url: str,
        product_name_override: str | None,
        audience: str | None,
        demo_goal_override: str | None,
        record_video: bool,
    ) -> None:
        t_start = time.perf_counter()
        trace: list[dict[str, Any]] = []
        warnings: list[dict[str, Any]] = []

        try:
            # ── Stage 1: Scrape Live Product with B3IQ Browsers / Vision ──────────
            self.store.update_kit(kit_id, status="running", stage="scrape", progress_pct=12)
            self._emit(
                kit_id,
                event_type="stage.started",
                stage="scrape",
                payload={"progress_pct": 12, "message": f"Scraping live product at {url} via B3IQ Browsers"},
            )

            scrape_raw, scrape_ms = await self.client.vision_scrape(url)
            final_url = str(scrape_raw.get("final_url") or url)
            scrape_md = str(scrape_raw.get("markdown") or "")
            scrape_links = [str(x) for x in (scrape_raw.get("links") or []) if x]
            scrape_meta = scrape_raw.get("metadata") if isinstance(scrape_raw.get("metadata"), dict) else {}
            headings = extract_headings(scrape_md)
            site_name = _extract_site_name(scrape_meta)
            page_title = _extract_page_title(scrape_meta)
            product_name = infer_product_name(
                final_url,
                override=product_name_override,
                title=page_title or (headings[0] if headings else None),
                site_name=site_name,
            )

            scrape_summary = {
                "url": url,
                "final_url": final_url,
                "status_code": scrape_raw.get("status_code"),
                "tier": scrape_raw.get("tier"),
                "title": scrape_meta.get("title"),
                "description": scrape_meta.get("description"),
                "headings": headings,
                "links_count": len(scrape_links),
                "markdown_chars": len(scrape_md),
                "markdown_excerpt": scrape_md[:2400],
                "warnings": scrape_raw.get("warnings") or [],
            }
            trace.append(
                {
                    "stage": "scrape",
                    "endpoint": "POST /v1/vision/scrape",
                    "status": "ok",
                    "duration_ms": scrape_ms,
                    "detail": f"HTTP {scrape_raw.get('status_code', 200)} · {len(scrape_md)} chars · {len(scrape_links)} links",
                }
            )
            self.store.update_kit(
                kit_id,
                final_url=final_url,
                product_name=product_name,
                scrape=scrape_summary,
                trace=trace,
                progress_pct=25,
            )
            self._emit(
                kit_id,
                event_type="stage.completed",
                stage="scrape",
                payload={
                    "progress_pct": 25,
                    "duration_ms": scrape_ms,
                    "product_name": product_name,
                    "message": f"Scraped {product_name} ({len(scrape_md)} chars, {len(scrape_links)} links)",
                },
            )

            # ── Stage 1b: Plan HN queries + tailored Render video goal ────────────
            plan, plan_trace = await self._plan_research(
                url=final_url,
                product_name=product_name,
                audience=audience,
                demo_goal_override=demo_goal_override,
                scrape_markdown=scrape_md,
                headings=headings,
                links=scrape_links,
                description=str(scrape_meta.get("description") or "") or None,
            )
            if not product_name_override and plan.get("product_name"):
                planned_name = str(plan["product_name"]).strip()
                if planned_name and planned_name.lower() != product_name.lower():
                    product_name = planned_name
            demo_goal = str(plan["demo_goal"])
            if plan_trace:
                trace.append(plan_trace)
            self.store.update_kit(
                kit_id,
                product_name=product_name,
                demo_goal=demo_goal,
                trace=trace,
                progress_pct=32,
            )

            # ── Stage 2 & 3 in Parallel: Hacker News Recon + B3IQ Render Media ───
            self.store.update_kit(kit_id, stage="hn_and_render", progress_pct=38)
            self._emit(
                kit_id,
                event_type="stage.started",
                stage="hn_recon",
                payload={
                    "progress_pct": 38,
                    "message": f"Searching Hacker News ({plan['hn_query']}) via io.b3os/hacker-news",
                },
            )
            self._emit(
                kit_id,
                event_type="stage.started",
                stage="render_media",
                payload={
                    "progress_pct": 42,
                    "message": (
                        "Capturing 1440px desktop + 390px mobile screenshots and recording MP4/GIF demo via B3IQ Render"
                        if record_video
                        else "Capturing 1440px desktop + 390px mobile screenshots via B3IQ Render"
                    ),
                },
            )

            async def run_hn_recon() -> dict[str, Any]:
                buckets: list[list[dict[str, Any]]] = []
                queries_run: list[dict[str, Any]] = []
                tried: set[tuple[str, str]] = set()

                async def _exec_hn_query(q: str, item_type: str, limit: int, *, is_fallback: bool = False) -> int:
                    clean_q = " ".join((q or "").split()).strip()
                    if not clean_q:
                        return 0
                    key = (clean_q.lower(), item_type)
                    if key in tried:
                        return 0
                    tried.add(key)
                    try:
                        res, elapsed = await self.client.search_hacker_news(
                            clean_q, item_type=item_type, hits_per_page=limit
                        )
                        out = res.get("output") if isinstance(res.get("output"), dict) else {}
                        raw_stories = out.get("stories")
                        if not isinstance(raw_stories, list):
                            raw_stories = out.get("hits") if isinstance(out.get("hits"), list) else []
                        buckets.append(raw_stories)
                        queries_run.append(
                            {
                                "query": clean_q,
                                "type": item_type,
                                "count": len(raw_stories),
                                "ms": elapsed,
                                **({"fallback": True} if is_fallback else {}),
                            }
                        )
                        trace.append(
                            {
                                "stage": "hn_recon",
                                "endpoint": "POST /v1/actions/call (io.b3os/hacker-news/search@1)",
                                "status": "ok",
                                "duration_ms": elapsed,
                                "detail": (
                                    f"fallback type={item_type} query='{clean_q}' -> {len(raw_stories)} threads"
                                    if is_fallback
                                    else f"type={item_type} query='{clean_q}' -> {len(raw_stories)} threads"
                                ),
                            }
                        )
                        return len(raw_stories)
                    except B3IQAPIError as exc:
                        warnings.append(exc.to_dict())
                        trace.append(
                            {
                                "stage": "hn_recon",
                                "endpoint": "POST /v1/actions/call (io.b3os/hacker-news/search@1)",
                                "status": "warning",
                                "duration_ms": 0.0,
                                "detail": exc.message,
                            }
                        )
                        return 0

                for q, item_type, limit in [
                    (plan["hn_query"], "story", 10),
                    (plan["show_hn_query"], "show_hn", 8),
                ]:
                    await _exec_hn_query(q, item_type, limit)

                merged = _dedupe_hn_stories(buckets, limit=12)

                # If narrow/brand queries returned too few threads, broaden to extracted category keywords
                if len(merged) < 2:
                    fallback_terms = build_hn_fallback_queries(
                        url=final_url,
                        product_name=product_name,
                        category=str(plan.get("category") or ""),
                        tagline=str(plan.get("tagline") or ""),
                        headings=headings,
                        description=str(scrape_meta.get("description") or "") or None,
                        markdown=scrape_md,
                    )
                    fallback_attempts = 0
                    for term in fallback_terms:
                        if len(merged) >= 3 or fallback_attempts >= 4:
                            break
                        fallback_attempts += 1
                        # Alternate story and show_hn when first fallback already returned stories
                        target_type = "show_hn" if len(merged) >= 1 and fallback_attempts > 1 else "story"
                        await _exec_hn_query(term, target_type, 8, is_fallback=True)
                        merged = _dedupe_hn_stories(buckets, limit=12)
                        if len(merged) < 3 and target_type == "story" and fallback_attempts < 4:
                            fallback_attempts += 1
                            await _exec_hn_query(term, "show_hn", 6, is_fallback=True)
                            merged = _dedupe_hn_stories(buckets, limit=12)

                self._emit(
                    kit_id,
                    event_type="stage.completed",
                    stage="hn_recon",
                    payload={
                        "progress_pct": 54,
                        "stories_count": len(merged),
                        "message": f"Analyzed {len(merged)} Hacker News competitor & Show HN threads",
                    },
                )
                return {"queries": queries_run, "stories": merged}

            async def run_screenshot(label: str, width: int, height: int) -> dict[str, Any]:
                try:
                    res, elapsed = await self.client.render_screenshot(
                        final_url, width=width, height=height, fmt="png"
                    )
                    arts = [_normalize_artifact(a) for a in (res.get("artifacts") or []) if isinstance(a, dict)]
                    primary = arts[0] if arts else {}
                    trace.append(
                        {
                            "stage": "render_screenshots",
                            "endpoint": "POST /v1/render/screenshots",
                            "status": "ok",
                            "duration_ms": elapsed,
                            "detail": f"{label} {width}x{height} ({res.get('id', 'shot')})",
                        }
                    )
                    return {
                        "id": res.get("id"),
                        "artifact_id": primary.get("id"),
                        "status": res.get("status") or "succeeded",
                        "width": res.get("width") or width,
                        "height": res.get("height") or height,
                        "format": res.get("format") or "png",
                        "url": primary.get("url"),
                        "proxy_url": primary.get("proxy_url"),
                        "direct_url": primary.get("direct_url"),
                        "bytes": primary.get("bytes"),
                        "duration_ms": elapsed,
                        "warnings": res.get("warnings") or [],
                    }
                except B3IQAPIError as exc:
                    warnings.append(exc.to_dict())
                    trace.append(
                        {
                            "stage": "render_screenshots",
                            "endpoint": "POST /v1/render/screenshots",
                            "status": "warning",
                            "duration_ms": 0.0,
                            "detail": f"{label} capture failed: {exc.message}",
                        }
                    )
                    return {"status": "failed", "width": width, "height": height, "error": exc.to_dict()}

            async def run_demo_video() -> dict[str, Any]:
                if not record_video:
                    return {"status": "skipped", "goal": demo_goal, "beats": [], "artifacts": []}
                sent_beats = build_video_beats(
                    url=final_url,
                    product_name=product_name,
                    demo_goal=demo_goal,
                    headings=headings,
                    key_claims=plan.get("key_claims") or [],
                )
                try:
                    created, create_ms, retry_after = await self.client.create_render_video(
                        final_url,
                        beats=sent_beats,
                        formats=["mp4", "gif", "poster"],
                    )
                    vid_id = str(created.get("id") or "")
                    status = str(created.get("status") or "queued").lower()
                    trace.append(
                        {
                            "stage": "render_video",
                            "endpoint": "POST /v1/render/videos",
                            "status": "ok",
                            "duration_ms": create_ms,
                            "detail": f"Created {vid_id} ({status}, {len(sent_beats)} beats)",
                        }
                    )
                    self._emit(
                        kit_id,
                        event_type="video.progress",
                        stage="render_media",
                        payload={
                            "video_id": vid_id,
                            "status": status,
                            "poll": 0,
                            "beats_count": len(sent_beats),
                            "message": f"Render video job {vid_id} accepted ({status})",
                        },
                    )
                    final_vid = created
                    polls = 0
                    if vid_id and status not in TERMINAL_VIDEO_STATUSES:
                        final_vid, polls = await self._poll_video(kit_id, vid_id, retry_after, sent_beats)

                    final_status = str(final_vid.get("status") or "failed").lower()
                    result = final_vid.get("result") if isinstance(final_vid.get("result"), dict) else {}
                    arts = [_normalize_artifact(a) for a in (result.get("artifacts") or []) if isinstance(a, dict)]
                    by_kind = {a["kind"]: a for a in arts}
                    mp4_art = by_kind.get("mp4") or next(
                        (a for a in arts if "mp4" in str(a.get("content_type") or "").lower()), {}
                    )
                    gif_art = by_kind.get("gif") or next(
                        (a for a in arts if "gif" in str(a.get("content_type") or "").lower()), {}
                    )
                    poster_art = by_kind.get("poster") or by_kind.get("image") or {}
                    returned_beats = final_vid.get("beats") if isinstance(final_vid.get("beats"), list) else []
                    beats = returned_beats if returned_beats else sent_beats

                    if final_status != "succeeded":
                        err_info = final_vid.get("error") or {
                            "code": "render_video_failed",
                            "detail": f"Video ended in status '{final_status}'",
                        }
                        warnings.append({"stage": "render_video", "endpoint": f"/v1/render/videos/{vid_id}", **err_info})

                    trace.append(
                        {
                            "stage": "render_video",
                            "endpoint": f"GET /v1/render/videos/{vid_id}",
                            "status": "ok" if final_status == "succeeded" else "warning",
                            "duration_ms": create_ms,
                            "detail": f"Final status={final_status} after {polls} polls ({len(arts)} artifacts)",
                        }
                    )
                    return {
                        "id": vid_id,
                        "status": final_status,
                        "goal": demo_goal,
                        "polls": polls,
                        "duration_ms": result.get("duration_ms") or mp4_art.get("duration_ms"),
                        "width": result.get("width") or mp4_art.get("width"),
                        "height": result.get("height") or mp4_art.get("height"),
                        "fps": result.get("fps"),
                        "mp4_url": mp4_art.get("url"),
                        "proxy_mp4_url": mp4_art.get("proxy_url"),
                        "direct_mp4_url": mp4_art.get("direct_url"),
                        "gif_url": gif_art.get("url"),
                        "proxy_gif_url": gif_art.get("proxy_url"),
                        "direct_gif_url": gif_art.get("direct_url"),
                        "poster_url": poster_art.get("url"),
                        "proxy_poster_url": poster_art.get("proxy_url"),
                        "direct_poster_url": poster_art.get("direct_url"),
                        "beats": beats,
                        "artifacts": arts,
                        "warnings": result.get("warnings") or [],
                        "error": final_vid.get("error") if final_status != "succeeded" else None,
                    }
                except B3IQAPIError as exc:
                    warnings.append(exc.to_dict())
                    trace.append(
                        {
                            "stage": "render_video",
                            "endpoint": "POST /v1/render/videos",
                            "status": "warning",
                            "duration_ms": 0.0,
                            "detail": exc.message,
                        }
                    )
                    return {
                        "status": "failed",
                        "goal": demo_goal,
                        "beats": sent_beats,
                        "artifacts": [],
                        "error": exc.to_dict(),
                    }

            hn_data, desktop_shot, mobile_shot, video_data = await asyncio.gather(
                run_hn_recon(),
                run_screenshot("desktop", 1440, 900),
                run_screenshot("mobile", 390, 844),
                run_demo_video(),
            )

            media_bundle = {
                "desktop_screenshot": desktop_shot,
                "mobile_screenshot": mobile_shot,
                "video": video_data,
            }
            self.store.update_kit(
                kit_id,
                hn=hn_data,
                media=media_bundle,
                warnings=warnings,
                trace=trace,
                progress_pct=74,
            )
            self._emit(
                kit_id,
                event_type="stage.completed",
                stage="render_media",
                payload={
                    "progress_pct": 74,
                    "video_status": video_data.get("status"),
                    "message": (
                        f"Media reel ready (desktop {desktop_shot.get('status')}, "
                        f"mobile {mobile_shot.get('status')}, video {video_data.get('status')})"
                    ),
                },
            )

            # ── Stage 4: Launch Copy Synthesis via b3os/default ──────────────────
            self.store.update_kit(kit_id, stage="synthesize", progress_pct=80)
            self._emit(
                kit_id,
                event_type="stage.started",
                stage="synthesize",
                payload={
                    "progress_pct": 80,
                    "message": f"Drafting Show HN, X thread, competitive matrix, and OG card with {self.settings.b3iq_model}",
                },
            )

            synthesized, llm_meta, synth_ms = await self._synthesize_launch_kit(
                url=final_url,
                product_name=product_name,
                audience=audience,
                demo_goal=demo_goal,
                scrape_markdown=scrape_md,
                scrape_meta=scrape_meta,
                hn_stories=hn_data.get("stories") or [],
                key_claims=plan.get("key_claims") or [],
            )
            trace.append(
                {
                    "stage": "synthesize",
                    "endpoint": "POST /v1/infer/chat/completions",
                    "status": "ok",
                    "duration_ms": synth_ms,
                    "model": llm_meta.get("model"),
                    "usage": llm_meta.get("usage"),
                    "detail": f"Generated Show HN ({synthesized['show_hn']['char_count']}/80), "
                    f"{len(synthesized['x_thread'])} X posts, {len(synthesized['competitor_matrix'])} matrix rows",
                }
            )

            hygiene = audit_copy_hygiene(
                synthesized,
                hn_story_count=len(hn_data.get("stories") or []),
                has_video=bool(
                    video_data.get("proxy_mp4_url")
                    or video_data.get("mp4_url")
                    or video_data.get("proxy_poster_url")
                    or video_data.get("poster_url")
                ),
                has_screenshots=bool(
                    desktop_shot.get("proxy_url")
                    or desktop_shot.get("url")
                    or mobile_shot.get("proxy_url")
                    or mobile_shot.get("url")
                ),
            )

            temp_record = {
                "product_name": product_name,
                "url": url,
                "final_url": final_url,
                "kit": synthesized,
            }
            og_svg = build_og_svg_from_kit(temp_record)
            total_ms = round((time.perf_counter() - t_start) * 1000.0, 1)

            final_kit = self.store.update_kit(
                kit_id,
                status="completed",
                stage="completed",
                progress_pct=100,
                kit=synthesized,
                hygiene=hygiene,
                og_svg=og_svg,
                warnings=warnings,
                trace=trace,
                duration_ms=total_ms,
                completed_at=utc_now_iso(),
            )
            self._emit(
                kit_id,
                event_type="kit.completed",
                stage="completed",
                payload={
                    "progress_pct": 100,
                    "duration_ms": total_ms,
                    "hygiene_score": hygiene["score"],
                    "message": f"Launch kit completed in {total_ms / 1000.0:.1f}s (Hygiene {hygiene['score']}/100)",
                    "kit_id": kit_id,
                    "status": final_kit["status"] if final_kit else "completed",
                },
            )

        except asyncio.CancelledError:
            try:
                self.store.update_kit(
                    kit_id,
                    status="failed",
                    stage="canceled",
                    error={"code": "canceled", "message": "Launch kit run was canceled"},
                )
            except sqlite3.Error:
                pass
            raise
        except B3IQAPIError as exc:
            err_dict = exc.to_dict()
            trace.append(
                {
                    "stage": exc.stage,
                    "endpoint": exc.endpoint,
                    "status": "error",
                    "duration_ms": 0.0,
                    "detail": exc.message,
                }
            )
            total_ms = round((time.perf_counter() - t_start) * 1000.0, 1)
            self.store.update_kit(
                kit_id,
                status="failed",
                stage=exc.stage,
                error=err_dict,
                warnings=warnings,
                trace=trace,
                duration_ms=total_ms,
            )
            self._emit(
                kit_id,
                event_type="kit.failed",
                stage=exc.stage,
                payload={"error": err_dict, "message": exc.message},
            )
        except Exception as exc:  # pragma: no cover - defensive catch
            err_dict = {
                "stage": "internal",
                "endpoint": "director",
                "code": "internal_error",
                "message": f"Unexpected director error: {exc}",
                "detail": str(exc),
            }
            total_ms = round((time.perf_counter() - t_start) * 1000.0, 1)
            self.store.update_kit(
                kit_id,
                status="failed",
                stage="internal",
                error=err_dict,
                warnings=warnings,
                trace=trace,
                duration_ms=total_ms,
            )
            self._emit(
                kit_id,
                event_type="kit.failed",
                stage="internal",
                payload={"error": err_dict, "message": err_dict["message"]},
            )

    async def evaluate_case(
        self,
        *,
        url: str,
        product_name: str | None = None,
        audience: str | None = None,
        demo_goal: str | None = None,
        scraped_markdown: str | None = None,
        hn_stories: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Synchronous evaluation entry point for B3IQ evals (`POST /api/eval`)."""
        md = scraped_markdown
        scrape_meta: dict[str, Any] = {}
        links: list[str] = []
        if not md:
            scraped, _ = await self.client.vision_scrape(url)
            md = str(scraped.get("markdown") or "")
            scrape_meta = scraped.get("metadata") if isinstance(scraped.get("metadata"), dict) else {}
            links = [str(x) for x in (scraped.get("links") or []) if x]

        headings = extract_headings(md)
        resolved_name = infer_product_name(
            url,
            override=product_name,
            title=_extract_page_title(scrape_meta) or (headings[0] if headings else None),
            site_name=_extract_site_name(scrape_meta),
        )
        resolved_goal = demo_goal or build_default_demo_goal(url, resolved_name, headings, links)

        stories = _dedupe_hn_stories([hn_stories]) if hn_stories else []
        if not stories:
            candidate_queries = [resolved_name] + build_hn_fallback_queries(
                url=url,
                product_name=resolved_name,
                headings=headings,
                description=str(scrape_meta.get("description") or "") or None,
                markdown=md,
            )[:3]
            for q in candidate_queries:
                try:
                    hn_res, _ = await self.client.search_hacker_news(q, item_type="story", hits_per_page=8)
                    out = hn_res.get("output") if isinstance(hn_res.get("output"), dict) else {}
                    raw_stories = out.get("stories") or out.get("hits") or []
                    stories = _dedupe_hn_stories([raw_stories])
                    if stories:
                        break
                except B3IQAPIError:
                    stories = []
                    break

        synthesized, _meta, _ms = await self._synthesize_launch_kit(
            url=url,
            product_name=resolved_name,
            audience=audience,
            demo_goal=resolved_goal,
            scrape_markdown=md,
            scrape_meta=scrape_meta,
            hn_stories=stories,
            key_claims=headings[:5],
        )
        hygiene = audit_copy_hygiene(synthesized, hn_story_count=len(stories))
        og_svg = build_og_svg_from_kit(
            {"product_name": resolved_name, "url": url, "final_url": url, "kit": synthesized}
        )
        og_valid = og_svg.lstrip().startswith("<svg") and "</svg>" in og_svg

        return {
            "product_name": resolved_name,
            "product_summary": synthesized["product_summary"],
            "positioning_angle": synthesized["positioning_angle"],
            "demo_goal": resolved_goal,
            "show_hn": synthesized["show_hn"],
            "x_thread": synthesized["x_thread"],
            "social_blurbs": synthesized["social_blurbs"],
            "competitor_matrix": synthesized["competitor_matrix"],
            "launch_checklist": synthesized["launch_checklist"],
            "hygiene": {
                "score": hygiene["score"],
                "show_hn_within_limit": hygiene["show_hn_within_limit"],
                "x_posts_within_limit": hygiene["x_posts_within_limit"],
                "cliche_hits": hygiene["cliche_hits"],
            },
            "og_svg_valid": og_valid,
        }
