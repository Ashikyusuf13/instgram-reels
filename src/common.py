"""Shared helpers for the Instagram Reels automation pipeline."""

from __future__ import annotations

import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT_DIR / "config"
POSTS_DIR = ROOT_DIR / "posts"
QUEUE_DIR = ROOT_DIR / "queue"
ASSETS_DIR = ROOT_DIR / "assets"

load_dotenv(ROOT_DIR / ".env")


def load_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        if default is not None:
            return default
        raise FileNotFoundError(f"JSON file not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def load_brand_config() -> dict[str, Any]:
    return load_json(CONFIG_DIR / "brand.json")


def get_post_dir(date_str: str) -> Path:
    post_dir = POSTS_DIR / date_str
    post_dir.mkdir(parents=True, exist_ok=True)
    return post_dir


def get_ffmpeg_path() -> str:
    """Return system ffmpeg if available, else bundled imageio-ffmpeg binary."""
    sys_ffmpeg = shutil.which("ffmpeg")
    if sys_ffmpeg:
        return sys_ffmpeg
    try:
        import imageio_ffmpeg  # type: ignore

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:  # pragma: no cover
        raise RuntimeError(
            "FFmpeg not found. Install FFmpeg or `pip install imageio-ffmpeg`."
        ) from exc


def get_ffprobe_path() -> str | None:
    return shutil.which("ffprobe")


def check_token_expiry_warning() -> str | None:
    """Return a warning message if IG_TOKEN_EXPIRES_AT is within 7 days."""
    raw = os.getenv("IG_TOKEN_EXPIRES_AT", "").strip()
    if not raw:
        return None
    try:
        if raw.isdigit():
            expires_at = datetime.fromtimestamp(int(raw), tz=timezone.utc)
        else:
            expires_at = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
    except ValueError:
        return f"Could not parse IG_TOKEN_EXPIRES_AT='{raw}'."

    days_left = (expires_at - datetime.now(tz=timezone.utc)).total_seconds() / 86400
    if days_left <= 0:
        return "EXPIRED: IG_ACCESS_TOKEN has expired! Refresh it in Meta Developer Dashboard."
    if days_left <= 7:
        return f"WARNING: IG_ACCESS_TOKEN expires in {days_left:.1f} days. Refresh it soon."
    return None
