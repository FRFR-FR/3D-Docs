"""Render the complete 18-scene timeline to one H.264 MP4 file."""
import bpy
import os

scene = bpy.context.scene
assert scene.camera is not None, "Cannot render without MasterCam."
assert scene.frame_start == 1 and scene.frame_end == 4320, (
    f"Expected 4,320 frames, received {scene.frame_start}-{scene.frame_end}"
)
assert len(bpy.data.objects) >= 150, "Scene geometry is unexpectedly incomplete."
assert abs(float(scene.camera.location.z) - 0.0) < 0.05, "Camera framing fix is missing."

# Blender 5.3.0 in this environment exposes legacy Eevee, not EEVEE Next.
# Select only an engine that this exact Blender build reports as available.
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
        eevee_settings.taa_render_samples = 4
    if hasattr(eevee_settings, "use_raytracing"):
        eevee_settings.use_raytracing = False
# Disable persistent render caches: the previous long render crashed in native
# Eevee after 16 frames on the software-rendered GitHub runner.
if hasattr(scene.render, "use_persistent_data"):
    scene.render.use_persistent_data = False

# Render at 720p portrait to keep CPU/software-renderer memory bounded.
scene.render.resolution_x = 720
scene.render.resolution_y = 1280
scene.render.resolution_percentage = 100
scene.render.fps = 24
scene.render.fps_base = 1.0
scene.render.threads_mode = "FIXED"
scene.render.threads = 2
scene.render.use_stamp = False
# Blender 5.x requires VIDEO media type before the FFMPEG format is exposed.
scene.render.image_settings.media_type = "VIDEO"
scene.render.image_settings.file_format = "FFMPEG"
scene.render.image_settings.color_mode = "RGB"

ff = scene.render.ffmpeg
ff.format = "MPEG4"
ff.codec = "H264"
ff.constant_rate_factor = "HIGH"
ff.ffmpeg_preset = "GOOD"
ff.video_bitrate = 12000
ff.maxrate = 16000
ff.buffersize = 24000
ff.gopsize = 48
ff.audio_codec = "NONE"

out_dir = os.path.abspath("output/theranos_experiment")
os.makedirs(out_dir, exist_ok=True)
frame_start = int(os.environ.get("RENDER_START_FRAME", "1"))
frame_end = int(os.environ.get("RENDER_END_FRAME", "4320"))
output_stub = os.environ.get(
    "RENDER_OUTPUT_STUB",
    os.path.join(out_dir, "Theranos_The_Rise_and_Fall_Part1")
)
expected_mp4 = output_stub + ".mp4"
if os.path.exists(expected_mp4):
    os.remove(expected_mp4)
scene.render.filepath = output_stub
scene.render.use_file_extension = True
scene.frame_start = frame_start
scene.frame_end = frame_end
scene.frame_set(frame_start)
bpy.context.view_layer.update()

print("FULL_MP4_RENDER_START")
print("Output:", expected_mp4)
print("Frames:", scene.frame_start, "-", scene.frame_end, "FPS:", scene.render.fps)
print("Resolution:", scene.render.resolution_x, "x", scene.render.resolution_y)
print("EEVEE samples:", getattr(eevee_settings, "taa_render_samples", "n/a"))
print("Persistent data:", getattr(scene.render, "use_persistent_data", False))
print("Codec: H.264 / MPEG-4, high-quality rate control, silent track")
bpy.ops.render.render(animation=True)
print("FULL_MP4_RENDER_FINISHED")
assert os.path.isfile(expected_mp4), f"Blender did not create the expected MP4: {expected_mp4}"
assert os.path.getsize(expected_mp4) > 10_000, "MP4 chunk is unexpectedly small."
print("MP4_BYTES:", os.path.getsize(expected_mp4))
