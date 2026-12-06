"""Build an original 10-second documentary scene with a faceless human walk-and-pickup action."""
from __future__ import annotations
import hashlib, json, math, os, sys
from pathlib import Path
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "assets" / "asset_registry.json"
OUT = ROOT / "output" / "fern_character_pickup_repaired"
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

def add_passive_collision(obj, friction=0.75, kinematic=False):
    if obj.type != "MESH":
        return
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    if obj.rigid_body is None:
        bpy.ops.rigidbody.object_add()
    if obj.rigid_body:
        obj.rigid_body.type = "PASSIVE"
        obj.rigid_body.kinematic = bool(kinematic)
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

def hand_grip_world(armature, hand_name):
    """World-space centre of the imported right-hand bone."""
    pose_hand = armature.pose.bones.get(hand_name)
    if pose_hand is None:
        raise RuntimeError(f"Right-hand pose bone is missing: {hand_name}")
    midpoint = (Vector(pose_hand.head) + Vector(pose_hand.tail)) * 0.5
    return armature.matrix_world @ midpoint


def linearize_object_curve(obj, data_paths):
    animation = obj.animation_data
    action = animation.action if animation else None
    if action is None:
        return
    for curve in getattr(action, "fcurves", ()):
        if curve.data_path in data_paths:
            for point in curve.keyframe_points:
                point.interpolation = "LINEAR"


def animate_person(root, armature, pickup_prop, scene):
    # Keep the exact imported 65-bone Mannequin Man and its native actions.
    walk_action = find_action("Walk")
    pickup_action = find_action("Pick Up")
    idle_action = find_action("Idle")
    if len(armature.data.bones) < 50:
        raise RuntimeError(f"Original mannequin rig is incomplete: {len(armature.data.bones)} bones")

    animation_data = armature.animation_data_create()
    for old_track in list(animation_data.nla_tracks):
        animation_data.nla_tracks.remove(old_track)
    animation_data.action = None
    track = animation_data.nla_tracks.new()
    track.name = "DOCUMENTARY PERFORMANCE | straight walk, pick up, idle hold"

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

    hand_name = next((
        name for name in ("mixamorig:RightHand", "mixamorigRightHand", "RightHand")
        if name in armature.pose.bones
    ), None)
    if hand_name is None:
        available = [bone.name for bone in armature.pose.bones]
        raise RuntimeError(f"Right-hand bone not found. Available bones: {available[:30]}")

    # The crate group's origin is its measured top-centre grip point. The human
    # must meet that real point, not a guessed floor-level pivot.
    grip_world = pickup_prop.matrix_world.translation.copy()
    base_root_z = float(root.location.z)
    root.rotation_euler.z = math.pi  # imported mannequin faces local -Y; world +Y is straight ahead
    root.location = (0.0, 0.0, base_root_z)
    bpy.context.view_layer.update()

    action_start, action_end = pickup_action.frame_range
    action_duration = max(1.0, float(action_end - action_start))
    preferred_frame = int(round(pickup_start + action_duration * 0.62))
    search_first = max(pickup_start + 1, int(math.ceil(pickup_start + action_duration * 0.30)))
    search_last = min(pickup_end - 2, int(math.floor(pickup_start + action_duration * 0.82)))
    samples = []
    for frame in range(search_first, search_last + 1):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        hand_point = hand_grip_world(armature, hand_name)
        samples.append((frame, hand_point.copy()))

    if not samples:
        raise RuntimeError(
            f"Pick Up action has no valid contact search frames: {search_first}-{search_last}"
        )
    nearest_frame, nearest_point = min(samples, key=lambda item: abs(float(item[1].z - grip_world.z)))
    preferred_point = next(
        (point for frame, point in samples if frame == preferred_frame),
        nearest_point,
    )
    preferred_vertical_gap = abs(float(preferred_point.z - grip_world.z))
    if preferred_frame in range(search_first, search_last + 1) and preferred_vertical_gap <= 0.10:
        contact_frame = preferred_frame
        sampled_hand_point = preferred_point
    else:
        contact_frame = nearest_frame
        sampled_hand_point = nearest_point

    # Do not lift the character off the floor to fake contact. Align the walk
    # endpoint in XY; vertical proximity must come from the actual pickup pose.
    vertical_gap = abs(float(sampled_hand_point.z - grip_world.z))
    if vertical_gap > 0.12:
        samples_text = [(frame, round(float(point.z), 3)) for frame, point in samples]
        raise RuntimeError(
            "Original Pick Up animation does not reach the crate's measured grip height: "
            f"crate_grip_z={grip_world.z:.3f}m; selected_hand_z={sampled_hand_point.z:.3f}m; "
            f"gap={vertical_gap:.3f}m; preferred={preferred_frame}; sampled={samples_text}"
        )

    root_at_sample = root.location.copy()
    destination = Vector((
        float(root_at_sample.x + grip_world.x - sampled_hand_point.x),
        float(root_at_sample.y + grip_world.y - sampled_hand_point.y),
        float(root_at_sample.z),
    ))
    walk_distance = 1.30
    start = destination - Vector((0.0, walk_distance, 0.0))
    if abs(float(destination.x - start.x)) > 0.001 or abs(float(destination.z - start.z)) > 0.001:
        raise RuntimeError("Walk path is not straight on the world Y axis")
    if float(destination.y - start.y) < 1.0:
        raise RuntimeError("Straight forward walk is too short")

    root.location = start
    root.keyframe_insert(data_path="location", frame=1)
    root.location = destination
    root.keyframe_insert(data_path="location", frame=walk_end)
    root.rotation_euler.z = math.pi
    root.keyframe_insert(data_path="rotation_euler", frame=1)
    root.keyframe_insert(data_path="rotation_euler", frame=walk_end)
    linearize_object_curve(root, {"location", "rotation_euler"})

    scene.frame_set(contact_frame)
    bpy.context.view_layer.update()
    contact_hand_point = hand_grip_world(armature, hand_name)
    measured_contact_gap = (contact_hand_point - grip_world).length
    if measured_contact_gap > 0.12:
        raise RuntimeError(
            f"Mannequin hand misses the measured crate grip point by {measured_contact_gap:.3f}m"
        )

    # The inverse matrix is captured after the hand and the top-centre anchor
    # coincide. The crate remains fixed before contact, then follows the hand.
    hand_world = armature.matrix_world @ armature.pose.bones[hand_name].matrix
    child_of = pickup_prop.constraints.new("CHILD_OF")
    child_of.name = "PROP ATTACH | right hand after verified contact"
    child_of.target = armature
    child_of.subtarget = hand_name
    child_of.inverse_matrix = hand_world.inverted() @ pickup_prop.matrix_world
    for frame, influence in ((contact_frame - 1, 0.0), (contact_frame, 1.0)):
        child_of.influence = influence
        child_of.keyframe_insert(data_path="influence", frame=frame)
    linearize_object_curve(
        pickup_prop,
        {'constraints["PROP ATTACH | right hand after verified contact"].influence'},
    )

    # Independent mechanical checks before rendering.
    original_grip = grip_world.copy()
    scene.frame_set(contact_frame - 1)
    bpy.context.view_layer.update()
    precontact_grip = pickup_prop.matrix_world.translation.copy()
    precontact_drift = (precontact_grip - original_grip).length
    if precontact_drift > 0.005:
        raise RuntimeError(f"Crate moved before hand contact: {precontact_drift:.4f}m")

    scene.frame_set(contact_frame)
    bpy.context.view_layer.update()
    contact_grip = pickup_prop.matrix_world.translation.copy()
    contact_hand_point = hand_grip_world(armature, hand_name)
    contact_gap = (contact_grip - contact_hand_point).length
    if contact_gap > 0.025:
        raise RuntimeError(f"Crate grip and hand are not connected at contact: {contact_gap:.4f}m")

    scene.frame_set(pickup_end)
    bpy.context.view_layer.update()
    lifted_grip = pickup_prop.matrix_world.translation.copy()
    lift_height = float(lifted_grip.z - contact_grip.z)
    lift_hand_point = hand_grip_world(armature, hand_name)
    lift_hand_gap = (lifted_grip - lift_hand_point).length
    if lift_height < 0.08:
        raise RuntimeError(f"Original Pick Up action did not visibly lift the crate: {lift_height:.3f}m")
    if lift_hand_gap > 0.035:
        raise RuntimeError(f"Crate lost hand attachment during lift: {lift_hand_gap:.3f}m")

    scene.frame_set(END)
    bpy.context.view_layer.update()
    held_grip = pickup_prop.matrix_world.translation.copy()
    held_hand_point = hand_grip_world(armature, hand_name)
    hold_hand_gap = (held_grip - held_hand_point).length
    if hold_hand_gap > 0.05:
        raise RuntimeError(f"Crate is no longer held by the mannequin at the end: {hold_hand_gap:.3f}m")

    forward_distance = float(destination.y - start.y)
    metrics = {
        "walk_start": [round(float(v), 5) for v in start],
        "walk_destination": [round(float(v), 5) for v in destination],
        "walk_forward_distance_m": round(forward_distance, 4),
        "walk_lateral_drift_m": round(abs(float(destination.x - start.x)), 5),
        "walk_vertical_drift_m": round(abs(float(destination.z - start.z)), 5),
        "contact_frame": int(contact_frame),
        "pickup_end_frame": int(pickup_end),
        "hand_to_crate_grip_at_contact_m": round(contact_gap, 5),
        "crate_precontact_drift_m": round(precontact_drift, 5),
        "crate_lift_during_pickup_m": round(lift_height, 4),
        "hand_to_crate_gap_during_lift_m": round(lift_hand_gap, 5),
        "hand_to_crate_gap_at_end_m": round(hold_hand_gap, 5),
        "pre_rigged_bone_count": int(len(armature.data.bones)),
        "native_animation_clips": [walk_action.name, pickup_action.name, idle_action.name],
    }
    scene["pickup_repair_mechanics"] = json.dumps(metrics, sort_keys=True)
    scene["pickup_repair_root_name"] = root.name
    scene["pickup_repair_armature_name"] = armature.name
    scene["pickup_repair_prop_root_name"] = pickup_prop.name
    scene["pickup_repair_hand_bone"] = hand_name
    scene["pickup_repair_walk_end"] = int(walk_end)
    scene["pickup_repair_contact_frame"] = int(contact_frame)
    scene["pickup_repair_lift_end"] = int(pickup_end)
    print(
        f"Character timing: straight forward walk 1-{walk_end}; "
        f"Pick Up {pickup_start}-{pickup_end}; Idle {idle_start}-{END}; contact={contact_frame}."
    )
    print(
        f"Verified mechanics: forward={forward_distance:.3f}m; lateral drift=0; "
        f"hand/crate contact={contact_gap:.4f}m; precontact crate drift={precontact_drift:.4f}m; "
        f"crate lift={lift_height:.3f}m; held gap at end={hold_hand_gap:.4f}m."
    )
    print(
        f"Original rig/actions preserved: {len(armature.data.bones)} bones; "
        f"{walk_action.name}, {pickup_action.name}, {idle_action.name}."
    )
    return metrics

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
    scene.cycles.samples = 24
    scene.cycles.use_denoising = True
    scene.cycles.preview_samples = 16
    scene.render.use_persistent_data = True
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
    for obj in desk + chair + lamp:
        add_passive_collision(obj)
    for obj in crate:
        add_passive_collision(obj, friction=0.8, kinematic=True)
    crate_low, crate_high = bounds(crate)
    crate_grip = Vector((
        (crate_low.x + crate_high.x) * 0.5,
        (crate_low.y + crate_high.y) * 0.5,
        crate_high.z,
    ))
    pickup_prop = make_group_root(
        crate, props, "PROP | imported wooden crate pickup", tuple(crate_grip)
    )

    person_root, person_rig, person_objects = import_rigged_character(pack["fern_mannequin_man"], characters)
    mechanics_report = animate_person(person_root, person_rig, pickup_prop, scene)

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
    scene.render.filepath = str(OUT / "fern_character_pickup_repaired.mp4")
    scene.render.use_file_extension = True
    (OUT / "mechanics_validation.json").write_text(json.dumps(mechanics_report, indent=2) + "\n", encoding="utf-8")
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "fern_character_pickup_repaired.blend"))
    print("Scene built: original factory set + original CC BY 4.0 rigged Mannequin Man retained.")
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
