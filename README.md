# Instagram Reels Daily Automation (Antigravity)

Automated **generate → preview → approve/edit → peak-time publish** pipeline for **9:16 Instagram Reels** using Python, `edge-tts`, Pexels/Pixabay free vertical stock clips, auto-captions (`.ass` / `WhisperX` optional), `FFmpeg`, **Instagram Insights peak-time optimization**, and the **Official Meta Instagram Graph API**.

## Pipeline Flow
1. **Daily Draft (Antigravity Automation):** Generates script, hook, description, caption + hashtags, voiceover (`edge-tts`), cover thumbnail, stock vertical B-roll clips, and burned-in captions (`reel.mp4`).
2. **Peak-Time Recommendation (`src/optimize_timing.py`):** Reads Instagram Insights (`online_followers` & recent Reels engagement rate/reach) to rank your audience's highest-reaction hours and days.
3. **Human-in-the-Loop Preview Gate:** Shows the full draft inside Antigravity chat. Reply to **edit** any part (script, voice, visuals, caption) or **approve** to publish.
4. **Publish & Git Sync (`src/publish_instagram.py`):** Uploads approved media to Cloudflare R2 / S3, publishes via the official Graph API (`media` → poll `FINISHED` → `media_publish`), records the permalink in `posts/YYYY-MM-DD/metadata.json`, and commits/pushes logs to Git.

## Quick Setup
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```
Fill in `.env` with:
- `PEXELS_API_KEY` or `PIXABAY_API_KEY` (free)
- `IG_USER_ID` & `IG_ACCESS_TOKEN` (Instagram Business/Creator account + Meta Developer App)
- `R2_*` credentials (Cloudflare R2 free tier, required so Meta can fetch your MP4 over public HTTPS)

## Core Commands
```powershell
# 1. Generate a complete Reel package from script.json
python src/build_reel.py --date 2026-12-26

# 2. Validate encoding specs (1080x1920, H.264, AAC, faststart)
python src/validate_media.py posts/2026-12-26/reel.mp4

# 3. Analyze user reaction & follower peak posting hours
python src/optimize_timing.py

# 4. Dry-run publish (no live upload)
python src/publish_instagram.py --date 2026-12-26 --dry-run

# 5. Live publish (only run AFTER approving preview!)
python src/publish_instagram.py --date 2026-12-26 --approve
```

## Security Notes
- Never commit `.env` or access tokens to Git.
- Live publishing requires `--approve` (or explicit approval in Antigravity chat).
- Long-lived Meta tokens expire after 60 days — `src/optimize_timing.py` and `src/publish_instagram.py` warn you 7 days before expiry.
