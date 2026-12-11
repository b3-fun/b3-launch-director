"""Environment-driven runtime settings for B3IQ Launch Director."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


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

    @property
    def db_path(self) -> Path:
        return self.data_dir / "launch_director.db"

    @classmethod
    def from_env(cls) -> "Settings":
        api_url = (os.getenv("B3IQ_API_URL") or "http://127.0.0.1:7700").strip().rstrip("/")
        api_key = (os.getenv("B3IQ_API_KEY") or "").strip()
        model = (os.getenv("B3IQ_MODEL") or "b3os/default").strip() or "b3os/default"
        data_dir = Path((os.getenv("DATA_DIR") or "./data").strip())
        demo_mode = _env_bool("DEMO_MODE", False)
        timeout_s = float(os.getenv("HTTP_TIMEOUT_S") or "90")
        poll_interval_s = float(os.getenv("VIDEO_POLL_INTERVAL_S") or "2.0")
        poll_timeout_s = float(os.getenv("VIDEO_POLL_TIMEOUT_S") or "240.0")
        return cls(
            b3iq_api_url=api_url,
            b3iq_api_key=api_key,
            b3iq_model=model,
            data_dir=data_dir,
            demo_mode=demo_mode,
            http_timeout_s=max(5.0, timeout_s),
            video_poll_interval_s=max(0.05, poll_interval_s),
            video_poll_timeout_s=max(5.0, poll_timeout_s),
        )
