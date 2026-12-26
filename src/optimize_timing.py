"""Instagram Insights & user-reaction peak-time optimizer.

Analyzes follower online hours and historical Reels engagement (likes, comments,
shares, saves, reach) via the official Meta Graph API to recommend the best
posting time in the configured timezone. Falls back cleanly to curated peak
windows when API credentials or historical posts are not yet available.
"""

from __future__ import annotations

import argparse
import os
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import requests

from common import CONFIG_DIR, check_token_expiry_warning, load_brand_config, save_json

PEAK_TIMES_PATH = CONFIG_DIR / "peak_times.json"


def compute_engagement_score(metrics: dict[str, int | float]) -> float:
    """Weighted reaction score prioritizing shares & saves (top Reels signals)."""
    likes = float(metrics.get("likes", 0))
    comments = float(metrics.get("comments", 0))
    shares = float(metrics.get("shares", 0))
    saved = float(metrics.get("saved", 0))
    plays = float(metrics.get("plays", 0))
    raw = likes * 1.0 + comments * 2.0 + shares * 3.0 + saved * 3.0
    if plays > 0:
        return round((raw / plays) * 100.0 + raw * 0.05, 4)
    return round(raw, 4)


def rank_hours_from_posts(posts: list[dict[str, Any]], tz_name: str = "Asia/Kolkata") -> list[dict[str, Any]]:
    tz = ZoneInfo(tz_name)
    buckets: dict[int, list[float]] = defaultdict(list)
    for post in posts:
        ts_raw = post.get("timestamp")
        if not ts_raw:
            continue
        dt = datetime.fromisoformat(str(ts_raw).replace("Z", "+00:00")).astimezone(tz)
        score = compute_engagement_score(post.get("metrics", {}))
        buckets[dt.hour].append(score)

    ranked = []
    for hour, scores in buckets.items():
        avg = sum(scores) / len(scores)
        ranked.append(
            {
                "hour_24": hour,
                "label": f"{hour:02d}:00",
                "avg_reaction_score": round(avg, 3),
                "sample_count": len(scores),
            }
        )
    ranked.sort(key=lambda x: (-x["avg_reaction_score"], -x["sample_count"], x["hour_24"]))
    return ranked


def _fetch_graph_data(ig_user_id: str, token: str, version: str) -> tuple[dict[str, int], list[dict[str, Any]]]:
    base = f"https://graph.facebook.com/{version}"
    online_hours: dict[str, int] = {}

    # 1. Follower online activity (requires >= 100 followers on Meta API)
    try:
        r = requests.get(
            f"{base}/{ig_user_id}/insights",
            params={"metric": "online_followers", "period": "lifetime", "access_token": token},
            timeout=20,
        )
        if r.ok:
            data = r.json().get("data", [])
            if data and data[0].get("values"):
                online_hours = data[0]["values"][-1].get("value", {}) or {}
    except Exception as exc:
        print(f"[timing] Note: could not fetch online_followers: {exc}")

    # 2. Recent published Reels & per-post reaction insights
    posts: list[dict[str, Any]] = []
    mr = requests.get(
        f"{base}/{ig_user_id}/media",
        params={
            "fields": "id,caption,media_type,timestamp,like_count,comments_count,permalink",
            "limit": 30,
            "access_token": token,
        },
        timeout=20,
    )
    mr.raise_for_status()
    for item in mr.json().get("data", []):
        metrics: dict[str, int] = {
            "likes": int(item.get("like_count", 0) or 0),
            "comments": int(item.get("comments_count", 0) or 0),
            "shares": 0,
            "saved": 0,
            "plays": 0,
        }
        try:
            ir = requests.get(
                f"{base}/{item['id']}/insights",
                params={"metric": "plays,reach,saved,shares", "access_token": token},
                timeout=15,
            )
            if ir.ok:
                for m in ir.json().get("data", []):
                    name = m.get("name")
                    vals = m.get("values", [])
                    if name and vals:
                        metrics[name] = int(vals[0].get("value", 0) or 0)
        except Exception:
            pass
        posts.append(
            {
                "id": item.get("id"),
                "timestamp": item.get("timestamp"),
                "permalink": item.get("permalink"),
                "metrics": metrics,
            }
        )
    return online_hours, posts


def _next_occurrence(time_hhmm: str, tz_name: str) -> str:
    tz = ZoneInfo(tz_name)
    now = datetime.now(tz)
    hh, mm = (int(x) for x in time_hhmm.split(":"))
    candidate = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if candidate <= now:
        candidate += timedelta(days=1)
    return candidate.isoformat()


def optimize_timing(offline: bool = False) -> dict[str, Any]:
    brand = load_brand_config()
    posting_cfg = brand.get("posting", {})
    tz_name = os.getenv("TIMEZONE") or posting_cfg.get("timezone", "Asia/Kolkata")
    fallback_slots = posting_cfg.get("fallback_peak_hours_ist", ["12:30", "18:30", "20:30"])

    warning = check_token_expiry_warning()
    if warning:
        print(f"[timing] {warning}")

    ig_user_id = os.getenv("IG_USER_ID", "").strip()
    token = os.getenv("IG_ACCESS_TOKEN", "").strip()
    version = os.getenv("IG_GRAPH_VERSION", "v22.0").strip()

    source = "fallback_defaults"
    ranked_posts_hours: list[dict[str, Any]] = []
    online_hours_ranked: list[dict[str, Any]] = []
    posts_analyzed = 0

    if not offline and ig_user_id and token:
        try:
            online_raw, posts = _fetch_graph_data(ig_user_id, token, version)
            posts_analyzed = len(posts)
            ranked_posts_hours = rank_hours_from_posts(posts, tz_name=tz_name)
            if online_raw:
                online_hours_ranked = sorted(
                    [{"hour_24": int(h), "label": f"{int(h):02d}:00", "online_followers": int(v)} for h, v in online_raw.items()],
                    key=lambda x: -x["online_followers"],
                )[:5]
            if ranked_posts_hours or online_hours_ranked:
                source = "instagram_insights"
        except Exception as exc:
            print(f"[timing] Warning: Graph API insights failed ({exc}); using fallback peak hours.")

    if source == "instagram_insights":
        # Blend reaction-based top hour with online-followers top hour
        if ranked_posts_hours:
            best_hhmm = ranked_posts_hours[0]["label"]
            top_slots = [x["label"] for x in ranked_posts_hours[:3]]
        else:
            best_hhmm = online_hours_ranked[0]["label"]
            top_slots = [x["label"] for x in online_hours_ranked[:3]]
    else:
        best_hhmm = fallback_slots[0]
        top_slots = list(fallback_slots)

    result = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "timezone": tz_name,
        "source": source,
        "posts_analyzed": posts_analyzed,
        "recommended_slot": best_hhmm,
        "next_recommended_post_at": _next_occurrence(best_hhmm, tz_name),
        "top_slots": top_slots,
        "reaction_ranked_hours": ranked_posts_hours[:5],
        "online_followers_top_hours": online_hours_ranked[:5],
    }
    save_json(PEAK_TIMES_PATH, result)
    print(f"[timing] Source={source} | Best slot={best_hhmm} ({tz_name}) | Top={top_slots}")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze Instagram reactions & recommend peak posting time")
    parser.add_argument("--offline", action="store_true", help="Skip Graph API calls and refresh fallback defaults")
    args = parser.parse_args()
    optimize_timing(offline=args.offline)


if __name__ == "__main__":
    main()
