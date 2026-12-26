# Instagram Reels Daily Automation (Cloud + Mobile + Antigravity)

End-to-end **generate → preview → edit / approve → peak-time publish** pipeline for **9:16 Instagram Reels** that works **even when your laptop is completely OFF**.

- **Cloud Generator:** GitHub Actions (`.github/workflows/daily_draft.yml`) runs daily at **10:00 AM IST** (before your peak windows) and on-demand from your phone.
- **Mobile Control Dashboard:** Vercel PWA (`web/`) lets you watch previews, read captions, see peak posting times, request edits, generate custom topics, and approve live uploads from any phone browser.
- **Public Video Storage:** Supports **Vercel Blob** *(easiest — 1-click inside Vercel)* or **Cloudflare R2** (10 GB/mo free).
- **Safe Publishing:** Official Meta Instagram Graph API (`publish_instagram.py`) — never publishes without explicit approval.
- **Peak-Time Optimizer:** Analyzes Instagram Insights (`online_followers` + `plays`, `reach`, `likes`, `comments`, `shares`, `saved`) to recommend your audience's highest-reaction slots.

## Architecture
```text
GitHub Actions (daily cron / mobile trigger)
  -> src/generate_script.py   (Gemini API free tier or queue fallback)
  -> src/build_reel.py        (edge-tts + Pexels/Pixabay + ASS captions + FFmpeg)
  -> src/validate_media.py    (1080x1920, H.264, AAC 48 kHz, faststart)
  -> src/optimize_timing.py   (Instagram Insights peak-time ranking)
  -> src/upload_storage.py    (Vercel Blob or Cloudflare R2 HTTPS URLs)
  -> src/update_manifest.py   (Updates web/public/data/posts.json for Vercel)
  -> Vercel Mobile Dashboard  (Preview video -> Edit OR Approve & Post)
  -> publish_reel.yml         (Meta Graph API -> saves live permalink to Git)
```

## Deploy in 3 Simple Steps

### 1. Deploy Vercel Mobile Dashboard
1. Import `Ashikyusuf13/instgram-reels` into Vercel.
2. Set **Root Directory** to `web`.
3. Add **Environment Variables** in Vercel:
   - `GITHUB_TOKEN` (GitHub fine-grained PAT with `Actions: Read & write` and `Contents: Read`)
   - `GITHUB_REPO` (`Ashikyusuf13/instgram-reels`)
   - `GITHUB_REF` (`master`)
   - `DASHBOARD_PIN` (any secret PIN you choose, e.g. 6+ digits)
   - `BLOB_READ_WRITE_TOKEN` (enable **Vercel Blob** inside Vercel Storage tab)
4. Deploy and open your Vercel URL on your phone → **Add to Home Screen**.

### 2. Add GitHub Actions Secrets
Open **Repo → Settings → Secrets and variables → Actions** and add:
- **Required for live posting:** `IG_USER_ID`, `IG_ACCESS_TOKEN`, `BLOB_READ_WRITE_TOKEN` *(or `R2_*` keys)*
- **Recommended for best content:** `GEMINI_API_KEY` (free), `PEXELS_API_KEY` (free)
- **Optional:** `PIXABAY_API_KEY`, `IG_TOKEN_EXPIRES_AT`, `GEMINI_MODEL`

### 3. Local Usage (Optional)
```powershell
.\.venv\Scripts\python.exe src\generate_script.py --date 2026-12-26
.\.venv\Scripts\python.exe src\build_reel.py --date 2026-12-26 --upload-draft
.\.venv\Scripts\python.exe src\publish_instagram.py --date 2026-12-26 --dry-run
.\.venv\Scripts\python.exe src\publish_instagram.py --date 2026-12-26 --approve
```

## Installed Skills-Only Stack (No Content/Video APIs Required)
Run `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install_skills.ps1` to clone all 15 verified GitHub repositories into `vendor/` and register **89 Antigravity skill folders** into `.agents/skills/` (enforced by `.agents/rules/local-no-api-mode.md`):
- **Content & Growth (`Jakeschincariol/instagram-agent-skill`):** `ig-reel`, `ig-caption`, `ig-human`, `ig-viral`, `ig-carousel`, `ig-plan`, `ig-profile`, `ig-story`, `ig-audit`, `ig-reply`, `ig-comment`, `ig-dm`, `ig-repurpose`
- **Video Editing & Shorts:** `kajisho5/ffmpeg-skill`, `ychoi-kr/claude-ffmpeg-skill`, `kurbaitaev/ghost-editor`, `AgriciDaniel/claude-shorts`
- **Motion Graphics, 3D & HTML-to-MP4:** `heygen-com/hyperframes`, `iart-ai/motion-skills`, `Barty-Bart/motion-graphics`, `mattypark/Motion-graphics-skill`, `CloudAI-X/threejs-skills`, `full-stack-skills/threejs-skills`
- **CLI & Research Tools:** `yt-dlp/yt-dlp` (installed in `.venv`), `openai/whisper`, `LPengYang/MotionClone`, `zhuyansen/awesome-claude-video-skills`

## Security Notes
- Never commit `.env` or API tokens to Git.
- Every mobile API trigger (`POST /api/trigger`) requires `DASHBOARD_PIN`.
- `publish_instagram.py` refuses to upload without `--approve`.
- `daily_draft.yml` passes mobile inputs safely via `env:` and bash arrays.
