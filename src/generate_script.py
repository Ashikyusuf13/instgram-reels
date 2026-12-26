"""AI script, caption & hashtag generator (Gemini API free tier + queue fallback)."""

from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import requests

from common import (
    CONFIG_DIR,
    POSTS_DIR,
    QUEUE_DIR,
    get_post_dir,
    load_brand_config,
    load_json,
    save_json,
)


def _list_past_topics(exclude_date: str | None = None) -> list[str]:
    topics: list[str] = []
    if not POSTS_DIR.exists():
        return topics
    for p in sorted(POSTS_DIR.iterdir()):
        if not p.is_dir() or p.name == exclude_date:
            continue
        script_path = p / "script.json"
        if script_path.exists():
            try:
                data = load_json(script_path)
                if data.get("topic"):
                    topics.append(str(data["topic"]))
            except Exception:
                pass
    return topics


def _extract_json_block(raw: str) -> dict[str, Any]:
    cleaned = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL)
    if fence:
        cleaned = fence.group(1)
    else:
        brace = re.search(r"(\{.*\})", cleaned, flags=re.DOTALL)
        if brace:
            cleaned = brace.group(1)
    return json.loads(cleaned)


def _call_gemini(prompt: str) -> dict[str, Any]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY not set")
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    resp = requests.post(
        url,
        params={"key": api_key},
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.75, "responseMimeType": "application/json"},
        },
        timeout=45,
    )
    resp.raise_for_status()
    data = resp.json()
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    return _extract_json_block(text)


def _pick_next_idea() -> dict[str, Any] | None:
    ideas = load_json(QUEUE_DIR / "ideas.json", default=[])
    for item in ideas:
        if item.get("status", "pending") == "pending":
            return item
    return None


def _mark_idea_used(idea_id: str, date_str: str) -> None:
    ideas_path = QUEUE_DIR / "ideas.json"
    ideas = load_json(ideas_path, default=[])
    changed = False
    for item in ideas:
        if item.get("id") == idea_id:
            item["status"] = "used"
            item["used_on"] = date_str
            changed = True
            break
    if changed:
        save_json(ideas_path, ideas)


def _build_fallback_script(
    date_str: str,
    topic: str,
    pillar: dict[str, Any],
    brand: dict[str, Any],
    keywords: list[str],
) -> dict[str, Any]:
    short_title = " ".join(topic.upper().split()[:6])
    hashtags = brand.get("hashtags", ["#reels", "#dailyreels", "#tips"])
    return {
        "date": date_str,
        "pillar": pillar.get("id", "quick-tip"),
        "topic": topic,
        "cover_title": short_title,
        "hook": f"{topic}.",
        "narration": (
            f"Most people skip the basics when it comes to {topic.lower()}. "
            "Focus on one clear action, keep it consistent every single day, "
            "and track what gets the most saves and shares from your audience."
        ),
        "cta": brand.get("cta", "Follow for one actionable tip every single day."),
        "visual_keywords": keywords or pillar.get("visual_keywords", ["modern desk", "smartphone vertical"]),
        "caption": f"{topic}\n\nSave this post and try it today. Comment your favorite tip below!",
        "hashtags": hashtags[:8],
    }


def generate_script(
    date_str: str,
    topic_override: str | None = None,
    instruction: str | None = None,
) -> dict[str, Any]:
    brand = load_brand_config()
    pillars = load_json(CONFIG_DIR / "content_pillars.json", default={"pillars": []}).get("pillars", [])
    post_dir = get_post_dir(date_str)
    existing_path = post_dir / "script.json"
    existing = load_json(existing_path, default=None) if existing_path.exists() else None
    past_topics = _list_past_topics(exclude_date=date_str)

    # Rotate content pillar by day-of-year
    doy = datetime.strptime(date_str, "%Y-%m-%d").timetuple().tm_yday
    pillar = pillars[doy % len(pillars)] if pillars else {"id": "quick-tip", "label": "Quick Tip", "hook_style": ""}

    selected_idea = None
    if topic_override:
        topic = topic_override.strip()
    elif instruction and existing and existing.get("topic"):
        topic = existing["topic"]
    else:
        selected_idea = _pick_next_idea()
        topic = selected_idea["topic"] if selected_idea else f"{pillar.get('label', 'Daily Tip')} for {brand.get('niche', 'creators')}"

    keywords = (selected_idea or {}).get("keywords") or pillar.get("visual_keywords", ["technology vertical", "modern workspace"])

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    script_data: dict[str, Any] | None = None

    if gemini_key:
        prompt = f"""You are a viral short-form Instagram Reels scriptwriter.
Return ONLY valid JSON with these exact keys:
- cover_title (string, max 6 punchy uppercase words)
- hook (string, 1 crisp attention-grabbing opening sentence)
- narration (string, 45-70 words spoken body, clear sentences, natural TTS phrasing, no emojis)
- cta (string, 1 short closing call-to-action)
- visual_keywords (array of 3 concise English stock-video search phrases)
- caption (string, engaging Instagram caption with line breaks and 1 save/share prompt)
- hashtags (array of 6-8 relevant hashtags starting with #)
- topic (string, concise final topic title)

Brand context:
- Brand: {brand.get('brand_name')}
- Niche: {brand.get('niche')}
- Audience: {brand.get('target_audience')}
- Tone: {brand.get('tone')}
- Language: {brand.get('language', 'en-IN')}
- Pillar: {pillar.get('label')} ({pillar.get('hook_style')})
- Avoid repeating these past topics: {past_topics[-15:]}
- Requested topic: {topic}
"""
        if instruction:
            prompt += f"\nEdit request from user (apply this carefully to the existing draft):\n{instruction}\n"
            if existing:
                prompt += f"\nCurrent draft JSON:\n{json.dumps(existing, ensure_ascii=False)}\n"

        try:
            ai = _call_gemini(prompt)
            script_data = {
                "date": date_str,
                "pillar": (existing or {}).get("pillar") or pillar.get("id", "quick-tip"),
                "topic": str(ai.get("topic") or topic).strip(),
                "cover_title": str(ai.get("cover_title") or topic).strip()[:60],
                "hook": str(ai.get("hook") or "").strip(),
                "narration": str(ai.get("narration") or "").strip(),
                "cta": str(ai.get("cta") or brand.get("cta", "")).strip(),
                "visual_keywords": list(ai.get("visual_keywords") or keywords)[:4],
                "caption": str(ai.get("caption") or "").strip(),
                "hashtags": list(ai.get("hashtags") or brand.get("hashtags", []))[:10],
                "generated_by": "gemini",
            }
            if instruction:
                script_data["last_edit_instruction"] = instruction
            print(f"[script] Generated via Gemini API for {date_str}: {script_data['topic']}")
        except Exception as exc:
            print(f"[script] Warning: Gemini API failed ({exc}); falling back to template/existing script.")

    if script_data is None:
        if existing and not topic_override:
            script_data = existing
            if instruction:
                script_data["last_edit_instruction"] = instruction
                script_data["caption"] = f"{existing.get('caption', '').strip()}\n\n(Note: GEMINI_API_KEY not set for auto-rewrite — edit requested: {instruction})"
            print(f"[script] Reused existing script.json for {date_str}")
        else:
            script_data = _build_fallback_script(date_str, topic, pillar, brand, keywords)
            script_data["generated_by"] = "fallback_template"
            print(f"[script] Generated via fallback template for {date_str}: {script_data['topic']}")

    save_json(existing_path, script_data)
    hashtags_line = " ".join(h if str(h).startswith("#") else f"#{h}" for h in script_data.get("hashtags", []))
    full_caption = f"{script_data.get('caption', '').strip()}\n\n{hashtags_line}".strip()
    (post_dir / "caption.txt").write_text(full_caption + "\n", encoding="utf-8")

    if selected_idea and not topic_override and not existing:
        _mark_idea_used(selected_idea["id"], date_str)

    return script_data


def main() -> None:
    tz_name = os.getenv("TIMEZONE", "Asia/Kolkata")
    default_date = datetime.now(ZoneInfo(tz_name)).strftime("%Y-%m-%d")
    parser = argparse.ArgumentParser(description="Generate or revise daily Reel script.json and caption.txt")
    parser.add_argument("--date", default=default_date, help="Post folder date (YYYY-MM-DD)")
    parser.add_argument("--topic", help="Custom topic override")
    parser.add_argument("--instruction", help="Edit instruction to revise the draft")
    args = parser.parse_args()
    generate_script(args.date, topic_override=args.topic, instruction=args.instruction)


if __name__ == "__main__":
    main()
