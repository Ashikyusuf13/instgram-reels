"""Unit tests for the Instagram Reels automation & cloud pipeline."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from common import CONFIG_DIR, QUEUE_DIR, load_json  # noqa: E402
from generate_captions import build_ass_content  # noqa: E402
from generate_script import _extract_json_block  # noqa: E402
from optimize_timing import compute_engagement_score, rank_hours_from_posts  # noqa: E402
from publish_instagram import publish_reel  # noqa: E402
from update_manifest import build_manifest  # noqa: E402


class PipelineTests(unittest.TestCase):
    def test_configs_are_valid_json(self) -> None:
        brand = load_json(CONFIG_DIR / "brand.json")
        pillars = load_json(CONFIG_DIR / "content_pillars.json")
        ideas = load_json(QUEUE_DIR / "ideas.json")
        self.assertIn("voice", brand)
        self.assertIn("video", brand)
        self.assertGreaterEqual(len(pillars["pillars"]), 3)
        self.assertGreaterEqual(len(ideas), 1)

    def test_ass_caption_generation(self) -> None:
        brand = load_json(CONFIG_DIR / "brand.json")
        words = [
            {"text": "Stop", "start": 0.0, "end": 0.3},
            {"text": "posting", "start": 0.3, "end": 0.7},
            {"text": "randomly", "start": 0.7, "end": 1.2},
            {"text": "today", "start": 1.2, "end": 1.6},
        ]
        ass = build_ass_content(words, brand, words_per_chunk=4)
        self.assertIn("[V4+ Styles]", ass)
        self.assertIn("Dialogue: 0,", ass)
        self.assertIn("RANDOMLY", ass)

    def test_extract_json_block_from_fenced_response(self) -> None:
        parsed = _extract_json_block('```json\n{"topic": "Test Reel", "hook": "Stop!"}\n```')
        self.assertEqual(parsed["topic"], "Test Reel")

    def test_peak_time_scoring_prioritizes_shares_and_saves(self) -> None:
        low = compute_engagement_score({"likes": 100, "comments": 0, "shares": 0, "saved": 0, "plays": 1000})
        high = compute_engagement_score({"likes": 60, "comments": 10, "shares": 25, "saved": 25, "plays": 1000})
        self.assertGreater(high, low)

        ranked = rank_hours_from_posts(
            [
                {"timestamp": "2026-12-20T13:00:00Z", "metrics": {"likes": 100, "shares": 20, "saved": 30, "plays": 1000}},
                {"timestamp": "2026-12-21T03:00:00Z", "metrics": {"likes": 20, "shares": 1, "saved": 1, "plays": 1000}},
            ],
            tz_name="Asia/Kolkata",
        )
        # 13:00 UTC == 18:30 IST -> hour 18
        self.assertEqual(ranked[0]["hour_24"], 18)

    def test_publish_blocks_without_approval(self) -> None:
        with self.assertRaises(PermissionError):
            publish_reel("2026-12-26", dry_run=False, approved=False)

    def test_manifest_builder_outputs_valid_structure(self) -> None:
        manifest = build_manifest()
        self.assertIn("posts", manifest)
        self.assertIn("peak_times", manifest)
        self.assertIsInstance(manifest["posts"], list)


if __name__ == "__main__":
    unittest.main()
