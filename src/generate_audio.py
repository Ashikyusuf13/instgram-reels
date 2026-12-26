"""Voiceover generator using edge-tts with word-level timing extraction."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

import edge_tts

from common import get_post_dir, load_brand_config, load_json, save_json


async def _synthesize(
    text: str,
    voice_id: str,
    rate: str,
    pitch: str,
    audio_path: Path,
    boundary: str = "WordBoundary",
) -> list[dict[str, Any]]:
    communicate = edge_tts.Communicate(
        text=text,
        voice=voice_id,
        rate=rate,
        pitch=pitch,
        boundary=boundary,
    )
    words: list[dict[str, Any]] = []
    audio_path.parent.mkdir(parents=True, exist_ok=True)
    with audio_path.open("wb") as audio_file:
        async for chunk in communicate.stream():
            ctype = chunk.get("type")
            if ctype == "audio":
                audio_file.write(chunk["data"])
            elif ctype in ("WordBoundary", "SentenceBoundary"):
                # edge-tts offsets/durations are in 100-nanosecond ticks
                start_sec = chunk["offset"] / 10_000_000.0
                dur_sec = chunk["duration"] / 10_000_000.0
                chunk_text = str(chunk.get("text", "")).strip()
                if chunk_text:
                    words.append(
                        {
                            "text": chunk_text,
                            "start": round(start_sec, 3),
                            "end": round(start_sec + max(dur_sec, 0.05), 3),
                            "type": ctype,
                        }
                    )
    return words


def _synthesize_with_fallback(
    text: str,
    voice_id: str,
    rate: str,
    pitch: str,
    audio_path: Path,
) -> tuple[str, list[dict[str, Any]]]:
    candidates = [voice_id] + [
        v for v in ("en-US-AndrewNeural", "en-US-AvaNeural", "en-IN-NeerjaNeural") if v != voice_id
    ]
    last_err: Exception | None = None
    for candidate in candidates:
        for boundary in ("WordBoundary", "SentenceBoundary"):
            try:
                words = asyncio.run(_synthesize(text, candidate, rate, pitch, audio_path, boundary=boundary))
                if audio_path.exists() and audio_path.stat().st_size > 1000:
                    return candidate, words
            except Exception as exc:
                last_err = exc
                print(f"[audio] Retry note: {candidate} ({boundary}) failed: {type(exc).__name__}")
    raise RuntimeError(f"All edge-tts voice attempts failed: {last_err}")


def generate_audio(
    post_dir: Path,
    voice_override: str | None = None,
    rate_override: str | None = None,
) -> dict[str, Any]:
    brand = load_brand_config()
    script = load_json(post_dir / "script.json")

    narration_parts = []
    if script.get("hook"):
        narration_parts.append(script["hook"].strip())
    if script.get("narration"):
        narration_parts.append(script["narration"].strip())
    elif script.get("body"):
        narration_parts.append(script["body"].strip())
    if script.get("cta"):
        narration_parts.append(script["cta"].strip())

    full_text = " ".join(p for p in narration_parts if p).strip()
    if not full_text:
        raise ValueError("script.json must contain narration/hook text.")

    voice_cfg = brand.get("voice", {})
    voice_id = voice_override or script.get("voice_id") or voice_cfg.get("voice_id", "en-IN-PrabhatNeural")
    rate = rate_override or script.get("voice_rate") or voice_cfg.get("rate", "+5%")
    pitch = script.get("voice_pitch") or voice_cfg.get("pitch", "+0Hz")

    audio_path = post_dir / "voiceover.mp3"
    timings_path = post_dir / "timings.json"

    used_voice, words = _synthesize_with_fallback(full_text, voice_id, rate, pitch, audio_path)
    duration = words[-1]["end"] if words else 0.0

    payload = {
        "voice_id": used_voice,
        "rate": rate,
        "pitch": pitch,
        "text": full_text,
        "duration_sec": round(duration, 3),
        "words": words,
    }
    save_json(timings_path, payload)
    print(f"[audio] Saved {audio_path} ({duration:.2f}s, {len(words)} timing markers, voice={used_voice})")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate voiceover audio via edge-tts")
    parser.add_argument("--date", required=True, help="Post folder date (YYYY-MM-DD)")
    parser.add_argument("--voice", help="Override edge-tts voice ID")
    parser.add_argument("--rate", help="Override speech rate (e.g. +10%)")
    args = parser.parse_args()
    generate_audio(get_post_dir(args.date), voice_override=args.voice, rate_override=args.rate)


if __name__ == "__main__":
    main()
