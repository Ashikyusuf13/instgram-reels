"""Generate Reels-style highlighted ASS captions from timings.json (or WhisperX)."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from common import get_post_dir, load_brand_config, load_json


def _fmt_ass_time(seconds: float) -> str:
    seconds = max(seconds, 0.0)
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    centis = int(round((seconds - int(seconds)) * 100))
    if centis >= 100:
        secs += 1
        centis -= 100
    return f"{hours}:{minutes:02d}:{secs:02d}.{centis:02d}"


def _escape_ass(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def _extract_words_whisperx(audio_path: Path) -> list[dict[str, Any]]:
    """Optional high-precision alignment using WhisperX when installed."""
    import whisperx  # type: ignore

    device = "cuda"
    try:
        import torch  # type: ignore

        if not torch.cuda.is_available():
            device = "cpu"
    except Exception:
        device = "cpu"

    compute_type = "float16" if device == "cuda" else "int8"
    model = whisperx.load_model("small", device, compute_type=compute_type)
    audio = whisperx.load_audio(str(audio_path))
    result = model.transcribe(audio, batch_size=8 if device == "cuda" else 4)
    align_model, metadata = whisperx.load_align_model(language_code=result["language"], device=device)
    aligned = whisperx.align(result["segments"], align_model, metadata, audio, device, return_char_alignments=False)
    words: list[dict[str, Any]] = []
    for seg in aligned.get("segments", []):
        for w in seg.get("words", []):
            if "start" in w and "end" in w and w.get("word"):
                words.append({"text": w["word"].strip(), "start": float(w["start"]), "end": float(w["end"])})
    return words


def build_ass_content(
    words: list[dict[str, Any]],
    brand: dict[str, Any],
    words_per_chunk: int = 4,
) -> str:
    vcfg = brand.get("video", {})
    width = int(vcfg.get("width", 1080))
    height = int(vcfg.get("height", 1920))
    font = vcfg.get("caption_font", "Arial Bold")
    font_size = int(vcfg.get("caption_font_size", 72))
    primary = vcfg.get("caption_primary_color", "&H00FFFFFF")
    highlight = vcfg.get("caption_highlight_color", "&H0000D4FF")
    outline = vcfg.get("caption_outline_color", "&H00000000")
    margin_v = int(vcfg.get("caption_margin_v", 420))

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
ScaledBorderAndShadow: yes
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font},{font_size},{primary},{highlight},{outline},&H64000000,-1,0,0,0,100,100,1,0,1,6,2,2,80,80,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    # Split sentence markers into pseudo-words if edge-tts returned SentenceBoundary
    normalized: list[dict[str, Any]] = []
    for w in words:
        tokens = str(w.get("text", "")).strip().split()
        if not tokens:
            continue
        if len(tokens) == 1:
            normalized.append({"text": tokens[0], "start": float(w["start"]), "end": float(w["end"])})
        else:
            step = max((float(w["end"]) - float(w["start"])) / len(tokens), 0.08)
            for idx, tok in enumerate(tokens):
                st = float(w["start"]) + idx * step
                normalized.append({"text": tok, "start": st, "end": st + step})

    events: list[str] = []
    for i in range(0, len(normalized), words_per_chunk):
        chunk = normalized[i : i + words_per_chunk]
        for active_idx, active_word in enumerate(chunk):
            st = _fmt_ass_time(active_word["start"])
            et = _fmt_ass_time(max(active_word["end"], active_word["start"] + 0.08))
            parts = []
            for j, token in enumerate(chunk):
                safe = _escape_ass(token["text"].upper())
                if j == active_idx:
                    parts.append(f"{{\\c{highlight}\\fscx108\\fscy108}}{safe}{{\\c{primary}\\fscx100\\fscy100}}")
                else:
                    parts.append(safe)
            events.append(f"Dialogue: 0,{st},{et},Default,,0,0,0,,{' '.join(parts)}")
    return header + "\n".join(events) + "\n"


def generate_captions(post_dir: Path, engine: str = "edge-tts", words_per_chunk: int = 4) -> Path:
    brand = load_brand_config()
    if engine == "whisperx":
        words = _extract_words_whisperx(post_dir / "voiceover.mp3")
    else:
        timings = load_json(post_dir / "timings.json")
        words = timings.get("words", [])
        if not words:
            raise ValueError("timings.json contains no word timings.")

    ass_path = post_dir / "captions.ass"
    ass_path.write_text(build_ass_content(words, brand, words_per_chunk=words_per_chunk), encoding="utf-8")
    print(f"[captions] Saved {ass_path} (engine={engine}, words={len(words)})")
    return ass_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate ASS word-highlighted captions")
    parser.add_argument("--date", required=True, help="Post folder date (YYYY-MM-DD)")
    parser.add_argument("--engine", choices=["edge-tts", "whisperx"], default="edge-tts")
    parser.add_argument("--chunk-size", type=int, default=4)
    args = parser.parse_args()
    generate_captions(get_post_dir(args.date), engine=args.engine, words_per_chunk=args.chunk_size)


if __name__ == "__main__":
    main()
