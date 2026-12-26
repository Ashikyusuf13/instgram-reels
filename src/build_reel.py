"""End-to-end Reel builder supporting full builds, selective rebuilds, draft upload & manifest sync."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone

from common import get_post_dir, load_json, save_json
from generate_assets import generate_assets, generate_cover_image
from generate_audio import generate_audio
from generate_captions import generate_captions
from optimize_timing import optimize_timing
from render_reel import render_reel
from update_manifest import build_manifest
from upload_storage import has_storage_configured, upload_post_media
from validate_media import inspect_mp4


def build_reel(
    date_str: str,
    only: str | None = None,
    voice: str | None = None,
    rate: str | None = None,
    fallback_assets: bool = False,
    caption_engine: str = "edge-tts",
    upload_draft: bool = False,
) -> None:
    post_dir = get_post_dir(date_str)
    script = load_json(post_dir / "script.json")

    if only in (None, "audio"):
        generate_audio(post_dir, voice_override=voice, rate_override=rate)

    if only in (None, "assets"):
        generate_assets(post_dir, force_fallback=fallback_assets)
    elif only == "cover":
        title = script.get("cover_title") or script.get("hook") or script.get("topic") or "Daily Reel"
        generate_cover_image(post_dir, title)

    if only in (None, "captions"):
        generate_captions(post_dir, engine=caption_engine)

    if only in (None, "render", "audio", "assets", "captions"):
        render_reel(post_dir)

    reel_path = post_dir / "reel.mp4"
    validation = inspect_mp4(reel_path)
    timing = optimize_timing()

    # Ensure caption.txt exists from script.json if caller didn't pre-write it
    caption_path = post_dir / "caption.txt"
    if not caption_path.exists() and script.get("caption"):
        hashtags = " ".join(script.get("hashtags", []))
        full_caption = f"{script['caption'].strip()}\n\n{hashtags}".strip()
        caption_path.write_text(full_caption + "\n", encoding="utf-8")

    meta_path = post_dir / "metadata.json"
    meta = load_json(meta_path, default={})
    if meta.get("status") != "published":
        meta["status"] = "draft"

    if upload_draft:
        if has_storage_configured():
            try:
                urls = upload_post_media(date_str, post_dir)
                meta["public_urls"] = urls
            except Exception as exc:
                print(f"[build] Warning: draft upload failed ({exc}); continuing with local files.")
        else:
            print("[build] Note: No BLOB_READ_WRITE_TOKEN or R2_* set — skipping draft cloud upload.")

    meta.update(
        {
            "date": date_str,
            "topic": script.get("topic"),
            "pillar": script.get("pillar"),
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "validation": validation,
            "recommended_post_time": timing.get("recommended_slot"),
            "next_recommended_post_at": timing.get("next_recommended_post_at"),
            "peak_time_source": timing.get("source"),
        }
    )
    save_json(meta_path, meta)
    build_manifest()

    print(f"[build] Done for {date_str} | Valid={validation['ok']} | Best time={timing.get('recommended_slot')}")
    if not validation["ok"]:
        raise SystemExit(f"Validation failed: {validation['errors']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build or selectively regenerate an Instagram Reel draft")
    parser.add_argument("--date", required=True, help="Post folder date (YYYY-MM-DD)")
    parser.add_argument("--only", choices=["audio", "assets", "cover", "captions", "render"])
    parser.add_argument("--voice", help="Override edge-tts voice ID")
    parser.add_argument("--rate", help="Override speech rate (e.g. +10%)")
    parser.add_argument("--fallback-assets", action="store_true", help="Use local gradient clips instead of stock APIs")
    parser.add_argument("--caption-engine", choices=["edge-tts", "whisperx"], default="edge-tts")
    parser.add_argument("--upload-draft", action="store_true", help="Upload draft MP4/cover to Vercel Blob or R2 for mobile preview")
    args = parser.parse_args()
    build_reel(
        date_str=args.date,
        only=args.only,
        voice=args.voice,
        rate=args.rate,
        fallback_assets=args.fallback_assets,
        caption_engine=args.caption_engine,
        upload_draft=args.upload_draft,
    )


if __name__ == "__main__":
    main()
