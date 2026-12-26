"""Visual asset fetcher (Pexels / Pixabay) with clean fallback + cover generator."""

from __future__ import annotations

import argparse
import os
import subprocess
import textwrap
from pathlib import Path
from typing import Any

import requests
from PIL import Image, ImageDraw, ImageFont

from common import get_ffmpeg_path, get_post_dir, load_brand_config, load_json


def _pick_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/calibrib.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _download_file(url: str, dest: Path, timeout: int = 60) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, stream=True, timeout=timeout) as resp:
        resp.raise_for_status()
        with dest.open("wb") as f:
            for chunk in resp.iter_content(chunk_size=1024 * 256):
                if chunk:
                    f.write(chunk)
    return dest


def fetch_pexels_vertical(query: str, per_page: int = 4) -> list[str]:
    api_key = os.getenv("PEXELS_API_KEY", "").strip()
    if not api_key:
        return []
    resp = requests.get(
        "https://api.pexels.com/videos/search",
        headers={"Authorization": api_key},
        params={"query": query, "orientation": "portrait", "per_page": per_page, "size": "medium"},
        timeout=25,
    )
    resp.raise_for_status()
    urls: list[str] = []
    for video in resp.json().get("videos", []):
        files = video.get("video_files", [])
        portrait = [
            f
            for f in files
            if f.get("file_type") == "video/mp4"
            and (f.get("height") or 0) >= (f.get("width") or 1)
            and (f.get("height") or 0) >= 720
        ]
        if portrait:
            best = sorted(portrait, key=lambda x: abs((x.get("height") or 0) - 1920))[0]
            if best.get("link"):
                urls.append(best["link"])
    return urls


def fetch_pixabay_vertical(query: str, per_page: int = 4) -> list[str]:
    api_key = os.getenv("PIXABAY_API_KEY", "").strip()
    if not api_key:
        return []
    resp = requests.get(
        "https://pixabay.com/api/videos/",
        params={"key": api_key, "q": query, "per_page": max(3, per_page)},
        timeout=25,
    )
    resp.raise_for_status()
    urls: list[str] = []
    for hit in resp.json().get("hits", []):
        vids = hit.get("videos", {})
        chosen = vids.get("large") or vids.get("medium") or {}
        if chosen.get("url"):
            urls.append(chosen["url"])
    return urls


def _generate_gradient_bg_image(width: int, height: int, top_rgb: tuple[int, int, int], bottom_rgb: tuple[int, int, int]) -> Image.Image:
    img = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(img)
    for y in range(height):
        t = y / max(height - 1, 1)
        r = int(top_rgb[0] * (1 - t) + bottom_rgb[0] * t)
        g = int(top_rgb[1] * (1 - t) + bottom_rgb[1] * t)
        b = int(top_rgb[2] * (1 - t) + bottom_rgb[2] * t)
        draw.line([(0, y), (width, y)], fill=(r, g, b))
    # Subtle glow accent circle
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.ellipse((width // 6, height // 5, width - width // 6, height // 5 + (width * 2 // 3)), fill=(56, 189, 248, 36))
    od.ellipse((-120, height - 700, 680, height + 100), fill=(168, 85, 247, 34))
    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


def generate_fallback_clip(dest: Path, duration_sec: float, width: int, height: int, fps: int, palette_idx: int = 0) -> Path:
    """Create a smooth animated vertical gradient clip when no stock API key is configured."""
    palettes = [
        ((10, 14, 34), (24, 38, 78)),
        ((20, 12, 38), (52, 22, 68)),
        ((8, 28, 34), (18, 56, 72)),
    ]
    top, bottom = palettes[palette_idx % len(palettes)]
    bg_img = dest.with_suffix(".png")
    _generate_gradient_bg_image(width, height, top, bottom).save(bg_img)

    ffmpeg = get_ffmpeg_path()
    total_frames = max(int(duration_sec * fps), fps)
    cmd = [
        ffmpeg,
        "-y",
        "-loop",
        "1",
        "-i",
        str(bg_img),
        "-vf",
        f"zoompan=z='min(zoom+0.0005,1.12)':d={total_frames}:s={width}x{height}:fps={fps},format=yuv420p",
        "-t",
        f"{duration_sec:.2f}",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "23",
        "-an",
        str(dest),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    bg_img.unlink(missing_ok=True)
    return dest


def generate_cover_image(post_dir: Path, title_text: str, width: int = 1080, height: int = 1920) -> Path:
    """Generate a high-contrast 9:16 cover thumbnail for Instagram Reels."""
    brand = load_brand_config()
    img = _generate_gradient_bg_image(width, height, (12, 16, 36), (34, 24, 62))
    draw = ImageDraw.Draw(img)

    # Top pill badge
    badge_font = _pick_font(38)
    badge_text = brand.get("brand_name", "DAILY REEL").upper()
    bbox = draw.textbbox((0, 0), badge_text, font=badge_font)
    bw, bh = bbox[2] - bbox[0], bbox[3] - bbox[1]
    bx, by = (width - bw) // 2, 420
    draw.rounded_rectangle([bx - 36, by - 18, bx + bw + 36, by + bh + 20], radius=40, fill=(0, 212, 255))
    draw.text((bx, by), badge_text, font=badge_font, fill=(10, 14, 28))

    # Main hook text
    title_font = _pick_font(86)
    lines = textwrap.wrap(title_text.strip(), width=18)[:5]
    line_heights = []
    for line in lines:
        lb = draw.textbbox((0, 0), line, font=title_font)
        line_heights.append(lb[3] - lb[1] + 24)
    total_h = sum(line_heights)
    y = (height - total_h) // 2
    for line, lh in zip(lines, line_heights):
        lb = draw.textbbox((0, 0), line, font=title_font)
        lw = lb[2] - lb[0]
        x = (width - lw) // 2
        draw.text((x + 4, y + 4), line, font=title_font, fill=(0, 0, 0))
        draw.text((x, y), line, font=title_font, fill=(255, 255, 255))
        y += lh

    # Accent underline
    draw.rounded_rectangle([width // 2 - 140, y + 40, width // 2 + 140, y + 54], radius=7, fill=(0, 212, 255))

    cover_path = post_dir / "cover.jpg"
    img.save(cover_path, format="JPEG", quality=92)
    print(f"[assets] Saved cover {cover_path}")
    return cover_path


def generate_assets(post_dir: Path, force_fallback: bool = False) -> dict[str, Any]:
    brand = load_brand_config()
    video_cfg = brand.get("video", {})
    width = int(video_cfg.get("width", 1080))
    height = int(video_cfg.get("height", 1920))
    fps = int(video_cfg.get("fps", 30))

    script = load_json(post_dir / "script.json")
    timings = load_json(post_dir / "timings.json", default={})
    total_dur = max(float(timings.get("duration_sec", 20.0)), 8.0)

    clips_dir = post_dir / "raw_clips"
    clips_dir.mkdir(parents=True, exist_ok=True)
    # Remove old generated clips on regeneration
    for old in clips_dir.glob("clip_*.mp4"):
        old.unlink(missing_ok=True)

    keywords = script.get("visual_keywords") or ["technology vertical", "modern workspace"]
    saved_clips: list[str] = []
    source_used = "fallback_gradient"

    if not force_fallback:
        candidate_urls: list[str] = []
        for kw in keywords[:4]:
            try:
                found = fetch_pexels_vertical(kw, per_page=2)
                if found:
                    source_used = "pexels"
                    candidate_urls.extend(found)
                else:
                    found_pb = fetch_pixabay_vertical(kw, per_page=2)
                    if found_pb:
                        source_used = "pixabay"
                        candidate_urls.extend(found_pb)
            except Exception as exc:
                print(f"[assets] Warning: stock lookup failed for '{kw}': {exc}")

        seen = set()
        unique_urls = [u for u in candidate_urls if not (u in seen or seen.add(u))][:4]
        for idx, url in enumerate(unique_urls):
            dest = clips_dir / f"clip_{idx:02d}.mp4"
            try:
                _download_file(url, dest)
                saved_clips.append(str(dest))
                print(f"[assets] Downloaded stock clip {dest.name} ({source_used})")
            except Exception as exc:
                print(f"[assets] Warning: download failed ({url}): {exc}")

    if not saved_clips:
        source_used = "fallback_gradient"
        num_segments = 3
        seg_dur = total_dur / num_segments + 1.0
        for idx in range(num_segments):
            dest = clips_dir / f"clip_{idx:02d}.mp4"
            generate_fallback_clip(dest, seg_dur, width, height, fps, palette_idx=idx)
            saved_clips.append(str(dest))
        print(f"[assets] Created {len(saved_clips)} gradient background clips (set PEXELS_API_KEY for stock video)")

    cover_title = script.get("cover_title") or script.get("hook") or script.get("topic") or "Daily Reel"
    cover_path = generate_cover_image(post_dir, cover_title, width=width, height=height)

    return {"source": source_used, "clips": saved_clips, "cover": str(cover_path)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch vertical stock clips and generate Reel cover")
    parser.add_argument("--date", required=True, help="Post folder date (YYYY-MM-DD)")
    parser.add_argument("--fallback", action="store_true", help="Force local gradient background clips")
    args = parser.parse_args()
    generate_assets(get_post_dir(args.date), force_fallback=args.fallback)


if __name__ == "__main__":
    main()
