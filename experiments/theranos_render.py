"""Render isolated PNG frames; FFmpeg performs all video encoding outside Blender."""
import bpy
import os

scene = bpy.context.scene
assert scene.camera is not None, "Cannot render without MasterCam."
assert scene.frame_start == 1 and scene.frame_end == 4320, (
    f"Expected 4,320 frames, received {scene.frame_start}-{scene.frame_end}"
)
assert len(bpy.data.objects) >= 150, "Scene geometry is unexpectedly incomplete."
assert abs(float(scene.camera.location.z) - 0.0) < 0.05, "Camera framing fix is missing."

engine_ids = {
    item.identifier
    for item in scene.render.bl_rna.properties["engine"].enum_items
}
if scene.render.engine not in engine_ids:
    raise RuntimeError(f"Saved render engine is unavailable: {scene.render.engine}")
if scene.render.engine not in {"BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"}:
    if "BLENDER_EEVEE" in engine_ids:
        scene.render.engine = "BLENDER_EEVEE"
    elif "BLENDER_EEVEE_NEXT" in engine_ids:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    else:
        raise RuntimeError(f"No Eevee engine in this Blender build: {sorted(engine_ids)}")

eevee_settings = getattr(scene, "eevee", None)
if eevee_settings is not None:
    if hasattr(eevee_settings, "taa_render_samples"):
        eevee_settings.taa_render_samples = 1
    if hasattr(eevee_settings, "use_raytracing"):
        eevee_settings.use_raytracing = False
if hasattr(scene.render, "use_persistent_data"):
    scene.render.use_persistent_data = False

# The GitHub runner uses software OpenGL. Half-resolution, one-sample source
# frames keep this CPU-only render within the Actions time budget; FFmpeg
# upscales the finished sequence to the requested 720x1280 delivery frame.
scene.render.resolution_x = 720
scene.render.resolution_y = 1280
scene.render.resolution_percentage = 50
scene.render.fps = 24
scene.render.fps_base = 1.0
scene.render.threads_mode = "FIXED"
scene.render.threads = 2
scene.render.use_stamp = False
scene.render.image_settings.media_type = "IMAGE"
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGB"
scene.render.image_settings.color_depth = "8"
scene.render.image_settings.compression = 15

out_dir = os.path.abspath("output/theranos_experiment")
frames_dir = os.path.join(out_dir, "frames")
os.makedirs(frames_dir, exist_ok=True)
frame_start = int(os.environ.get("RENDER_START_FRAME", "1"))
frame_end = int(os.environ.get("RENDER_END_FRAME", "4320"))
assert 1 <= frame_start <= frame_end <= 4320, (frame_start, frame_end)

scene.render.filepath = os.path.join(frames_dir, "frame_")
scene.render.use_file_extension = True
scene.frame_start = frame_start
scene.frame_end = frame_end
scene.frame_set(frame_start)
bpy.context.view_layer.update()

print("PNG_SEQUENCE_RENDER_START")
print("Frames:", frame_start, "-", frame_end, "FPS:", scene.render.fps)
print("Source resolution:", 360, "x", 640, "(50% of 720x1280)")
print("EEVEE samples:", getattr(eevee_settings, "taa_render_samples", "n/a"))
print("Persistent data:", getattr(scene.render, "use_persistent_data", False))
bpy.ops.render.render(animation=True)
print("PNG_SEQUENCE_RENDER_FINISHED")
expected = [os.path.join(frames_dir, f"frame_{i:04d}.png") for i in (frame_start, frame_end)]
for path in expected:
    assert os.path.isfile(path) and os.path.getsize(path) > 1000, f"Missing/invalid rendered frame: {path}"
print("PNG_CHUNK_VERIFIED", frame_start, frame_end)
