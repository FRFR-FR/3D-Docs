"""Render representative frames and validate the assembled 18-scene Blender project."""
import bpy
import json
import os

scene = bpy.context.scene
assert bpy.data.filepath, "The project must be saved before QA."
assert scene.frame_start == 1
assert scene.frame_end == 18 * 240, f"Unexpected timeline end: {scene.frame_end}"
assert scene.camera is not None, "Master camera is missing."
assert len(bpy.data.objects) >= 150, f"Unexpectedly low object count: {len(bpy.data.objects)}"

# Every scene must remain present after assembly.
for n in range(1, 19):
    assert bpy.data.objects.get(f"Caption_{n}_Bar") is not None, f"Scene {n} caption bar missing"
    assert bpy.data.objects.get(f"Caption_{n}_Txt") is not None, f"Scene {n} caption text missing"

cam = scene.camera
camera_samples = []
for n in range(1, 19):
    frame = 1 + (n - 1) * 240
    scene.frame_set(frame)
    expected_y = 10.0 - 100.0 * (n - 1)
    actual_y = float(cam.location.y)
    assert abs(actual_y - expected_y) < 0.05, (n, actual_y, expected_y)
    camera_samples.append({"scene": n, "frame": frame, "camera_y": actual_y})

root = os.path.dirname(bpy.data.filepath)
qa_dir = os.path.join(root, "qa")
os.makedirs(qa_dir, exist_ok=True)
scene.render.image_settings.file_format = "PNG"
scene.render.resolution_percentage = 35
scene.render.filepath = os.path.join(qa_dir, "scene_")
frames = [1, 241, 481, 1201, 1921, 2881, 4320]
rendered = []
for frame in frames:
    scene.frame_set(frame)
    # Use a distinct deterministic filename; otherwise write_still overwrites
    # the previous sample because Blender does not append frame numbers here.
    scene.render.filepath = os.path.join(qa_dir, f"scene_{frame:04d}.png")
    bpy.ops.render.render(write_still=True)
    rendered.append(frame)

report = {
    "status": "passed",
    "blender_version": bpy.app.version_string,
    "timeline_frames": scene.frame_end,
    "fps": scene.render.fps,
    "resolution": [scene.render.resolution_x, scene.render.resolution_y],
    "object_count": len(bpy.data.objects),
    "mesh_count": sum(1 for obj in bpy.data.objects if obj.type == "MESH"),
    "scene_count": 18,
    "camera_samples": camera_samples,
    "qa_frames": rendered,
    "qa_resolution_percentage": 35,
}
with open(os.path.join(root, "execution_report.json"), "w", encoding="utf-8") as f:
    json.dump(report, f, indent=2)
print(json.dumps(report, indent=2))
