"""Validate the complete Theranos scene layout and render visual QA frames."""
import bpy
import json
import os
import numpy as np
from bpy_extras.object_utils import world_to_camera_view

scene = bpy.context.scene
assert bpy.data.filepath, "The project must be saved before QA."
assert scene.frame_start == 1
assert scene.frame_end == 18 * 240, f"Unexpected timeline end: {scene.frame_end}"
assert scene.camera is not None, "Master camera is missing."
assert len(bpy.data.objects) >= 150, f"Unexpectedly low object count: {len(bpy.data.objects)}"

cam = scene.camera
assert abs(float(cam.location.z) - (-0.8)) < 0.05, "Camera is not centred on the 16:9 scene window."

# The portrait canvas contains a centred 16:9 picture window. Ensure a real,
# representative object from every scene projects inside that window and in
# front of the camera, not merely somewhere in the full 9:16 canvas.
hero_objects = {
    1: "Droplet",
    2: "Edison",
    3: "Cylinder",
    4: "S4_9B",
    5: "S5_monitor",
    6: "S6_holmes_head",
    7: "S7_holmes_head",
    8: "S8_holmes_head",
    9: "S9_h_head",
    10: "S10_holo",
    11: "S11_sign",
    12: "S12_pt0_head",
    13: "S13_t0_head",
    14: "S14_h_head",
    15: "S15_h_head",
    16: "S16_p0_head",
    17: "S17_lbl1",
    18: "S18_headline",
}
window_ratio = 6.075 / 19.2
window_min = (1.0 - window_ratio) / 2.0
window_max = (1.0 + window_ratio) / 2.0
camera_samples = []
for n, object_name in hero_objects.items():
    frame = 1 + (n - 1) * 240
    scene.frame_set(frame)
    bpy.context.view_layer.update()
    expected_y = -0.8 * 0 + 10.0 - 100.0 * (n - 1)
    assert abs(float(cam.location.y) - expected_y) < 0.05, (n, cam.location.y, expected_y)
    obj = bpy.data.objects.get(object_name)
    assert obj is not None, f"Scene {n} hero object missing: {object_name}"
    ndc = world_to_camera_view(scene, cam, obj.matrix_world.translation)
    assert ndc.z > 0.0, f"Scene {n} hero is behind the camera: {object_name}, {tuple(ndc)}"
    assert 0.02 <= ndc.x <= 0.98, f"Scene {n} hero is outside the horizontal frame: {object_name}, {tuple(ndc)}"
    assert window_min <= ndc.y <= window_max, f"Scene {n} hero is outside the 16:9 picture window: {object_name}, {tuple(ndc)}"
    camera_samples.append({
        "scene": n, "frame": frame, "camera_y": float(cam.location.y),
        "hero_object": object_name, "camera_xy": [float(ndc.x), float(ndc.y)]
    })

root = os.path.dirname(bpy.data.filepath)
qa_dir = os.path.join(root, "qa")
os.makedirs(qa_dir, exist_ok=True)
scene.render.image_settings.file_format = "PNG"
scene.render.resolution_percentage = 15
scene.render.image_settings.color_mode = "RGB"
frames = [1, 241, 4081]
rendered = []
visual_checks = []
for frame in frames:
    scene.frame_set(frame)
    bpy.context.view_layer.update()
    path = os.path.join(qa_dir, f"visible_{frame:04d}.png")
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    assert os.path.isfile(path) and os.path.getsize(path) > 1000, f"Missing QA render: {path}"

    image = bpy.data.images.load(path, check_existing=False)
    w, h = image.size
    pixels = np.asarray(image.pixels[:], dtype=np.float32).reshape((h, w, 4))[:, :, :3]
    y0 = int(window_min * h)
    y1 = int(window_max * h)
    band = pixels[y0:y1, int(w * 0.10):int(w * 0.90), :]
    y_a = int(band.shape[0] * 0.25)
    y_b = int(band.shape[0] * 0.75)
    center = band[y_a:y_b, :, :]
    contrast = float(np.std(center))
    assert contrast > 0.008, f"Rendered scene {frame} appears visually empty (contrast={contrast:.5f})."
    visual_checks.append({"frame": frame, "size": [w, h], "center_stddev": contrast})
    rendered.append(os.path.basename(path))
    bpy.data.images.remove(image)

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
    "qa_resolution_percentage": 15,
    "visual_checks": visual_checks,
}
with open(os.path.join(root, "execution_report.json"), "w", encoding="utf-8") as f:
    json.dump(report, f, indent=2)
print(json.dumps(report, indent=2))
