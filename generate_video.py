"""
AI Video Generator — "Introducing Bhagat Singh"
=================================================

A single-file Python pipeline that produces a ~10-second introductory video
about the Indian freedom fighter Bhagat Singh using ONLY free, no-signup APIs.

Pipeline
--------
1. Narration  : crafted script -> edge-tts (free Microsoft neural voices)
2. Visuals    : 5 cinematic stills -> Pollinations.ai (free, no API key)
3. Music      : a subtle ambient pad synthesised locally (royalty-free)
4. Assembly   : MoviePy adds a title card, Ken Burns motion, on-screen
                captions, fade in/out, mixes music under the narration,
                and exports a vertical (Reels/Shorts) MP4.

Run
---
    pip install -r requirements.txt
    python generate_video.py

Output
------
    output/output.mp4   (~12s, 1080x1920 vertical, 30fps, voiceover + music)

No API keys, accounts, or payment required.
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
import urllib.parse
from pathlib import Path

import numpy as np
import requests

# MoviePy 1.0.3 still references the old Pillow constant Image.ANTIALIAS, which
# was removed in Pillow 10. Restore it for backwards compatibility.
from PIL import Image as _PILImage
from PIL import ImageDraw, ImageFont

if not hasattr(_PILImage, "ANTIALIAS"):
    _PILImage.ANTIALIAS = _PILImage.LANCZOS

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
NARRATION_PATH = OUTPUT_DIR / "narration.mp3"
FINAL_VIDEO_PATH = OUTPUT_DIR / "output.mp4"

# Video specs — vertical 1080x1920 for Reels / Shorts / TikTok.
WIDTH, HEIGHT = 1080, 1920
FPS = 30

# Title card shown at the start.
TITLE_TEXT = "Bhagat Singh"
TITLE_DATES = "1907 – 1931"
TITLE_SUBTITLE = "Indian Freedom Fighter & Revolutionary"
TITLE_CARD_DURATION = 2.2  # seconds

# Fade durations (seconds).
FADE_DURATION = 1.0

# Background music level relative to narration (0..1). Kept subtle.
MUSIC_VOLUME = 0.10

# Free Microsoft neural voice (clear, expressive). Alternatives:
#   "en-IN-PrabhatNeural" (Indian English male)
#   "en-US-GuyNeural"     (US male)
TTS_VOICE = "en-IN-PrabhatNeural"

# Slightly faster delivery to land the script close to the 10-second target.
TTS_RATE = "+25%"

# Tightened to ~20 words so it lands near 10 seconds at the rate above.
NARRATION = (
    "Bhagat Singh, a fearless revolutionary of India's freedom struggle. "
    "At twenty-three, he embraced martyrdom for the nation. "
    "Inquilab Zindabad! Long live the revolution!"
)

# One cinematic still per ~2-second scene. Each prompt follows the structure
# subject + setting + lighting + medium + quality cues — deliberate prompt
# engineering for the strongest possible visuals.
SCENE_PROMPTS = [
    "Cinematic portrait of a young Indian revolutionary in the 1920s, wearing a "
    "felt fedora hat, determined eyes, sepia film tone, dramatic side lighting, "
    "highly detailed, 35mm photograph",

    "1920s colonial India street, freedom protesters marching with banners, "
    "dramatic golden-hour light, dust in the air, cinematic, photorealistic",

    "Vintage prison cell with a single beam of light through iron bars, symbolic "
    "of sacrifice and unbroken resolve, moody, cinematic, photorealistic",

    "Indian national tricolour flag waving against a dramatic dawn sky, hopeful "
    "and powerful, cinematic, ultra detailed",

    "Glowing golden text 'Inquilab Zindabad' over a radiant sunrise across India, "
    "inspirational, cinematic, warm golden tones",
]

# One short caption per scene, shown as a subtitle synced to that scene.
SCENE_CAPTIONS = [
    "Bhagat Singh",
    "A fearless revolutionary",
    "of India's freedom struggle",
    "At twenty-three, he embraced martyrdom",
    "Inquilab Zindabad — Long live the revolution!",
]

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def log(step: str, message: str) -> None:
    print(f"[{step}] {message}", flush=True)


def ensure_dirs() -> None:
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Step 1 — Narration (edge-tts)
# ---------------------------------------------------------------------------


async def _synthesize(text: str, voice: str, out_path: Path) -> None:
    import edge_tts

    communicate = edge_tts.Communicate(text, voice, rate=TTS_RATE)
    await communicate.save(str(out_path))


def generate_narration() -> None:
    log("TTS", f"Synthesizing narration with voice '{TTS_VOICE}'...")
    asyncio.run(_synthesize(NARRATION, TTS_VOICE, NARRATION_PATH))
    if not NARRATION_PATH.exists() or NARRATION_PATH.stat().st_size == 0:
        raise RuntimeError("Narration audio was not created.")
    log("TTS", f"Saved narration -> {NARRATION_PATH.name}")


# ---------------------------------------------------------------------------
# Step 2 — Visuals (Pollinations.ai)
# ---------------------------------------------------------------------------


def generate_image(prompt: str, index: int, seed: int) -> Path:
    """Fetch a single still from Pollinations.ai (free, no key)."""
    encoded = urllib.parse.quote(prompt, safe="")
    url = (
        f"https://image.pollinations.ai/prompt/{encoded}"
        f"?width={WIDTH}&height={HEIGHT}&nologo=true&seed={seed}&model=flux"
    )
    out_path = IMAGES_DIR / f"scene_{index:02d}.png"

    last_error: Exception | None = None
    for attempt in range(1, 4):
        try:
            log("IMAGE", f"Scene {index}: requesting (attempt {attempt})...")
            resp = requests.get(url, timeout=120)
            resp.raise_for_status()
            if not resp.content or len(resp.content) < 1000:
                raise RuntimeError("Empty/too-small image response.")
            out_path.write_bytes(resp.content)
            log("IMAGE", f"Scene {index}: saved -> {out_path.name}")
            return out_path
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            log("IMAGE", f"Scene {index}: failed ({exc}); retrying...")
            time.sleep(3 * attempt)

    raise RuntimeError(f"Could not generate image for scene {index}: {last_error}")


def generate_all_images() -> list[Path]:
    paths: list[Path] = []
    for i, prompt in enumerate(SCENE_PROMPTS, start=1):
        paths.append(generate_image(prompt, i, seed=1000 + i))
    return paths


# ---------------------------------------------------------------------------
# Step 3 — Text rendering (Pillow, no ImageMagick needed)
# ---------------------------------------------------------------------------


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    """Load a system TrueType font with sensible Windows/cross-platform fallbacks."""
    candidates = (
        ["arialbd.ttf", "ariblk.ttf", "segoeuib.ttf", "DejaVuSans-Bold.ttf"]
        if bold
        else ["arial.ttf", "segoeui.ttf", "DejaVuSans.ttf"]
    )
    for name in candidates:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _draw_centered_text(
    draw: "ImageDraw.ImageDraw",
    text: str,
    font: ImageFont.FreeTypeFont,
    center_x: int,
    top_y: int,
    fill=(255, 255, 255, 255),
    stroke=4,
) -> int:
    """Draw horizontally centered text; return the height consumed."""
    bbox = draw.textbbox((0, 0), text, font=font, stroke_width=stroke)
    w = bbox[2] - bbox[0]
    h = bbox[3] - bbox[1]
    draw.text(
        (center_x - w / 2, top_y),
        text,
        font=font,
        fill=fill,
        stroke_width=stroke,
        stroke_fill=(0, 0, 0, 230),
    )
    return h


def _caption_overlay_array(text: str) -> np.ndarray:
    """Render a bottom-third subtitle (with a soft shadow strip) to an RGBA array."""
    img = _PILImage.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    font = _load_font(int(WIDTH * 0.052), bold=True)

    # Word-wrap to fit within ~90% of the width.
    max_w = int(WIDTH * 0.9)
    words = text.split()
    lines: list[str] = []
    line = ""
    for word in words:
        trial = (line + " " + word).strip()
        if draw.textlength(trial, font=font) <= max_w:
            line = trial
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)

    line_h = int(font.size * 1.25)
    block_h = line_h * len(lines)
    start_y = int(HEIGHT * 0.80) - block_h // 2

    # Subtle translucent strip behind the captions for readability.
    pad = int(WIDTH * 0.04)
    strip = _PILImage.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(strip)
    sdraw.rectangle(
        [0, start_y - pad, WIDTH, start_y + block_h + pad],
        fill=(0, 0, 0, 90),
    )
    img = _PILImage.alpha_composite(img, strip)
    draw = ImageDraw.Draw(img)

    y = start_y
    for ln in lines:
        _draw_centered_text(draw, ln, font, WIDTH // 2, y, fill=(255, 236, 179, 255))
        y += line_h

    return np.array(img)


def _title_overlay_array() -> np.ndarray:
    """Render the title card text block to an RGBA array."""
    img = _PILImage.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    title_font = _load_font(int(WIDTH * 0.12), bold=True)
    dates_font = _load_font(int(WIDTH * 0.06), bold=False)
    sub_font = _load_font(int(WIDTH * 0.042), bold=False)

    cx = WIDTH // 2
    y = int(HEIGHT * 0.36)
    y += _draw_centered_text(draw, TITLE_TEXT, title_font, cx, y, fill=(255, 215, 0, 255)) + int(HEIGHT * 0.03)
    y += _draw_centered_text(draw, TITLE_DATES, dates_font, cx, y, fill=(255, 255, 255, 255)) + int(HEIGHT * 0.02)
    _draw_centered_text(draw, TITLE_SUBTITLE, sub_font, cx, y, fill=(220, 220, 220, 255))

    return np.array(img)


# ---------------------------------------------------------------------------
# Step 4 — Background music (synthesised locally, royalty-free)
# ---------------------------------------------------------------------------


def make_background_music(duration: float, fps: int = 44100):
    """Generate a subtle, slowly evolving ambient pad — fully royalty-free."""
    from moviepy.audio.AudioClip import AudioArrayClip

    t = np.linspace(0, duration, int(duration * fps), endpoint=False)

    def chord(freqs: list[float]) -> np.ndarray:
        wave = np.zeros_like(t)
        for f in freqs:
            # Two slightly detuned sines per note for a warm, analog pad feel.
            wave += np.sin(2 * np.pi * f * t)
            wave += 0.5 * np.sin(2 * np.pi * (f * 1.004) * t)
        return wave / (len(freqs) * 1.5)

    # A gentle minor-flavoured progression (A minor -> F major feel).
    chord_a = chord([110.00, 164.81, 220.00, 261.63])
    chord_b = chord([87.31, 130.81, 220.00, 349.23])

    # Smooth crossfade between the two chords around the midpoint.
    mid = duration / 2
    xf = min(1.5, duration / 4)
    blend = np.clip((t - (mid - xf / 2)) / xf, 0.0, 1.0)
    signal = chord_a * (1 - blend) + chord_b * blend

    # Overall fade in / out envelope.
    env = np.ones_like(t)
    fade_n = int(min(FADE_DURATION + 0.5, duration / 3) * fps)
    if fade_n > 0:
        env[:fade_n] = np.linspace(0, 1, fade_n)
        env[-fade_n:] = np.linspace(1, 0, fade_n)

    signal = signal * env * MUSIC_VOLUME
    stereo = np.column_stack([signal, signal]).astype(np.float32)
    return AudioArrayClip(stereo, fps=fps)


# ---------------------------------------------------------------------------
# Step 5 — Assembly (MoviePy)
# ---------------------------------------------------------------------------


def _ken_burns_clip(image_path: Path, duration: float, caption: str | None):
    """An ImageClip with a slow zoom-in (Ken Burns) effect plus an optional caption."""
    from moviepy.editor import ImageClip, CompositeVideoClip

    base = ImageClip(str(image_path)).set_duration(duration)
    base = base.resize(newsize=(WIDTH, HEIGHT))
    zooming = base.resize(lambda t: 1 + 0.06 * (t / max(duration, 0.01)))
    zooming = zooming.set_position(("center", "center"))

    layers = [zooming]
    if caption:
        cap = ImageClip(_caption_overlay_array(caption), transparent=True)
        cap = cap.set_duration(duration).crossfadein(0.3)
        layers.append(cap)

    return CompositeVideoClip(layers, size=(WIDTH, HEIGHT)).set_duration(duration)


def _title_card_clip(duration: float):
    """A title card: the portrait, darkened, with name + dates + subtitle."""
    from moviepy.editor import ImageClip, CompositeVideoClip, ColorClip

    bg_path = IMAGES_DIR / "scene_01.png"
    if bg_path.exists():
        bg = ImageClip(str(bg_path)).set_duration(duration).resize(newsize=(WIDTH, HEIGHT))
        # Slow push-in on the portrait behind the title.
        bg = bg.resize(lambda t: 1 + 0.04 * (t / max(duration, 0.01)))
        bg = bg.set_position(("center", "center"))
        dim = ColorClip((WIDTH, HEIGHT), color=(0, 0, 0)).set_opacity(0.55).set_duration(duration)
        layers = [bg, dim]
    else:
        layers = [ColorClip((WIDTH, HEIGHT), color=(10, 10, 15)).set_duration(duration)]

    title = ImageClip(_title_overlay_array(), transparent=True)
    title = title.set_duration(duration).crossfadein(0.5)
    layers.append(title)

    return CompositeVideoClip(layers, size=(WIDTH, HEIGHT)).set_duration(duration)


def build_video(image_paths: list[Path]) -> None:
    from moviepy.editor import (
        AudioFileClip,
        CompositeAudioClip,
        concatenate_videoclips,
    )

    log("VIDEO", "Loading narration audio...")
    narration = AudioFileClip(str(NARRATION_PATH))
    narration_dur = max(narration.duration, 1.0)
    per_scene = narration_dur / len(image_paths)
    total = TITLE_CARD_DURATION + narration_dur
    log(
        "VIDEO",
        f"Title {TITLE_CARD_DURATION:.1f}s + narration {narration_dur:.2f}s "
        f"= {total:.2f}s total ({per_scene:.2f}s/scene)",
    )

    log("VIDEO", "Building title card, scenes, and captions...")
    title_clip = _title_card_clip(TITLE_CARD_DURATION)
    scene_clips = [
        _ken_burns_clip(p, per_scene, SCENE_CAPTIONS[i] if i < len(SCENE_CAPTIONS) else None)
        for i, p in enumerate(image_paths)
    ]

    video = concatenate_videoclips([title_clip, *scene_clips], method="compose")

    log("VIDEO", "Synthesising royalty-free background music...")
    music = make_background_music(total)

    # Narration starts after the title card; music plays under everything.
    mixed = CompositeAudioClip([music, narration.set_start(TITLE_CARD_DURATION)])

    video = video.set_audio(mixed).set_duration(total)
    video = video.fadein(FADE_DURATION).fadeout(FADE_DURATION)

    log("VIDEO", f"Rendering -> {FINAL_VIDEO_PATH.name} (this can take a minute)...")
    video.write_videofile(
        str(FINAL_VIDEO_PATH),
        fps=FPS,
        codec="libx264",
        audio_codec="aac",
        threads=4,
        preset="medium",
    )

    # Clean up clip resources.
    narration.close()
    music.close()
    title_clip.close()
    for c in scene_clips:
        c.close()
    video.close()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> int:
    print("=" * 60)
    print("  AI Video Generator — Introducing Bhagat Singh")
    print("=" * 60)

    ensure_dirs()

    try:
        generate_narration()
        image_paths = generate_all_images()
        build_video(image_paths)
    except Exception as exc:  # noqa: BLE001
        log("ERROR", str(exc))
        return 1

    print("-" * 60)
    log("DONE", f"Video ready: {FINAL_VIDEO_PATH}")
    print("-" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
