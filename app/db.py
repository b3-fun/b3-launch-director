"""SQLite persistence layer (WAL mode) for launch kits and SSE event logs."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _loads(raw: str | None, default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return default


class KitStore:
    """Thread-safe SQLite store persisted on the mounted B3IQ volume."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(
            str(self.db_path),
            check_same_thread=False,
            isolation_level=None,
        )
        self._conn.row_factory = sqlite3.Row
        self._configure()
        self._init_schema()
        self.recover_interrupted_kits()

    def _configure(self) -> None:
        with self._lock:
            self._conn.execute("PRAGMA journal_mode = WAL;")
            self._conn.execute("PRAGMA synchronous = NORMAL;")
            self._conn.execute("PRAGMA foreign_keys = ON;")
            self._conn.execute("PRAGMA busy_timeout = 5000;")

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS kits (
                    id TEXT PRIMARY KEY,
                    url TEXT NOT NULL,
                    final_url TEXT,
                    product_name TEXT NOT NULL,
                    audience TEXT,
                    demo_goal TEXT,
                    record_video INTEGER NOT NULL DEFAULT 1,
                    status TEXT NOT NULL DEFAULT 'queued',
                    stage TEXT NOT NULL DEFAULT 'queued',
                    progress_pct INTEGER NOT NULL DEFAULT 0,
                    demo_mode INTEGER NOT NULL DEFAULT 0,
                    scrape_json TEXT,
                    hn_json TEXT,
                    media_json TEXT,
                    kit_json TEXT,
                    og_svg TEXT,
                    hygiene_json TEXT,
                    warnings_json TEXT NOT NULL DEFAULT '[]',
                    error_json TEXT,
                    trace_json TEXT NOT NULL DEFAULT '[]',
                    duration_ms REAL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    completed_at TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_kits_created_at
                    ON kits(created_at DESC);

                CREATE TABLE IF NOT EXISTS kit_events (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    kit_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (kit_id) REFERENCES kits(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_kit_events_kit_seq
                    ON kit_events(kit_id, seq);
                """
            )

    def recover_interrupted_kits(self) -> int:
        """Mark any queued/running kits left over from a prior crashed process as failed."""
        now = utc_now_iso()
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, stage FROM kits WHERE status IN ('queued', 'running')"
            ).fetchall()
            if not rows:
                return 0
            for row in rows:
                kit_id = str(row["id"])
                stage = str(row["stage"] or "interrupted")
                err = {
                    "stage": stage,
                    "endpoint": "director",
                    "code": "server_restart",
                    "message": "Interrupted by server restart",
                    "detail": "Interrupted by server restart",
                }
                self._conn.execute(
                    """
                    UPDATE kits
                    SET status = 'failed',
                        error_json = ?,
                        updated_at = ?,
                        completed_at = ?
                    WHERE id = ? AND status IN ('queued', 'running')
                    """,
                    (_dumps(err), now, now, kit_id),
                )
                try:
                    self._conn.execute(
                        """
                        INSERT INTO kit_events (kit_id, event_type, stage, payload_json, created_at)
                        VALUES (?, 'kit.failed', ?, ?, ?)
                        """,
                        (
                            kit_id,
                            stage,
                            _dumps({"error": err, "message": "Interrupted by server restart"}),
                            now,
                        ),
                    )
                except sqlite3.IntegrityError:
                    pass
            return len(rows)

    def ping(self) -> bool:
        with self._lock:
            try:
                row = self._conn.execute("SELECT 1").fetchone()
                return bool(row and row[0] == 1)
            except sqlite3.Error:
                return False

    def close(self) -> None:
        with self._lock:
            try:
                self._conn.execute("PRAGMA wal_checkpoint(PASSIVE);")
            except sqlite3.Error:
                pass
            self._conn.close()

    def create_kit(
        self,
        *,
        url: str,
        product_name: str,
        audience: str | None,
        demo_goal: str | None,
        record_video: bool,
        demo_mode: bool,
    ) -> dict[str, Any]:
        kit_id = f"kit_{uuid.uuid4().hex[:14]}"
        now = utc_now_iso()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO kits (
                    id, url, final_url, product_name, audience, demo_goal,
                    record_video, status, stage, progress_pct, demo_mode,
                    warnings_json, trace_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 'queued', 'queued', 0, ?, '[]', '[]', ?, ?)
                """,
                (
                    kit_id,
                    url,
                    url,
                    product_name,
                    audience,
                    demo_goal,
                    1 if record_video else 0,
                    1 if demo_mode else 0,
                    now,
                    now,
                ),
            )
        return self.get_kit(kit_id)  # type: ignore[return-value]

    def update_kit(self, kit_id: str, **fields: Any) -> dict[str, Any] | None:
        if not fields:
            return self.get_kit(kit_id)
        allowed_json = {
            "scrape": "scrape_json",
            "hn": "hn_json",
            "media": "media_json",
            "kit": "kit_json",
            "hygiene": "hygiene_json",
            "warnings": "warnings_json",
            "error": "error_json",
            "trace": "trace_json",
        }
        allowed_scalar = {
            "final_url",
            "product_name",
            "audience",
            "demo_goal",
            "status",
            "stage",
            "progress_pct",
            "og_svg",
            "duration_ms",
            "completed_at",
        }
        cols: list[str] = []
        vals: list[Any] = []
        for k, v in fields.items():
            if k in allowed_json:
                cols.append(f"{allowed_json[k]} = ?")
                vals.append(None if v is None else _dumps(v))
            elif k in allowed_scalar:
                cols.append(f"{k} = ?")
                vals.append(v)
        if not cols:
            return self.get_kit(kit_id)
        cols.append("updated_at = ?")
        vals.append(utc_now_iso())
        vals.append(kit_id)
        with self._lock:
            self._conn.execute(f"UPDATE kits SET {', '.join(cols)} WHERE id = ?", vals)
        return self.get_kit(kit_id)

    def append_event(
        self,
        kit_id: str,
        *,
        event_type: str,
        stage: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO kit_events (kit_id, event_type, stage, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (kit_id, event_type, stage, _dumps(payload), now),
            )
            seq = cur.lastrowid
        return {
            "seq": seq,
            "kit_id": kit_id,
            "event_type": event_type,
            "stage": stage,
            "payload": payload,
            "created_at": now,
        }

    def list_events(self, kit_id: str, *, after_seq: int = 0) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT seq, kit_id, event_type, stage, payload_json, created_at
                FROM kit_events
                WHERE kit_id = ? AND seq > ?
                ORDER BY seq ASC
                """,
                (kit_id, after_seq),
            ).fetchall()
        return [
            {
                "seq": r["seq"],
                "kit_id": r["kit_id"],
                "event_type": r["event_type"],
                "stage": r["stage"],
                "payload": _loads(r["payload_json"], {}),
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def _row_to_summary(self, row: sqlite3.Row) -> dict[str, Any]:
        kit_data = _loads(row["kit_json"], {}) or {}
        media = _loads(row["media_json"], {}) or {}
        hygiene = _loads(row["hygiene_json"], {}) or {}
        video = media.get("video") or {}
        return {
            "id": row["id"],
            "url": row["url"],
            "final_url": row["final_url"] or row["url"],
            "product_name": row["product_name"],
            "audience": row["audience"],
            "demo_goal": row["demo_goal"],
            "record_video": bool(row["record_video"]),
            "status": row["status"],
            "stage": row["stage"],
            "progress_pct": row["progress_pct"],
            "demo_mode": bool(row["demo_mode"]),
            "show_hn_title": (kit_data.get("show_hn") or {}).get("title"),
            "has_video": bool(video.get("mp4_url") or video.get("proxy_mp4_url")),
            "hygiene_score": hygiene.get("score"),
            "duration_ms": row["duration_ms"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "completed_at": row["completed_at"],
        }

    def _row_to_full(self, row: sqlite3.Row) -> dict[str, Any]:
        summary = self._row_to_summary(row)
        summary.update(
            {
                "scrape": _loads(row["scrape_json"], None),
                "hn": _loads(row["hn_json"], None),
                "media": _loads(row["media_json"], None),
                "kit": _loads(row["kit_json"], None),
                "hygiene": _loads(row["hygiene_json"], None),
                "warnings": _loads(row["warnings_json"], []),
                "error": _loads(row["error_json"], None),
                "trace": _loads(row["trace_json"], []),
                "has_og_svg": bool(row["og_svg"]),
            }
        )
        return summary

    def list_kits(self, *, query: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        safe_limit = max(1, min(200, limit))
        with self._lock:
            if query and query.strip():
                like = f"%{query.strip().lower()}%"
                rows = self._conn.execute(
                    """
                    SELECT * FROM kits
                    WHERE lower(product_name) LIKE ? OR lower(url) LIKE ? OR lower(coalesce(audience, '')) LIKE ?
                    ORDER BY created_at DESC
                    LIMIT ?
                    """,
                    (like, like, like, safe_limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM kits ORDER BY created_at DESC LIMIT ?",
                    (safe_limit,),
                ).fetchall()
        return [self._row_to_summary(r) for r in rows]

    def get_kit(self, kit_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM kits WHERE id = ?", (kit_id,)).fetchone()
        if not row:
            return None
        return self._row_to_full(row)

    def get_og_svg(self, kit_id: str) -> str | None:
        with self._lock:
            row = self._conn.execute("SELECT og_svg FROM kits WHERE id = ?", (kit_id,)).fetchone()
        if not row or not row["og_svg"]:
            return None
        return str(row["og_svg"])

    def update_checklist_item(self, kit_id: str, item_id: str, done: bool) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT kit_json FROM kits WHERE id = ?", (kit_id,)).fetchone()
            if not row:
                return None
            kit_data = _loads(row["kit_json"], None)
            if not isinstance(kit_data, dict):
                return None
            checklist = kit_data.get("launch_checklist") or []
            matched = False
            for item in checklist:
                if isinstance(item, dict) and str(item.get("id")) == item_id:
                    item["done"] = bool(done)
                    matched = True
                    break
            if not matched:
                return None
            self._conn.execute(
                "UPDATE kits SET kit_json = ?, updated_at = ? WHERE id = ?",
                (_dumps(kit_data), utc_now_iso(), kit_id),
            )
        return self.get_kit(kit_id)

    def delete_kit(self, kit_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM kits WHERE id = ?", (kit_id,))
            return cur.rowcount > 0

    def find_artifact_direct_url(self, artifact_id: str) -> str | None:
        """Look up a stored signed direct_url for a Render artifact across saved kits."""
        if not artifact_id:
            return None
        with self._lock:
            rows = self._conn.execute(
                "SELECT media_json FROM kits WHERE media_json IS NOT NULL AND media_json LIKE ? ORDER BY created_at DESC LIMIT 20",
                (f"%{artifact_id}%",),
            ).fetchall()

        def _walk(node: Any) -> str | None:
            if isinstance(node, dict):
                if str(node.get("artifact_id") or node.get("id") or "") == artifact_id:
                    for k in ("direct_url", "url"):
                        val = str(node.get(k) or "").strip()
                        if val.startswith(("https://", "http://")):
                            return val
                for v in node.values():
                    found = _walk(v)
                    if found:
                        return found
            elif isinstance(node, list):
                for item in node:
                    found = _walk(item)
                    if found:
                        return found
            return None

        for row in rows:
            found = _walk(_loads(row["media_json"], None))
            if found:
                return found
        return None
