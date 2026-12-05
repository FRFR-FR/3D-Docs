"""Assemble an original 10-second cinematic documentary establishing shot."""
from __future__ import annotations
import hashlib, json, os, sys
from pathlib import Path
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "assets" / "asset_registry.json"
OUT = ROOT / "output" / "fern_style_test"
FPS, SECONDS = 24, 10
END = FPS * SECONDS

def load_records():
    data = json.loads(REGISTRY.read_text(encoding="utf-8"))
    return {item["id"]: item for item in data.get("assets", [])}

def verify_asset(record):
    for field in ("local_path", "source_url", "creator", "license", "attribution", "sha256"):
        if not record.get(field):
            raise ValueError(f"{record.get('id')} missing provenance field: {field}")
    if record["license"] != "CC0 1.0":
        raise ValueError(f"Unapproved asset license: {record['license']}")
    path = (ROOT / record["local_path"]).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest().lower() != record["sha256"].lower():
        raise ValueError(f"SHA-256 mismatch for {record['id']}")
    return path

def clear_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)

def import_asset(record, collection):
    path = verify_asset(record)
    with bpy.data.libraries.load(str(path), link=False) as (source, target):
        target.objects = list(source.objects)
    objects = [obj for obj in target.objects if obj is not None]
    if not objects:
        raise RuntimeError(f"No objects found in {path.name}")
    for obj in objects:
        if obj.name not in collection.objects.keys():
            collection.objects.link(obj)
    return objects

def bounds(objects):
    points = [obj.matrix_world @ Vector(corner) for obj in objects if obj.type == "MESH" for corner in obj.bound_box]
    if not points:
        raise RuntimeError("Imported geometry has no measurable bounds")
    low = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
    high = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
    return low, high

def stage_asset(objects, target_width, location):
    low, high = bounds(objects)
    dimensions = high - low
    factor = target_width / max(dimensions.x, dimensions.y, 0.001)
    center = (low + high) * 0.5
    offset = Vector(location)
    for obj in objects:
        matrix = obj.matrix_world.copy()
        matrix.translation = (matrix.translation - center) * factor
        matrix.translation.z += -low.z * factor
        matrix.translation += offset
        obj.matrix_world = matrix
        obj.scale = obj.scale * factor

def add_passive_collision(obj, friction=0.75):
    if obj.type != "MESH":
        return
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.rigidbody.object_add()
    if obj.rigid_body:
        obj.rigid_body.type = "PASSIVE"
        obj.rigid_body.collision_shape = "MESH"
        obj.rigid_body.friction = friction
        obj.rigid_body.restitution = 0.01
        obj.rigid_body.use_margin = True
        obj.rigid_body.collision_margin = 0.002
    obj.select_set(False)

def add_stage_floor():
    bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, -0.03))
    floor = bpy.context.object
    floor.name = "STAGE | charcoal microcement floor"
    material = bpy.data.materials.new("STAGE | charcoal microcement")
    material.diffuse_color = (0.025, 0.032, 0.04, 1)
    material.use_nodes = True
    shader = material.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (0.025, 0.032, 0.04, 1)
    shader.inputs["Roughness"].default_value = 0.78
    floor.data.materials.append(material)
    add_passive_collision(floor, 0.9)
    return floor

def add_area_light(name, location, target, energy, color, size):
    data = bpy.data.lights.new(name, "AREA")
    data.energy, data.color, data.shape, data.size = energy, color, "DISK", size
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()
    return obj

def add_camera():
    data = bpy.data.cameras.new("CAMERA | 40mm documentary lens")
    data.lens, data.sensor_width = 40, 36
    data.dof.use_dof = True
    data.dof.aperture_fstop = 4.0
    camera = bpy.data.objects.new("CAMERA | slow investigative push", data)
    bpy.context.scene.collection.objects.link(camera)
    bpy.context.scene.camera = camera
    shots = (
        (1, (4.8, -7.6, 4.1), (0.0, 0.0, 1.0)),
        (END, (3.3, -5.1, 2.9), (0.0, 0.05, 1.05))
    )
    for frame, position, target in shots:
        camera.location = position
        camera.rotation_euler = (Vector(target) - camera.location).to_track_quat("-Z", "Y").to_euler()
        camera.keyframe_insert(data_path="location", frame=frame)
        camera.keyframe_insert(data_path="rotation_euler", frame=frame)
    camera.data.dof.focus_distance = 7.0
    # Blender 5.x layered Actions do not expose the legacy fcurves API.
    # Keep Blender's native Bezier interpolation for these camera keys.
    return camera

def configure_world(record):
    path = verify_asset(record)
    world = bpy.data.worlds.new("WORLD | abandoned factory ambience")
    bpy.context.scene.world = world
    world.use_nodes = True
    nodes, links = world.node_tree.nodes, world.node_tree.links
    environment = nodes.new("ShaderNodeTexEnvironment")
    environment.image = bpy.data.images.load(str(path), check_existing=True)
    environment.interpolation = "Linear"
    background = nodes.get("Background")
    links.new(environment.outputs["Color"], background.inputs["Color"])
    background.inputs["Strength"].default_value = 0.18

def build():
    if bpy.app.version < (5, 2, 5):
        raise RuntimeError(
            f"Blender 5.2.5 or newer is required; current runtime is {bpy.app.version_string}"
        )
    pack = load_records()
    required = ("metal_office_desk", "ArmChair_01", "hanging_industrial_lamp", "abandoned_factory_canteen_01")
    missing = [asset_id for asset_id in required if asset_id not in pack]
    if missing:
        raise RuntimeError(f"Run engine/polyhaven_sync.py first; missing: {missing}")

    clear_scene()
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 32
    scene.cycles.use_denoising = True
    scene.cycles.preview_samples = 16
    scene.render.resolution_x, scene.render.resolution_y = 1280, 720
    scene.render.resolution_percentage = 100
    scene.render.fps = FPS
    scene.frame_start, scene.frame_end = 1, END
    scene.view_settings.view_transform = "AgX"
    scene.render.film_transparent = False
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.35
    scene.render.threads_mode = "FIXED"
    scene.render.threads = max(1, min(8, os.cpu_count() or 2))
    scene.render.use_stamp = False

    configure_world(pack["abandoned_factory_canteen_01"])
    props = bpy.data.collections.new("SET | imported CC0 assets")
    scene.collection.children.link(props)

    desk = import_asset(pack["metal_office_desk"], props)
    chair = import_asset(pack["ArmChair_01"], props)
    lamp = import_asset(pack["hanging_industrial_lamp"], props)
    stage_asset(desk, 2.05, (0.0, 0.0, 0.0))
    stage_asset(chair, 0.92, (0.0, -1.35, 0.0))
    stage_asset(lamp, 0.95, (0.0, 0.08, 2.75))
    for obj in desk + chair + lamp:
        add_passive_collision(obj)

    add_stage_floor()
    key = add_area_light("LIGHT | warm motivated key", (1.5, -3.2, 4.8), (0, 0, 1), 850, (1.0, 0.73, 0.48), 4.0)
    add_area_light("LIGHT | cool fill", (-3.5, -0.5, 2.8), (0, 0, 1), 520, (0.48, 0.64, 1.0), 3.0)
    add_area_light("LIGHT | hard rim", (0, 3.5, 4.2), (0, 0, 1), 1100, (1.0, 0.84, 0.62), 2.2)
    add_camera()

    key.data.keyframe_insert(data_path="energy", frame=1)
    key.keyframe_insert(data_path="location", frame=1)
    key.data.energy = 920
    key.location = (2.0, -2.8, 4.5)
    key.data.keyframe_insert(data_path="energy", frame=END)
    key.keyframe_insert(data_path="location", frame=END)
    # Preserve Blender 5.x native Bezier interpolation for light animation.

    OUT.mkdir(parents=True, exist_ok=True)
    scene.frame_set(1)
    # Blender 5.x gates valid file formats behind the selected media type.
    # Set VIDEO before choosing FFMPEG, or the enum is filtered to still images.
    scene.render.image_settings.media_type = "VIDEO"
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "HIGH"
    scene.render.ffmpeg.ffmpeg_preset = "GOOD"
    scene.render.ffmpeg.audio_codec = "NONE"
    scene.render.filepath = str(OUT / "fern_style_test.mp4")
    scene.render.use_file_extension = True
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "fern_style_test.blend"))
    print("Scene built: 3 imported CC0 models + HDRI, mesh colliders, layered lights, 40mm camera dolly.")
    print(f"Duration: {SECONDS}s / {END} frames at {FPS} fps. Output: {scene.render.filepath}")

if __name__ == "__main__":
    try:
        build()
        if "--render" in sys.argv:
            bpy.ops.render.render(animation=True)
    except Exception:
        import traceback
        traceback.print_exc()
        # Blender can otherwise return process exit code 0 after a Python exception.
        sys.exit(1)
