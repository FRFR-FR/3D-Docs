"""Render one representative pickup frame and fail fast if the scene stalls."""
from __future__ import annotations
import argparse
import sys
import time
from pathlib import Path
import bpy

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "fern_character_pickup_repaired" / "benchmark"

def arguments() -> argparse.Namespace:
    raw = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--frame", type=int, default=150)
    parser.add_argument("--max-seconds", type=float, default=180.0)
    return parser.parse_args(raw)

def main() -> None:
    args = arguments()
    scene = bpy.context.scene
    contact = int(scene.get("pickup_repair_contact_frame", args.frame))
    pickup_end = int(scene.get("pickup_repair_lift_end", args.frame))
    frames = sorted(set((contact, max(contact, min(pickup_end, contact + 20)))))
    OUT.mkdir(parents=True, exist_ok=True)
    scene.render.use_persistent_data = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"

    total_start = time.perf_counter()
    for frame in frames:
        if not scene.frame_start <= frame <= scene.frame_end:
            raise ValueError(f"Benchmark frame {frame} is outside {scene.frame_start}-{scene.frame_end}")
        scene.frame_set(frame)
        scene.render.filepath = str(OUT / f"pickup_frame_{frame:03d}")
        started = time.perf_counter()
        print(
            f"[benchmark] Frame {frame}: {scene.render.resolution_x}x{scene.render.resolution_y}, "
            f"{scene.cycles.samples} samples, {scene.render.threads} CPU threads, "
            f"persistent_data={scene.render.use_persistent_data}",
            flush=True,
        )
        bpy.ops.render.render(write_still=True)
        image_path = OUT / f"pickup_frame_{frame:03d}.png"
        if not image_path.is_file() or image_path.stat().st_size == 0:
            raise RuntimeError(f"Benchmark image was not created: {image_path}")
        print(
            f"[benchmark] PASS frame={frame} elapsed_seconds={time.perf_counter()-started:.2f} "
            f"file_bytes={image_path.stat().st_size}",
            flush=True,
        )
    elapsed = time.perf_counter() - total_start
    if elapsed > args.max_seconds:
        raise RuntimeError(f"Mechanics benchmark exceeded {args.max_seconds:.0f}s: {elapsed:.2f}s")
    print(f"[benchmark] ALL MECHANICS FRAMES PASS total_seconds={elapsed:.2f}", flush=True)

if __name__ == "__main__":
    main()
