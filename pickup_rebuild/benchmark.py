"""Render action-key frames and estimate the full 1080p output cost."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "fern_pickup_rebuild" / "benchmark"
REPORT = OUT / "benchmark_report.json"


def arguments():
    raw = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-frame-seconds", type=float, default=180.0)
    parser.add_argument("--max-estimated-minutes", type=float, default=135.0)
    return parser.parse_args(raw)


def main():
    args = arguments()
    scene = bpy.context.scene
    walk_end = int(scene["walk_end_frame"])
    contact = int(scene["contact_frame"])
    lift = int(scene["lift_frame"])
    hold = int(scene["hold_frame"])
    frames = sorted(set((
        1,
        max(1, walk_end // 2),
        walk_end,
        contact,
        lift,
        hold,
    )))
    if len(frames) < 5:
        raise RuntimeError(f"Insufficient distinct benchmark frames: {frames}")

    OUT.mkdir(parents=True, exist_ok=True)
    scene.render.use_persistent_data = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    results = []

    for frame in frames:
        scene.frame_set(frame)
        scene.render.filepath = str(OUT / f"phase_{frame:03d}")
        target = OUT / f"phase_{frame:03d}.png"
        started = time.perf_counter()
        print(
            f"[benchmark] frame={frame}; {scene.render.resolution_x}x{scene.render.resolution_y}; "
            f"cycles={scene.cycles.samples}; denoise={scene.cycles.use_denoising}",
            flush=True,
        )
        bpy.ops.render.render(write_still=True)
        elapsed = time.perf_counter() - started
        if not target.is_file() or target.stat().st_size < 20_000:
            raise RuntimeError(f"Benchmark image missing/too small: {target}")
        results.append({
            "frame": frame,
            "seconds": round(elapsed, 3),
            "bytes": target.stat().st_size,
            "file": target.name,
        })
        print(
            f"[benchmark] frame {frame} done in {elapsed:.2f}s "
            f"({target.stat().st_size:,} bytes)",
            flush=True,
        )
        if elapsed > args.max_frame_seconds:
            raise RuntimeError(
                f"Frame {frame} took {elapsed:.1f}s; limit={args.max_frame_seconds:.1f}s"
            )

    mean_seconds = sum(item["seconds"] for item in results) / len(results)
    max_seconds = max(item["seconds"] for item in results)
    total_frames = scene.frame_end - scene.frame_start + 1
    estimated_minutes = mean_seconds * total_frames / 60.0
    report = {
        "status": "passed" if estimated_minutes <= args.max_estimated_minutes else "failed",
        "scene": "fern_pickup_rebuild",
        "resolution": [scene.render.resolution_x, scene.render.resolution_y],
        "fps": scene.render.fps,
        "samples": results,
        "mean_frame_seconds": round(mean_seconds, 3),
        "max_frame_seconds": round(max_seconds, 3),
        "frame_count": total_frames,
        "estimated_full_render_minutes": round(estimated_minutes, 2),
        "render_budget_minutes": args.max_estimated_minutes,
    }
    REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(
        f"[benchmark] estimated full render={estimated_minutes:.1f} min; "
        f"mean={mean_seconds:.2f}s/frame; max={max_seconds:.2f}s/frame",
        flush=True,
    )
    if estimated_minutes > args.max_estimated_minutes:
        raise RuntimeError(
            f"Projected full render {estimated_minutes:.1f}min exceeds "
            f"{args.max_estimated_minutes:.1f}min budget"
        )
    print(f"[benchmark] PASS; report={REPORT}", flush=True)


if __name__ == "__main__":
    main()
