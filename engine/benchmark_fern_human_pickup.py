"""Render and verify the human's floor contact and two-palm crate hold."""
from __future__ import annotations
import json
from pathlib import Path
import bpy

OUT = Path(__file__).resolve().parents[1] / "output" / "fern_human_pickup_repaired"
PROJECT = OUT / "fern_human_pickup_repaired.blend"

def main():
    if not PROJECT.is_file():
        raise FileNotFoundError(PROJECT)
    if bpy.context.scene.camera is None:
        raise RuntimeError("Human pickup benchmark scene has no camera")
    report = json.loads((OUT / "mechanics_validation.json").read_text(encoding="utf-8"))
    if report["human_final_foot_clearance_m"] > 0.06:
        raise RuntimeError("Human is floating above the floor")
    if report["crate_support_gap_m"] > 0.02:
        raise RuntimeError("Crate does not rest on the desktop before contact")
    for sample in report["two_palm_geometry_samples"]:
        if sample["left_palm_to_grip_m"] > 0.19 or sample["right_palm_to_grip_m"] > 0.19:
            raise RuntimeError(f"Two-palm contact validation failed at frame {sample['frame']}")
    OUT.joinpath("benchmark").mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    original_x, original_y, original_percentage = scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage
    original_samples = scene.cycles.samples
    original_format = scene.render.image_settings.file_format
    scene.render.resolution_x, scene.render.resolution_y = 1280, 720
    scene.render.resolution_percentage = 50
    scene.cycles.samples = 8
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    for frame in (84, 112, 160, 240):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        scene.render.filepath = str(OUT / "benchmark" / f"human_pickup_{frame:04d}.png")
        bpy.ops.render.render(write_still=True)
        path = Path(scene.render.filepath)
        if not path.is_file() or path.stat().st_size < 10_000:
            raise RuntimeError(f"Benchmark render missing or too small: {path}")
        print(f"BENCHMARK VERIFIED: frame={frame}, bytes={path.stat().st_size}")
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = original_x, original_y, original_percentage
    scene.cycles.samples = original_samples
    scene.render.image_settings.file_format = original_format
    print("Human floor, desk support, and both skinned palm contact points passed.")
if __name__ == "__main__":
    main()
