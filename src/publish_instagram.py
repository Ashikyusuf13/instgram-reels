"""Official Meta Instagram Graph API Reels publisher with safety & idempotency guards."""

from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

from common import check_token_expiry_warning, get_post_dir, load_brand_config, load_json, save_json
from update_manifest import build_manifest
from upload_storage import upload_post_media
from validate_media import inspect_mp4


def _poll_container(base: str, container_id: str, token: str, timeout_sec: int = 180) -> None:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        resp = requests.get(
            f"{base}/{container_id}",
            params={"fields": "status_code,status", "access_token": token},
            timeout=20,
        )
        resp.raise_for_status()
        body = resp.json()
        code = body.get("status_code", "")
        print(f"[publish] Container {container_id} status={code}")
        if code == "FINISHED":
            return
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram container failed: {body}")
        time.sleep(5)
    raise TimeoutError(f"Container {container_id} did not finish within {timeout_sec}s.")


def publish_reel(
    date_str: str,
    dry_run: bool = False,
    approved: bool = False,
) -> dict[str, Any]:
    post_dir = get_post_dir(date_str)
    meta_path = post_dir / "metadata.json"
    meta = load_json(meta_path, default={})
    caption_path = post_dir / "caption.txt"
    reel_path = post_dir / "reel.mp4"

    if meta.get("status") == "published" and meta.get("ig_media_id") and not dry_run:
        raise RuntimeError(f"Post {date_str} is already published (ig_media_id={meta['ig_media_id']}).")

    if not dry_run and not approved:
        raise PermissionError(
            "Safety block: Live publishing requires --approve after you review and approve the preview."
        )

    validation = inspect_mp4(reel_path)
    if not validation["ok"]:
        raise ValueError(f"Media validation failed: {validation['errors']}")

    caption = caption_path.read_text(encoding="utf-8").strip() if caption_path.exists() else ""
    brand = load_brand_config()
    share_to_feed = bool(brand.get("posting", {}).get("share_to_feed", True))

    warning = check_token_expiry_warning()
    if warning:
        print(f"[publish] {warning}")

    if dry_run:
        result = {
            "mode": "dry_run",
            "date": date_str,
            "validation": validation,
            "caption_chars": len(caption),
            "share_to_feed": share_to_feed,
            "ready_to_publish": True,
        }
        print(f"[publish] DRY RUN OK: {result}")
        return result

    ig_user_id = os.getenv("IG_USER_ID", "").strip()
    token = os.getenv("IG_ACCESS_TOKEN", "").strip()
    version = os.getenv("IG_GRAPH_VERSION", "v22.0").strip()
    if not (ig_user_id and token):
        raise RuntimeError("Missing IG_USER_ID or IG_ACCESS_TOKEN in .env.")

    existing_urls = meta.get("public_urls") or {}
    if existing_urls.get("video_url"):
        urls = existing_urls
        print(f"[publish] Reusing already-uploaded public URLs: {urls['video_url']}")
    else:
        urls = upload_post_media(date_str, post_dir)
    base = f"https://graph.facebook.com/{version}"

    # Step 1: Create Reel container
    payload: dict[str, Any] = {
        "media_type": "REELS",
        "video_url": urls["video_url"],
        "caption": caption,
        "share_to_feed": str(share_to_feed).lower(),
        "access_token": token,
    }
    if urls.get("cover_url"):
        payload["cover_url"] = urls["cover_url"]

    create_resp = requests.post(f"{base}/{ig_user_id}/media", data=payload, timeout=30)
    create_resp.raise_for_status()
    container_id = create_resp.json()["id"]
    print(f"[publish] Created container {container_id}")

    # Step 2: Poll until Instagram finishes processing the MP4
    _poll_container(base, container_id, token)

    # Step 3: Publish the container
    pub_resp = requests.post(
        f"{base}/{ig_user_id}/media_publish",
        data={"creation_id": container_id, "access_token": token},
        timeout=30,
    )
    pub_resp.raise_for_status()
    ig_media_id = pub_resp.json()["id"]

    # Step 4: Fetch permalink (best effort)
    permalink = None
    try:
        pr = requests.get(
            f"{base}/{ig_media_id}",
            params={"fields": "permalink", "access_token": token},
            timeout=15,
        )
        if pr.ok:
            permalink = pr.json().get("permalink")
    except Exception:
        pass

    meta.update(
        {
            "date": date_str,
            "status": "published",
            "ig_media_id": ig_media_id,
            "ig_container_id": container_id,
            "permalink": permalink,
            "published_at": datetime.now(timezone.utc).isoformat(),
            "public_urls": urls,
        }
    )
    save_json(meta_path, meta)
    build_manifest()
    print(f"[publish] SUCCESS! Published Reel ID={ig_media_id} URL={permalink}")
    return meta


def main() -> None:
    parser = argparse.ArgumentParser(description="Publish approved Reel via Meta Instagram Graph API")
    parser.add_argument("--date", required=True, help="Post folder date (YYYY-MM-DD)")
    parser.add_argument("--dry-run", action="store_true", help="Validate without uploading or posting")
    parser.add_argument("--approve", action="store_true", help="Confirm user approved preview for live post")
    args = parser.parse_args()
    try:
        publish_reel(args.date, dry_run=args.dry_run, approved=args.approve)
    except Exception as exc:
        print(f"[publish] ERROR: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
