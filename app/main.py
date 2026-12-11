"""FastAPI service for B3IQ Launch Director."""

from __future__ import annotations

import asyncio
import json
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, RedirectResponse, StreamingResponse

from app import __version__
from app.b3iq_client import B3IQAPIError, B3IQClient, DemoB3IQClient
from app.config import Settings
from app.db import KitStore
from app.director import LaunchDirector
from app.exporter import build_kit_zip, render_kit_markdown, slugify
from app.models import ChecklistPatchRequest, CreateKitRequest, EvalRequest
from app.og_card import build_og_svg_from_kit

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
SAFE_ARTIFACT_ID = re.compile(r"^[A-Za-z0-9_-]{4,80}$")
SAFE_FILENAME = re.compile(r"^[A-Za-z0-9._-]{1,80}$")
TERMINAL_EVENTS = frozenset({"kit.completed", "kit.failed"})


def _sse_frame(event_type: str, data: dict[str, Any], event_id: int | None = None) -> str:
    parts: list[str] = []
    if event_id is not None:
        parts.append(f"id: {event_id}")
    parts.append(f"event: {event_type}")
    parts.append(f"data: {json.dumps(data, ensure_ascii=False)}")
    return "\n".join(parts) + "\n\n"


def create_app(
    settings: Settings | None = None,
    *,
    client: B3IQClient | None = None,
) -> FastAPI:
    cfg = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
        store = KitStore(cfg.db_path)
        api_client = client or (DemoB3IQClient(cfg) if cfg.demo_mode else B3IQClient(cfg))
        director = LaunchDirector(cfg, store, api_client)
        app_instance.state.settings = cfg
        app_instance.state.store = store
        app_instance.state.client = api_client
        app_instance.state.director = director
        try:
            yield
        finally:
            await director.shutdown()
            await api_client.aclose()
            store.close()

    app = FastAPI(
        title="B3IQ Launch Director",
        version=__version__,
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def add_cache_control(request: Request, call_next: Any) -> Response:
        response: Response = await call_next(request)
        if "cache-control" not in response.headers:
            response.headers["Cache-Control"] = "private, no-cache"
        return response

    def _store(request: Request) -> KitStore:
        return request.app.state.store

    def _director(request: Request) -> LaunchDirector:
        return request.app.state.director

    def _client(request: Request) -> B3IQClient:
        return request.app.state.client

    def _settings(request: Request) -> Settings:
        return request.app.state.settings

    # ── Health & Static UI ───────────────────────────────────────────────────

    @app.get("/healthz")
    async def healthz(request: Request) -> JSONResponse:
        store = _store(request)
        s = _settings(request)
        try:
            db_ok = bool(store.ping())
        except Exception:
            db_ok = False
        return JSONResponse(
            status_code=200 if db_ok else 503,
            content={
                "ok": db_ok,
                "app": s.app_name,
                "version": __version__,
                "db": "ok" if db_ok else "error",
                "model": s.b3iq_model,
                "demo_mode": s.demo_mode,
            },
        )

    def _static_file(filename: str, media_type: str) -> FileResponse:
        path = STATIC_DIR / filename
        if not path.is_file():
            raise HTTPException(status_code=404, detail=f"Static asset '{filename}' not found")
        return FileResponse(
            path,
            media_type=media_type,
            headers={"Cache-Control": "private, no-cache"},
        )

    @app.get("/")
    async def index() -> FileResponse:
        return _static_file("index.html", "text/html; charset=utf-8")

    @app.get("/b3iq-ui.css")
    async def b3iq_ui_css() -> FileResponse:
        return _static_file("b3iq-ui.css", "text/css; charset=utf-8")

    @app.get("/manrope.woff2")
    async def manrope_woff2() -> FileResponse:
        return _static_file("manrope.woff2", "font/woff2")

    @app.get("/geist-mono.woff2")
    async def geist_mono_woff2() -> FileResponse:
        return _static_file("geist-mono.woff2", "font/woff2")

    @app.get("/styles.css")
    async def styles_css() -> FileResponse:
        return _static_file("styles.css", "text/css; charset=utf-8")

    @app.get("/app.js")
    async def app_js() -> FileResponse:
        return _static_file("app.js", "application/javascript; charset=utf-8")

    @app.get("/favicon.svg")
    async def favicon_svg() -> FileResponse:
        return _static_file("favicon.svg", "image/svg+xml")

    @app.get("/favicon.ico")
    async def favicon_ico() -> Response:
        return Response(status_code=204, headers={"Cache-Control": "private, no-cache"})

    # ── Launch Kit CRUD & Live SSE Stream ────────────────────────────────────

    @app.post("/api/kits", status_code=201)
    async def create_kit(body: CreateKitRequest, request: Request) -> JSONResponse:
        director = _director(request)
        kit = director.start_run(
            url=body.url,
            product_name=body.product_name,
            audience=body.audience,
            demo_goal=body.demo_goal,
            record_video=body.record_video,
        )
        return JSONResponse(
            status_code=201,
            content={
                "id": kit["id"],
                "status": kit["status"],
                "stream_url": f"./api/kits/{kit['id']}/stream",
                "kit": kit,
            },
        )

    @app.get("/api/kits")
    async def list_kits(
        request: Request,
        q: str | None = Query(default=None, max_length=120),
        limit: int = Query(default=50, ge=1, le=200),
    ) -> dict[str, Any]:
        store = _store(request)
        items = store.list_kits(query=q, limit=limit)
        return {"items": items, "total": len(items)}

    @app.get("/api/kits/{kit_id}")
    async def get_kit(kit_id: str, request: Request) -> dict[str, Any]:
        kit = _store(request).get_kit(kit_id)
        if not kit:
            raise HTTPException(status_code=404, detail=f"Launch kit '{kit_id}' not found")
        return kit

    @app.delete("/api/kits/{kit_id}")
    async def delete_kit(kit_id: str, request: Request) -> dict[str, Any]:
        store = _store(request)
        director = _director(request)
        if not store.get_kit(kit_id):
            raise HTTPException(status_code=404, detail=f"Launch kit '{kit_id}' not found")
        await director.cancel_run(kit_id)
        deleted = store.delete_kit(kit_id)
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Launch kit '{kit_id}' not found")
        return {"ok": True, "deleted_id": kit_id}

    @app.patch("/api/kits/{kit_id}/checklist")
    async def patch_checklist(
        kit_id: str,
        body: ChecklistPatchRequest,
        request: Request,
    ) -> dict[str, Any]:
        updated = _store(request).update_checklist_item(kit_id, body.item_id, body.done)
        if not updated:
            raise HTTPException(
                status_code=404,
                detail=f"Launch kit '{kit_id}' or checklist item '{body.item_id}' not found",
            )
        return updated

    @app.get("/api/kits/{kit_id}/stream")
    async def stream_kit(kit_id: str, request: Request) -> StreamingResponse:
        store = _store(request)
        director = _director(request)
        kit = store.get_kit(kit_id)
        if not kit:
            raise HTTPException(status_code=404, detail=f"Launch kit '{kit_id}' not found")

        last_event_id = 0
        raw_last = request.headers.get("last-event-id")
        if raw_last and raw_last.isdigit():
            last_event_id = int(raw_last)

        async def event_generator() -> AsyncIterator[str]:
            nonlocal last_event_id
            queue = director.hub.subscribe(kit_id)
            try:
                # 1. Replay persisted events first so reconnecting clients catch up
                stored_events = store.list_events(kit_id, after_seq=last_event_id)
                for ev in stored_events:
                    last_event_id = max(last_event_id, int(ev["seq"]))
                    yield _sse_frame(ev["event_type"], ev, event_id=ev["seq"])
                    if ev["event_type"] in TERMINAL_EVENTS:
                        return

                current = store.get_kit(kit_id)
                if current and current["status"] in {"completed", "failed"}:
                    terminal_type = "kit.completed" if current["status"] == "completed" else "kit.failed"
                    yield _sse_frame(
                        terminal_type,
                        {
                            "kit_id": kit_id,
                            "event_type": terminal_type,
                            "stage": current["stage"],
                            "payload": {"status": current["status"], "error": current.get("error")},
                        },
                    )
                    return

                # 2. Live push loop with keepalive comments for reverse proxies
                while True:
                    if await request.is_disconnected():
                        return
                    try:
                        ev = await asyncio.wait_for(queue.get(), timeout=15.0)
                    except asyncio.TimeoutError:
                        yield ": keepalive\n\n"
                        latest = store.get_kit(kit_id)
                        if not latest or latest["status"] in {"completed", "failed"}:
                            return
                        continue

                    seq = int(ev.get("seq") or 0)
                    if seq and seq <= last_event_id:
                        continue
                    if seq:
                        last_event_id = seq
                    yield _sse_frame(ev["event_type"], ev, event_id=seq or None)
                    if ev["event_type"] in TERMINAL_EVENTS:
                        return
            finally:
                director.hub.unsubscribe(kit_id, queue)

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "private, no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    # ── Generated OG SVG & Export Bundles ────────────────────────────────────

    @app.get("/api/kits/{kit_id}/og.svg")
    async def get_og_svg(kit_id: str, request: Request) -> Response:
        store = _store(request)
        kit = store.get_kit(kit_id)
        if not kit:
            raise HTTPException(status_code=404, detail=f"Launch kit '{kit_id}' not found")
        svg = store.get_og_svg(kit_id) or build_og_svg_from_kit(kit)
        return Response(
            content=svg,
            media_type="image/svg+xml; charset=utf-8",
            headers={"Cache-Control": "private, no-cache"},
        )

    @app.get("/api/kits/{kit_id}/export.md")
    async def export_markdown(kit_id: str, request: Request) -> PlainTextResponse:
        kit = _store(request).get_kit(kit_id)
        if not kit:
            raise HTTPException(status_code=404, detail=f"Launch kit '{kit_id}' not found")
        md = render_kit_markdown(kit)
        slug = slugify(str(kit.get("product_name") or kit_id))
        return PlainTextResponse(
            content=md,
            media_type="text/markdown; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{slug}-launch-kit.md"',
                "Cache-Control": "private, no-cache",
            },
        )

    @app.get("/api/kits/{kit_id}/export.zip")
    async def export_zip(kit_id: str, request: Request) -> Response:
        store = _store(request)
        kit = store.get_kit(kit_id)
        if not kit:
            raise HTTPException(status_code=404, detail=f"Launch kit '{kit_id}' not found")
        og_svg = store.get_og_svg(kit_id) or build_og_svg_from_kit(kit)
        payload = build_kit_zip(kit, og_svg)
        slug = slugify(str(kit.get("product_name") or kit_id))
        return Response(
            content=payload,
            media_type="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="{slug}-launch-kit.zip"',
                "Cache-Control": "private, no-cache",
            },
        )

    # ── Render Artifact Proxy (MP4 byte-range + GIF + PNG screenshots) ───────

    @app.get("/api/artifacts/{artifact_id}/{filename}")
    async def proxy_artifact(artifact_id: str, filename: str, request: Request) -> Response:
        if not SAFE_ARTIFACT_ID.match(artifact_id) or not SAFE_FILENAME.match(filename):
            raise HTTPException(status_code=400, detail="Invalid artifact identifier or filename")
        range_header = request.headers.get("range")
        api_client = _client(request)
        # Always redirect via a fresh signed URL (including on Range requests so <video> seeking works natively).
        refreshed_url = await api_client.get_render_artifact_url(artifact_id)
        if not refreshed_url:
            # In hosted B3IQ sandboxes where the service grant has render:run (without render:read),
            # fall back to the signed direct_url returned when the Render job completed.
            refreshed_url = _store(request).find_artifact_direct_url(artifact_id)
        if refreshed_url:
            return RedirectResponse(
                url=refreshed_url,
                status_code=307,
                headers={"Cache-Control": "private, no-cache"},
            )
        try:
            upstream = await api_client.fetch_render_artifact(
                artifact_id,
                filename,
                range_header=range_header,
            )
        except B3IQAPIError as exc:
            status = exc.status_code if exc.status_code and 400 <= exc.status_code < 600 else 502
            return JSONResponse(status_code=status, content={"error": exc.to_dict()})

        resp_headers: dict[str, str] = {
            "Cache-Control": "private, no-cache",
            "X-Content-Type-Options": "nosniff",
        }
        for h in ("accept-ranges", "content-range", "content-length"):
            if h in upstream.headers:
                resp_headers[h.title()] = upstream.headers[h]
        return Response(
            content=upstream.content,
            status_code=upstream.status_code,
            media_type=upstream.headers.get("content-type", "application/octet-stream"),
            headers=resp_headers,
        )

    # ── Evaluation Endpoint (`b3iq.yaml` evals) ──────────────────────────────

    @app.post("/api/eval")
    async def run_eval(body: EvalRequest, request: Request) -> JSONResponse:
        try:
            result = await _director(request).evaluate_case(
                url=body.url,
                product_name=body.product_name,
                audience=body.audience,
                demo_goal=body.demo_goal,
                scraped_markdown=body.scraped_markdown,
                hn_stories=body.hn_stories,
            )
        except B3IQAPIError as exc:
            status = exc.status_code if exc.status_code and 400 <= exc.status_code < 600 else 502
            return JSONResponse(status_code=status, content={"error": exc.to_dict()})
        return JSONResponse(status_code=200, content=result)

    return app


app = create_app()
