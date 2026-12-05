"""Build an original 10-second documentary scene with a faceless human walk-and-pickup action."""
from __future__ import annotations
import hashlib, json, math, os, sys
from pathlib import Path
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "assets" / "asset_registry.json"
OUT = ROOT / "output" / "fern_character_pickup_test"
FPS, SECONDS = 24, 10
END = FPS * SECONDS

def load_records():
    data = json.loads(REGISTRY.read_text(encoding="utf-8"))
    return {item["id"]: item for item in data.get("assets", [])}

def verify_asset(record):
    for field in ("local_path", "source_url", "creator", "license", "attribution", "sha256"):
        if not record.get(field):
            raise ValueError(f"{record.get('id')} missing provenance field: {field}")
    if record["license"] not in {"CC0 1.0", "CC BY 4.0"}:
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

def import_rigged_character(record, collection):
    path = verify_asset(record)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    imported = [obj for obj in bpy.data.objects if obj not in before]
    if not imported:
        raise RuntimeError(f"No objects imported from character: {path.name}")
    for obj in imported:
        for old_collection in list(obj.users_collection):
            old_collection.objects.unlink(obj)
        collection.objects.link(obj)
    armature = next((obj for obj in imported if obj.type == "ARMATURE"), None)
    if armature is None:
        raise RuntimeError("The mannequin GLB contains no armature")
    root = armature
    imported_set = set(imported)
    while root.parent is not None and root.parent in imported_set:
        root = root.parent
    mesh_objects = [obj for obj in imported if obj.type == "MESH"]
    if not mesh_objects:
        raise RuntimeError("The mannequin GLB contains no skinned mesh")
    low, _ = bounds(mesh_objects)
    root.location.z -= low.z
    tune_character_materials(mesh_objects)
    for image in bpy.data.images:
        if image.source == "FILE" and image.filepath:
            try:
                image.pack()
            except Exception:
                pass
    return root, armature, imported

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

def make_group_root(objects, collection, name, location):
    root = bpy.data.objects.new(name, None)
    collection.objects.link(root)
    root.empty_display_type = "PLAIN_AXES"
    root.empty_display_size = 0.12
    root.location = location
    for obj in objects:
        world = obj.matrix_world.copy()
        obj.parent = root
        obj.matrix_world = world
    return root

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
        (1, (4.8, -7.6, 4.1), (0.45, -0.15, 1.0)),
        (END, (3.3, -5.1, 2.9), (0.45, -0.15, 1.05))
    )
    for frame, position, target in shots:
        camera.location = position
        camera.rotation_euler = (Vector(target) - camera.location).to_track_quat("-Z", "Y").to_euler()
        camera.keyframe_insert(data_path="location", frame=frame)
        camera.keyframe_insert(data_path="rotation_euler", frame=frame)
    camera.data.dof.focus_distance = 7.0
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

def tune_character_materials(mesh_objects):
    """Retain dark joint details and neutralize the mannequin's bright blue body finish."""
    seen = set()
    for obj in mesh_objects:
        for material in obj.data.materials:
            if material is None or material.name in seen:
                continue
            seen.add(material.name)
            material.diffuse_color = (0.24, 0.26, 0.27, 1.0)
            if not material.use_nodes:
                continue
            shader = next((n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if shader is None:
                continue
            base = shader.inputs.get("Base Color")
            if base is not None:
                rgba = tuple(base.default_value)
                if max(rgba[:3]) > 0.16:
                    base.default_value = (0.24, 0.26, 0.27, 1.0)
            roughness = shader.inputs.get("Roughness")
            if roughness is not None:
                roughness.default_value = 0.72
            metallic = shader.inputs.get("Metallic")
            if metallic is not None:
                metallic.default_value = 0.0

def find_action(name_fragment):
    matches = [action for action in bpy.data.actions if name_fragment.casefold() in action.name.casefold()]
    if not matches:
        available = sorted(action.name for action in bpy.data.actions)
        raise RuntimeError(f"Missing character animation {name_fragment!r}. Available actions: {available}")
    exact = [action for action in matches if action.name.casefold() == name_fragment.casefold()]
    return exact[0] if exact else matches[0]

def add_nla_strip(track, action, start_frame, repeat=1.0):
    strip = track.strips.new(action.name, int(start_frame), action)
    slots = getattr(action, "slots", None)
    if slots is not None and len(slots) and hasattr(strip, "action_slot"):
        strip.action_slot = slots[0]
    strip.blend_type = "REPLACE"
    strip.extrapolation = "NOTHING"
    strip.repeat = float(repeat)
    strip.blend_in = 0.0
    strip.blend_out = 0.0
    return strip

def animate_person(root, armature, pickup_prop, scene):
    walk_action = find_action("Walk")
    pickup_action = find_action("Pick Up")
    idle_action = find_action("Idle")

    animation_data = armature.animation_data_create()
    for old_track in list(animation_data.nla_tracks):
        animation_data.nla_tracks.remove(old_track)
    animation_data.action = None
    track = animation_data.nla_tracks.new()
    track.name = "DOCUMENTARY PERFORMANCE | walk, pick up, idle"

    walk_strip = add_nla_strip(track, walk_action, 1, repeat=4.0)
    scene.frame_set(1)
    bpy.context.view_layer.update()
    walk_end = int(math.ceil(walk_strip.frame_end))

    pickup_start = walk_end + 1
    pickup_strip = add_nla_strip(track, pickup_action, pickup_start, repeat=1.0)
    pickup_end = int(math.ceil(pickup_strip.frame_end))
    idle_start = pickup_end + 1
    remaining = max(1, END - idle_start + 1)
    idle_duration = max(1.0, float(idle_action.frame_range[1] - idle_action.frame_range[0]))
    add_nla_strip(track, idle_action, idle_start, repeat=max(1.0, (remaining + 2) / idle_duration))

    start = Vector((2.65, -0.15, 0.0))
    destination = Vector((1.22, -0.72, 0.0))
    direction = destination - start
    root.location = start
    root.keyframe_insert(data_path="location", frame=1)
    root.location = destination
    root.keyframe_insert(data_path="location", frame=walk_end)
    # The imported GLB faces local -Y after the glTF-to-Blender axis conversion.
    root.rotation_euler.z = math.atan2(direction.x, -direction.y)
    root.keyframe_insert(data_path="rotation_euler", frame=1)
    root.keyframe_insert(data_path="rotation_euler", frame=walk_end)

    hand_name = next((name for name in ("mixamorig:RightHand", "mixamorigRightHand", "RightHand") if name in armature.pose.bones), None)
    if hand_name is None:
        available = [bone.name for bone in armature.pose.bones]
        raise RuntimeError(f"Right-hand bone not found. Available bones: {available[:30]}")
    action_start, action_end = pickup_action.frame_range
    contact_frame = int(round(pickup_start + (action_end - action_start) * 0.62))
    scene.frame_set(contact_frame)
    bpy.context.view_layer.update()
    hand_world = armature.matrix_world @ armature.pose.bones[hand_name].matrix
    child_of = pickup_prop.constraints.new("CHILD_OF")
    child_of.name = "PROP ATTACH | right hand after pickup"
    child_of.target = armature
    child_of.subtarget = hand_name
    child_of.inverse_matrix = hand_world.inverted() @ pickup_prop.matrix_world
    for frame, influence in ((contact_frame - 2, 0.0), (contact_frame + 2, 1.0)):
        child_of.influence = influence
        child_of.keyframe_insert(data_path="influence", frame=frame)
    print(f"Character timing: Walk 1-{walk_end}; Pick Up {pickup_start}-{pickup_end}; Idle {idle_start}-{END}.")
    print(f"Animation clips: {walk_action.name}, {pickup_action.name}, {idle_action.name}; pickup bone: {hand_name}.")

def build():
    if bpy.app.version < (5, 2, 5):
        raise RuntimeError(f"Blender 5.2.5 or newer is required; current runtime is {bpy.app.version_string}")
    pack = load_records()
    required = (
        "metal_office_desk", "ArmChair_01", "hanging_industrial_lamp",
        "abandoned_factory_canteen_01", "wooden_crate_01", "fern_mannequin_man"
    )
    missing = [asset_id for asset_id in required if asset_id not in pack]
    if missing:
        raise RuntimeError(f"Run both asset download steps first; missing: {missing}")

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
    characters = bpy.data.collections.new("CHARACTER | licensed faceless mannequin")
    scene.collection.children.link(characters)

    desk = import_asset(pack["metal_office_desk"], props)
    chair = import_asset(pack["ArmChair_01"], props)
    lamp = import_asset(pack["hanging_industrial_lamp"], props)
    crate = import_asset(pack["wooden_crate_01"], props)
    stage_asset(desk, 2.05, (0.0, 0.0, 0.0))
    stage_asset(chair, 0.92, (0.0, -1.35, 0.0))
    stage_asset(lamp, 0.95, (0.0, 0.08, 2.75))
    stage_asset(crate, 0.34, (0.86, -0.86, 0.0))
    for obj in desk + chair + lamp + crate:
        add_passive_collision(obj)
    pickup_prop = make_group_root(crate, props, "PROP | imported wooden crate pickup", (0.86, -0.86, 0.0))

    person_root, person_rig, person_objects = import_rigged_character(pack["fern_mannequin_man"], characters)
    animate_person(person_root, person_rig, pickup_prop, scene)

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

    OUT.mkdir(parents=True, exist_ok=True)
    scene.frame_set(1)
    scene.render.image_settings.media_type = "VIDEO"
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "HIGH"
    scene.render.ffmpeg.ffmpeg_preset = "GOOD"
    scene.render.ffmpeg.audio_codec = "NONE"
    scene.render.filepath = str(OUT / "fern_character_pickup_test.mp4")
    scene.render.use_file_extension = True
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "fern_character_pickup_test.blend"))
    print("Scene built: existing factory set + imported CC0 crate + CC BY 4.0 rigged mannequin.")
    print(f"Character credit: {pack['fern_mannequin_man']['attribution']}")
    print(f"Duration: {SECONDS}s / {END} frames at {FPS} fps. Output: {scene.render.filepath}")

if __name__ == "__main__":
    try:
        build()
        if "--render" in sys.argv:
            bpy.ops.render.render(animation=True)
    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(1)
