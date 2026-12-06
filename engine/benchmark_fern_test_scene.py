"""Render one representative frame and fail fast if the pickup scene is too slow."""
from __future__ import annotations
import argparse
import sys
import time
from pathlib import Path
import bpy

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "fern_character_pickup_test" / "benchmark"

def arguments():
    raw = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--frame", type=int, default=None)
    parser.add_argument("--max-seconds", type=float, default=180.0)
    return parser.parse_args(raw)

def main():
    args = arguments()
    scene = bpy.context.scene
    frame = args.frame if args.frame is not None else int(scene.get("benchmark_frame", 150))
    if not scene.frame_start <= frame <= scene.frame_end:
        raise ValueError(f"Benchmark frame {frame} is outside {scene.frame_start}-{scene.frame_end}")
    OUT.mkdir(parents=True, exist_ok=True)
    scene.render.use_persistent_data = True
    scene.frame_set(frame)
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.filepath = str(OUT / f"pickup_frame_{frame:03d}")
    start = time.perf_counter()
    print(
        f"[benchmark] Start frame={frame}, size={scene.render.resolution_x}x{scene.render.resolution_y}, "
        f"samples={scene.cycles.samples}, persistent_data={scene.render.use_persistent_data}",
        flush=True,
    )
    bpy.ops.render.render(write_still=True)
    elapsed = time.perf_counter() - start
    image_path = OUT / f"pickup_frame_{frame:03d}.png"
    if not image_path.is_file() or image_path.stat().st_size == 0:
        raise RuntimeError(f"Benchmark image was not created: {image_path}")
    print(f"[benchmark] PASS frame={frame} seconds={elapsed:.2f} bytes={image_path.stat().st_size}", flush=True)
    if elapsed > args.max_seconds:
        raise RuntimeError(f"Benchmark exceeded {args.max_seconds:.0f}s limit: {elapsed:.2f}s")

if __name__ == "__main__":
    main()
