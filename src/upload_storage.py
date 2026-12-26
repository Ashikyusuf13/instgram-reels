"""Public HTTPS media uploader supporting Vercel Blob (recommended) & Cloudflare R2."""

from __future__ import annotations

import os
from pathlib import Path

import requests


def has_storage_configured() -> bool:
    if os.getenv("BLOB_READ_WRITE_TOKEN", "").strip():
        return True
    return all(
        os.getenv(k, "").strip()
        for k in ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET", "R2_PUBLIC_BASE_URL")
    )


def _upload_vercel_blob(local_path: Path, remote_key: str, content_type: str) -> str:
    token = os.getenv("BLOB_READ_WRITE_TOKEN", "").strip()
    if not token:
        raise RuntimeError("Missing BLOB_READ_WRITE_TOKEN.")

    url = f"https://blob.vercel-storage.com/{remote_key.lstrip('/')}"
    with local_path.open("rb") as f:
        resp = requests.put(
            url,
            data=f,
            headers={
                "Authorization": f"Bearer {token}",
                "x-content-type": content_type,
                "x-add-random-suffix": "0",
                "x-cache-control-max-age": "3600",
            },
            timeout=120,
        )
    resp.raise_for_status()
    data = resp.json()
    public_url = data.get("url")
    if not public_url:
        raise RuntimeError(f"Vercel Blob response missing url: {data}")
    return str(public_url)


def _upload_r2(local_path: Path, remote_key: str, content_type: str) -> str:
    import boto3

    account_id = os.getenv("R2_ACCOUNT_ID", "").strip()
    access_key = os.getenv("R2_ACCESS_KEY_ID", "").strip()
    secret_key = os.getenv("R2_SECRET_ACCESS_KEY", "").strip()
    bucket = os.getenv("R2_BUCKET", "").strip()
    public_base = os.getenv("R2_PUBLIC_BASE_URL", "").strip().rstrip("/")

    if not (account_id and access_key and secret_key and bucket and public_base):
        raise RuntimeError("Missing Cloudflare R2 environment variables.")

    client = boto3.client(
        "s3",
        endpoint_url=f"https://{account_id}.r2.cloudflarestorage.com",
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name="auto",
    )
    client.upload_file(
        str(local_path),
        bucket,
        remote_key,
        ExtraArgs={"ContentType": content_type},
    )
    return f"{public_base}/{remote_key.lstrip('/')}"


def upload_public_file(local_path: Path, remote_key: str, content_type: str) -> str:
    if os.getenv("BLOB_READ_WRITE_TOKEN", "").strip():
        return _upload_vercel_blob(local_path, remote_key, content_type)
    if os.getenv("R2_ACCOUNT_ID", "").strip():
        return _upload_r2(local_path, remote_key, content_type)
    raise RuntimeError(
        "No public storage configured. Set BLOB_READ_WRITE_TOKEN (Vercel Blob) or R2_* (Cloudflare R2)."
    )


def upload_post_media(date_str: str, post_dir: Path) -> dict[str, str]:
    reel_path = post_dir / "reel.mp4"
    cover_path = post_dir / "cover.jpg"
    if not reel_path.exists():
        raise FileNotFoundError(f"Missing Reel video: {reel_path}")

    provider = "vercel_blob" if os.getenv("BLOB_READ_WRITE_TOKEN", "").strip() else "cloudflare_r2"
    video_url = upload_public_file(reel_path, f"reels/{date_str}/reel.mp4", "video/mp4")
    urls = {"provider": provider, "video_url": video_url}
    if cover_path.exists():
        urls["cover_url"] = upload_public_file(cover_path, f"reels/{date_str}/cover.jpg", "image/jpeg")
    print(f"[storage] Uploaded via {provider}: {urls}")
    return urls
