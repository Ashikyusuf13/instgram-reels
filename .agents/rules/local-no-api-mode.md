---
trigger: always_on
---

# Local Skills-Only Mode (No Content/Video APIs)

For ALL Instagram Reels content creation, strategy, hooks, scripts, captions, humanizing, motion graphics, editing, and video rendering in this workspace:

1. **DO NOT call external AI/content/stock APIs** (`GEMINI_API_KEY`, `PEXELS_API_KEY`, `PIXABAY_API_KEY`, OpenAI API, HeyGen API, etc.).
2. **USE the installed Antigravity workspace skills in `.agents/skills/`** directly:
   - **Instagram Content & Strategy** (`Jakeschincariol/instagram-agent-skill`): `ig-*` skills (`ig-reel`, `ig-caption`, `ig-human`, `ig-viral`, `ig-profile`, etc.) for viral hooks, natural human-sounding scripts, optimized captions, and weekly calendars.
   - **FFmpeg & Local Video Editing**: `ffmpeg-skill`, `claude-ffmpeg-skill`, `ghost-editor`, `claude-shorts` for cuts, 9:16 vertical framing, silence removal, loudness normalization, and animated captions.
   - **Motion Graphics, 3D & HTML→MP4 Rendering**: `hyperframes`, `motion-skills-iart`, `motion-graphics-barty`, `motion-graphics-matty`, `threejs-skills-*` for programmatic animated Reels without paid stock APIs.
   - **Local CLI Tools** (`vendor/` & `.venv`): `yt-dlp` for downloading permitted reference/source media, `whisper` for offline transcription, `edge-tts` for free neural voiceover, and `FFmpeg` (via `imageio-ffmpeg`) for H.264/AAC/`faststart` MP4 encoding.
3. **Only step that requires external account access:** Uploading/publishing to Instagram itself (either official Meta Graph API tokens — free — or uploading the rendered `posts/YYYY-MM-DD/reel.mp4` manually from your phone).
4. **Always preview before publishing** — never run `publish_instagram.py --approve` without explicit user confirmation.
