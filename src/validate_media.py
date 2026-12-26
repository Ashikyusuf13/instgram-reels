"""Validate that a rendered MP4 meets Meta Instagram Reels specifications."""

from __future__ import annotations

import argparse
import re
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any

from common import get_ffmpeg_path


def has_faststart_moov(mp4_path: Path) -> bool:
    """Inspect top-level MP4 boxes to ensure `moov` appears before `mdat`."""
    moov_pos: int | None = None
    mdat_pos: int | None = None
    file_size = mp4_path.stat().st_size

    with mp4_path.open("rb") as f:
        offset = 0
        while offset + 8 <= file_size:
            f.seek(offset)
            header = f.read(8)
            if len(header) < 8:
                break
            box_size, box_type = struct.unpack(">I4s", header)
            name = box_type.decode("ascii", errors="ignore")
            if box_size == 1:
                ext = f.read(8)
                if len(ext) < 8:
                    break
                box_size = struct.unpack(">Q", ext)[0]
            elif box_size == 0:
                box_size = file_size - offset

            if name == "moov" and moov_pos is None:
                moov_pos = offset
            elif name == "mdat" and mdat_pos is None:
                mdat_pos = offset

            if box_size < 8:
                break
            offset += box_size

    return moov_pos is not None and (mdat_pos is None or moov_pos < mdat_pos)


def inspect_mp4(mp4_path: Path) -> dict[str, Any]:
    if not mp4_path.exists():
        return {"ok": False, "errors": [f"File not found: {mp4_path}"]}

    ffmpeg = get_ffmpeg_path()
    proc = subprocess.run(
        [ffmpeg, "-i", str(mp4_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        errors="replace",
    )
    info = proc.stderr

    dur_match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", info)
    duration = (
        int(dur_match.group(1)) * 3600 + int(dur_match.group(2)) * 60 + float(dur_match.group(3))
        if dur_match
        else 0.0
    )
    vid_match = re.search(r"Video:\s*([^,\s]+).*?,\s*(\d{2,5})x(\d{2,5})", info)
    aud_match = re.search(r"Audio:\s*([^,\s]+).*?,\s*(\d+)\s*Hz", info)

    vcodec = vid_match.group(1) if vid_match else "unknown"
    width = int(vid_match.group(2)) if vid_match else 0
    height = int(vid_match.group(3)) if vid_match else 0
    acodec = aud_match.group(1) if aud_match else "none"
    sample_rate = int(aud_match.group(2)) if aud_match else 0
    size_mb = round(mp4_path.stat().st_size / (1024 * 1024), 2)
    faststart = has_faststart_moov(mp4_path)

    errors: list[str] = []
    if vcodec not in ("h264", "hevc"):
        errors.append(f"Video codec must be h264/hevc (got {vcodec})")
    if width <= 0 or height <= 0:
        errors.append("Could not detect video dimensions")
    elif round(width / height, 2) != round(9 / 16, 2):
        errors.append(f"Aspect ratio should be 9:16 (got {width}x{height})")
    if acodec != "aac":
        errors.append(f"Audio codec must be aac (got {acodec})")
    if not (3.0 <= duration <= 90.0):
        errors.append(f"Duration must be between 3s and 90s for Reels (got {duration:.2f}s)")
    if not faststart:
        errors.append("MP4 moov atom is not at front (add -movflags +faststart)")

    return {
        "ok": len(errors) == 0,
        "path": str(mp4_path),
        "size_mb": size_mb,
        "duration_sec": round(duration, 2),
        "resolution": f"{width}x{height}",
        "video_codec": vcodec,
        "audio_codec": acodec,
        "audio_sample_rate": sample_rate,
        "faststart": faststart,
        "errors": errors,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate MP4 against Instagram Reels specs")
    parser.add_argument("mp4", help="Path to MP4 file")
    args = parser.parse_args()
    result = inspect_mp4(Path(args.mp4))
    print(result)
    if not result["ok"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
