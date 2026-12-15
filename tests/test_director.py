"""Comprehensive unit and HTTP integration tests for B3IQ Launch Director."""

from __future__ import annotations

import asyncio
import io
import json
import re
import threading
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

import httpx
import pytest
from b3iq import AsyncB3IQ
from fastapi.testclient import TestClient

from app.b3iq_client import B3IQAPIError, B3IQClient
from app.config import Settings
from app.db import KitStore
from app.director import audit_copy_hygiene, build_hn_fallback_queries, infer_product_name
from app.main import create_app
from app.models import normalize_target_url
from app.og_card import render_og_svg


def _sample_synthesis_payload() -> dict[str, Any]:
    return {
        "product_summary": (
            "pgbranch creates isolated local Postgres 16 branches in 140 ms using APFS or ZFS copy-on-write clones."
        ),
        "positioning_angle": (
            "HN teams complain that Docker volume copies slow down migration CI. "
            "pgbranch skips container volume duplication entirely with native filesystem clones."
        ),
        "show_hn": {
            "title": "Show HN: pgbranch – Copy-on-write local Postgres 16 branches in 140 ms",
            "body": (
                "Hi HN — I built pgbranch because resetting a 4 GB local Postgres volume between feature branches "
                "was taking nearly a minute on Docker Desktop.\n\n"
                "It shells out to APFS or ZFS clone primitives to fork the Postgres data directory in ~140 ms and "
                "assigns an ephemeral local port per branch. CI can run migration up/down checks against seeded data "
                "without rebuilding containers.\n\n"
                "Right now it requires APFS (macOS) or ZFS (Linux) and does not replicate across hosts. "
                "Curious how others handle fast migration branches on ext4."
            ),
            "first_comment_tips": [
                "Post exact timings measured on a 4 GB database with hardware specs.",
                "Clarify ext4 fallback behavior up front.",
                "Link directly to the Go clone wrapper file on GitHub.",
            ],
        },
        "x_thread": [
            {
                "index": 1,
                "text": "Built pgbranch: copy-on-write local Postgres 16 branches in 140 ms using APFS or ZFS clones. Single Go binary, MIT licensed.",
                "media_hint": "Attach the 12-second Render MP4 demo video",
            },
            {
                "index": 2,
                "text": "Copying Docker Compose Postgres volumes between branches wastes minutes every day. Filesystem clones fork the data dir without duplicating blocks.",
                "media_hint": "Attach Desktop 1440px hero screenshot",
            },
            {
                "index": 3,
                "text": "Run `pgbranch create feat-billing` to snapshot schema + anonymized seed data, test destructive migrations, and drop the branch when done.",
                "media_hint": "Attach generated OG summary card SVG",
            },
            {
                "index": 4,
                "text": "Tradeoff: requires APFS on macOS or ZFS on Linux. We skipped custom storage daemons so crashes stay plain Postgres recovery.",
                "media_hint": "Attach Mobile 390px screenshot",
            },
            {
                "index": 5,
                "text": "Free open-source CLI, optional $29/mo team sync server. Source and docs: https://pgbranch.example.test",
                "media_hint": "Link preview card",
            },
        ],
        "social_blurbs": {
            "product_hunt_tagline": "Copy-on-write local Postgres branches in 140 ms",
            "product_hunt_maker_comment": (
                "We wrote pgbranch to stop waiting on Docker Postgres volume copies during migration testing. "
                "One Go binary creates isolated Postgres 16 branches via APFS/ZFS clones in under 200 ms."
            ),
            "linkedin_post": (
                "We released pgbranch (MIT), a single Go binary that creates isolated local Postgres 16 branches "
                "in 140 ms using APFS and ZFS copy-on-write clones. It removes Docker Compose volume duplication "
                "from local dev and CI migration checks."
            ),
            "changelog_blurb": (
                "pgbranch v1.0 ships instant APFS/ZFS Postgres 16 branching, CI rollback verification, and an MIT CLI."
            ),
        },
        "competitor_matrix": [
            {
                "competitor": "Docker Compose Postgres volumes",
                "hn_signal": "Why Docker Postgres volumes ruin local migration testing (189 pts)",
                "strength": "Works identically on ext4 and macOS without filesystem setup.",
                "gap_or_pain": "Full volume copy takes 30-90 seconds on multi-GB seed databases.",
                "our_edge": "pgbranch forks data directories via copy-on-write in 140 ms.",
                "hn_url": "https://news.ycombinator.com/item?id=41009811",
            },
            {
                "competitor": "Hosted cloud DB branching",
                "hn_signal": "Show HN: Neon-style local Postgres branching with ZFS (312 pts)",
                "strength": "Zero local storage management and instant preview URLs.",
                "gap_or_pain": "Requires internet connectivity and paid compute for local tests.",
                "our_edge": "Runs 100% offline as a single MIT binary with zero vendor lock-in.",
                "hn_url": "https://news.ycombinator.com/item?id=41001122",
            },
        ],
        "launch_checklist": [
            {
                "id": "chk-1",
                "phase": "Pre-Launch",
                "task": "Verify live demo and README install command",
                "detail": "Run brew/go install on a clean shell before posting.",
                "done": False,
            },
            {
                "id": "chk-2",
                "phase": "Pre-Launch",
                "task": "Inspect Render MP4 demo clip",
                "detail": "Confirm smooth scroll and legible CLI output.",
                "done": False,
            },
            {
                "id": "chk-3",
                "phase": "Pre-Launch",
                "task": "Upload 1200x630 OG card",
                "detail": "Verify unfurl image on X and Slack.",
                "done": False,
            },
            {
                "id": "chk-4",
                "phase": "Launch",
                "task": "Submit Show HN and paste maker comment",
                "detail": "Publish between 08:30 and 10:30 ET.",
                "done": False,
            },
            {
                "id": "chk-5",
                "phase": "Post-Launch",
                "task": "Track ext4 and Windows questions",
                "detail": "Log top platform requests in GitHub issues.",
                "done": False,
            },
        ],
        "og_card": {
            "eyebrow": "SHOW HN // POSTGRES CLI",
            "headline": "pgbranch: Postgres 16 branches in 140 ms",
            "subline": "Copy-on-write APFS/ZFS local clones without Docker volume copies.",
            "metrics": [
                {"label": "BRANCH TIME", "value": "140 ms"},
                {"label": "LICENSE", "value": "MIT / GO"},
                {"label": "HN SIGNALS", "value": "2 THREADS"},
            ],
        },
    }


def _client(settings: Settings, api: Any, *, max_retries: int = 3) -> B3IQClient:
    """The app's client on a mock API: the SDK sends every call to `api`, as it would from inside the service."""
    transport = api if isinstance(api, httpx.AsyncBaseTransport) else httpx.MockTransport(api)
    http = httpx.AsyncClient(transport=transport)
    sdk = AsyncB3IQ(node_url="http://b3iq.test", api_key=None, http_client=http, max_retries=max_retries)
    return B3IQClient(settings, sdk=sdk)


def _problem(status: int, code: str, detail: str, *, headers: dict[str, str] | None = None) -> httpx.Response:
    """An error as the API sends it: an RFC 9457 problem."""
    return httpx.Response(
        status,
        headers={"content-type": "application/problem+json", **(headers or {})},
        content=json.dumps(
            {
                "type": f"https://docs.b3iq.org/errors#{code}",
                "title": code.replace("_", " ").capitalize(),
                "status": status,
                "code": code,
                "detail": detail,
            }
        ),
    )


class MockB3IQGateway:
    """In-memory mock implementing the exact verified B3IQ OpenAPI v1 routes."""

    def __init__(self, *, fail_scrape: bool = False, fail_infer: bool = False) -> None:
        self.fail_scrape = fail_scrape
        self.fail_infer = fail_infer
        self.calls: list[dict[str, Any]] = []
        self.video_polls = 0
        self.mp4_bytes = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isomFAKE_MP4_STREAM_PAYLOAD"
        self.gif_bytes = b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"
        self.png_bytes = b"\x89PNG\r\n\x1a\nMOCK_PNG_BYTES_1440X900"

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        body = None
        if request.content:
            try:
                body = json.loads(request.content.decode("utf-8"))
            except ValueError:
                body = None
        self.calls.append(
            {
                "method": request.method,
                "path": path,
                "auth": request.headers.get("authorization"),
                "range": request.headers.get("range"),
                "body": body,
            }
        )

        # 1. B3IQ Vision Scrape
        if request.method == "POST" and path == "/v1/vision/scrape":
            if self.fail_scrape:
                return _problem(502, "scrape_failed", "Target returned 502 upstream")
            assert body is not None
            assert body["formats"] == ["markdown", "links"]
            return httpx.Response(
                200,
                json={
                    "object": "scrape",
                    "url": body["url"],
                    "final_url": body["url"],
                    "status_code": 200,
                    "tier": "browser",
                    "cache": {"state": "miss", "age_s": 0},
                    "markdown": (
                        "# pgbranch — Copy-on-write Postgres 16 branches\n\n"
                        "Branch local Postgres databases in 140 ms with APFS or ZFS clones.\n"
                        "## Features\n- Single Go binary\n- MIT license\n"
                    ),
                    "links": [f"{body['url'].rstrip('/')}/docs", f"{body['url'].rstrip('/')}/pricing"],
                    "metadata": {"title": "pgbranch — Instant Local Postgres Branches", "description": "Fast DB clones"},
                    "warnings": [],
                    "timing": {"total_ms": 42.1},
                },
            )

        # 2. B3IQ Action Pack (io.b3os/hacker-news/search@1)
        if request.method == "POST" and path == "/v1/actions/call":
            assert body is not None
            assert body["ref"] == "io.b3os/hacker-news/search@1"
            item_type = body["input"].get("type", "story")
            if item_type == "show_hn":
                stories = [
                    {
                        "id": "41001122",
                        "title": "Show HN: Neon-style local Postgres branching with ZFS",
                        "url": "https://github.com/example/zfs-pg",
                        "hn_url": "https://news.ycombinator.com/item?id=41001122",
                        "author": "pgdev",
                        "points": 312,
                        "comments": 141,
                        "created_at": "2026-04-12T15:00:00Z",
                        "created_at_i": 1776006000,
                        "text": None,
                    }
                ]
            else:
                stories = [
                    {
                        "id": "41009811",
                        "title": "Why Docker Postgres volumes ruin local migration testing",
                        "url": "https://blog.example.com/docker-pg",
                        "hn_url": "https://news.ycombinator.com/item?id=41009811",
                        "author": "dbops",
                        "points": 189,
                        "comments": 94,
                        "created_at": "2026-06-03T18:22:00Z",
                        "created_at_i": 1780510920,
                        "text": None,
                    }
                ]
            return httpx.Response(
                200,
                json={
                    "object": "action_result",
                    "ref": "io.b3os/hacker-news/search@1.0.1",
                    "output": {"stories": stories, "total": len(stories), "page": 0, "pages": 1},
                    "timing": {"total_ms": 21.4},
                },
            )

        # 3. B3IQ Render Screenshots
        if request.method == "POST" and path == "/v1/render/screenshots":
            assert body is not None
            assert "dpr" in body
            assert "device_scale_factor" not in body
            assert body["wait_until"] == "auto"
            w = body["viewport"]["width"]
            h = body["viewport"]["height"]
            art_id = f"art_shot_{w}x{h}_0123456789abcd"
            return httpx.Response(
                200,
                json={
                    "id": f"shot_{w}_0123456789abcdefghij",
                    "object": "screenshot",
                    "status": "succeeded",
                    "source": {"url": body["url"]},
                    "width": w,
                    "height": h,
                    "format": "png",
                    "artifacts": [
                        {
                            "id": art_id,
                            "object": "artifact",
                            "kind": "image",
                            "content_type": "image/png",
                            "width": w,
                            "height": h,
                            "bytes": len(self.png_bytes),
                            "url": f"https://usercontent.b3os.org/a/{art_id}/capture.png",
                        }
                    ],
                    "created_at": "2026-12-11T00:00:00Z",
                    "expires_at": "2026-12-18T00:00:00Z",
                    "metadata": {},
                },
            )

        # 4. B3IQ Render Videos (Create + Poll) — strict B3OS OpenAPI VideoCreateRequest schema
        if request.method == "POST" and path == "/v1/render/videos":
            assert body is not None
            allowed_top_keys = {"source", "beats", "voice", "formats", "output", "style"}
            assert set(body.keys()).issubset(allowed_top_keys)
            assert "goal" not in body
            assert body["source"]["url"].startswith("http")
            assert body["voice"] is None
            assert isinstance(body["beats"], list) and len(body["beats"]) >= 1
            for beat in body["beats"]:
                assert set(beat.keys()).issubset({"title", "say", "do", "hold_ms"})
                assert isinstance(beat["title"], str) and 1 <= len(beat["title"]) <= 200
                if "say" in beat:
                    assert isinstance(beat["say"], str) and len(beat["say"]) <= 2000
                assert isinstance(beat["do"], list) and len(beat["do"]) >= 1
                for step in beat["do"]:
                    assert step["kind"] in {"wait", "scroll"}
                assert isinstance(beat["hold_ms"], int) and 0 <= beat["hold_ms"] <= 10000
            assert set(body["formats"]) == {"mp4", "gif", "poster"}
            assert body["output"] == {"width": 1280, "height": 720, "fps": 24}
            assert body["style"]["click_effect"] == "ripple"
            return httpx.Response(
                202,
                headers={"Retry-After": "1"},
                json={
                    "id": "vid_01m5t4yg394wegr3j4y01qb363",
                    "object": "video",
                    "status": "queued",
                    "queue_position": 1,
                    "source": body["source"],
                },
            )

        if request.method == "GET" and path == "/v1/render/videos/vid_01m5t4yg394wegr3j4y01qb363":
            self.video_polls += 1
            if self.video_polls == 1:
                return httpx.Response(
                    200,
                    json={
                        "id": "vid_01m5t4yg394wegr3j4y01qb363",
                        "object": "video",
                        "status": "running",
                        "progress": {"completed": 2, "total": 4, "unit": "beats"},
                    },
                )
            return httpx.Response(
                200,
                json={
                    "id": "vid_01m5t4yg394wegr3j4y01qb363",
                    "object": "video",
                    "status": "succeeded",
                    "progress": {"completed": 4, "total": 4, "unit": "beats"},
                    "result": {
                        "duration_ms": 11200,
                        "width": 1280,
                        "height": 720,
                        "fps": 24,
                        "artifacts": [
                            {
                                "id": "art_mp4_0123456789abcdefgh",
                                "object": "artifact",
                                "kind": "mp4",
                                "content_type": "video/mp4",
                                "width": 1280,
                                "height": 720,
                                "bytes": len(self.mp4_bytes),
                                "duration_ms": 11200,
                                "url": "https://usercontent.b3os.org/a/art_mp4/video.mp4",
                                "url_expires_at": "2026-12-12T00:00:00Z",
                                "expires_at": "2026-12-18T00:00:00Z",
                            },
                            {
                                "id": "art_gif_0123456789abcdefgh",
                                "object": "artifact",
                                "kind": "gif",
                                "content_type": "image/gif",
                                "width": 640,
                                "height": 360,
                                "bytes": len(self.gif_bytes),
                                "duration_ms": 11200,
                                "url": "https://usercontent.b3os.org/a/art_gif/video.gif",
                                "url_expires_at": "2026-12-12T00:00:00Z",
                                "expires_at": "2026-12-18T00:00:00Z",
                            },
                            {
                                "id": "art_pst_0123456789abcdefgh",
                                "object": "artifact",
                                "kind": "poster",
                                "content_type": "image/png",
                                "width": 1280,
                                "height": 720,
                                "bytes": len(self.png_bytes),
                                "duration_ms": None,
                                "url": "https://usercontent.b3os.org/a/art_pst/poster.png",
                                "url_expires_at": "2026-12-12T00:00:00Z",
                                "expires_at": "2026-12-18T00:00:00Z",
                            },
                        ],
                    },
                },
            )

        # 5. B3IQ Render Artifact Metadata & Content (with Range support)
        if request.method == "GET" and path.startswith("/v1/render/artifacts/") and "/content/" not in path:
            art_id = path.rsplit("/", 1)[-1]
            return httpx.Response(
                200,
                json={
                    "id": art_id,
                    "object": "artifact",
                    "kind": "mp4" if "art_mp4_" in art_id else "image",
                    "content_type": "video/mp4" if "art_mp4_" in art_id else "image/png",
                    "url": f"https://usercontent.b3os.org/a/{art_id}/refreshed?m=n1&exp=9999999999&sig=mock",
                },
            )

        if request.method == "GET" and path.startswith("/v1/render/artifacts/"):
            if "art_mp4_" in path:
                data, ct = self.mp4_bytes, "video/mp4"
            elif "art_gif_" in path:
                data, ct = self.gif_bytes, "image/gif"
            else:
                data, ct = self.png_bytes, "image/png"
            rng = request.headers.get("range")
            if rng and rng.startswith("bytes="):
                start_s, end_s = rng.removeprefix("bytes=").split("-", 1)
                start = int(start_s) if start_s else 0
                end = int(end_s) if end_s else len(data) - 1
                chunk = data[start : end + 1]
                return httpx.Response(
                    206,
                    content=chunk,
                    headers={
                        "content-type": ct,
                        "accept-ranges": "bytes",
                        "content-range": f"bytes {start}-{end}/{len(data)}",
                        "content-length": str(len(chunk)),
                    },
                )
            return httpx.Response(
                200,
                content=data,
                headers={"content-type": ct, "accept-ranges": "bytes", "content-length": str(len(data))},
            )

        # 6. B3IQ Chat Completions (OpenAI wire format)
        if request.method == "POST" and path == "/v1/infer/chat/completions":
            if self.fail_infer:
                return httpx.Response(
                    503,
                    json={"error": {"code": "model_unavailable", "message": "Inference node overloaded"}},
                )
            assert body is not None
            assert body["model"] == "b3os/default"
            assert request.headers.get("authorization") is None
            schema_name = ((body.get("response_format") or {}).get("json_schema") or {}).get("name")
            if schema_name == "launch_research_plan":
                content = json.dumps(
                    {
                        "product_name": "pgbranch",
                        "tagline": "Copy-on-write local Postgres 16 branches in 140 ms",
                        "category": "postgres developer tools",
                        "hn_query": "postgres branching local",
                        "show_hn_query": "postgres branching",
                        "demo_goal": "Open pgbranch, show the 140 ms clone headline, then scroll to docs and pricing.",
                        "key_claims": ["140 ms APFS/ZFS clones", "MIT Go binary"],
                    }
                )
            else:
                content = json.dumps(_sample_synthesis_payload())
            return httpx.Response(
                200,
                json={
                    "id": "chatcmpl-test",
                    "model": "b3os/default",
                    "choices": [{"index": 0, "message": {"role": "assistant", "content": content}}],
                    "usage": {"prompt_tokens": 410, "completion_tokens": 620, "total_tokens": 1030},
                },
            )

        return _problem(404, "route_not_found", f"Unhandled mock route {path}")


# ── Unit Tests ───────────────────────────────────────────────────────────────


def test_url_normalization_and_product_name_inference() -> None:
    assert normalize_target_url("pgbranch.example.test") == "https://pgbranch.example.test"
    assert infer_product_name("https://github.com/b3-fun/b3-launch-director") == "b3-launch-director"
    assert infer_product_name("https://pgbranch.example.test", title="pgbranch — Instant Local Postgres") == "pgbranch"
    with pytest.raises(ValueError):
        normalize_target_url("ftp://example.com/file")


def test_og_svg_generator_is_valid_xml_and_escapes_input() -> None:
    svg = render_og_svg(
        product_name="Acme <CLI> & Co",
        url="https://acme.example.test/docs",
        eyebrow="SHOW HN",
        headline="Fast <zero-key> launch workbench & media reel",
        subline="Quotes \"work\" and ampersands & stay valid XML.",
        metrics=[{"label": "LATENCY", "value": "140 ms"}],
    )
    root = ET.fromstring(svg)
    assert root.tag.endswith("svg")
    assert root.attrib["width"] == "1200"
    assert root.attrib["height"] == "630"


def test_copy_hygiene_auditor_flags_cliches_and_passes_clean_copy() -> None:
    clean = _sample_synthesis_payload()
    clean["show_hn"]["char_count"] = len(clean["show_hn"]["title"])
    report = audit_copy_hygiene(clean, hn_story_count=2, has_video=True, has_screenshots=True)
    assert report["score"] == 100
    assert report["show_hn_within_limit"] is True
    assert report["x_posts_within_limit"] is True
    assert report["cliche_hits"] == []

    sloppy = _sample_synthesis_payload()
    sloppy["show_hn"]["body"] = "We are excited to announce our seamless game-changer to delve into databases."
    bad_report = audit_copy_hygiene(sloppy, hn_story_count=2)
    assert bad_report["score"] < 80
    assert "excited to announce" in bad_report["cliche_hits"]
    assert "seamless" in bad_report["cliche_hits"]


# ── End-to-End API Integration Tests (Mocked B3IQ Gateway) ──────────────────


def test_full_launch_director_pipeline_sse_sqlite_artifacts_and_exports(tmp_path: Path) -> None:
    gateway = MockB3IQGateway()
    settings = Settings(
        b3iq_model="b3os/default",
        data_dir=tmp_path,
        demo_mode=False,
        video_poll_interval_s=0.05,
        video_poll_timeout_s=10.0,
    )
    app = create_app(settings, client=_client(settings, gateway.handler))

    with TestClient(app) as tc:
        # Health & static UI hygiene
        hz = tc.get("/healthz")
        assert hz.status_code == 200
        assert hz.json()["ok"] is True
        assert hz.json()["db"] == "ok"
        assert hz.json()["demo_mode"] is False

        html = tc.get("/")
        assert html.status_code == 200
        assert "private, no-cache" in html.headers["cache-control"]
        assert './styles.css' in html.text
        assert './app.js' in html.text

        for asset in ("/b3iq-ui.css", "/styles.css", "/app.js", "/favicon.svg"):
            r = tc.get(asset)
            assert r.status_code == 200
            assert "private, no-cache" in r.headers["cache-control"]

        fav_ico = tc.get("/favicon.ico")
        assert fav_ico.status_code in {200, 204}

        for font_asset in ("/manrope.woff2", "/geist-mono.woff2"):
            fr = tc.get(font_asset)
            assert fr.status_code == 200
            assert "font/woff2" in fr.headers["content-type"]
            assert len(fr.content) > 1000

        # Create kit
        created = tc.post(
            "/api/kits",
            json={
                "url": "https://pgbranch.example.test",
                "audience": "Backend engineers",
                "record_video": True,
            },
        )
        assert created.status_code == 201
        payload = created.json()
        kit_id = payload["id"]
        assert payload["stream_url"] == f"./api/kits/{kit_id}/stream"

        # Consume live SSE stream until completion
        events: list[tuple[str, dict[str, Any]]] = []
        with tc.stream("GET", f"/api/kits/{kit_id}/stream") as stream:
            assert stream.status_code == 200
            assert "text/event-stream" in stream.headers["content-type"]
            current_event = ""
            for line in stream.iter_lines():
                if line.startswith("event: "):
                    current_event = line.removeprefix("event: ").strip()
                elif line.startswith("data: "):
                    events.append((current_event, json.loads(line.removeprefix("data: "))))

        event_names = [e[0] for e in events]
        assert "stage.started" in event_names
        assert "video.progress" in event_names
        assert "kit.completed" in event_names

        # Verify persisted full kit
        detail = tc.get(f"/api/kits/{kit_id}")
        assert detail.status_code == 200
        kit = detail.json()
        assert kit["status"] == "completed"
        assert kit["product_name"] == "pgbranch"
        assert kit["kit"]["show_hn"]["title"].startswith("Show HN:")
        assert len(kit["kit"]["show_hn"]["title"]) <= 80
        assert len(kit["kit"]["x_thread"]) == 5
        assert len(kit["hn"]["stories"]) == 2
        assert kit["media"]["video"]["status"] == "succeeded"
        assert kit["media"]["video"]["proxy_mp4_url"].startswith("./api/artifacts/art_mp4_")
        assert kit["media"]["video"]["mp4_url"] == kit["media"]["video"]["proxy_mp4_url"]
        assert kit["media"]["video"]["direct_mp4_url"] == "https://usercontent.b3os.org/a/art_mp4/video.mp4"
        assert kit["media"]["video"]["gif_url"] == kit["media"]["video"]["proxy_gif_url"]
        assert kit["media"]["video"]["poster_url"] == kit["media"]["video"]["proxy_poster_url"]
        assert len(kit["media"]["video"]["beats"]) >= 2
        assert kit["media"]["desktop_screenshot"]["url"] == kit["media"]["desktop_screenshot"]["proxy_url"]
        assert kit["media"]["desktop_screenshot"]["url"].startswith("./api/artifacts/art_shot_1440x900_")
        assert kit["media"]["desktop_screenshot"]["artifact_id"].startswith("art_shot_1440x900_")
        assert kit["media"]["mobile_screenshot"]["url"] == kit["media"]["mobile_screenshot"]["proxy_url"]
        assert kit["media"]["mobile_screenshot"]["url"].startswith("./api/artifacts/art_shot_390x844_")
        assert kit["hygiene"]["score"] == 100

        # Verify exact B3IQ gateway calls, sent with no key as from inside the service
        assert all(c["auth"] is None for c in gateway.calls)
        called_paths = {(c["method"], c["path"]) for c in gateway.calls}
        assert ("POST", "/v1/vision/scrape") in called_paths
        assert ("POST", "/v1/actions/call") in called_paths
        assert ("POST", "/v1/render/screenshots") in called_paths
        assert ("POST", "/v1/render/videos") in called_paths
        assert ("GET", "/v1/render/videos/vid_01m5t4yg394wegr3j4y01qb363") in called_paths
        assert ("POST", "/v1/infer/chat/completions") in called_paths

        # Artifact endpoint ALWAYS refreshes signed usercontent URL via 307 (including on Range requests!)
        mp4_path = kit["media"]["video"]["proxy_mp4_url"].removeprefix(".")
        refreshed = tc.get(mp4_path, follow_redirects=False)
        assert refreshed.status_code == 307
        assert refreshed.headers["location"].startswith("https://usercontent.b3os.org/a/art_mp4_")

        ranged = tc.get(mp4_path, headers={"Range": "bytes=0-15"}, follow_redirects=False)
        assert ranged.status_code == 307
        assert ranged.headers["location"].startswith("https://usercontent.b3os.org/a/art_mp4_")

        # OG SVG endpoint
        og = tc.get(f"/api/kits/{kit_id}/og.svg")
        assert og.status_code == 200
        assert "image/svg+xml" in og.headers["content-type"]
        assert ET.fromstring(og.text).tag.endswith("svg")

        # Checklist toggle persists in SQLite
        patched = tc.patch(f"/api/kits/{kit_id}/checklist", json={"item_id": "chk-1", "done": True})
        assert patched.status_code == 200
        assert patched.json()["kit"]["launch_checklist"][0]["done"] is True

        # History listing & search
        listing = tc.get("/api/kits?q=pgbranch")
        assert listing.status_code == 200
        assert listing.json()["total"] == 1
        assert listing.json()["items"][0]["id"] == kit_id

        # Markdown export uses durable proxy_url links (never 24h-expiring usercontent URLs)
        md_resp = tc.get(f"/api/kits/{kit_id}/export.md")
        assert md_resp.status_code == 200
        assert "pgbranch-launch-kit.md" in md_resp.headers["content-disposition"]
        assert "Show HN: pgbranch" in md_resp.text
        assert "https://news.ycombinator.com/item?id=41001122" in md_resp.text
        assert kit["media"]["video"]["proxy_mp4_url"] in md_resp.text
        assert kit["media"]["desktop_screenshot"]["proxy_url"] in md_resp.text
        assert "usercontent.b3os.org" not in md_resp.text

        # ZIP export bundle
        zip_resp = tc.get(f"/api/kits/{kit_id}/export.zip")
        assert zip_resp.status_code == 200
        assert "application/zip" in zip_resp.headers["content-type"]
        with zipfile.ZipFile(io.BytesIO(zip_resp.content)) as zf:
            names = set(zf.namelist())
            assert "pgbranch/launch-kit.md" in names
            assert "pgbranch/show-hn.txt" in names
            assert "pgbranch/x-thread.txt" in names
            assert "pgbranch/og-card.svg" in names
            assert "pgbranch/kit.json" in names

        # Evaluation endpoint (`/api/eval`)
        cases_path = Path(__file__).resolve().parent.parent / "evals" / "cases.jsonl"
        first_case = json.loads(cases_path.read_text(encoding="utf-8").splitlines()[0])
        eval_resp = tc.post("/api/eval", json=first_case["input"])
        assert eval_resp.status_code == 200
        eval_data = eval_resp.json()
        assert eval_data["show_hn"]["title"].startswith("Show HN:")
        assert eval_data["og_svg_valid"] is True
        assert eval_data["hygiene"]["show_hn_within_limit"] is True
        assert eval_data["hygiene"]["x_posts_within_limit"] is True

        # Delete kit cleanly
        deleted = tc.delete(f"/api/kits/{kit_id}")
        assert deleted.status_code == 200
        assert tc.get(f"/api/kits/{kit_id}").status_code == 404


def test_upstream_failure_surfaces_honest_structured_error_without_faking(tmp_path: Path) -> None:
    gateway = MockB3IQGateway(fail_scrape=True, fail_infer=True)
    settings = Settings(data_dir=tmp_path, demo_mode=False)
    app = create_app(settings, client=_client(settings, gateway.handler))

    with TestClient(app) as tc:
        created = tc.post("/api/kits", json={"url": "https://broken.example.test", "record_video": False})
        assert created.status_code == 201
        kit_id = created.json()["id"]

        seen_events: list[str] = []
        with tc.stream("GET", f"/api/kits/{kit_id}/stream") as stream:
            for line in stream.iter_lines():
                if line.startswith("event: "):
                    seen_events.append(line.removeprefix("event: ").strip())
        assert "kit.failed" in seen_events

        failed_kit = tc.get(f"/api/kits/{kit_id}").json()
        assert failed_kit["status"] == "failed"
        assert failed_kit["kit"] is None
        assert failed_kit["error"]["code"] == "scrape_failed"
        assert failed_kit["error"]["status_code"] == 502

        eval_err = tc.post(
            "/api/eval",
            json={"url": "https://broken.example.test", "scraped_markdown": "# Broken\nTest"},
        )
        assert eval_err.status_code == 503
        assert eval_err.json()["error"]["code"] == "model_unavailable"


def test_explicit_demo_mode_preview_flow(tmp_path: Path) -> None:
    settings = Settings(
        data_dir=tmp_path,
        demo_mode=True,
        video_poll_interval_s=0.05,
    )
    app = create_app(settings)

    with TestClient(app) as tc:
        assert tc.get("/healthz").json()["demo_mode"] is True
        created = tc.post("/api/kits", json={"url": "https://demo-product.example.test", "record_video": True})
        assert created.status_code == 201
        kit_id = created.json()["id"]

        with tc.stream("GET", f"/api/kits/{kit_id}/stream") as stream:
            for _ in stream.iter_lines():
                pass

        kit = tc.get(f"/api/kits/{kit_id}").json()
        assert kit["status"] == "completed"
        assert kit["demo_mode"] is True
        assert kit["kit"]["show_hn"]["title"].startswith("Show HN:")
        assert kit["media"]["desktop_screenshot"]["url"].startswith("data:image/svg+xml;base64,")


def test_partial_render_failure_keeps_copy_and_records_warning(tmp_path: Path) -> None:
    gateway = MockB3IQGateway()

    def handler_with_video_failure(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/v1/render/videos":
            return _problem(422, "render_blocked", "Target blocked automated video capture")
        return gateway.handler(request)

    settings = Settings(data_dir=tmp_path, demo_mode=False, video_poll_interval_s=0.05)
    app = create_app(settings, client=_client(settings, handler_with_video_failure))

    with TestClient(app) as tc:
        created = tc.post("/api/kits", json={"url": "https://pgbranch.example.test", "record_video": True})
        assert created.status_code == 201
        kit_id = created.json()["id"]
        with tc.stream("GET", f"/api/kits/{kit_id}/stream") as stream:
            for _ in stream.iter_lines():
                pass
        kit = tc.get(f"/api/kits/{kit_id}").json()
        assert kit["status"] == "completed"
        assert kit["media"]["video"]["status"] == "failed"
        assert any(w.get("code") == "render_blocked" for w in kit["warnings"])
        assert kit["kit"]["show_hn"]["title"].startswith("Show HN:")


def test_input_and_artifact_security_validation(tmp_path: Path) -> None:
    app = create_app(Settings(data_dir=tmp_path, demo_mode=True))
    with TestClient(app) as tc:
        bad_url = tc.post("/api/kits", json={"url": "javascript:alert(1)"})
        assert bad_url.status_code == 422

        bad_art = tc.get("/api/artifacts/..bad!/video.mp4")
        assert bad_art.status_code == 400

        missing_kit = tc.get("/api/kits/kit_does_not_exist")
        assert missing_kit.status_code == 404


# ── New Regression & Hardening Tests ─────────────────────────────────────────


def test_brand_capitalization_preserves_acronyms_and_scraped_metadata() -> None:
    assert infer_product_name("https://b3iq.org") == "B3IQ"
    assert infer_product_name("https://b3os.org") == "B3OS"
    assert infer_product_name("https://myapi.dev") == "MyAPI"
    assert infer_product_name("https://duckdb.org") == "DuckDB"
    assert infer_product_name("https://ai-sdk.dev") == "AI SDK"
    assert infer_product_name("https://fastml.io") == "FastML"
    assert infer_product_name("https://openui.dev") == "OpenUI"
    assert infer_product_name("https://devhq.io") == "DevHQ"
    assert infer_product_name("https://sqlcli.dev") == "SQLCLI"
    # Common non-acronym English words should not be mangled
    assert infer_product_name("https://cosmos.dev") == "Cosmos"
    assert infer_product_name("https://flux.io") == "Flux"
    # Scraped og:site_name and <title> casing preserved verbatim
    assert infer_product_name("https://b3iq.org", site_name="B3IQ") == "B3IQ"
    assert infer_product_name("https://example.com", site_name="acmeAI") == "acmeAI"
    assert infer_product_name("https://b3iq.org", title="Agent Cloud — B3IQ") == "B3IQ"
    assert infer_product_name("https://myapi.dev", title="MyAPI: Fast REST Gateway") == "MyAPI"


def test_hn_recon_falls_back_to_category_keywords_when_brand_returns_zero(tmp_path: Path) -> None:
    gateway = MockB3IQGateway()
    hn_queries_seen: list[tuple[str, str]] = []

    def handler_with_narrow_hn_misses(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/v1/vision/scrape":
            body = json.loads(request.content.decode("utf-8"))
            return httpx.Response(
                200,
                json={
                    "object": "scrape",
                    "url": body["url"],
                    "final_url": body["url"],
                    "status_code": 200,
                    "tier": "browser",
                    "markdown": (
                        "# B3IQ — Autonomous AI Agent Infrastructure\n\n"
                        "Deploy sandboxed AI agents with platform inference, browser rendering, and action packs.\n"
                        "## Features\n- Isolated sandbox runtime\n- Browser rendering API\n"
                    ),
                    "links": ["https://b3iq.org/docs", "https://b3iq.org/pricing"],
                    "metadata": {
                        "title": "B3IQ — AI Agent Infrastructure",
                        "og:site_name": "B3IQ",
                        "description": "Zero-key sandboxed AI agent infrastructure and inference.",
                    },
                    "warnings": [],
                },
            )
        if request.method == "POST" and request.url.path == "/v1/infer/chat/completions":
            body = json.loads(request.content.decode("utf-8"))
            schema_name = ((body.get("response_format") or {}).get("json_schema") or {}).get("name")
            if schema_name == "launch_research_plan":
                # Simulate an overly narrow planner returning brand-specific queries that get 0 HN hits
                content = json.dumps(
                    {
                        "product_name": "B3Iq",  # Also verifies brand casing doesn't regress from B3IQ -> B3Iq
                        "tagline": "Autonomous AI agent sandboxes",
                        "category": "AI agent sandbox",
                        "hn_query": "b3iq.org",
                        "show_hn_query": "B3IQ platform",
                        "demo_goal": "Show B3IQ homepage and pricing.",
                        "key_claims": ["Isolated agent sandboxes", "Platform inference"],
                    }
                )
                return httpx.Response(
                    200,
                    json={
                        "id": "chatcmpl-plan",
                        "model": "b3os/default",
                        "choices": [{"index": 0, "message": {"role": "assistant", "content": content}}],
                    },
                )
        if request.method == "POST" and request.url.path == "/v1/actions/call":
            body = json.loads(request.content.decode("utf-8"))
            q = body["input"]["query"]
            item_type = body["input"].get("type", "story")
            hn_queries_seen.append((q, item_type))
            if "b3iq" in q.lower():
                return httpx.Response(
                    200,
                    json={
                        "object": "action_result",
                        "ref": "io.b3os/hacker-news/search@1.0.1",
                        "output": {"stories": [], "total": 0, "page": 0, "pages": 0},
                    },
                )
            stories = [
                {
                    "id": "55001100" if item_type == "story" else "55002200",
                    "title": f"Show HN: Sandboxed AI agent runtime ({q})" if item_type == "show_hn" else f"Running AI agents in microVM sandboxes ({q})",
                    "url": "https://github.com/example/agent-sandbox",
                    "hn_url": f"https://news.ycombinator.com/item?id={'55001100' if item_type == 'story' else '55002200'}",
                    "author": "agentdev",
                    "points": 240,
                    "comments": 110,
                    "created_at": "2026-09-01T12:00:00Z",
                }
            ]
            return httpx.Response(
                200,
                json={
                    "object": "action_result",
                    "ref": "io.b3os/hacker-news/search@1.0.1",
                    "output": {"stories": stories, "total": len(stories), "page": 0, "pages": 1},
                },
            )
        return gateway.handler(request)

    fallback_list = build_hn_fallback_queries(
        url="https://b3iq.org",
        product_name="B3IQ",
        category="AI agent sandbox",
        headings=["B3IQ — Autonomous AI Agent Infrastructure"],
        markdown="Deploy sandboxed AI agents with platform inference.",
    )
    assert fallback_list
    assert all("b3iq" not in q.lower() for q in fallback_list)

    settings = Settings(data_dir=tmp_path, demo_mode=False, video_poll_interval_s=0.05)
    app = create_app(settings, client=_client(settings, handler_with_narrow_hn_misses))

    with TestClient(app) as tc:
        created = tc.post("/api/kits", json={"url": "https://b3iq.org", "record_video": False})
        assert created.status_code == 201
        kit_id = created.json()["id"]
        with tc.stream("GET", f"/api/kits/{kit_id}/stream") as stream:
            for _ in stream.iter_lines():
                pass
        kit = tc.get(f"/api/kits/{kit_id}").json()
        assert kit["status"] == "completed"
        assert kit["product_name"] == "B3IQ"
        assert len(kit["hn"]["stories"]) >= 2
        assert any(q.get("fallback") for q in kit["hn"]["queries"])
        assert len(hn_queries_seen) > 2


def test_b3iq_client_retries_a_busy_api_and_reports_the_api_error() -> None:
    async def run() -> None:
        settings = Settings(retry_max_retries=3)

        # A 429 and a 503 that say the request did no work are retried by the SDK until the call succeeds.
        attempts = 0

        def busy_then_ok(request: httpx.Request) -> httpx.Response:
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                return _problem(429, "concurrency_limited", "Too many concurrent renders", headers={"Retry-After": "0"})
            if attempts == 2:
                return _problem(503, "node_unavailable", "Render node restarting", headers={"Retry-After": "0"})
            return httpx.Response(200, json={"object": "scrape", "url": "https://example.com", "markdown": "ok"})

        client = _client(settings, busy_then_ok)
        try:
            payload, _ = await client.vision_scrape("https://example.com")
            assert payload["markdown"] == "ok"
            assert attempts == 3
        finally:
            await client.aclose()

        # A 429 that never clears is raised after the first attempt and the configured retries.
        attempts = 0

        def always_busy(request: httpx.Request) -> httpx.Response:
            nonlocal attempts
            attempts += 1
            return _problem(429, "concurrency_limited", "Still rate limited", headers={"Retry-After": "0"})

        client = _client(settings, always_busy, max_retries=settings.retry_max_retries)
        try:
            with pytest.raises(B3IQAPIError) as busy:
                await client.vision_scrape("https://example.com")
            assert (busy.value.status_code, busy.value.code) == (429, "concurrency_limited")
            assert (busy.value.stage, busy.value.endpoint) == ("scrape", "/v1/vision/scrape")
            assert attempts == 4
        finally:
            await client.aclose()

        # An error the API returns reaches the app with its status, code and detail, without a retry on 4xx.
        for status_code, code in ((400, "invalid_request"), (401, "unauthorized"), (403, "forbidden"), (404, "route_not_found")):
            attempts = 0

            def refuse(request: httpx.Request, status_code: int = status_code, code: str = code) -> httpx.Response:
                nonlocal attempts
                attempts += 1
                return _problem(status_code, code, "Client error")

            client = _client(settings, refuse)
            try:
                with pytest.raises(B3IQAPIError) as refused:
                    await client.vision_scrape("https://example.com")
                assert (refused.value.status_code, refused.value.code, refused.value.detail) == (status_code, code, "Client error")
                assert attempts == 1
            finally:
                await client.aclose()

    asyncio.run(run())


def test_the_app_reaches_b3iq_only_through_the_sdk() -> None:
    for module in sorted((Path(__file__).resolve().parent.parent / "app").glob("*.py")):
        code = module.read_text(encoding="utf-8")
        for library in ("httpx", "requests", "aiohttp", "urllib.request"):
            assert not re.search(rf"^\s*(import|from) {re.escape(library)}\b", code, re.M), (
                f"app/{module.name} imports {library}: call B3IQ through the b3iq SDK"
            )


def test_screenshot_concurrency_semaphore_caps_inflight_at_two() -> None:
    in_flight = 0
    max_seen = 0

    class AsyncSlowTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            nonlocal in_flight, max_seen
            in_flight += 1
            max_seen = max(max_seen, in_flight)
            try:
                await asyncio.sleep(0.04)
                return httpx.Response(
                    200,
                    json={
                        "id": "shot_1",
                        "object": "screenshot",
                        "status": "succeeded",
                        "width": 1440,
                        "height": 900,
                        "format": "png",
                        "artifacts": [],
                    },
                )
            finally:
                in_flight -= 1

    async def run() -> None:
        client = _client(Settings(), AsyncSlowTransport())
        try:
            results = await asyncio.gather(
                *(client.render_screenshot(f"https://example.com/{i}") for i in range(5))
            )
            assert len(results) == 5
            assert max_seen == 2
        finally:
            await client.aclose()

    asyncio.run(run())


def test_artifact_bytes_are_read_through_the_sdk(monkeypatch: pytest.MonkeyPatch) -> None:
    art_id = "art_01m5t3nhzatn0b868d7pf7fh82"
    signed_url = "https://usercontent.b3os.org/a/art-01m5t3nhzatn0b868d7pf7fh82/video.mp4?node=n1&exp=9999999999&sig=mock"
    mp4 = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isomFAKE_MP4_STREAM_PAYLOAD"
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(f"{request.method} {request.url.raw_path.decode()}")
        if request.url.path == f"/v1/render/artifacts/{art_id}":
            return httpx.Response(
                200,
                json={"id": art_id, "object": "artifact", "kind": "mp4", "content_type": "video/mp4", "url": signed_url},
            )
        if request.url.path == f"/v1/render/artifacts/{art_id}/content/video.mp4":
            return httpx.Response(200, content=mp4, headers={"content-type": "video/mp4"})
        return _problem(404, "artifact_not_found", "No such artifact")

    async def run() -> None:
        client = _client(Settings(), handler)
        try:
            assert await client.get_render_artifact_url(art_id) == signed_url

            # The SDK reads the signed URL's bytes from the node and returns the whole file, Range or not.
            got = await client.fetch_render_artifact(art_id, "video.mp4", range_header="bytes=0-15")
            assert (got.status_code, got.content) == (200, mp4)
            assert got.headers == {"content-type": "video/mp4", "content-length": str(len(mp4))}
            assert seen[-1] == f"GET /v1/render/artifacts/{art_id}/content/video.mp4?node=n1&exp=9999999999&sig=mock"

            # An artifact the API does not have has no URL, and its bytes fail with the API's error.
            assert await client.get_render_artifact_url("art_missing") is None
            with pytest.raises(B3IQAPIError) as missing:
                await client.fetch_render_artifact("art_missing", "video.mp4")
            assert (missing.value.stage, missing.value.status_code, missing.value.code) == (
                "artifact_proxy",
                404,
                "artifact_not_found",
            )

            # A download that fails outside the API is reported as an unreachable upstream.
            async def blocked(*args: Any, **kwargs: Any) -> None:
                raise OSError("egress denied")

            monkeypatch.setattr(type(client._b3iq.render), "fetch_artifact", blocked)
            with pytest.raises(B3IQAPIError) as unreachable:
                await client.fetch_render_artifact(art_id, "video.mp4")
            assert (unreachable.value.status_code, unreachable.value.code) == (502, "upstream_unreachable")
        finally:
            await client.aclose()

    asyncio.run(run())


def test_artifact_proxy_answers_the_api_error_when_it_has_no_url_to_redirect_to(tmp_path: Path) -> None:
    def no_render_read(request: httpx.Request) -> httpx.Response:
        return _problem(403, "forbidden", "This credential cannot read artifacts")

    settings = Settings(data_dir=tmp_path, demo_mode=False)
    app = create_app(settings, client=_client(settings, no_render_read))
    with TestClient(app) as tc:
        resp = tc.get("/api/artifacts/art_01m5t3nhzatn0b868d7pf7fh82/video.mp4", headers={"Range": "bytes=0-15"})
        assert resp.status_code == 403
        error = resp.json()["error"]
        assert (error["stage"], error["code"], error["status_code"]) == ("artifact_proxy", "forbidden", 403)


def test_healthz_returns_503_when_db_fails_and_favicon_never_404(tmp_path: Path) -> None:
    app = create_app(Settings(data_dir=tmp_path, demo_mode=True))
    with TestClient(app) as tc:
        assert tc.get("/favicon.ico").status_code == 204
        assert tc.get("/healthz").status_code == 200

        # Simulate DB failure
        app.state.store.ping = lambda: False  # type: ignore[method-assign]
        unhealthy = tc.get("/healthz")
        assert unhealthy.status_code == 503
        assert unhealthy.json()["ok"] is False
        assert unhealthy.json()["db"] == "error"


def test_db_startup_recovery_marks_leftover_queued_and_running_kits_failed(tmp_path: Path) -> None:
    db_path = tmp_path / "launch_director.db"
    store1 = KitStore(db_path)
    k_queued = store1.create_kit(
        url="https://queued.example.test",
        product_name="QueuedApp",
        audience=None,
        demo_goal=None,
        record_video=False,
        demo_mode=False,
    )
    k_running = store1.create_kit(
        url="https://running.example.test",
        product_name="RunningApp",
        audience=None,
        demo_goal=None,
        record_video=False,
        demo_mode=False,
    )
    store1.update_kit(k_running["id"], status="running", stage="render_media", progress_pct=45)
    k_done = store1.create_kit(
        url="https://done.example.test",
        product_name="DoneApp",
        audience=None,
        demo_goal=None,
        record_video=False,
        demo_mode=False,
    )
    store1.update_kit(k_done["id"], status="completed", stage="completed", progress_pct=100)
    store1.close()

    # Re-opening KitStore simulates process startup after crash
    store2 = KitStore(db_path)
    try:
        q_after = store2.get_kit(k_queued["id"])
        r_after = store2.get_kit(k_running["id"])
        d_after = store2.get_kit(k_done["id"])
        assert q_after is not None and q_after["status"] == "failed"
        assert q_after["error"]["message"] == "Interrupted by server restart"
        assert r_after is not None and r_after["status"] == "failed"
        assert r_after["error"]["message"] == "Interrupted by server restart"
        assert d_after is not None and d_after["status"] == "completed"
        # Terminal SSE event was also recorded for recovered kits
        events = store2.list_events(k_running["id"])
        assert any(e["event_type"] == "kit.failed" for e in events)
    finally:
        store2.close()


def test_delete_running_kit_cancels_active_task_without_fk_error(tmp_path: Path) -> None:
    scrape_started = threading.Event()

    class BlockingScrapeTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            if request.url.path == "/v1/vision/scrape":
                scrape_started.set()
                await asyncio.sleep(10.0)
            return httpx.Response(200, json={})

    settings = Settings(data_dir=tmp_path, demo_mode=False)
    app = create_app(settings, client=_client(settings, BlockingScrapeTransport()))

    with TestClient(app) as tc:
        created = tc.post("/api/kits", json={"url": "https://slow.example.test", "record_video": False})
        assert created.status_code == 201
        kit_id = created.json()["id"]
        assert scrape_started.wait(timeout=2.0)

        # Delete while pipeline task is actively running
        deleted = tc.delete(f"/api/kits/{kit_id}")
        assert deleted.status_code == 200
        assert deleted.json() == {"ok": True, "deleted_id": kit_id}
        assert tc.get(f"/api/kits/{kit_id}").status_code == 404
        assert kit_id not in app.state.director._tasks

        # Direct _emit() after deletion must swallow SQLite FK IntegrityError safely
        res = app.state.director._emit(
            kit_id,
            event_type="stage.completed",
            stage="scrape",
            payload={"message": "late event after delete"},
        )
        assert res is None


def test_demo_artifact_proxy_fallback_serves_svg(tmp_path: Path) -> None:
    app = create_app(Settings(data_dir=tmp_path, demo_mode=True))
    with TestClient(app) as tc:
        resp = tc.get("/api/artifacts/art_demo_shot_1440x900/capture.svg", follow_redirects=False)
        assert resp.status_code == 200
        assert "image/svg+xml" in resp.headers["content-type"]
        assert resp.text.lstrip().startswith("<svg")


