"""Real B3IQ HTTP client (in-sandbox grant auth or local API key) + explicit DEMO_MODE client."""

from __future__ import annotations

import asyncio
import base64
import email.utils
import json
import re
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse
from xml.sax.saxutils import escape

import httpx

from app.config import Settings, is_placeholder_api_key
from app.models import format_brand_stem

RETRYABLE_STATUS_CODES = frozenset({429, 503})
MAX_RETRY_AFTER_S = 5.0


def _parse_retry_after(headers: httpx.Headers, *, max_delay_s: float) -> float | None:
    raw = (headers.get("retry-after") or "").strip()
    if not raw:
        return None
    try:
        secs = float(raw)
        return max(0.0, min(secs, max_delay_s))
    except ValueError:
        pass
    try:
        dt = email.utils.parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        delta = (dt - datetime.now(timezone.utc)).total_seconds()
        return max(0.0, min(delta, max_delay_s))
    except (TypeError, ValueError):
        return None


def _sanitize_script_step(step: dict[str, Any]) -> dict[str, Any] | None:
    kind = str(step.get("kind") or "").strip().lower()
    if kind == "wait":
        ms = max(0, min(10000, int(step.get("ms") if step.get("ms") is not None else 600)))
        return {"kind": "wait", "ms": ms}
    if kind == "scroll":
        by = step.get("by") if isinstance(step.get("by"), dict) else {}
        x = int(by.get("x") or 0)
        y = int(by.get("y") or 480)
        dur = max(
            0,
            min(10000, int(step.get("duration_ms") if step.get("duration_ms") is not None else 600)),
        )
        return {"kind": "scroll", "by": {"x": x, "y": y}, "duration_ms": dur}
    return None


def sanitize_video_beats(beats: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Coerce beats into valid B3OS OpenAPI Beat objects (additionalProperties: false)."""
    sanitized: list[dict[str, Any]] = []
    for idx, raw in enumerate(beats or [], start=1):
        if not isinstance(raw, dict):
            continue
        title = " ".join(str(raw.get("title") or f"Beat {idx}").split())[:200] or f"Beat {idx}"
        raw_steps = raw.get("do") if isinstance(raw.get("do"), list) else []
        steps = [
            clean_step
            for item in raw_steps
            if isinstance(item, dict)
            and (clean_step := _sanitize_script_step(item)) is not None
        ]
        if not steps:
            steps = [{"kind": "wait", "ms": 800}]
        hold_raw = raw.get("hold_ms")
        hold_ms = max(0, min(10000, int(hold_raw if hold_raw is not None else 1200)))
        beat_obj: dict[str, Any] = {
            "title": title,
            "do": steps,
            "hold_ms": hold_ms,
        }
        raw_say = raw.get("say")
        if raw_say is not None:
            say_text = " ".join(str(raw_say).split())[:2000]
            if say_text:
                beat_obj["say"] = say_text
        sanitized.append(beat_obj)

    if not sanitized:
        sanitized = [
            {
                "title": "Hero & Value Prop",
                "say": "Frame the hero headline and primary call to action.",
                "do": [{"kind": "wait", "ms": 800}],
                "hold_ms": 1400,
            },
            {
                "title": "Core Capabilities",
                "say": "Scroll through core product features and documentation.",
                "do": [{"kind": "scroll", "by": {"x": 0, "y": 480}, "duration_ms": 600}],
                "hold_ms": 1400,
            },
        ]
    return sanitized


class B3IQAPIError(Exception):
    """Structured error raised whenever a B3IQ gateway call fails."""

    def __init__(
        self,
        *,
        stage: str,
        endpoint: str,
        message: str,
        status_code: int | None = None,
        code: str = "upstream_error",
        detail: str | None = None,
    ) -> None:
        super().__init__(message)
        self.stage = stage
        self.endpoint = endpoint
        self.message = message
        self.status_code = status_code
        self.code = code
        self.detail = detail or message

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "endpoint": self.endpoint,
            "code": self.code,
            "status_code": self.status_code,
            "message": self.message,
            "detail": self.detail,
        }


def _parse_error_payload(resp: httpx.Response) -> tuple[str, str]:
    try:
        data = resp.json()
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict):
                code = str(err.get("code") or err.get("type") or f"http_{resp.status_code}")
                msg = str(err.get("message") or err.get("detail") or resp.reason_phrase or "Upstream error")
                return code, msg
            code = str(data.get("code") or data.get("type") or f"http_{resp.status_code}")
            msg = str(
                data.get("detail")
                or data.get("message")
                or data.get("title")
                or resp.reason_phrase
                or "Upstream error"
            )
            return code, msg
    except ValueError:
        pass
    text = (resp.text or resp.reason_phrase or f"HTTP {resp.status_code}").strip()
    return f"http_{resp.status_code}", text[:320]


def extract_json_object(raw: str) -> dict[str, Any]:
    """Parse a JSON object from model output, tolerating fenced markdown blocks."""
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        parsed = json.loads(text[start : end + 1])
        if isinstance(parsed, dict):
            return parsed
    raise ValueError("Model output did not contain a valid JSON object")


class B3IQClient:
    """Async client talking to B3IQ at http://127.0.0.1:7700 (grant auth) or api.b3iq.org."""

    def __init__(
        self,
        settings: Settings,
        *,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(
            base_url=settings.b3iq_api_url,
            timeout=httpx.Timeout(settings.http_timeout_s, connect=10.0),
        )
        # Bound concurrent Render screenshot requests across concurrent kits.
        self._screenshot_sem = asyncio.Semaphore(2)

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    def _headers(self, *, for_infer: bool = False, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers: dict[str, str] = {
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        key = (self.settings.b3iq_api_key or "").strip()
        if key and not is_placeholder_api_key(key):
            headers["Authorization"] = f"Bearer {key}"
        elif for_infer:
            # Inside a B3IQ sandbox, the sandbox grant authenticates the request with zero secrets.
            headers["Authorization"] = "Bearer in-sandbox"
        if extra:
            headers.update(extra)
        return headers

    def _compute_retry_delay(self, resp: httpx.Response, attempt: int) -> float:
        cap = min(MAX_RETRY_AFTER_S, max(0.0, self.settings.retry_max_delay_s))
        retry_after = _parse_retry_after(resp.headers, max_delay_s=cap)
        if retry_after is not None:
            return retry_after
        return min(cap, max(0.0, self.settings.retry_base_delay_s) * (2**attempt))

    async def _request_json(
        self,
        method: str,
        path: str,
        *,
        stage: str,
        json_body: dict[str, Any] | None = None,
        for_infer: bool = False,
        timeout_s: float | None = None,
    ) -> tuple[dict[str, Any], float, httpx.Headers]:
        t0 = time.perf_counter()
        max_retries = max(0, self.settings.retry_max_retries)
        resp: httpx.Response | None = None

        for attempt in range(max_retries + 1):
            try:
                resp = await self._client.request(
                    method,
                    path,
                    json=json_body,
                    headers=self._headers(for_infer=for_infer),
                    timeout=timeout_s or self.settings.http_timeout_s,
                )
            except httpx.TimeoutException as exc:
                raise B3IQAPIError(
                    stage=stage,
                    endpoint=path,
                    status_code=504,
                    code="upstream_timeout",
                    message=f"B3IQ request timed out calling {method} {path}",
                    detail=str(exc),
                ) from exc
            except httpx.HTTPError as exc:
                raise B3IQAPIError(
                    stage=stage,
                    endpoint=path,
                    status_code=502,
                    code="upstream_unreachable",
                    message=f"Could not reach B3IQ gateway at {self.settings.b3iq_api_url}{path}",
                    detail=str(exc),
                ) from exc

            if resp.status_code in RETRYABLE_STATUS_CODES and attempt < max_retries:
                delay = self._compute_retry_delay(resp, attempt)
                await asyncio.sleep(delay)
                continue
            break

        assert resp is not None
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        if resp.status_code >= 400:
            code, detail = _parse_error_payload(resp)
            raise B3IQAPIError(
                stage=stage,
                endpoint=path,
                status_code=resp.status_code,
                code=code,
                message=f"B3IQ {path} returned HTTP {resp.status_code}: {detail}",
                detail=detail,
            )

        try:
            payload = resp.json()
        except ValueError as exc:
            raise B3IQAPIError(
                stage=stage,
                endpoint=path,
                status_code=resp.status_code,
                code="invalid_json",
                message=f"B3IQ {path} returned a non-JSON response body",
                detail=resp.text[:300],
            ) from exc

        if not isinstance(payload, dict):
            payload = {"data": payload}
        return payload, elapsed_ms, resp.headers

    async def vision_scrape(self, url: str) -> tuple[dict[str, Any], float]:
        payload, elapsed_ms, _ = await self._request_json(
            "POST",
            "/v1/vision/scrape",
            stage="scrape",
            json_body={
                "url": url,
                "formats": ["markdown", "links"],
                "only_main_content": False,
            },
            timeout_s=75.0,
        )
        return payload, elapsed_ms

    async def call_action(
        self,
        ref: str,
        input_data: dict[str, Any],
        *,
        stage: str = "hn_recon",
        timeout_s: float = 45.0,
    ) -> tuple[dict[str, Any], float]:
        normalized_ref = ref if "@" in ref else f"{ref}@1"
        payload, elapsed_ms, _ = await self._request_json(
            "POST",
            "/v1/actions/call",
            stage=stage,
            json_body={"ref": normalized_ref, "input": input_data},
            timeout_s=timeout_s,
        )
        return payload, elapsed_ms

    async def search_hacker_news(
        self,
        query: str,
        *,
        item_type: str = "story",
        hits_per_page: int = 10,
    ) -> tuple[dict[str, Any], float]:
        return await self.call_action(
            "io.b3os/hacker-news/search@1",
            {
                "query": query[:500],
                "type": item_type,
                "hits_per_page": max(1, min(100, hits_per_page)),
            },
            stage="hn_recon",
        )

    async def render_screenshot(
        self,
        url: str,
        *,
        width: int = 1440,
        height: int = 900,
        fmt: str = "png",
        dpr: int = 1,
        wait_until: str = "auto",
        wait_for_ms: int = 300,
        style: dict[str, str] | None = None,
    ) -> tuple[dict[str, Any], float]:
        body: dict[str, Any] = {
            "url": url,
            "viewport": {"width": width, "height": height},
            "dpr": dpr,
            "format": fmt,
            "wait_until": wait_until,
            "wait_for_ms": wait_for_ms,
            "overlays": "remove",
        }
        if style:
            body["style"] = style
        async with self._screenshot_sem:
            payload, elapsed_ms, _ = await self._request_json(
                "POST",
                "/v1/render/screenshots",
                stage="render_screenshots",
                json_body=body,
                timeout_s=90.0,
            )
        return payload, elapsed_ms

    async def create_render_video(
        self,
        url: str,
        *,
        beats: list[dict[str, Any]],
        formats: list[str] | None = None,
    ) -> tuple[dict[str, Any], float, int | None]:
        clean_beats = sanitize_video_beats(beats)
        payload, elapsed_ms, headers = await self._request_json(
            "POST",
            "/v1/render/videos",
            stage="render_video",
            json_body={
                "source": {"url": url},
                "beats": clean_beats,
                "voice": None,
                "formats": formats or ["mp4", "gif", "poster"],
                "output": {"width": 1280, "height": 720, "fps": 24},
                "style": {
                    "background": "auto",
                    "frame": "browser",
                    "cursor": "arrow",
                    "click_effect": "ripple",
                },
            },
            timeout_s=90.0,
        )
        retry_after: int | None = None
        if "retry-after" in headers:
            try:
                retry_after = int(headers["retry-after"])
            except ValueError:
                retry_after = None
        return payload, elapsed_ms, retry_after

    async def get_render_video(self, video_id: str) -> tuple[dict[str, Any], float]:
        payload, elapsed_ms, _ = await self._request_json(
            "GET",
            f"/v1/render/videos/{video_id}",
            stage="render_video",
            timeout_s=30.0,
        )
        return payload, elapsed_ms

    async def get_render_artifact_url(self, artifact_id: str) -> str | None:
        """Fetch a fresh signed usercontent.b3os.org URL for a Render artifact."""
        try:
            payload, _, _ = await self._request_json(
                "GET",
                f"/v1/render/artifacts/{artifact_id}",
                stage="artifact_proxy",
                timeout_s=20.0,
            )
        except B3IQAPIError:
            return None
        url = str(payload.get("url") or "").strip()
        return url if url.startswith(("https://", "http://")) else None

    async def fetch_render_artifact(
        self,
        artifact_id: str,
        filename: str,
        *,
        range_header: str | None = None,
    ) -> httpx.Response:
        headers: dict[str, str] = {}
        key = (self.settings.b3iq_api_key or "").strip()
        if key and not is_placeholder_api_key(key):
            headers["Authorization"] = f"Bearer {key}"
        if range_header:
            headers["Range"] = range_header
        max_retries = max(0, self.settings.retry_max_retries)
        resp: httpx.Response | None = None
        for attempt in range(max_retries + 1):
            try:
                resp = await self._client.get(
                    f"/v1/render/artifacts/{artifact_id}/content/{filename}",
                    headers=headers,
                    timeout=60.0,
                )
            except httpx.HTTPError as exc:
                raise B3IQAPIError(
                    stage="artifact_proxy",
                    endpoint=f"/v1/render/artifacts/{artifact_id}/content/{filename}",
                    status_code=502,
                    code="upstream_unreachable",
                    message="Could not fetch Render artifact from B3IQ gateway",
                    detail=str(exc),
                ) from exc
            if resp.status_code in RETRYABLE_STATUS_CODES and attempt < max_retries:
                await asyncio.sleep(self._compute_retry_delay(resp, attempt))
                continue
            break
        assert resp is not None
        if resp.status_code >= 400:
            code, detail = _parse_error_payload(resp)
            raise B3IQAPIError(
                stage="artifact_proxy",
                endpoint=f"/v1/render/artifacts/{artifact_id}/content/{filename}",
                status_code=resp.status_code,
                code=code,
                message=f"Render artifact returned HTTP {resp.status_code}: {detail}",
                detail=detail,
            )
        return resp

    async def chat_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema_name: str,
        json_schema: dict[str, Any],
        stage: str = "synthesize",
        temperature: float = 0.25,
        max_tokens: int = 2800,
    ) -> tuple[dict[str, Any], dict[str, Any], float]:
        def _body(use_schema: bool) -> dict[str, Any]:
            body: dict[str, Any] = {
                "model": self.settings.b3iq_model,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
            if use_schema:
                body["response_format"] = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": schema_name,
                        "strict": True,
                        "schema": json_schema,
                    },
                }
            return body

        try:
            raw_resp, elapsed_ms, _ = await self._request_json(
                "POST",
                "/v1/infer/chat/completions",
                stage=stage,
                json_body=_body(True),
                for_infer=True,
                timeout_s=120.0,
            )
        except B3IQAPIError as exc:
            if exc.status_code in {400, 422}:
                raw_resp, elapsed_ms, _ = await self._request_json(
                    "POST",
                    "/v1/infer/chat/completions",
                    stage=stage,
                    json_body=_body(False),
                    for_infer=True,
                    timeout_s=120.0,
                )
            else:
                raise

        choices = raw_resp.get("choices") or []
        content = ""
        if choices and isinstance(choices[0], dict):
            msg = choices[0].get("message") or {}
            content = str(msg.get("content") or "")

        try:
            parsed = extract_json_object(content)
        except Exception as exc:
            raise B3IQAPIError(
                stage=stage,
                endpoint="/v1/infer/chat/completions",
                status_code=502,
                code="invalid_model_json",
                message="Inference model returned invalid JSON while generating the launch kit",
                detail=f"{exc}: {content[:260]}",
            ) from exc

        meta = {
            "model": raw_resp.get("model") or self.settings.b3iq_model,
            "usage": raw_resp.get("usage") or {},
        }
        return parsed, meta, elapsed_ms


class DemoB3IQClient(B3IQClient):
    """Explicit offline preview client — used ONLY when DEMO_MODE=1."""

    def __init__(self, settings: Settings) -> None:
        super().__init__(settings, http_client=None)
        self._video_polls: dict[str, int] = {}
        self._video_beats: dict[str, list[dict[str, Any]]] = {}

    async def aclose(self) -> None:
        return None

    def _svg_bytes(self, title: str, subtitle: str, width: int, height: int) -> bytes:
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}">'
            f'<rect width="100%" height="100%" fill="#0B0F1E"/>'
            f'<rect x="28" y="28" width="{width - 56}" height="56" rx="6" fill="#11172F" '
            f'stroke="#2450FF" stroke-opacity="0.65"/>'
            f'<text x="50" y="62" fill="#D9D9D9" font-family="ui-monospace, Menlo, monospace" '
            f'font-size="16">DEMO_MODE=1 // {escape(title)} ({width}x{height})</text>'
            f'<rect x="28" y="106" width="{width - 56}" height="{height - 134}" rx="8" '
            f'fill="#141C38" stroke="#2D3761"/>'
            f'<text x="56" y="176" fill="#F3F4F8" font-family="ui-sans-serif, system-ui, sans-serif" '
            f'font-size="30" font-weight="700">{escape(subtitle[:52])}</text>'
            f'<text x="56" y="218" fill="#9496A8" font-family="ui-sans-serif, system-ui, sans-serif" '
            f'font-size="16">Offline preview asset. Run against B3IQ to record live MP4, GIF, and PNG renders.</text>'
            f'<rect x="56" y="260" width="184" height="44" rx="6" fill="#2450FF"/>'
            f'<text x="82" y="287" fill="#FFFFFF" font-family="ui-sans-serif, system-ui, sans-serif" '
            f'font-size="15" font-weight="600">Inspect Live Flow</text>'
            f"</svg>"
        )
        return svg.encode("utf-8")

    def _svg_data_uri(self, title: str, subtitle: str, width: int, height: int) -> str:
        encoded = base64.b64encode(self._svg_bytes(title, subtitle, width, height)).decode("ascii")
        return f"data:image/svg+xml;base64,{encoded}"

    async def vision_scrape(self, url: str) -> tuple[dict[str, Any], float]:
        host = (urlparse(url).netloc or "product.dev").removeprefix("www.")
        name = format_brand_stem(host.split(".")[0])
        md = (
            f"# {name} — Fast developer workflow tooling\n\n"
            f"{name} turns a single repository URL into an isolated preview environment and automated test run in 14 seconds.\n\n"
            "## Key Capabilities\n"
            "- Single-file YAML declaration with reproducible lockfile installs.\n"
            "- Isolated network egress deny by default during runtime.\n"
            "- Built-in SQLite volume persistence and live SSE build logs.\n\n"
            "## Pricing\n"
            "Apache-2.0 open source self-hostable runtime. Hosted compute metered per second with a $25 default spend cap.\n"
        )
        return (
            {
                "object": "scrape",
                "url": url,
                "final_url": url,
                "status_code": 200,
                "tier": "demo",
                "cache": {"state": "bypass", "age_s": 0},
                "markdown": md,
                "links": [
                    f"{url.rstrip('/')}/docs",
                    f"{url.rstrip('/')}/pricing",
                    f"{url.rstrip('/')}/changelog",
                ],
                "metadata": {
                    "title": f"{name} — Developer Workflow Runtime",
                    "description": f"Isolated preview and release tooling for {host}.",
                },
                "warnings": ["demo_mode: Offline DEMO_MODE=1 preview response."],
                "timing": {"total_ms": 14.2},
            },
            14.2,
        )

    async def search_hacker_news(
        self,
        query: str,
        *,
        item_type: str = "story",
        hits_per_page: int = 10,
    ) -> tuple[dict[str, Any], float]:
        label = "Show HN" if item_type == "show_hn" else "Discussion"
        stories = [
            {
                "id": "50120411",
                "title": f"Show HN: Fast preview sandboxes without Docker-in-Docker ({query[:24]})",
                "url": "https://github.com/example/fast-sandbox",
                "hn_url": "https://news.ycombinator.com/item?id=50120411",
                "author": "sysbuilder",
                "points": 284,
                "comments": 132,
                "created_at": "2026-08-18T14:22:00Z",
                "created_at_i": 1787062920,
                "text": None,
            },
            {
                "id": "50155890",
                "title": f"{label}: Why launch demos break on cold containers and flaky scripts",
                "url": "https://notes.example.org/cold-demos",
                "hn_url": "https://news.ycombinator.com/item?id=50155890",
                "author": "infra_kai",
                "points": 176,
                "comments": 89,
                "created_at": "2026-09-09T17:45:00Z",
                "created_at_i": 1788975900,
                "text": None,
            },
            {
                "id": "50188902",
                "title": "Ask HN: What tools actually save time on Show HN launch day?",
                "url": None,
                "hn_url": "https://news.ycombinator.com/item?id=50188902",
                "author": "indie_ops",
                "points": 143,
                "comments": 97,
                "created_at": "2026-10-02T16:10:00Z",
                "created_at_i": 1790957400,
                "text": None,
            },
        ]
        return (
            {
                "object": "action_result",
                "ref": "io.b3os/hacker-news/search@1.0.1",
                "output": {
                    "stories": stories[:hits_per_page],
                    "total": len(stories),
                    "page": 0,
                    "pages": 1,
                },
                "timing": {"total_ms": 11.8},
            },
            11.8,
        )

    async def render_screenshot(
        self,
        url: str,
        *,
        width: int = 1440,
        height: int = 900,
        fmt: str = "png",
        dpr: int = 1,
        wait_until: str = "auto",
        wait_for_ms: int = 300,
        style: dict[str, str] | None = None,
    ) -> tuple[dict[str, Any], float]:
        label = "MOBILE CAPTURE" if width <= 480 else "DESKTOP CAPTURE"
        art_id = f"art_demo_shot_{width}x{height}"
        return (
            {
                "id": f"shot_demo_{width}x{height}",
                "object": "screenshot",
                "status": "succeeded",
                "width": width,
                "height": height,
                "format": "svg",
                "final_url": url,
                "status_code": 200,
                "artifacts": [
                    {
                        "id": art_id,
                        "object": "artifact",
                        "kind": "image",
                        "content_type": "image/svg+xml",
                        "width": width,
                        "height": height,
                        "bytes": 960,
                        "url": self._svg_data_uri(label, url, width, height),
                    }
                ],
                "warnings": ["demo_mode: Offline SVG preview generated instead of live browser render."],
                "timing": {"total_ms": 18.5},
            },
            18.5,
        )

    async def create_render_video(
        self,
        url: str,
        *,
        beats: list[dict[str, Any]],
        formats: list[str] | None = None,
    ) -> tuple[dict[str, Any], float, int | None]:
        vid_id = f"vid_demo_{int(time.time() * 1000) % 1000000}"
        clean_beats = sanitize_video_beats(beats)
        self._video_polls[vid_id] = 0
        self._video_beats[vid_id] = clean_beats
        return (
            {
                "id": vid_id,
                "object": "video",
                "status": "queued",
                "queue_position": 1,
                "source": {"url": url},
                "beats": clean_beats,
            },
            9.4,
            1,
        )

    async def get_render_video(self, video_id: str) -> tuple[dict[str, Any], float]:
        step = self._video_polls.get(video_id, 0) + 1
        self._video_polls[video_id] = step
        beats = self._video_beats.get(video_id) or sanitize_video_beats(None)
        total_steps = max(2, len(beats))
        if step == 1:
            return (
                {
                    "id": video_id,
                    "object": "video",
                    "status": "running",
                    "progress": {"completed": max(1, total_steps // 2), "total": total_steps, "unit": "beats"},
                    "beats": beats,
                },
                7.2,
            )
        return (
            {
                "id": video_id,
                "object": "video",
                "status": "succeeded",
                "progress": {"completed": total_steps, "total": total_steps, "unit": "beats"},
                "beats": beats,
                "result": {
                    "duration_ms": 9400,
                    "width": 1280,
                    "height": 720,
                    "fps": 24,
                    "artifacts": [
                        {
                            "id": "art_demo_poster",
                            "object": "artifact",
                            "kind": "poster",
                            "content_type": "image/svg+xml",
                            "width": 1280,
                            "height": 720,
                            "duration_ms": None,
                            "bytes": 1024,
                            "url": self._svg_data_uri("VIDEO POSTER", video_id, 1280, 720),
                            "url_expires_at": None,
                            "expires_at": None,
                        }
                    ],
                    "warnings": ["demo_mode: Live MP4/GIF recording requires a B3IQ Render gateway."],
                },
            },
            8.6,
        )

    async def get_render_artifact_url(self, artifact_id: str) -> str | None:
        return None

    async def fetch_render_artifact(
        self,
        artifact_id: str,
        filename: str,
        *,
        range_header: str | None = None,
    ) -> httpx.Response:
        if artifact_id.startswith("art_demo_"):
            data = self._svg_bytes(artifact_id, filename, 1280, 720)
            return httpx.Response(
                200,
                content=data,
                headers={"content-type": "image/svg+xml", "content-length": str(len(data))},
            )
        raise B3IQAPIError(
            stage="artifact_proxy",
            endpoint=f"/v1/render/artifacts/{artifact_id}/content/{filename}",
            status_code=404,
            code="artifact_not_found",
            message=f"Demo artifact {artifact_id} not found",
        )

    async def chat_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema_name: str,
        json_schema: dict[str, Any],
        stage: str = "synthesize",
        temperature: float = 0.25,
        max_tokens: int = 2800,
    ) -> tuple[dict[str, Any], dict[str, Any], float]:
        # Extract product name and URL hints from user prompt for crisp demo output
        m_name = re.search(r"Product Name:\s*(.+)", user_prompt)
        m_url = re.search(r"Target URL:\s*(.+)", user_prompt)
        product = (m_name.group(1).strip() if m_name else "Launch Product")[:48]
        url = (m_url.group(1).strip() if m_url else "https://example.dev")[:120]
        host = (urlparse(url).netloc or url).removeprefix("www.")

        if schema_name == "launch_research_plan":
            return (
                {
                    "product_name": product,
                    "tagline": f"{product} ships reproducible developer previews from one YAML file.",
                    "category": "developer infrastructure",
                    "hn_query": f"{product} developer preview sandbox",
                    "show_hn_query": "developer preview sandbox CLI",
                    "demo_goal": (
                        f"Open {host}, linger on the hero headline and main CTA, scroll through core capabilities, "
                        "and end on pricing and docs links."
                    ),
                    "key_claims": [
                        "Single-file manifest with lockfile-pinned builds",
                        "Runtime egress deny with volume persistence",
                        "Transparent pricing with built-in spend cap",
                    ],
                },
                {"model": "demo/offline", "usage": {"prompt_tokens": 0, "completion_tokens": 0}},
                12.0,
            )

        title = f"Show HN: {product} – Isolated workflow previews from one manifest"
        if len(title) > 80:
            title = f"Show HN: {product[:32]} – Reproducible workflow previews"

        kit = {
            "product_summary": (
                f"{product} ({host}) gives developers reproducible builds, isolated runtime defaults, "
                "and transparent pricing without stitching together third-party glue."
            ),
            "positioning_angle": (
                "HN builders repeatedly complain about flaky Docker-in-Docker demos and surprise cloud bills. "
                f"{product} wins by leading with deterministic lockfile builds, zero external keys, and a hard spend cap."
            ),
            "show_hn": {
                "title": title[:80],
                "body": (
                    f"Hi HN — I built {product} ({url}) because spinning up a reliable live preview still takes "
                    "too much YAML glue and secret juggling.\n\n"
                    "The architecture keeps runtime egress closed by default, persists state to a mounted SQLite volume, "
                    "and puts a hard spend cap on public ports before anything reaches the internet. Every build runs "
                    "from your lockfile so the deployed binary matches local tests.\n\n"
                    "Right now the main tradeoff is single-worker SQLite simplicity over multi-region writes. "
                    "Would love feedback on where that ceiling hits your real projects first."
                ),
                "first_comment_tips": [
                    "Link directly to the manifest file and architecture diagram in your first reply.",
                    "Share one concrete cold-start or build duration number measured from your own logs.",
                    "Answer pricing and lock-in questions with plain numbers and self-hosting steps.",
                ],
            },
            "x_thread": [
                {
                    "index": 1,
                    "text": f"Shipped {product}: point it at a repo and get an isolated preview with lockfile builds and a hard spend cap. Live at {url}",
                    "media_hint": "Attach the 12-second Render MP4 demo clip",
                },
                {
                    "index": 2,
                    "text": "Most launch demos break on launch day for two boring reasons: drifting container dependencies and uncapped API keys. We locked both down by default.",
                    "media_hint": "Attach Desktop 1440px hero screenshot",
                },
                {
                    "index": 3,
                    "text": "How it works: one declarative manifest, lockfile-only install step, runtime egress denied, and SQLite WAL mounted on a persistent volume.",
                    "media_hint": "Attach OG summary card SVG",
                },
                {
                    "index": 4,
                    "text": "Tradeoff we chose on purpose: single-node SQLite first instead of distributed coordination. Zero external DB setup, sub-millisecond reads, easy backup.",
                    "media_hint": "Attach Mobile 390px screenshot",
                },
                {
                    "index": 5,
                    "text": f"Source is Apache-2.0 and runs locally or in one command. Try it here and tell us what breaks: {url}",
                    "media_hint": "Include direct link card",
                },
            ],
            "social_blurbs": {
                "product_hunt_tagline": f"Reproducible {product[:26]} previews from one manifest"[:60],
                "product_hunt_maker_comment": (
                    f"We built {product} to cut launch-day infrastructure busywork. Instead of wiring separate preview "
                    "runners, secret vaults, and monitoring scripts, you declare one manifest and ship with built-in "
                    "persistence and spend limits."
                ),
                "linkedin_post": (
                    f"We just released {product} ({url}). Teams kept losing hours to brittle staging containers and "
                    "unbounded demo bills right before a launch. This release locks builds to repo lockfiles, isolates "
                    "runtime network egress, and persists state on a mounted SQLite volume. Happy to hear what teams "
                    "run into when testing it on real repos."
                ),
                "changelog_blurb": (
                    f"{product} is now live at {url} with lockfile-pinned builds, isolated runtime defaults, "
                    "persistent SQLite storage, and one-command deployment."
                ),
            },
            "competitor_matrix": [
                {
                    "competitor": "Docker-in-Docker CI previews",
                    "hn_signal": "Show HN: Fast preview sandboxes without Docker-in-Docker (284 pts)",
                    "strength": "Familiar container tooling across existing pipelines.",
                    "gap_or_pain": "Slow cold starts, privileged daemon risk, and brittle volume cleanup.",
                    "our_edge": f"{product} runs isolated builds with pinned lockfiles and zero host daemon.",
                    "hn_url": "https://news.ycombinator.com/item?id=50120411",
                },
                {
                    "competitor": "Ad-hoc cloud scripts",
                    "hn_signal": "Why launch demos break on cold containers and flaky scripts (176 pts)",
                    "strength": "Full control over raw VMs and networking.",
                    "gap_or_pain": "Manual secret rotation, no spend caps, and fragile launch-day patches.",
                    "our_edge": "Single declarative manifest with built-in spend cap and readiness probes.",
                    "hn_url": "https://news.ycombinator.com/item?id=50155890",
                },
                {
                    "competitor": "Manual launch playbooks",
                    "hn_signal": "Ask HN: What tools actually save time on Show HN launch day? (143 pts)",
                    "strength": "Tailored copy crafted by hand for every channel.",
                    "gap_or_pain": "Hours spent recording videos, cropping screenshots, and checking HN threads.",
                    "our_edge": "Generates grounded media, HN benchmarking, and channel-ready drafts in one run.",
                    "hn_url": "https://news.ycombinator.com/item?id=50188902",
                },
            ],
            "launch_checklist": [
                {
                    "id": "chk-1",
                    "phase": "Pre-Launch",
                    "task": "Verify live demo URL without login walls",
                    "detail": "HN readers close tabs within 5 seconds if a signup gate blocks the product.",
                    "done": False,
                },
                {
                    "id": "chk-2",
                    "phase": "Pre-Launch",
                    "task": "Trim MP4 demo clip under 25 seconds",
                    "detail": "Confirm the Render MP4 opens directly on the working UI with zero blank frames.",
                    "done": False,
                },
                {
                    "id": "chk-3",
                    "phase": "Pre-Launch",
                    "task": "Verify OG image and meta description",
                    "detail": "Upload the 1200x630 OG card and test unfurls on X, Slack, and LinkedIn.",
                    "done": False,
                },
                {
                    "id": "chk-4",
                    "phase": "Launch",
                    "task": "Post Show HN between 08:30 and 10:30 US Eastern",
                    "detail": "Paste the maker comment immediately after submitting the URL.",
                    "done": False,
                },
                {
                    "id": "chk-5",
                    "phase": "Launch",
                    "task": "Publish X thread with MP4 attached to post 1",
                    "detail": "Keep link in post 1 or reply so the video preview fills the card.",
                    "done": False,
                },
                {
                    "id": "chk-6",
                    "phase": "Post-Launch",
                    "task": "Respond to every technical HN comment in the first 3 hours",
                    "detail": "Cite benchmarks, tradeoffs, and architecture decisions directly.",
                    "done": False,
                },
            ],
            "og_card": {
                "eyebrow": "SHOW HN LAUNCH KIT",
                "headline": f"{product}: Reproducible previews without secret sprawl",
                "subline": f"Live media, HN teardown, and launch copy generated for {host}.",
                "metrics": [
                    {"label": "TARGET", "value": host[:22]},
                    {"label": "HN SIGNALS", "value": "3 THREADS"},
                    {"label": "ASSETS", "value": "VIDEO + COPY"},
                ],
            },
        }
        return kit, {"model": "demo/offline", "usage": {"prompt_tokens": 0, "completion_tokens": 0}}, 18.0
