"""Environment-driven runtime settings for B3IQ Launch Director."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


PLACEHOLDER_API_KEYS = frozenset(
    {
        "in-sandbox",
        "your-b3iq-api-key-here",
        "your_b3iq_api_key_here",
        "your-api-key-here",
        "your_api_key_here",
        "your-api-key",
        "your_api_key",
        "your-key-here",
        "replace-me",
        "replace_me",
        "changeme",
        "change-me",
        "change_me",
        "placeholder",
        "none",
        "null",
        "unset",
        "redacted",
        "xxx",
        "xxxx",
    }
)


def is_placeholder_api_key(key: str | None) -> bool:
    """Return True when an API key is empty or an obvious template placeholder."""
    if not key:
        return True
    cleaned = key.strip()
    if not cleaned:
        return True
    lower = cleaned.lower()
    if lower in PLACEHOLDER_API_KEYS:
        return True
    if (lower.startswith("<") and lower.endswith(">")) or (
        lower.startswith("${") and lower.endswith("}")
    ):
        return True
    if lower.startswith(("your-", "your_", "replace-", "replace_", "placeholder-", "placeholder_")):
        return True
    return False


def resolve_api_key(primary: str | None, fallback: str | None = None) -> str:
    """Pick the first real (non-placeholder) API key from primary or fallback."""
    for candidate in (primary, fallback):
        if candidate and not is_placeholder_api_key(candidate):
            return candidate.strip()
    return ""


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True, slots=True)
class Settings:
    app_name: str = "b3-launch-director"
    b3iq_api_url: str = "http://127.0.0.1:7700"
    b3iq_api_key: str = ""
    b3iq_model: str = "b3os/default"
    data_dir: Path = Path("./data")
    demo_mode: bool = False
    http_timeout_s: float = 90.0
    video_poll_interval_s: float = 2.0
    video_poll_timeout_s: float = 240.0
    retry_max_retries: int = 3
    retry_base_delay_s: float = 0.5
    retry_max_delay_s: float = 5.0

    @property
    def db_path(self) -> Path:
        return self.data_dir / "launch_director.db"

    @classmethod
    def from_env(cls) -> "Settings":
        api_url = (
            os.getenv("B3IQ_API_URL") or os.getenv("B3OS_API_URL") or "http://127.0.0.1:7700"
        ).strip().rstrip("/")
        api_key = resolve_api_key(os.getenv("B3IQ_API_KEY"), os.getenv("B3OS_API_KEY"))
        model = (os.getenv("B3IQ_MODEL") or "b3os/default").strip() or "b3os/default"
        data_dir = Path((os.getenv("DATA_DIR") or "./data").strip())
        demo_mode = _env_bool("DEMO_MODE", False)
        timeout_s = float(os.getenv("HTTP_TIMEOUT_S") or "90")
        poll_interval_s = float(os.getenv("VIDEO_POLL_INTERVAL_S") or "2.0")
        poll_timeout_s = float(os.getenv("VIDEO_POLL_TIMEOUT_S") or "240.0")
        retry_max = int(os.getenv("HTTP_RETRY_MAX") or "3")
        retry_base = float(os.getenv("HTTP_RETRY_BASE_DELAY_S") or "0.5")
        retry_cap = float(os.getenv("HTTP_RETRY_MAX_DELAY_S") or "5.0")
        return cls(
            b3iq_api_url=api_url,
            b3iq_api_key=api_key,
            b3iq_model=model,
            data_dir=data_dir,
            demo_mode=demo_mode,
            http_timeout_s=max(5.0, timeout_s),
            video_poll_interval_s=max(0.05, poll_interval_s),
            video_poll_timeout_s=max(5.0, poll_timeout_s),
            retry_max_retries=max(0, min(5, retry_max)),
            retry_base_delay_s=max(0.0, retry_base),
            retry_max_delay_s=max(0.0, min(5.0, retry_cap)),
        )
