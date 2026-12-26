"""FFmpeg compositor that renders Instagram-compliant 9:16 H.264/AAC MP4 Reels."""

from __future__ import annotations

import argparse
import re
import subprocess
from pathlib import Path

from common import ASSETS_DIR, get_ffmpeg_path, get_post_dir, load_brand_config, load_json


def _probe_duration(media_path: Path, ffmpeg: str) -> float:
    proc = subprocess.run(
        [ffmpeg, "-i", str(media_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        errors="replace",
    )
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr)
    if not match:
        return 0.0
    h, m, s = int(match.group(1)), int(match.group(2)), float(match.group(3))
    return h * 3600 + m * 60 + s


def _escape_ass_filter_path(path: Path) -> str:
    """Escape Windows drive colon & backslashes for FFmpeg ass= filter."""
    posix = path.resolve().as_posix()
    posix = posix.replace(":", r"\:")
    posix = posix.replace("'", r"\'")
    return posix


def render_reel(post_dir: Path) -> Path:
    brand = load_brand_config()
    vcfg = brand.get("video", {})
    width = int(vcfg.get("width", 1080))
    height = int(vcfg.get("height", 1920))
    fps = int(vcfg.get("fps", 30))

    ffmpeg = get_ffmpeg_path()
    audio_path = post_dir / "voiceover.mp3"
    ass_path = post_dir / "captions.ass"
    clips_dir = post_dir / "raw_clips"
    out_path = post_dir / "reel.mp4"

    if not audio_path.exists():
        raise FileNotFoundError(f"Missing voiceover: {audio_path}")
    raw_clips = sorted(clips_dir.glob("clip_*.mp4"))
    if not raw_clips:
        raise FileNotFoundError(f"No clips found in {clips_dir}")

    timings = load_json(post_dir / "timings.json", default={})
    audio_dur = _probe_duration(audio_path, ffmpeg) or float(timings.get("duration_sec", 15.0))
    target_dur = round(audio_dur + 0.6, 2)

    # Normalize every clip to exact target dimensions/fps/pix_fmt before concatenating
    temp_dir = post_dir / "_render_tmp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    seg_dur = max(target_dur / len(raw_clips), 3.0)
    norm_clips: list[Path] = []
    for idx, clip in enumerate(raw_clips):
        norm = temp_dir / f"norm_{idx:02d}.mp4"
        vf = (
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},fps={fps},format=yuv420p"
        )
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-stream_loop",
                "-1",
                "-i",
                str(clip),
                "-t",
                f"{seg_dur:.2f}",
                "-vf",
                vf,
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "22",
                "-an",
                str(norm),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        norm_clips.append(norm)

    concat_list = temp_dir / "concat.txt"
    concat_list.write_text(
        "\n".join(f"file '{p.resolve().as_posix()}'" for p in norm_clips) + "\n",
        encoding="utf-8",
    )

    merged_video = temp_dir / "merged.mp4"
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_list),
            "-t",
            f"{target_dur:.2f}",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "21",
            "-an",
            str(merged_video),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )

    # Subtle bottom gradient scrim + burned-in ASS captions
    vf_parts = ["drawbox=x=0:y=ih*0.50:w=iw:h=ih*0.50:color=black@0.28:t=fill"]
    if ass_path.exists():
        vf_parts.append(f"ass='{_escape_ass_filter_path(ass_path)}'")
    vf_final = ",".join(vf_parts)

    bgm_candidates = sorted((ASSETS_DIR / "bgm").glob("*.mp3")) if (ASSETS_DIR / "bgm").exists() else []
    cmd = [ffmpeg, "-y", "-i", str(merged_video), "-i", str(audio_path)]

    if bgm_candidates:
        cmd += [
            "-stream_loop",
            "-1",
            "-i",
            str(bgm_candidates[0]),
            "-filter_complex",
            f"[0:v]{vf_final}[v];[1:a]volume=1.0[va];[2:a]volume=0.12[ba];[va][ba]amix=inputs=2:duration=first:dropout_transition=2[a]",
            "-map",
            "[v]",
            "-map",
            "[a]",
        ]
    else:
        cmd += [
            "-vf",
            vf_final,
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
        ]

    cmd += [
        "-t",
        f"{target_dur:.2f}",
        "-c:v",
        "libx264",
        "-profile:v",
        "high",
        "-pix_fmt",
        "yuv420p",
        "-r",
        str(fps),
        "-crf",
        "20",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-movflags",
        "+faststart",
        str(out_path),
    ]

    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    # Clean up temporary intermediate renders
    for p in temp_dir.glob("*"):
        p.unlink(missing_ok=True)
    temp_dir.rmdir()

    size_mb = out_path.stat().st_size / (1024 * 1024)
    print(f"[render] Saved {out_path} ({target_dur:.2f}s, {size_mb:.2f} MB)")
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Render final 9:16 Instagram Reel MP4")
    parser.add_argument("--date", required=True, help="Post folder date (YYYY-MM-DD)")
    args = parser.parse_args()
    render_reel(get_post_dir(args.date))


if __name__ == "__main__":
    main()
