#!/usr/bin/env python3
"""Generate three original, loopable background clips for faceless videos."""
from __future__ import annotations

import csv
import hashlib
import math
import random
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "background-loops"
WIDTH, HEIGHT = 1280, 720
FPS, DURATION = 15, 8
FRAME_COUNT = FPS * DURATION


def paper_mesh(frame_dir: Path) -> None:
    rng = random.Random(17)
    grain = [(rng.randrange(WIDTH), rng.randrange(HEIGHT),
              rng.choice([(226, 225, 217), (231, 230, 222), (237, 236, 228)]))
             for _ in range(1700)]
    for frame in range(FRAME_COUNT):
        phase = 2 * math.pi * frame / FRAME_COUNT
        ox, oy = 5 * math.sin(phase), 4 * math.cos(phase)
        im = Image.new("RGB", (WIDTH, HEIGHT), (246, 245, 237))
        draw = ImageDraw.Draw(im)
        for x in range(-HEIGHT, WIDTH + HEIGHT, 12):
            draw.line((x + ox, 0, x + HEIGHT + ox, HEIGHT),
                      fill=(225, 224, 215), width=1)
            draw.line((x + ox, 0, x - HEIGHT + ox, HEIGHT),
                      fill=(235, 234, 226), width=1)
        for x, y, colour in grain:
            draw.point((x, y), fill=colour)
        im.save(frame_dir / f"frame_{frame:04d}.png", optimize=True)


def grey_static(frame_dir: Path) -> None:
    rng = random.Random(29)
    im = Image.new("RGB", (WIDTH, HEIGHT), (199, 200, 197))
    pix = im.load()
    for _ in range(15000):
        x, y = rng.randrange(WIDTH), rng.randrange(HEIGHT)
        base = pix[x, y]
        delta = rng.choice((-2, -1, 1, 2))
        pix[x, y] = tuple(max(0, min(255, c + delta)) for c in base)
    for frame in range(FRAME_COUNT):
        im.save(frame_dir / f"frame_{frame:04d}.png", optimize=True)


def paper_particles(frame_dir: Path) -> None:
    rng = random.Random(43)
    dots = [(rng.randrange(WIDTH), rng.randrange(HEIGHT), rng.choice((1, 1, 2)))
            for _ in range(95)]
    rings = [(270, 345, 94), (825, 245, 60), (1010, 535, 116)]
    for frame in range(FRAME_COUNT):
        phase = 2 * math.pi * frame / FRAME_COUNT
        im = Image.new("RGB", (WIDTH, HEIGHT), (245, 243, 234))
        draw = ImageDraw.Draw(im)
        for x in range(64, WIDTH, 96):
            draw.line((x, 0, x, HEIGHT), fill=(238, 236, 226), width=1)
        for y in range(48, HEIGHT, 96):
            draw.line((0, y, WIDTH, y), fill=(238, 236, 226), width=1)
        pulse = 1.0 + 0.018 * math.sin(phase)
        for cx, cy, radius in rings:
            r = radius * pulse
            for scale, colour in ((1.0, (224, 222, 211)),
                                  (0.82, (232, 230, 220)),
                                  (0.64, (237, 235, 226))):
                rr = r * scale
                draw.ellipse((cx - rr, cy - rr, cx + rr, cy + rr),
                             outline=colour, width=1)
        drift = 2.0 * math.sin(phase)
        for i, (x, y, size) in enumerate(dots):
            yy = (y + drift * (1 if i % 2 else -1)) % HEIGHT
            draw.ellipse((x, yy, x + size, yy + size), fill=(220, 218, 207))
        im.save(frame_dir / f"frame_{frame:04d}.png", optimize=True)


def encode(frame_dir: Path, destination: Path) -> None:
    command = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-framerate", str(FPS), "-i", str(frame_dir / "frame_%04d.png"),
        "-frames:v", str(FRAME_COUNT), "-an",
        "-c:v", "libx264", "-preset", "slow", "-crf", "24",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(destination),
    ]
    subprocess.run(command, check=True)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [
        ("01_paper_mesh_loop.mp4", "Warm paper mesh",
         "Pale ivory paper with a fine woven mesh and a very slow drift."),
        ("02_light_grey_static_loop.mp4", "Light grey static",
         "Matte neutral light-grey field with barely visible fine grain; static."),
        ("03_neutral_paper_particles_loop.mp4", "Neutral paper particles",
         "Warm paper field with faint editorial grid, soft rings and subtle drifting particles."),
    ]
    renderers = (paper_mesh, grey_static, paper_particles)
    with tempfile.TemporaryDirectory(prefix="background-loops-") as temp:
        temp_root = Path(temp)
        for index, (filename, _, _) in enumerate(jobs):
            frame_dir = temp_root / f"set_{index}"
            frame_dir.mkdir()
            renderers[index](frame_dir)
            encode(frame_dir, OUT / filename)

    readme = """# Faceless YouTube Background Loops

Three original, procedurally generated background clips for explainer, documentary,
commentary and other faceless-video formats.

| File | Look | Suggested use |
|---|---|---|
| 01_paper_mesh_loop.mp4 | Warm ivory woven paper mesh with a very slow drift | General narration, text panels and diagrams |
| 02_light_grey_static_loop.mp4 | Matte light-grey field with very fine grain | Minimal layouts, subtitles and screenshots |
| 03_neutral_paper_particles_loop.mp4 | Pale paper, faint grid, subtle rings and particles | Chapter cards, transitions and quiet explainer sections |

Technical details: 1280×720, 16:9, H.264 MP4, 15 fps, 8 seconds each, silent.
Each clip is designed to repeat continuously. The grey background is intentionally
static; the paper mesh and particle treatment use restrained motion.

These are original generated assets made for this repository. No stock footage or
third-party media is bundled, and no attribution is required. Place the clip on a
background track, extend it to the scene length, then overlay footage, screenshots,
captions or diagrams.
"""
    (OUT / "README.md").write_text(readme, encoding="utf-8")
    with (OUT / "background_loops_catalog.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["filename", "title", "description", "width", "height",
                         "duration_seconds", "fps", "codec", "audio", "loopable",
                         "origin", "licence"])
        for filename, title, description in jobs:
            digest = hashlib.sha256((OUT / filename).read_bytes()).hexdigest()
            writer.writerow([filename, title, description, WIDTH, HEIGHT,
                             DURATION, FPS, "H.264", "none", "yes",
                             "original generated", "no attribution required"])
            print(f"{filename}: {digest}")


if __name__ == "__main__":
    main()
