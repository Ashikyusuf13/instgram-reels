"""Upload approved Reel MP4 & cover image to Cloudflare R2 / S3-compatible storage."""

from __future__ import annotations

import os
from pathlib import Path

import boto3


def _build_s3_client():
    account_id = os.getenv("R2_ACCOUNT_ID", "").strip()
    access_key = os.getenv("R2_ACCESS_KEY_ID", "").strip()
    secret_key = os.getenv("R2_SECRET_ACCESS_KEY", "").strip()
    if not (account_id and access_key and secret_key):
        raise RuntimeError(
            "Missing R2 credentials in .env (R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY)."
        )
    endpoint = f"https://{account_id}.r2.cloudflarestorage.com"
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name="auto",
    )


def upload_public_file(local_path: Path, remote_key: str, content_type: str) -> str:
    bucket = os.getenv("R2_BUCKET", "").strip()
    public_base = os.getenv("R2_PUBLIC_BASE_URL", "").strip().rstrip("/")
    if not (bucket and public_base):
        raise RuntimeError("Missing R2_BUCKET or R2_PUBLIC_BASE_URL in .env.")

    client = _build_s3_client()
    client.upload_file(
        str(local_path),
        bucket,
        remote_key,
        ExtraArgs={"ContentType": content_type},
    )
    return f"{public_base}/{remote_key.lstrip('/')}"


def upload_post_media(date_str: str, post_dir: Path) -> dict[str, str]:
    reel_path = post_dir / "reel.mp4"
    cover_path = post_dir / "cover.jpg"
    if not reel_path.exists():
        raise FileNotFoundError(f"Missing Reel video: {reel_path}")

    video_url = upload_public_file(reel_path, f"reels/{date_str}/reel.mp4", "video/mp4")
    urls = {"video_url": video_url}
    if cover_path.exists():
        urls["cover_url"] = upload_public_file(cover_path, f"reels/{date_str}/cover.jpg", "image/jpeg")
    print(f"[storage] Uploaded public URLs: {urls}")
    return urls
