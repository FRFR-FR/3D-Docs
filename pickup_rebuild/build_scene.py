"""Fresh 10-second human/crate pickup scene; independent of the legacy test builder."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sys
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "assets" / "asset_registry.json"
OUT = ROOT / "output" / "fern_pickup_rebuild"
FPS = 24
FRAME_COUNT = 240
END = FRAME_COUNT
HUMAN_ID = "fern_casual_human"
TARGET_HEIGHT = 1.75
TARGET_RESOLUTION = (1280, 720)


def log(message: str) -> None:
    print(f"[PICKUP-REBUILD] {message}", flush=True)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_registry() -> dict:
    if not REGISTRY.is_file():
        raise FileNotFoundError(f"Asset registry missing: {REGISTRY}")
    data = json.loads(REGISTRY.read_text(encoding="utf-8"))
    records = data.get("assets")
    if not isinstance(records, list):
        raise TypeError("Asset registry must contain an assets array")
    ids = [item.get("id") for item in records if isinstance(item, dict)]
    if len(ids) != len(records) or len(ids) != len(set(ids)):
        raise ValueError("Asset registry contains malformed or duplicate asset IDs")
    return {item["id"]: item for item in records}


def verify_asset(record: dict) -> Path:
    required = ("id", "local_path", "source_url", "creator", "license", "attribution", "sha256")
    missing = [name for name in required if not record.get(name)]
    if missing:
        raise ValueError(f"{record.get('id', 'unknown')} missing provenance fields: {missing}")
    if record["license"] not in {"CC0 1.0", "CC BY 4.0"}:
        raise ValueError(f"Unapproved asset licence: {record['license']}")
    if not str(record["source_url"]).startswith("https://"):
        raise ValueError(f"Non-HTTPS asset source: {record['source_url']}")
    if not re.fullmatch(r"[0-9a-fA-F]{64}", str(record["sha256"])):
        raise ValueError(f"Malformed SHA-256 for {record['id']}")
    path = (ROOT / record["local_path"]).resolve()
    if not path.is_relative_to(ROOT.resolve()):
        raise ValueError(f"Asset path escapes repository: {record['local_path']}")
    if not path.is_file():
        raise FileNotFoundError(path)
    if sha256(path).lower() != str(record["sha256"]).lower():
        raise RuntimeError(f"SHA-256 verification failed for {record['id']}")
    resolution = record.get("resolution")
    if resolution:
        match = re.fullmatch(r"(\d+)k", str(resolution).lower())
        if not match or int(match.group(1)) > 4:
            raise RuntimeError(f"Asset exceeds 4K source limit: {record['id']} resolution={resolution}")
    return path


def remove_previous_scene() -> None:
    """Clear only the in-memory scene. Never delete previous render folders."""
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for datablocks in (
        bpy.data.meshes, bpy.data.curves, bpy.data.cameras, bpy.data.lights,
        bpy.data.materials, bpy.data.actions, bpy.data.armatures,
    ):
        for datablock in list(datablocks):
            if datablock.users == 0:
                datablocks.remove(datablock)
    for collection in list(bpy.data.collections):
        if collection.users == 0:
            bpy.data.collections.remove(collection)


def make_collection(name: str):
    collection = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(collection)
    return collection


def import_blend_asset(record: dict, collection):
    path = verify_asset(record)
    with bpy.data.libraries.load(str(path), link=False) as (source, target):
        target.objects = list(source.objects)
    objects = [obj for obj in target.objects if obj is not None]
    if not objects:
        raise RuntimeError(f"No objects found in imported asset {record['id']}")
    for obj in objects:
        for old_collection in list(obj.users_collection):
            old_collection.objects.unlink(obj)
        collection.objects.link(obj)
    return objects


def world_bounds(objects, evaluated: bool = True):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points = []
    for obj in objects:
        if obj.type != "MESH":
            continue
        if evaluated:
            evaluated_obj = obj.evaluated_get(depsgraph)
            mesh = evaluated_obj.to_mesh()
            matrix_world = evaluated_obj.matrix_world
            try:
                used = {index for polygon in mesh.polygons for index in polygon.vertices}
                if not used:
                    used = set(range(len(mesh.vertices)))
                points.extend(matrix_world @ mesh.vertices[index].co for index in used)
            finally:
                evaluated_obj.to_mesh_clear()
        else:
            points.extend(obj.matrix_world @ Vector(corner) for corner in obj.bound_box)
    if not points:
        raise RuntimeError("Imported geometry has no measurable surface vertices")
    low = Vector((min(point.x for point in points), min(point.y for point in points), min(point.z for point in points)))
    high = Vector((max(point.x for point in points), max(point.y for point in points), max(point.z for point in points)))
    return low, high


def stage_asset(objects, collection, name: str, target_width: float, location):
    """Group, uniformly scale and place one imported asset without altering its mesh."""
    low, high = world_bounds(objects, evaluated=False)
    dimensions = high - low
    horizontal = max(float(dimensions.x), float(dimensions.y))
    if horizontal <= 0.001:
        raise RuntimeError(f"{name}: invalid imported dimensions {tuple(dimensions)}")
    factor = float(target_width) / horizontal
    center = (low + high) * 0.5
    offset = Vector(location)

    object_set = set(objects)
    roots = [obj for obj in objects if obj.parent not in object_set]
    if not roots:
        raise RuntimeError(f"{name}: imported hierarchy has no root objects")

    root = bpy.data.objects.new(f"STAGE ROOT | {name}", None)
    collection.objects.link(root)
    root.empty_display_type = "PLAIN_AXES"
    root.empty_display_size = 0.12

    for obj in roots:
        world = obj.matrix_world.copy()
        obj.parent = root
        obj.matrix_parent_inverse = Matrix.Identity(4)
        obj.matrix_world = world

    root.scale = (factor, factor, factor)
    root.location = (
        offset.x - center.x * factor,
        offset.y - center.y * factor,
        offset.z - low.z * factor,
    )
    bpy.context.view_layer.update()

    placed_low, placed_high = world_bounds(objects, evaluated=False)
    placed_dimensions = placed_high - placed_low
    placed_center = Vector(((placed_low.x + placed_high.x) * 0.5, (placed_low.y + placed_high.y) * 0.5))
    if abs(float(placed_low.z - offset.z)) > 0.008:
        raise RuntimeError(f"{name}: floor placement error {placed_low.z - offset.z:.4f}m")
    if (placed_center - Vector((offset.x, offset.y))).length > 0.015:
        raise RuntimeError(f"{name}: XY centring error {tuple(placed_center)}")
    if abs(max(placed_dimensions.x, placed_dimensions.y) - target_width) > 0.02:
        raise RuntimeError(f"{name}: scale error, got {max(placed_dimensions.x, placed_dimensions.y):.3f}m")
    log(f"Staged imported {name}: dimensions={tuple(round(float(v), 3) for v in placed_dimensions)}m")
    return root


def add_passive_mesh_collider(obj, friction: float = 0.75, kinematic: bool = False) -> None:
    if obj.type != "MESH":
        return
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    if obj.rigid_body is None:
        bpy.ops.rigidbody.object_add()
    body = obj.rigid_body
    if body is None:
        raise RuntimeError(f"Could not create rigid-body collider for {obj.name}")
    body.type = "PASSIVE"
    body.kinematic = bool(kinematic)
    body.collision_shape = "MESH"
    body.friction = friction
    body.restitution = 0.0
    body.use_margin = True
    body.collision_margin = 0.001
    obj.select_set(False)


def make_crate_grip_root(crate_root, crate_objects, collection):
    # Snapshot the complete world-space placement before introducing a parent.
    # The grip Empty must have an evaluated world matrix before parenting; reading
    # matrix_world immediately after setting location can return a stale matrix
    # and make the child's translation apply twice.
    original_low, original_high = world_bounds(crate_objects, evaluated=False)
    original_low = original_low.copy()
    original_high = original_high.copy()
    original_world = crate_root.matrix_world.copy()
    grip = Vector((
        (original_low.x + original_high.x) * 0.5,
        (original_low.y + original_high.y) * 0.5,
        original_high.z,
    ))

    grip_root = bpy.data.objects.new("PROP ROOT | crate top-centre grip origin", None)
    collection.objects.link(grip_root)
    grip_root.empty_display_type = "SPHERE"
    grip_root.empty_display_size = 0.035
    grip_root.location = grip

    # Force Blender to evaluate the grip root's transform before assigning it
    # as a parent. Then restore the child's saved world transform explicitly.
    bpy.context.view_layer.update()
    parent_world = grip_root.matrix_world.copy()
    if abs(float(parent_world.to_3x3().determinant())) < 1e-8:
        raise RuntimeError("Crate grip root has a singular world transform")

    crate_root.parent = grip_root
    crate_root.matrix_parent_inverse = Matrix.Identity(4)
    crate_root.matrix_world = original_world
    bpy.context.view_layer.update()

    actual_low, actual_high = world_bounds(crate_objects, evaluated=False)
    low_error = (actual_low - original_low).length
    high_error = (actual_high - original_high).length
    matrix_error = max(
        abs(float(crate_root.matrix_world[row][column] - original_world[row][column]))
        for row in range(4) for column in range(4)
    )
    grip_actual = grip_root.matrix_world.translation.copy()
    grip_error = (grip_actual - grip).length
    if max(low_error, high_error, matrix_error, grip_error) > 0.005:
        raise RuntimeError(
            "Crate world transform was not preserved during parenting: "
            f"low_error={low_error:.6f}m; high_error={high_error:.6f}m; "
            f"matrix_error={matrix_error:.6f}; grip_error={grip_error:.6f}m; "
            f"original_bounds=({tuple(original_low)}, {tuple(original_high)}); "
            f"actual_bounds=({tuple(actual_low)}, {tuple(actual_high)}); "
            f"grip_expected={tuple(grip)}; grip_actual={tuple(grip_actual)}"
        )

    height = float(original_high.z - original_low.z)
    if not 0.20 <= height <= 0.65:
        raise RuntimeError(f"Imported crate height is implausible: {height:.3f}m")
    log(
        f"Crate grip parenting verified: bounds preserved (low={low_error:.6f}m, "
        f"high={high_error:.6f}m), matrix error={matrix_error:.6f}, grip error={grip_error:.6f}m"
    )
    return grip_root, grip, height


def normalized_bone_name(value: str) -> str:
    value = value.casefold().replace("mixamorig", "")
    return re.sub(r"[^a-z0-9]", "", value)


def find_bone(armature, aliases, required=True):
    normalized = {normalized_bone_name(alias) for alias in aliases}
    scored = []
    for bone in armature.data.bones:
        name = normalized_bone_name(bone.name)
        if name in normalized:
            scored.append((100, bone.name))
        elif any(name.endswith(alias) for alias in normalized):
            scored.append((80, bone.name))
    if scored:
        scored.sort(reverse=True)
        return scored[0][1]
    if required:
        raise RuntimeError(f"Required bone {aliases} not found; available bones={[bone.name for bone in armature.data.bones]}")
    return None


def iter_action_fcurves(action):
    """Support Blender 5.x layered Actions and legacy actions."""
    legacy = getattr(action, "fcurves", None)
    if legacy is not None:
        yield from legacy
        return
    for layer in getattr(action, "layers", ()):
        for strip in getattr(layer, "strips", ()):
            bags = getattr(strip, "channelbags", None)
            if bags is not None:
                for bag in bags:
                    yield from getattr(bag, "fcurves", ())
                continue
            getter = getattr(strip, "channelbag", None)
            if getter is not None:
                for slot in getattr(action, "slots", ()):
                    try:
                        bag = getter(slot)
                    except Exception:
                        bag = None
                    if bag is not None:
                        yield from getattr(bag, "fcurves", ())


def set_interpolation(obj, paths, interpolation="LINEAR"):
    animation = obj.animation_data
    if not animation:
        raise RuntimeError(f"{obj.name} has no animation data")
    actions = []
    if animation.action:
        actions.append(animation.action)
    for track in animation.nla_tracks:
        for strip in track.strips:
            if strip.action and strip.action not in actions:
                actions.append(strip.action)
    edited = 0
    for action in actions:
        for curve in iter_action_fcurves(action):
            if curve.data_path not in paths:
                continue
            for point in curve.keyframe_points:
                point.interpolation = interpolation
                if interpolation == "BEZIER":
                    point.handle_left_type = "AUTO_CLAMPED"
                    point.handle_right_type = "AUTO_CLAMPED"
                edited += 1
    if edited == 0:
        raise RuntimeError(f"No F-curves were edited for {obj.name} paths={paths}")


def find_action(name_fragment: str):
    matches = [action for action in bpy.data.actions if name_fragment.casefold() in action.name.casefold()]
    if not matches:
        raise RuntimeError(f"Native animation clip {name_fragment!r} missing; available={[action.name for action in bpy.data.actions]}")
    exact = [action for action in matches if action.name.casefold() == name_fragment.casefold()]
    return exact[0] if exact else matches[0]


def add_nla_strip(track, action, start_frame: int, repeat: float = 1.0, scale: float = 1.0):
    strip = track.strips.new(action.name, int(start_frame), action)
    slots = getattr(action, "slots", None)
    if slots is not None and len(slots) and hasattr(strip, "action_slot"):
        strip.action_slot = slots[0]
    strip.blend_type = "REPLACE"
    strip.extrapolation = "NOTHING"
    strip.repeat = float(repeat)
    strip.scale = float(scale)
    strip.blend_in = 4.0
    strip.blend_out = 4.0
    return strip


def import_human(record, collection):
    path = verify_asset(record)
    if record.get("purpose") != "animation_rig_source":
        raise RuntimeError(f"Human asset is not explicitly registered as a pre-rigged animation source: {record.get('id')}")
    registered_bones = int(record.get("bone_count", 0))
    registered_clips = {str(name).casefold() for name in record.get("animation_names", [])}
    if registered_bones < 50 or not {"walk", "idle"}.issubset(registered_clips):
        raise RuntimeError(
            "Human source must arrive pre-rigged with at least 50 bones and native Walk/Idle clips; "
            f"bones={registered_bones}, clips={sorted(registered_clips)}"
        )
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path), import_ktx_texture=True)
    imported = [obj for obj in bpy.data.objects if obj not in before]
    if not imported:
        raise RuntimeError("Licensed clothed human GLB imported no objects")
    imported_set = set(imported)
    for obj in imported:
        for old_collection in list(obj.users_collection):
            old_collection.objects.unlink(obj)
        collection.objects.link(obj)

    armature = next((obj for obj in imported if obj.type == "ARMATURE"), None)
    meshes = [obj for obj in imported if obj.type == "MESH"]
    if armature is None or not meshes:
        raise RuntimeError("Imported human must contain both a visible mesh and an armature")
    bone_count = len(armature.data.bones)
    if bone_count < 50:
        raise RuntimeError(f"Imported human rig is incomplete: {bone_count} bones")

    hand_name = find_bone(armature, ("RightHand", "Hand_R", "HandR", "RHand"))
    left_foot_name = find_bone(armature, ("LeftFoot", "Foot_L", "FootL", "LFoot"), required=False)
    right_foot_name = find_bone(armature, ("RightFoot", "Foot_R", "FootR", "RFoot"), required=False)
    hips_name = find_bone(armature, ("Hips", "Hip", "Pelvis"), required=False)

    controller = bpy.data.objects.new("CHARACTER ROOT | walk path controller", None)
    collection.objects.link(controller)
    controller.empty_display_type = "PLAIN_AXES"
    controller.empty_display_size = 0.24
    roots = [obj for obj in imported if obj.parent not in imported_set]
    if not roots:
        raise RuntimeError("Imported character has no top-level hierarchy nodes")
    for obj in roots:
        matrix = obj.matrix_world.copy()
        obj.parent = controller
        obj.matrix_parent_inverse = Matrix.Identity(4)
        obj.matrix_world = matrix

    # Start from the source rest pose. The wide arm span in this pose is normal;
    # it is not used as a body-width gate. Height is measured along the corrected
    # vertical axis, and the rig's own named bones are checked independently.
    if armature.animation_data:
        armature.animation_data.action = None
        for old_track in list(armature.animation_data.nla_tracks):
            armature.animation_data.nla_tracks.remove(old_track)
    for pose_bone in armature.pose.bones:
        pose_bone.matrix_basis = Matrix.Identity(4)
    bpy.context.scene.frame_set(1)
    bpy.context.view_layer.update()

    importer_basis = armature.matrix_world.to_3x3()
    source_up = (importer_basis @ Vector((0.0, 1.0, 0.0))).normalized()
    source_forward = (importer_basis @ Vector((0.0, 0.0, 1.0))).normalized()
    source_forward = source_forward.normalized()
    source_up = (source_up - source_forward * source_up.dot(source_forward)).normalized()
    if abs(float(source_up.dot(source_forward))) > 0.01:
        raise RuntimeError("Imported human up and forward axes are not orthogonal")
    source_right = source_up.cross(source_forward).normalized()
    target_up = Vector((0.0, 0.0, 1.0))
    target_forward = Vector((0.0, 1.0, 0.0))
    target_right = target_up.cross(target_forward).normalized()
    source_basis = Matrix((source_right, source_up, source_forward)).transposed()
    target_basis = Matrix((target_right, target_up, target_forward)).transposed()
    controller.rotation_mode = "QUATERNION"
    controller.rotation_quaternion = (target_basis @ source_basis.transposed()).to_quaternion()
    controller.location = (0.0, 0.0, 0.0)
    bpy.context.view_layer.update()

    up_dot = float((controller.rotation_quaternion @ source_up).dot(target_up))
    forward_dot = float((controller.rotation_quaternion @ source_forward).dot(target_forward))
    if up_dot < 0.995 or forward_dot < 0.995:
        raise RuntimeError(f"Imported human axis alignment failed: up={up_dot:.4f}, forward={forward_dot:.4f}")

    low, high = world_bounds(meshes, evaluated=True)
    dimensions = high - low
    height = float(dimensions.z)
    if not 0.75 <= height <= 4.0:
        raise RuntimeError(f"Imported human is not upright: world dimensions={tuple(float(v) for v in dimensions)}")
    scale = TARGET_HEIGHT / height
    controller.scale = (scale, scale, scale)
    bpy.context.view_layer.update()
    scaled_low, scaled_high = world_bounds(meshes, evaluated=True)
    ground_offset = -float(scaled_low.z)
    if abs(ground_offset) > TARGET_HEIGHT:
        raise RuntimeError(f"Character origin/foot offset is implausible: {ground_offset:.3f}m")
    controller.location = (1.48, -1.72, ground_offset)
    bpy.context.view_layer.update()
    final_low, final_high = world_bounds(meshes, evaluated=True)
    final_height = float(final_high.z - final_low.z)
    if abs(float(final_low.z)) > 0.008:
        raise RuntimeError(f"Human feet do not sit on the ground plane: z={final_low.z:.4f}m")
    if abs(final_height - TARGET_HEIGHT) > 0.02:
        raise RuntimeError(f"Normalized human height mismatch: {final_height:.3f}m")

    # Retain the imported material palette and make cloth less glossy.
    materials = set()
    for obj in meshes:
        for material in obj.data.materials:
            if not material or material.name in materials or not material.use_nodes:
                continue
            materials.add(material.name)
            shader = next((node for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED"), None)
            if shader:
                roughness = shader.inputs.get("Roughness")
                if roughness is not None:
                    roughness.default_value = max(0.48, float(roughness.default_value))

    if bone_count < 50 or not any(
        mod.type == "ARMATURE" and mod.object == armature
        for mesh in meshes for mod in mesh.modifiers
    ):
        raise RuntimeError("Imported human must retain its original pre-rigged armature binding")
    log(
        f"Imported pre-rigged CC0 clothed human: bones={bone_count}, meshes={len(meshes)}, "
        f"height={final_height:.3f}m, source arm span retained, up-dot={up_dot:.4f}, forward-dot={forward_dot:.4f}"
    )
    return controller, armature, meshes, bone_count, hand_name, left_foot_name, right_foot_name, hips_name, ground_offset


def configure_world(record):
    path = verify_asset(record)
    world = bpy.data.worlds.new("WORLD | imported up to 4K factory HDRI")
    world.use_nodes = True
    bpy.context.scene.world = world
    nodes = world.node_tree.nodes
    links = world.node_tree.links
    environment = nodes.new("ShaderNodeTexEnvironment")
    environment.image = bpy.data.images.load(str(path), check_existing=True)
    environment.interpolation = "Linear"
    background = nodes.get("Background")
    links.new(environment.outputs["Color"], background.inputs["Color"])
    background.inputs["Strength"].default_value = 0.20


def add_stage_floor(collection):
    bpy.ops.mesh.primitive_plane_add(size=80.0, location=(0.0, 0.0, 0.0))
    floor = bpy.context.object
    floor.name = "COLLIDER | ground floor"
    for old_collection in list(floor.users_collection):
        old_collection.objects.unlink(floor)
    collection.objects.link(floor)
    material = bpy.data.materials.new("MATERIAL | charcoal industrial concrete")
    material.diffuse_color = (0.032, 0.040, 0.050, 1.0)
    material.use_nodes = True
    shader = material.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (0.032, 0.040, 0.050, 1.0)
    shader.inputs["Roughness"].default_value = 0.82
    floor.data.materials.append(material)
    add_passive_mesh_collider(floor, friction=0.9)
    return floor


def add_area_light(name, location, target, energy, color, size):
    light_data = bpy.data.lights.new(name, "AREA")
    light_data.energy = energy
    light_data.color = color
    light_data.shape = "DISK"
    light_data.size = size
    light_obj = bpy.data.objects.new(name, light_data)
    bpy.context.scene.collection.objects.link(light_obj)
    light_obj.location = location
    light_obj.rotation_euler = (Vector(target) - light_obj.location).to_track_quat("-Z", "Y").to_euler()
    return light_obj


def add_camera():
    data = bpy.data.cameras.new("CAMERA | 40mm documentary frame")
    data.lens = 40.0
    data.sensor_width = 36.0
    data.dof.use_dof = True
    data.dof.aperture_fstop = 6.3
    camera = bpy.data.objects.new("CAMERA | full-body action coverage", data)
    bpy.context.scene.collection.objects.link(camera)
    bpy.context.scene.camera = camera
    target = Vector((1.48, -0.28, 0.90))
    camera.location = (4.6, -5.6, 2.85)
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera.data.dof.focus_distance = (target - camera.location).length
    return camera


def set_keyframes_linear(obj, data_path="location"):
    set_interpolation(obj, (data_path,), "LINEAR")


def set_keyframes_smooth(obj, data_path="location"):
    set_interpolation(obj, (data_path,), "BEZIER")


def keyframe_hand_target(target, start_position, grip_position, walk_end, contact_frame, lift_frame, hold_frame):
    raised = grip_position + Vector((0.0, 0.0, 0.46))
    keys = (
        (walk_end, start_position),
        (walk_end + 5, start_position),
        (contact_frame, grip_position),
        (lift_frame - 1, grip_position),
        (lift_frame, raised),
        (hold_frame, raised),
        (END, raised),
    )
    for frame, position in keys:
        target.location = position
        target.keyframe_insert(data_path="location", frame=frame)
    set_keyframes_smooth(target)


def validate_registry_resolution(records):
    relevant = [records[name] for name in (
        "metal_office_desk", "ArmChair_01", "hanging_industrial_lamp",
        "wooden_crate_01", "abandoned_factory_canteen_01"
    )]
    for record in relevant:
        value = str(record.get("resolution", "")).lower()
        match = re.fullmatch(r"(\d+)k", value)
        if not match or int(match.group(1)) > 4:
            raise RuntimeError(f"Set asset is outside the requested 4K maximum: {record['id']}={value}")
    log("Source asset cap verified: no Poly Haven model/HDRI exceeds 4K")


def build() -> None:
    if bpy.app.version < (5, 3, 0):
        raise RuntimeError(f"Blender 5.3.0 required, found {bpy.app.version_string}")

    records = load_registry()
    required = (
        "metal_office_desk", "ArmChair_01", "hanging_industrial_lamp",
        "wooden_crate_01", "abandoned_factory_canteen_01", HUMAN_ID,
    )
    missing = [asset_id for asset_id in required if asset_id not in records]
    if missing:
        raise RuntimeError(f"Required externally authored licensed assets missing: {missing}")
    validate_registry_resolution(records)

    remove_previous_scene()
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = END
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 32
    scene.cycles.use_denoising = True
    scene.cycles.preview_samples = 16
    scene.render.use_persistent_data = True
    scene.render.resolution_x, scene.render.resolution_y = TARGET_RESOLUTION
    scene.render.resolution_percentage = 100
    scene.render.fps = FPS
    scene.render.fps_base = 1.0
    scene.view_settings.view_transform = "AgX"
    scene.render.film_transparent = False
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.25
    scene.render.threads_mode = "FIXED"
    scene.render.threads = max(1, min(8, os.cpu_count() or 2))
    scene.render.use_stamp = False

    set_collection = make_collection("SET | imported CC0 up to 4K environment")
    human_collection = make_collection("CHARACTER | imported CC0 clothed human")
    prop_collection = make_collection("PROPS | imported CC0 crate")
    lighting_collection = make_collection("LIGHTING | cinematic 3-point")

    configure_world(records["abandoned_factory_canteen_01"])

    desk = import_blend_asset(records["metal_office_desk"], set_collection)
    chair = import_blend_asset(records["ArmChair_01"], set_collection)
    lamp = import_blend_asset(records["hanging_industrial_lamp"], set_collection)
    crate = import_blend_asset(records["wooden_crate_01"], prop_collection)

    stage_asset(desk, set_collection, "metal office desk", 2.05, (0.0, 0.0, 0.0))
    stage_asset(chair, set_collection, "office chair", 0.92, (0.0, -1.35, 0.0))
    stage_asset(lamp, set_collection, "industrial pendant lamp", 0.95, (0.0, 0.08, 2.75))
    crate_group = stage_asset(crate, prop_collection, "wooden crate", 0.55, (1.58, -0.13, 0.0))

    for obj in desk + chair + lamp:
        add_passive_mesh_collider(obj)
    for obj in crate:
        add_passive_mesh_collider(obj, friction=0.8, kinematic=True)
    grip_root, grip_position, crate_height = make_crate_grip_root(crate_group, crate, prop_collection)

    (
        controller, armature, human_meshes, bone_count, hand_name,
        left_foot_name, right_foot_name, hips_name, ground_offset,
    ) = import_human(records[HUMAN_ID], human_collection)

    walk_action = find_action("walk")
    idle_action = find_action("idle")
    animation_data = armature.animation_data_create()
    animation_data.action = None
    for old_track in list(animation_data.nla_tracks):
        animation_data.nla_tracks.remove(old_track)

    track = animation_data.nla_tracks.new()
    track.name = "PERFORMANCE | natural walk then relaxed idle"

    # 1.30m straight walk at 1.0m/s: root motion and the native in-place
    # animation share the same duration, preventing skating or diagonal drift.
    walk_distance = 1.30
    target_speed = 1.0
    target_walk_seconds = walk_distance / target_speed
    source_walk_frames = max(1.0, float(walk_action.frame_range[1] - walk_action.frame_range[0]))
    source_walk_seconds = source_walk_frames / FPS
    walk_scale = target_walk_seconds / source_walk_seconds
    walk_strip = add_nla_strip(track, walk_action, 1, repeat=1.0, scale=walk_scale)
    walk_strip.blend_in = 2.0
    walk_strip.blend_out = 3.0
    walk_end = int(math.ceil(walk_strip.frame_end))
    actual_walk_seconds = max(1.0 / FPS, (walk_strip.frame_end - walk_strip.frame_start) / FPS)

    idle_start = walk_end + 1
    remaining_frames = END - idle_start + 1
    idle_length = max(1.0, float(idle_action.frame_range[1] - idle_action.frame_range[0]))
    add_nla_strip(track, idle_action, idle_start, repeat=max(1.0, remaining_frames / idle_length + 1.0), scale=1.0)

    walk_start = Vector((1.48, -1.72, ground_offset))
    walk_stop = Vector((1.48, -0.42, ground_offset))
    if abs(float(walk_stop.x - walk_start.x)) > 1e-6:
        raise RuntimeError("Internal walk path is not straight on the Y axis")
    controller.location = walk_start
    controller.keyframe_insert(data_path="location", frame=1)
    controller.location = walk_stop
    controller.keyframe_insert(data_path="location", frame=walk_end)
    set_keyframes_linear(controller)

    # Inspect the animated character surface for the entire walk. This also
    # corrects any small root-height offset caused by the source gait.
    gait_lowest = math.inf
    for frame in range(1, walk_end + 1):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        low, _ = world_bounds(human_meshes, evaluated=True)
        gait_lowest = min(gait_lowest, float(low.z))
    gait_correction = -gait_lowest
    if abs(gait_correction) > 0.006:
        ground_offset += gait_correction
        walk_start.z = ground_offset
        walk_stop.z = ground_offset
        controller.location = walk_start
        controller.keyframe_insert(data_path="location", frame=1)
        controller.location = walk_stop
        controller.keyframe_insert(data_path="location", frame=walk_end)
        set_keyframes_linear(controller)

    corrected_lowest = math.inf
    for frame in range(1, walk_end + 1):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        low, _ = world_bounds(human_meshes, evaluated=True)
        corrected_lowest = min(corrected_lowest, float(low.z))
    if abs(corrected_lowest) > 0.008:
        raise RuntimeError(f"Animated gait does not remain grounded: minimum z={corrected_lowest:.4f}m")

    contact_frame = walk_end + 24
    lift_frame = contact_frame + 12
    hold_frame = contact_frame + 36
    if hold_frame >= END - 12:
        raise RuntimeError("Pickup action timing leaves insufficient hold time")

    scene.frame_set(walk_end)
    bpy.context.view_layer.update()
    hand_bone = armature.pose.bones.get(hand_name)
    if hand_bone is None:
        raise RuntimeError(f"Right hand pose bone disappeared: {hand_name}")
    hand_start = armature.matrix_world @ Vector(hand_bone.tail)

    reach_distance = math.hypot(grip_position.x - walk_stop.x, grip_position.y - walk_stop.y)
    if reach_distance > 0.48:
        raise RuntimeError(f"Crate is outside a normal arm reach: {reach_distance:.3f}m")

    hand_target = bpy.data.objects.new("IK TARGET | right hand crate contact", None)
    human_collection.objects.link(hand_target)
    hand_target.empty_display_type = "SPHERE"
    hand_target.empty_display_size = 0.04
    hand_target.location = hand_start

    pole_target = bpy.data.objects.new("IK POLE | right elbow direction", None)
    human_collection.objects.link(pole_target)
    pole_target.empty_display_type = "CIRCLE"
    pole_target.empty_display_size = 0.12
    pole_target.location = (walk_stop.x + 0.48, walk_stop.y + 0.16, 0.95)

    ik = hand_bone.constraints.new("IK")
    ik.name = "IK | hand reaches measured crate grip"
    ik.target = hand_target
    ik.pole_target = pole_target
    ik.chain_count = 3
    ik.use_tail = True
    ik.use_stretch = False
    ik.influence = 0.0
    ik.keyframe_insert(data_path="influence", frame=walk_end)
    ik.influence = 1.0
    ik.keyframe_insert(data_path="influence", frame=walk_end + 5)

    keyframe_hand_target(hand_target, hand_start, grip_position, walk_end, contact_frame, lift_frame, hold_frame)

    # The crate remains motionless until the hand arrives. The grip root and
    # hand target coincide at contact, so enabling the constraint creates no jump.
    attach = grip_root.constraints.new("COPY_LOCATION")
    attach.name = "PICKUP | zero-offset follow hand"
    attach.target = hand_target
    attach.use_offset = False
    attach.owner_space = "WORLD"
    attach.target_space = "WORLD"
    attach.influence = 0.0
    attach.keyframe_insert(data_path="influence", frame=contact_frame - 1)
    attach.influence = 1.0
    attach.keyframe_insert(data_path="influence", frame=contact_frame)
    attach.keyframe_insert(data_path="influence", frame=END)
    set_interpolation(grip_root, ('constraints["PICKUP | zero-offset follow hand"].influence',), "LINEAR")

    floor = add_stage_floor(set_collection)
    key = add_area_light("LIGHT | warm soft key", (1.7, -3.4, 4.8), (1.3, -0.2, 0.9), 1050, (1.0, 0.77, 0.58), 4.2)
    fill = add_area_light("LIGHT | cool fill", (-3.6, -0.2, 3.0), (1.3, -0.2, 0.9), 700, (0.52, 0.68, 1.0), 3.4)
    rim = add_area_light("LIGHT | warm rim", (0.2, 3.8, 4.4), (1.3, -0.2, 0.9), 1250, (1.0, 0.86, 0.68), 2.5)
    for light in (key, fill, rim):
        for old_collection in list(light.users_collection):
            old_collection.objects.unlink(light)
        lighting_collection.objects.link(light)
    camera = add_camera()

    scene["rebuild_version"] = "1.0"
    scene["human_asset_id"] = HUMAN_ID
    scene["human_controller_name"] = controller.name
    scene["human_armature_name"] = armature.name
    scene["human_mesh_names"] = json.dumps([obj.name for obj in human_meshes])
    scene["right_hand_bone_name"] = hand_name
    scene["left_foot_bone_name"] = left_foot_name or ""
    scene["right_foot_bone_name"] = right_foot_name or ""
    scene["hips_bone_name"] = hips_name or ""
    scene["hand_target_name"] = hand_target.name
    scene["crate_grip_root_name"] = grip_root.name
    scene["crate_mesh_names"] = json.dumps([obj.name for obj in crate])
    scene["static_mesh_names"] = json.dumps([obj.name for obj in desk + chair + lamp])
    scene["floor_name"] = floor.name
    scene["camera_name"] = camera.name
    scene["walk_start_frame"] = 1
    scene["walk_end_frame"] = walk_end
    scene["contact_frame"] = contact_frame
    scene["lift_frame"] = lift_frame
    scene["hold_frame"] = hold_frame
    scene["expected_path_x"] = float(walk_start.x)
    scene["expected_walk_distance_m"] = walk_distance
    scene["expected_walk_speed_mps"] = target_speed
    scene["expected_height_m"] = TARGET_HEIGHT
    scene["expected_crate_height_m"] = crate_height
    scene["expected_ground_offset_m"] = float(ground_offset)
    scene["gait_ground_correction_m"] = float(gait_correction)
    scene["gait_minimum_z_m"] = float(corrected_lowest)
    scene["render_width"] = TARGET_RESOLUTION[0]
    scene["render_height"] = TARGET_RESOLUTION[1]
    scene["source_asset_resolution_cap"] = "4K"
    scene["human_rig_source_type"] = "pre_rigged_imported_asset"
    scene["human_source_rig_bones"] = int(bone_count)
    scene["human_source_native_animations"] = json.dumps(["walk", "idle"])
    scene["quality_gate_version"] = "1.0"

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
    scene.render.filepath = str(OUT / "fern_pickup_rebuild_720p.mp4")
    scene.render.use_file_extension = True

    project_path = OUT / "fern_pickup_rebuild.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(project_path))

    log(f"Saved fresh scene: {project_path}")
    log(f"Output: {TARGET_RESOLUTION[0]}x{TARGET_RESOLUTION[1]} at {FPS}fps, {END} frames, 10 seconds")
    log(f"Walk: {tuple(walk_start)} -> {tuple(walk_stop)}, {walk_distance / actual_walk_seconds:.3f}m/s, frames 1-{walk_end}")
    log(f"Pickup: contact={contact_frame}, lift={lift_frame}, hold={hold_frame}; crate lift=0.46m")
    log(f"Human rig: {bone_count} bones; crate height={crate_height:.3f}m")
    log("Previous output folders were not touched.")


if __name__ == "__main__":
    try:
        build()
    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(1)
