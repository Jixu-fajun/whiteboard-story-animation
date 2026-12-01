# whiteboard-story-animation

> Turn SRT subtitles or a narration script into a hand-drawn whiteboard explainer video.

A dual-engine whiteboard animation generator. It produces 9:16 vertical videos in a signature **orange marker pen** style out of the box, with word-level cueing, deterministic frame rendering, theme switching, text-to-speech, and automated QA. Built for science explainers, short lessons, and knowledge cards.

[中文 README](README.md) · [License](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)

---

## Features

- **Two rendering engines**
  - **Track B (vector, default)**: SVG paths drawn stroke by stroke. `frame_at(t)` is a pure function of time — every frame is reproducible, seekable, and re-renderable in isolation. Ideal for icons, flowcharts, maps, charts and punchline text.
  - **Track A (reveal)**: region-mask "ink revealing" with continuous brush strokes, for illustrated character/scene storytelling.
- **Pictures follow the narration**: elements appear in semantic order; word-level cueing via `"cue": {"word": "keyword"}`.
- **Theme switching**: `marker` (default) / `midnight` / `paper` / `classic` / `warm` / `cool` / `mint` / `sakura`, plus custom JSON.
- **Full toolchain**: SRT-to-story, TTS (edge-tts, falls back to apiz on 403), original-audio alignment, strict layout auditing, frame sampling, and final video verification.
- **Batteries included**: bundled MiSans Chinese font (commercial use permitted), 30+ ready-made doodle strokes, and 45 real maps.

---

## Install

```bash
pip install -r requirements.txt        # Pillow
# FFmpeg (with libx264) must be installed and on PATH
```

Optional:

```bash
pip install edge-tts                   # narration voice (zh-CN-XiaoxiaoNeural)
pip install faster-whisper             # original audio alignment (align.py)
pip install -r requirements-art.txt    # Track A art generation (render_art.py)
```

Track A needs its own virtual environment on first use:

```bash
cd scripts/reveal
python prepare_env.py --check
python prepare_env.py
```

Self-check:

```bash
cd scripts
python doctor.py
python selftest.py
```

---

## Quick start (Track B)

```bash
# 1. subtitles -> story.json + timeline.json
python scripts/srt_to_story.py subtitles.srt ./myvideo --theme marker --track vector

# 2. edit ./myvideo/story.json and fill in `elements` for each scene
#    start from assets/通用分镜模板.json; strokes reference assets/图库.md

# 3. (optional) narration audio
python scripts/tts.py ./myvideo/story.json

# 4. checks
python scripts/render.py ./myvideo/story.with_audio.json --check
python scripts/audit.py ./myvideo/story.with_audio.json --strict

# 5. sample frame -> render
python scripts/render.py ./myvideo/story.with_audio.json --frame-at 1.5 -o ./myvideo/sample.png
python scripts/render.py ./myvideo/story.with_audio.json --timeline ./myvideo/timeline.json -o ./myvideo/out.mp4

# 6. QA
python scripts/check_frames.py ./myvideo/story.with_audio.json --sample 5 --out ./myvideo/sheet.jpg
python scripts/verify.py --file ./myvideo/out.mp4
```

> Sample a frame near the **end** of a scene (e.g. second 6-7 of an 8-second scene) — at the start the strokes are still being drawn.

---

## License & attribution

- Code: **MIT License** — see [LICENSE](LICENSE).
- **MiSans font**: trademark owned by Xiaomi, free for all uses including commercial; the font itself may not be modified. See `assets/fonts/LICENSE-MiSans.txt`.
- **Hand art**: the **"姜哥爱胡说"** text printed on the pen in `assets/drawing-hand.png` is the author's personal mark and is retained. Replace the image if you need your own branding.
- Some visual style recipes were adapted from MIT-licensed projects — see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
