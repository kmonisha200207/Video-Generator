# Introducing Bhagat Singh — AI Video Generator

A single-file Python pipeline that generates a **~10-second video** introducing
the Indian freedom fighter **Bhagat Singh**, using only **free, no-signup APIs**.

> Built as the screening assignment for the Junior AI Developer role: take a
> script, run it through a Python AI workflow, and squeeze the best visual and
> audio results out of today's free AI models.

## Demo

![Demo of the generated video](assets/demo.gif)

<sub>Animated preview (downscaled). Watch the full-quality vertical video at [`output/output.mp4`](output/output.mp4).</sub>

---

## What it does

| Stage | Service | Cost | API key? |
|-------|---------|------|----------|
| Narration (TTS) | [edge-tts](https://github.com/rany2/edge-tts) — Microsoft neural voices | Free | No |
| Visuals (text-to-image) | [Pollinations.ai](https://pollinations.ai) | Free | No |
| Background music | Synthesised locally with NumPy (ambient pad) | Free | No |
| Assembly | MoviePy + FFmpeg | Free | No |

The pipeline:

1. Converts a crafted narration script to speech (`en-IN-PrabhatNeural`).
2. Generates **5 cinematic stills** (one per ~2-second scene) from carefully
   engineered prompts.
3. Synthesises a **subtle royalty-free ambient music bed** under the narration.
4. Builds the final cut: an opening **title card** (name + dates), a **Ken Burns**
   slow-zoom per still, **on-screen captions** synced to each scene, and a
   **fade in / fade out** — exported as a **vertical 1080×1920** Reels/Shorts MP4.

---

## Requirements

- **Python 3.9+**
- **FFmpeg** installed and on your `PATH` (MoviePy uses it to render).
  - Windows: `winget install Gyan.FFmpeg` (or download from ffmpeg.org)
  - macOS: `brew install ffmpeg`
  - Linux: `sudo apt install ffmpeg`

## Setup & run

```bash
pip install -r requirements.txt
python generate_video.py
```

The final video appears at `output/output.mp4`, with intermediate stills in
`output/images/` and the voiceover at `output/narration.mp3`.

---

## Prompt-engineering strategy

Each image prompt is built with a deliberate structure:

```
subject  +  setting/era  +  lighting  +  medium  +  quality cues
```

Example:

> *Cinematic portrait of a young Indian revolutionary in the 1920s, wearing a
> felt fedora hat, determined eyes, sepia film tone, dramatic side lighting,
> highly detailed, 35mm photograph*

This layered approach gives the model strong, unambiguous direction on **who**,
**where**, **how it's lit**, and **what visual style** — producing consistent,
cinematic frames instead of generic images. The narration is kept to ~28 words
so it lands close to the 10-second target at a natural speaking pace.

## Customising

Open `generate_video.py` and edit:

- `NARRATION` — the spoken script.
- `SCENE_PROMPTS` — the per-scene image prompts.
- `SCENE_CAPTIONS` — the on-screen subtitle for each scene.
- `TITLE_TEXT`, `TITLE_DATES`, `TITLE_SUBTITLE` — the opening title card.
- `TTS_VOICE` — try `en-US-GuyNeural`, `en-GB-RyanNeural`, etc.
- `MUSIC_VOLUME` — background music level (0..1).
- `WIDTH`, `HEIGHT`, `FPS` — output format (default `1080x1920` vertical).
