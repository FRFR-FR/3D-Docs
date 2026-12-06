"""Benchmark representative walk, contact and pickup frames before the full render."""
from __future__ import annotations
import argparse
import json
import sys
import time
from pathlib import Path
import bpy

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "fern_character_pickup_test" / "benchmark"
REPORT = OUT / "benchmark_report.json"


def arguments():
    raw = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-seconds", type=float, default=180.0,
                        help="Maximum time allowed for any representative frame")
    parser.add_argument("--max-estimated-minutes", type=float, default=132.0,
                        help="Maximum projected duration for the 240-frame render")
    return parser.parse_args(raw)


def main():
    args = arguments()
    scene = bpy.context.scene
    walk_start = int(scene.get("walk_start_frame", scene.frame_start))
    walk_end = int(scene.get("walk_end_frame", scene.frame_end))
    contact = int(scene.get("pickup_contact_frame", scene.frame_end))
    hold = int(scene.get("pickup_hold_frame", scene.frame_end))
    frames = sorted(set((
        walk_start,
        (walk_start + walk_end) // 2,
        walk_end,
        min(scene.frame_end, contact + 5),
        hold,
        int(scene.get("benchmark_frame", hold)),
    )))
    frames = [frame for frame in frames if scene.frame_start <= frame <= scene.frame_end]
    if len(frames) < 4:
        raise RuntimeError(f"Not enough distinct representative frames to benchmark: {frames}")

    OUT.mkdir(parents=True, exist_ok=True)
    scene.render.use_persistent_data = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    timings = []

    for frame in frames:
        scene.frame_set(frame)
        scene.render.filepath = str(OUT / f"pickup_frame_{frame:03d}")
        start = time.perf_counter()
        print(
            f"[benchmark] Rendering frame={frame}; resolution="
            f"{scene.render.resolution_x}x{scene.render.resolution_y}; "
            f"samples={scene.cycles.samples}; persistent_data=True",
            flush=True,
        )
        bpy.ops.render.render(write_still=True)
        elapsed = time.perf_counter() - start
        image_path = OUT / f"pickup_frame_{frame:03d}.png"
        if not image_path.is_file() or image_path.stat().st_size < 10_000:
            raise RuntimeError(f"Benchmark frame is missing or implausibly small: {image_path}")
        timings.append({
            "frame": frame,
            "seconds": round(elapsed, 3),
            "bytes": image_path.stat().st_size,
            "path": image_path.relative_to(ROOT).as_posix(),
        })
        print(
            f"[benchmark] Frame {frame} complete in {elapsed:.2f}s "
            f"({image_path.stat().st_size:,} bytes)",
            flush=True,
        )
        if elapsed > args.max_seconds:
            raise RuntimeError(
                f"Representative frame {frame} exceeded {args.max_seconds:.0f}s: {elapsed:.2f}s"
            )

    mean_seconds = sum(item["seconds"] for item in timings) / len(timings)
    max_seconds = max(item["seconds"] for item in timings)
    estimated_seconds = mean_seconds * (scene.frame_end - scene.frame_start + 1)
    estimated_minutes = estimated_seconds / 60.0
    report = {
        "status": "passed" if estimated_minutes <= args.max_estimated_minutes else "failed",
        "scene": "fern_character_pickup_test",
        "samples": timings,
        "mean_frame_seconds": round(mean_seconds, 3),
        "max_frame_seconds": round(max_seconds, 3),
        "estimated_240_frame_render_minutes": round(estimated_minutes, 2),
        "render_frame_count": scene.frame_end - scene.frame_start + 1,
        "estimated_render_limit_minutes": args.max_estimated_minutes,
    }
    REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(
        f"[benchmark] Estimated full render: {estimated_minutes:.1f} minutes "
        f"(mean={mean_seconds:.2f}s/frame; max={max_seconds:.2f}s/frame)",
        flush=True,
    )
    if estimated_minutes > args.max_estimated_minutes:
        raise RuntimeError(
            f"Estimated full render {estimated_minutes:.1f}min exceeds "
            f"{args.max_estimated_minutes:.1f}min job safety budget"
        )
    print(f"[benchmark] PASS; report={REPORT}", flush=True)


if __name__ == "__main__":
    main()
