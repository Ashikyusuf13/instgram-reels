"""Syncs posts/*/metadata.json into web/public/data/posts.json for the Vercel mobile dashboard."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from common import CONFIG_DIR, POSTS_DIR, ROOT_DIR, load_brand_config, load_json, save_json

MANIFEST_PATH = ROOT_DIR / "web" / "public" / "data" / "posts.json"


def build_manifest() -> dict[str, Any]:
    brand = load_brand_config()
    peak = load_json(CONFIG_DIR / "peak_times.json", default={})
    entries: list[dict[str, Any]] = []

    if POSTS_DIR.exists():
        for post_dir in sorted(POSTS_DIR.iterdir(), reverse=True):
            if not post_dir.is_dir():
                continue
            meta = load_json(post_dir / "metadata.json", default={})
            script = load_json(post_dir / "script.json", default={})
            caption_path = post_dir / "caption.txt"
            caption = caption_path.read_text(encoding="utf-8").strip() if caption_path.exists() else script.get("caption", "")
            public_urls = meta.get("public_urls") or {}

            entries.append(
                {
                    "date": post_dir.name,
                    "status": meta.get("status", "draft"),
                    "topic": meta.get("topic") or script.get("topic") or post_dir.name,
                    "pillar": meta.get("pillar") or script.get("pillar"),
                    "hook": script.get("hook", ""),
                    "narration": script.get("narration", ""),
                    "cta": script.get("cta", ""),
                    "cover_title": script.get("cover_title", ""),
                    "caption": caption,
                    "hashtags": script.get("hashtags", []),
                    "video_url": public_urls.get("video_url"),
                    "cover_url": public_urls.get("cover_url"),
                    "storage_provider": public_urls.get("provider"),
                    "validation": meta.get("validation"),
                    "recommended_post_time": meta.get("recommended_post_time") or peak.get("recommended_slot"),
                    "next_recommended_post_at": meta.get("next_recommended_post_at") or peak.get("next_recommended_post_at"),
                    "peak_time_source": meta.get("peak_time_source") or peak.get("source"),
                    "ig_media_id": meta.get("ig_media_id"),
                    "permalink": meta.get("permalink"),
                    "published_at": meta.get("published_at"),
                    "updated_at": meta.get("updated_at"),
                    "last_edit_instruction": script.get("last_edit_instruction"),
                }
            )

    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "brand_name": brand.get("brand_name", "Instagram Reels"),
        "niche": brand.get("niche", ""),
        "timezone": peak.get("timezone", brand.get("posting", {}).get("timezone", "Asia/Kolkata")),
        "peak_times": {
            "source": peak.get("source", "fallback_defaults"),
            "recommended_slot": peak.get("recommended_slot", "12:30"),
            "top_slots": peak.get("top_slots", ["12:30", "18:30", "20:30"]),
            "posts_analyzed": peak.get("posts_analyzed", 0),
        },
        "posts": entries,
    }
    save_json(MANIFEST_PATH, manifest)
    print(f"[manifest] Updated {MANIFEST_PATH} ({len(entries)} posts)")
    return manifest


if __name__ == "__main__":
    build_manifest()
