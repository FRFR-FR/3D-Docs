# Re-run requested: regenerate the verified human pickup MP4.
"""Build the 10-second human walk-and-pickup scene with physical placement gates."""
from __future__ import annotations
import hashlib
import json
import math
import os
import re
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "assets" / "asset_registry.json"
OUT = ROOT / "output" / "fern_character_pickup_test"
FPS, SECONDS = 24, 10
END = FPS * SECONDS
HUMAN_ID = "fern_casual_human"

def load_records():
    data = json.loads(REGISTRY.read_text(encoding="utf-8"))
    assets = data.get("assets", [])
    if not isinstance(assets, list):
        raise TypeError("Asset registry 'assets' must be a JSON array")
    ids = [item.get("id") for item in assets if isinstance(item, dict)]
    if len(ids) != len(assets) or len(ids) != len(set(ids)):
        raise ValueError("Asset registry contains malformed or duplicate asset IDs")
    return {item["id"]: item for item in assets}

def verify_asset(record):
    required = ("local_path", "source_url", "creator", "license", "attribution", "sha256")
    missing = [field for field in required if not record.get(field)]
    if missing:
        raise ValueError(f"{record.get('id')} missing provenance fields: {missing}")
    if record["license"] not in {"CC0 1.0", "CC BY 4.0"}:
        raise ValueError(f"Unapproved asset license: {record['license']}")
    if not str(record["source_url"]).startswith("https://"):
        raise ValueError(f"Asset source must be HTTPS: {record['source_url']}")
    if not re.fullmatch(r"[0-9a-fA-F]{64}", str(record["sha256"])):
        raise ValueError(f"Asset SHA-256 is malformed: {record.get('id')}")
    path = (ROOT / record["local_path"]).resolve()
    if not path.is_relative_to(ROOT.resolve()):
        raise ValueError(f"Asset path escapes the repository: {record['local_path']}")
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

def world_bounds(objects):
    points = [
        obj.matrix_world @ Vector(corner)
        for obj in objects if obj.type == "MESH"
        for corner in obj.bound_box
    ]
    if not points:
        raise RuntimeError("Imported geometry has no measurable bounds")
    low = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
    high = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
    return low, high

def raw_world_bounds(objects, surface_only=True):
    """Measure original mesh vertices; optionally ignore unreferenced loose vertices."""
    points = []
    for obj in objects:
        if obj.type != "MESH":
            continue
        used = (
            {index for polygon in obj.data.polygons for index in polygon.vertices}
            if surface_only else set(range(len(obj.data.vertices)))
        )
        if not used:
            used = set(range(len(obj.data.vertices)))
        points.extend(obj.matrix_world @ obj.data.vertices[index].co for index in used)
    if not points:
        raise RuntimeError("Imported character mesh has no measurable vertices")
    low = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
    high = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
    return low, high


def evaluated_world_bounds(objects, surface_only=True):
    """Measure evaluated skinned surface vertices in world space."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points = []
    for obj in objects:
        if obj.type != "MESH":
            continue
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        try:
            used = (
                {index for polygon in mesh.polygons for index in polygon.vertices}
                if surface_only else set(range(len(mesh.vertices)))
            )
            if not used:
                used = set(range(len(mesh.vertices)))
            points.extend(evaluated.matrix_world @ mesh.vertices[index].co for index in used)
        finally:
            evaluated.to_mesh_clear()
    if not points:
        raise RuntimeError("Evaluated character geometry has no measurable vertices")
    low = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
    high = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
    return low, high



def set_linear_interpolation(obj, paths=("location",)):
    animation = obj.animation_data
    if not animation:
        return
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
                point.interpolation = "LINEAR"
                edited += 1
    if edited == 0:
        raise RuntimeError(
            f"Could not set LINEAR interpolation on {obj.name}; "
            f"no matching F-curves found for {tuple(paths)}"
        )


def stage_asset(objects, target_width, location):
    """Scale/position an imported asset as one hierarchy without double transforms."""
    low, high = world_bounds(objects)
    dimensions = high - low
    factor = target_width / max(dimensions.x, dimensions.y, 0.001)
    center = (low + high) * 0.5
    offset = Vector(location)
    object_set = set(objects)
    top_level = [obj for obj in objects if obj.parent not in object_set]
    if not top_level:
        raise RuntimeError("Imported set asset has no top-level objects")

    root = bpy.data.objects.new("STAGE ROOT | imported asset group", None)
    bpy.context.scene.collection.objects.link(root)
    root.empty_display_type = "PLAIN_AXES"
    root.empty_display_size = 0.12
    for obj in top_level:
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

    placed_low, placed_high = world_bounds(objects)
    placed_dimensions = placed_high - placed_low
    horizontal_center = Vector(((placed_low.x + placed_high.x) * 0.5,
                                (placed_low.y + placed_high.y) * 0.5))
    expected_center = Vector((offset.x, offset.y))
    if abs(float(placed_low.z - offset.z)) > 0.006:
        raise RuntimeError(
            f"Imported asset ground placement failed: bottom z={placed_low.z:.4f}m, "
            f"expected={offset.z:.4f}m"
        )
    if (horizontal_center - expected_center).length > 0.01:
        raise RuntimeError(
            f"Imported asset centring failed: center={tuple(horizontal_center)}, "
            f"expected={tuple(expected_center)}"
        )
    if abs(max(placed_dimensions.x, placed_dimensions.y) - target_width) > 0.015:
        raise RuntimeError(
            f"Imported asset scale failed: width={max(placed_dimensions.x, placed_dimensions.y):.3f}m, "
            f"expected={target_width:.3f}m"
        )
    return root

def set_smooth_interpolation(obj, paths=("location",)):
    animation = obj.animation_data
    if not animation or not animation.action:
        return
    for curve in getattr(animation.action, "fcurves", []):
        if curve.data_path not in paths:
            continue
        for point in curve.keyframe_points:
            point.interpolation = "BEZIER"
            point.handle_left_type = "AUTO_CLAMPED"
            point.handle_right_type = "AUTO_CLAMPED"

def normalized_bone_name(value):
    value = value.casefold().replace("mixamorig", "")
    return re.sub(r"[^a-z0-9]", "", value)

def find_bone(armature, aliases, required=True):
    alias_set = {normalized_bone_name(alias) for alias in aliases}
    scored = []
    for bone in armature.data.bones:
        key = normalized_bone_name(bone.name)
        score = 0
        if key in alias_set:
            score = 100
        elif any(key.endswith(alias) for alias in alias_set):
            score = 80
        elif any(alias.endswith(key) for alias in alias_set if len(key) >= 4):
            score = 50
        if score:
            scored.append((score, bone.name))
    if scored:
        scored.sort(reverse=True)
        return scored[0][1]
    if required:
        raise RuntimeError(f"Could not map required humanoid bone from {aliases}; available: {[b.name for b in armature.data.bones]}")
    return None

def find_action(name_fragment):
    matches = [action for action in bpy.data.actions if name_fragment.casefold() in action.name.casefold()]
    if not matches:
        raise RuntimeError(
            f"Missing native {name_fragment!r} action; available actions: {sorted(a.name for a in bpy.data.actions)}"
        )
    exact = [action for action in matches if action.name.casefold() == name_fragment.casefold()]
    return exact[0] if exact else matches[0]

def add_nla_strip(track, action, start_frame, repeat=1.0, scale=1.0):
    strip = track.strips.new(action.name, int(start_frame), action)
    slots = getattr(action, "slots", None)
    if slots is not None and len(slots) and hasattr(strip, "action_slot"):
        strip.action_slot = slots[0]
    strip.blend_type = "REPLACE"
    strip.extrapolation = "NOTHING"
    strip.repeat = float(repeat)
    strip.scale = float(scale)
    strip.blend_in = 6.0
    strip.blend_out = 6.0
    return strip

def import_human(record, collection):
    path = verify_asset(record)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path), import_ktx_texture=True)
    imported = [obj for obj in bpy.data.objects if obj not in before]
    if not imported:
        raise RuntimeError("The clothed human GLB imported no objects")
    imported_set = set(imported)
    for obj in imported:
        for old_collection in list(obj.users_collection):
            old_collection.objects.unlink(obj)
        collection.objects.link(obj)
    armature = next((obj for obj in imported if obj.type == "ARMATURE"), None)
    meshes = [obj for obj in imported if obj.type == "MESH"]
    if armature is None or not meshes:
        raise RuntimeError("The visible human needs both a skinned mesh and an armature")
    skin_bones = len(armature.data.bones)
    if skin_bones < 50:
        raise RuntimeError(f"Visible model is not a full humanoid rig: {skin_bones} bones")
    right_hand = find_bone(armature, ("RightHand", "Hand_R", "HandR", "RHand"))
    hips = find_bone(armature, ("Hips", "Hip", "Pelvis"), required=False)
    left_foot = find_bone(armature, ("LeftFoot", "Foot_L", "FootL", "LFoot"), required=False)
    right_foot = find_bone(armature, ("RightFoot", "Foot_R", "FootR", "RFoot"), required=False)

    controller = bpy.data.objects.new("CHARACTER | straight-walk root controller", None)
    collection.objects.link(controller)
    controller.empty_display_type = "PLAIN_AXES"
    controller.empty_display_size = 0.25
    roots = [obj for obj in imported if obj.parent not in imported_set]
    if not roots:
        raise RuntimeError("Could not identify the imported character root nodes")
    for obj in roots:
        world = obj.matrix_world.copy()
        obj.parent = controller
        obj.matrix_world = world

    # Clear any automatically selected source action while measuring the
    # neutral geometry; the imported native actions remain in bpy.data.actions.
    if armature.animation_data:
        armature.animation_data.action = None
        for old_track in list(armature.animation_data.nla_tracks):
            armature.animation_data.nla_tracks.remove(old_track)

    # The GLB importer can retain a non-neutral evaluated pose even after the
    # active clip is detached. Restore the true armature rest pose before
    # measuring the source mesh; native clips remain available as datablocks.
    for pose_bone in armature.pose.bones:
        pose_bone.matrix_basis = Matrix.Identity(4)
    bpy.context.scene.frame_set(1)
    bpy.context.view_layer.update()

    # The GLB is authored Y-up and +Z-forward (its vendor dimensions are
    # X=width, Y=height, Z=depth). Align BOTH its up and forward axes. Rotating
    # only +Z can turn the character upside down when the importer has already
    # converted the GLTF Y-up basis to Blender Z-up.
    imported_basis = armature.matrix_world.to_3x3()
    source_up_raw = imported_basis @ Vector((0.0, 1.0, 0.0))
    source_forward_raw = imported_basis @ Vector((0.0, 0.0, 1.0))
    if source_up_raw.length < 0.5 or source_forward_raw.length < 0.5:
        raise RuntimeError("Could not determine the imported character's up/forward axes")
    source_forward = source_forward_raw.normalized()
    source_up = source_up_raw.normalized()
    source_up = (source_up - source_forward * source_up.dot(source_forward)).normalized()
    if abs(source_up.dot(source_forward)) > 0.01:
        raise RuntimeError("Imported up and forward axes are not orthogonal")

    source_right = source_up.cross(source_forward).normalized()
    target_up = Vector((0.0, 0.0, 1.0))
    target_forward = Vector((0.0, 1.0, 0.0))
    target_right = target_up.cross(target_forward).normalized()
    source_basis = Matrix((source_right, source_up, source_forward)).transposed()
    target_basis = Matrix((target_right, target_up, target_forward)).transposed()
    orientation_correction = (target_basis @ source_basis.transposed()).to_quaternion()

    controller.rotation_mode = "QUATERNION"
    controller.rotation_quaternion = orientation_correction
    controller.location = (0.0, 0.0, 0.0)
    bpy.context.scene.frame_set(1)
    bpy.context.view_layer.update()

    aligned_up = (controller.rotation_quaternion @ source_up).normalized()
    aligned_forward = (controller.rotation_quaternion @ source_forward).normalized()
    up_dot = float(aligned_up.dot(target_up))
    forward_dot = float(aligned_forward.dot(target_forward))
    if up_dot < 0.999 or forward_dot < 0.999:
        raise RuntimeError(
            f"Character basis alignment failed: up dot={up_dot:.5f}, "
            f"forward dot={forward_dot:.5f}; source up={tuple(source_up)}, "
            f"source forward={tuple(source_forward)}"
        )
    print(
        f"[human] Aligned asset Y-up/+Z-forward basis to scene Z-up/+Y-forward; "
        f"up dot={up_dot:.5f}, forward dot={forward_dot:.5f}; "
        f"source world up={tuple(source_up_raw)}, source world forward={tuple(source_forward_raw)}"
    )

    raw_low, raw_high = raw_world_bounds(meshes, surface_only=True)
    raw_dimensions = raw_high - raw_low
    all_raw_low, all_raw_high = raw_world_bounds(meshes, surface_only=False)
    all_raw_dimensions = all_raw_high - all_raw_low
    low, high = evaluated_world_bounds(meshes, surface_only=True)
    dimensions = high - low
    all_eval_low, all_eval_high = evaluated_world_bounds(meshes, surface_only=False)
    all_eval_dimensions = all_eval_high - all_eval_low
    source_dimensions = tuple(float(axis) for axis in dimensions)
    print(
        f"[human][mesh-audit] surface raw bounds={tuple(round(float(v), 4) for v in raw_dimensions)}; "
        f"all raw vertex bounds={tuple(round(float(v), 4) for v in all_raw_dimensions)}; "
        f"surface skinned bounds={tuple(round(float(v), 4) for v in dimensions)}; "
        f"all evaluated vertex bounds={tuple(round(float(v), 4) for v in all_eval_dimensions)}; "
        f"surface vertices={sum(len({idx for poly in obj.data.polygons for idx in poly.vertices}) for obj in meshes)}; "
        f"total vertices={sum(len(obj.data.vertices) for obj in meshes)}; "
        f"armature world matrix={tuple(tuple(round(float(value), 4) for value in row) for row in armature.matrix_world)}; "
        f"mesh world matrix={tuple(tuple(round(float(value), 4) for value in row) for row in meshes[0].matrix_world)}; "
        f"mesh modifiers={[ (mod.name, mod.type, getattr(getattr(mod, 'object', None), 'name', None), getattr(mod, 'show_viewport', None)) for mod in meshes[0].modifiers ]}"
    )
    if any(not math.isfinite(size) or size <= 0.02 for size in source_dimensions):
        raise RuntimeError(f"Human model has invalid oriented bounds: {source_dimensions}")
    height = source_dimensions[2]
    if not 0.75 <= height <= 4.0:
        raise RuntimeError(f"Human is not upright after glTF axis correction: oriented bounds={source_dimensions}")
    horizontal_depth = min(source_dimensions[0], source_dimensions[1])
    if horizontal_depth > height * 0.65:
        raise RuntimeError(
            "Human proportions are implausible after full up/forward basis correction: "
            f"height={height:.3f}m, narrow horizontal dimension={horizontal_depth:.3f}m, "
            f"bounds={source_dimensions}; expected source approx 1.37x1.79x0.38m"
        )

    scale = 1.75 / height
    controller.scale = (scale, scale, scale)
    bpy.context.view_layer.update()

    # Measure the evaluated skinned geometry after scale and rotation, then
    # place its lowest vertex exactly on the stage plane. Do not assume the GLB
    # object's origin is at the feet.
    scaled_low, scaled_high = evaluated_world_bounds(meshes)
    ground_offset = -float(scaled_low.z)
    if not math.isfinite(ground_offset) or abs(ground_offset) > 1.75:
        raise RuntimeError(f"Character ground-origin correction is implausible: {ground_offset:.3f}m")
    controller.location = (1.48, -1.72, ground_offset)
    bpy.context.view_layer.update()
    final_low, final_high = evaluated_world_bounds(meshes)
    final_dimensions = final_high - final_low
    if abs(final_low.z) > 0.005:
        raise RuntimeError(f"Could not place human feet on floor: lowest mesh z={final_low.z:.4f}m")
    if abs(final_dimensions.z - 1.75) > 0.015:
        raise RuntimeError(f"Normalized human height is wrong: {final_dimensions.z:.3f}m")

    print(
        f"[human] Oriented source bounds {source_dimensions}; "
        f"normalized dimensions {tuple(round(float(v), 3) for v in final_dimensions)}m; "
        f"ground-origin correction={ground_offset:.3f}m"
    )

    # Preserve the imported material look; only make glossy clothing more natural.
    seen_materials = set()
    for obj in meshes:
        for material in obj.data.materials:
            if not material or material.name in seen_materials or not material.use_nodes:
                continue
            seen_materials.add(material.name)
            shader = next((node for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED"), None)
            if shader:
                roughness = shader.inputs.get("Roughness")
                if roughness is not None:
                    roughness.default_value = max(0.48, float(roughness.default_value))
    return controller, armature, meshes, skin_bones, right_hand, left_foot, right_foot, hips, height, ground_offset

def add_passive_collision(obj, friction=0.75):
    if obj.type != "MESH":
        return
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    if obj.rigid_body is None:
        bpy.ops.rigidbody.object_add()
    if obj.rigid_body:
        obj.rigid_body.type = "PASSIVE"
        obj.rigid_body.kinematic = False
        obj.rigid_body.collision_shape = "MESH"
        obj.rigid_body.friction = friction
        obj.rigid_body.restitution = 0.0
        obj.rigid_body.use_margin = True
        obj.rigid_body.collision_margin = 0.001
    obj.select_set(False)

def add_stage_floor():
    bpy.ops.mesh.primitive_plane_add(size=100, location=(0, 0, 0.0))
    floor = bpy.context.object
    floor.name = "COLLIDER | passive floor"
    material = bpy.data.materials.new("STAGE | charcoal microcement")
    material.diffuse_color = (0.025, 0.032, 0.04, 1)
    material.use_nodes = True
    shader = material.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (0.025, 0.032, 0.04, 1)
    shader.inputs["Roughness"].default_value = 0.78
    floor.data.materials.append(material)
    add_passive_collision(floor, 0.9)
    return floor

def make_grip_root(objects, collection):
    low, high = world_bounds(objects)
    grip = Vector(((low.x + high.x) * 0.5, (low.y + high.y) * 0.5, high.z))
    root = bpy.data.objects.new("PROP | crate grip-point origin", None)
    collection.objects.link(root)
    root.empty_display_type = "SPHERE"
    root.empty_display_size = 0.035
    root.location = grip
    root.matrix_world = Matrix.Translation(grip)

    # Parent only the imported hierarchy roots. Their descendants keep their
    # existing parent links, while every top-level world transform is preserved.
    parent_inverse = root.matrix_world.inverted()
    object_set = set(objects)
    top_level = [obj for obj in objects if obj.parent not in object_set]
    if not top_level:
        raise RuntimeError("Crate hierarchy has no top-level objects")
    for obj in top_level:
        world = obj.matrix_world.copy()
        obj.parent = root
        obj.matrix_parent_inverse = parent_inverse
        obj.matrix_world = world

    bpy.context.view_layer.update()
    actual_low, actual_high = world_bounds(objects)
    expected_grip = Vector((
        (actual_low.x + actual_high.x) * 0.5,
        (actual_low.y + actual_high.y) * 0.5,
        actual_high.z,
    ))
    actual_grip = root.matrix_world.translation.copy()
    grip_error = (actual_grip - expected_grip).length
    if grip_error > 0.015:
        raise RuntimeError(
            "Crate grip anchor changed during parenting: "
            f"anchor={tuple(actual_grip)}, expected_top_centre={tuple(expected_grip)}, "
            f"error={grip_error:.4f}m"
        )
    return root, actual_grip, actual_high.z - actual_low.z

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
    data.dof.aperture_fstop = 4.5
    camera = bpy.data.objects.new("CAMERA | full-body pickup coverage", data)
    bpy.context.scene.collection.objects.link(camera)
    bpy.context.scene.camera = camera
    target = (1.48, -0.35, 0.9)
    camera.location = (4.9, -5.3, 3.0)
    camera.rotation_euler = (Vector(target) - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera.data.dof.focus_distance = (Vector(target) - camera.location).length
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

def keyframe_hand_target(target, start_position, grip_position, walk_end, contact_frame, lift_frame, hold_frame):
    lifted_position = grip_position + Vector((0.0, 0.0, 0.46))
    keys = (
        (walk_end, start_position),
        (walk_end + 4, start_position),
        (contact_frame, grip_position),
        # Hold the hand exactly at the crate grip until the designated lift
        # frame. The prop must not start moving during the contact/attachment beat.
        (lift_frame - 1, grip_position),
        (lift_frame, lifted_position),
        (hold_frame, lifted_position),
        (END, lifted_position),
    )
    for frame, position in keys:
        target.location = position
        target.keyframe_insert(data_path="location", frame=frame)
    set_smooth_interpolation(target, ("location",))

def build():
    if bpy.app.version < (5, 3, 0):
        raise RuntimeError(f"Blender 5.3.0 or newer is required for native KTX2 import; current runtime is {bpy.app.version_string}")
    pack = load_records()
    required = (
        "metal_office_desk", "ArmChair_01", "hanging_industrial_lamp",
        "abandoned_factory_canteen_01", "wooden_crate_01", HUMAN_ID
    )
    missing = [asset_id for asset_id in required if asset_id not in pack]
    if missing:
        raise RuntimeError(f"Required licensed assets are missing: {missing}")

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
    scene.render.motion_blur_shutter = 0.28
    scene.render.threads_mode = "FIXED"
    scene.render.threads = max(1, min(8, os.cpu_count() or 2))
    scene.render.use_stamp = False

    configure_world(pack["abandoned_factory_canteen_01"])
    props = bpy.data.collections.new("SET | imported CC0 assets")
    scene.collection.children.link(props)
    characters = bpy.data.collections.new("CHARACTER | clothed CC0 human")
    scene.collection.children.link(characters)

    desk = import_asset(pack["metal_office_desk"], props)
    chair = import_asset(pack["ArmChair_01"], props)
    lamp = import_asset(pack["hanging_industrial_lamp"], props)
    crate = import_asset(pack["wooden_crate_01"], props)
    stage_asset(desk, 2.05, (0.0, 0.0, 0.0))
    stage_asset(chair, 0.92, (0.0, -1.35, 0.0))
    stage_asset(lamp, 0.95, (0.0, 0.08, 2.75))
    stage_asset(crate, 0.55, (1.58, -0.13, 0.0))

    for obj in desk + chair + lamp:
        add_passive_collision(obj)
    for obj in crate:
        add_passive_collision(obj)
        # The crate is a passive collider, but its transform is animation-driven
        # after pickup. Mark it kinematic so the rigid-body world follows the
        # zero-offset hand attachment rather than freezing it as a static body.
        if obj.rigid_body is None:
            raise RuntimeError(f"Crate collision body was not created: {obj.name}")
        obj.rigid_body.kinematic = True
    grip_root, grip_position, crate_height = make_grip_root(crate, props)
    if not 0.20 <= crate_height <= 0.65:
        raise RuntimeError(f"Pickup prop dimensions are implausible: height={crate_height:.3f}m")

    (
        controller, armature, human_meshes, bone_count, hand_name,
        left_foot_name, right_foot_name, hips_name, measured_height, ground_offset
    ) = import_human(pack[HUMAN_ID], characters)

    walk_action = find_action("walk")
    idle_action = find_action("idle")
    animation_data = armature.animation_data_create()
    for old_track in list(animation_data.nla_tracks):
        animation_data.nla_tracks.remove(old_track)
    animation_data.action = None
    track = animation_data.nla_tracks.new()
    track.name = "HUMAN PERFORMANCE | walk to pickup and idle"
    # Casual Walker's native walk cycle is a one-second in-place clip designed
    # for 1.3m/s root travel. Time-scale one cycle to the staged 1.30m approach;
    # do not repeat it three times over the same short path.
    walk_distance = 1.30
    expected_walk_speed = 1.30
    source_walk_frames = max(1.0, float(walk_action.frame_range[1] - walk_action.frame_range[0]))
    source_walk_seconds = source_walk_frames / FPS
    target_walk_seconds = walk_distance / expected_walk_speed
    walk_scale = target_walk_seconds / source_walk_seconds
    walk_strip = add_nla_strip(track, walk_action, 1, repeat=1.0, scale=walk_scale)
    walk_strip.blend_in = 2.0
    walk_strip.blend_out = 2.0
    walk_end = int(math.ceil(walk_strip.frame_end))
    actual_walk_seconds = max(1.0 / FPS, (walk_strip.frame_end - walk_strip.frame_start) / FPS)

    # Blender NLA tracks reject overlapping strips on the same track.
    # Start idle on the first frame after walk; retain the imported 24fps clip rate.
    idle_start = walk_end + 1
    remaining = END - idle_start + 1
    idle_length = max(1.0, float(idle_action.frame_range[1] - idle_action.frame_range[0]))
    add_nla_strip(track, idle_action, idle_start, repeat=max(1.0, (remaining / idle_length) + 1.0), scale=1.0)

    walk_start = Vector((1.48, -1.72, ground_offset))
    walk_stop = Vector((1.48, -0.42, ground_offset))
    path_direction = (walk_stop - walk_start).normalized()
    controller.location = walk_start
    controller.keyframe_insert(data_path="location", frame=1)
    controller.location = walk_stop
    controller.keyframe_insert(data_path="location", frame=walk_end)
    set_linear_interpolation(controller, ("location",))

    # A neutral-frame ground offset is not sufficient for an animated walk:
    # verify the deformed, skinned surface over the complete approach cycle.
    walk_minimum_z = math.inf
    for frame in range(1, walk_end + 1):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        animated_low, _ = evaluated_world_bounds(human_meshes)
        walk_minimum_z = min(walk_minimum_z, float(animated_low.z))
    gait_ground_adjustment = -walk_minimum_z
    if abs(gait_ground_adjustment) > 0.005:
        ground_offset += gait_ground_adjustment
        walk_start.z = ground_offset
        walk_stop.z = ground_offset
        controller.location = walk_start
        controller.keyframe_insert(data_path="location", frame=1)
        controller.location = walk_stop
        controller.keyframe_insert(data_path="location", frame=walk_end)
        set_linear_interpolation(controller, ("location",))
        print(
            f"[human] Corrected animated gait ground offset by {gait_ground_adjustment:.4f}m "
            f"(initial minimum z={walk_minimum_z:.4f}m)"
        )

    # Re-sample after the correction. A bad rig/animation must stop before IK,
    # contact placement or rendering, rather than be hidden by a loose tolerance.
    corrected_minimum_z = math.inf
    for frame in range(1, walk_end + 1):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        animated_low, _ = evaluated_world_bounds(human_meshes)
        corrected_minimum_z = min(corrected_minimum_z, float(animated_low.z))
    if abs(corrected_minimum_z) > 0.005:
        raise RuntimeError(
            f"Animated human is not grounded after gait correction: minimum z={corrected_minimum_z:.4f}m"
        )

    # Check the actual imported forward vector before the animation is saved.
    scene.frame_set(walk_end)
    bpy.context.view_layer.update()
    hand_bone = armature.pose.bones.get(hand_name)
    if hand_bone is None:
        raise RuntimeError(f"Right hand pose bone is missing: {hand_name}")
    hand_start = armature.matrix_world @ Vector(hand_bone.tail)

    # The crate is staged beside the character's straight path. Its root is at
    # the upper grip point, not its geometric centre, so the contact check is exact.
    grip_position = grip_root.matrix_world.translation.copy()
    horizontal_reach = math.hypot(grip_position.x - walk_stop.x, grip_position.y - walk_stop.y)
    if horizontal_reach > 0.48:
        raise RuntimeError(f"Crate is outside a normal arm reach: horizontal gap={horizontal_reach:.3f}m")
    crate_low_after_parenting, crate_high_after_parenting = world_bounds(crate)
    expected_grip = Vector((
        (crate_low_after_parenting.x + crate_high_after_parenting.x) * 0.5,
        (crate_low_after_parenting.y + crate_high_after_parenting.y) * 0.5,
        crate_high_after_parenting.z,
    ))
    grip_error = (grip_position - expected_grip).length
    if grip_error > 0.015:
        raise RuntimeError(
            "Crate grip origin is not at the measured top centre: "
            f"anchor={tuple(grip_position)}, expected={tuple(expected_grip)}, "
            f"error={grip_error:.4f}m"
        )

    hand_target = bpy.data.objects.new("IK TARGET | right hand crate grip", None)
    characters.objects.link(hand_target)
    hand_target.empty_display_type = "SPHERE"
    hand_target.empty_display_size = 0.045
    hand_target.location = hand_start

    pole_target = bpy.data.objects.new("IK POLE | right elbow", None)
    characters.objects.link(pole_target)
    pole_target.empty_display_type = "CIRCLE"
    pole_target.empty_display_size = 0.12
    pole_target.location = (walk_stop.x + 0.52, walk_stop.y + 0.12, 0.95)

    ik = hand_bone.constraints.new("IK")
    ik.name = "QUALITY GATE | right hand reaches the actual crate grip"
    ik.target = hand_target
    ik.pole_target = pole_target
    ik.chain_count = 3
    ik.use_tail = True
    ik.use_stretch = False
    ik.influence = 0.0
    ik.keyframe_insert(data_path="influence", frame=walk_end)
    ik.influence = 1.0
    ik.keyframe_insert(data_path="influence", frame=walk_end + 4)

    contact_frame = walk_end + 36
    lift_frame = contact_frame + 16
    hold_frame = contact_frame + 30
    keyframe_hand_target(
        hand_target, hand_start, grip_position, walk_end,
        contact_frame, lift_frame, hold_frame
    )

    # The crate remains on the floor until the hand reaches the grip point.
    # It then follows the very same IK target, with no preserved spatial offset.
    attach = grip_root.constraints.new("COPY_LOCATION")
    attach.name = "QUALITY GATE | zero-offset hand-to-crate attachment"
    attach.target = hand_target
    attach.use_offset = False
    attach.owner_space = "WORLD"
    attach.target_space = "WORLD"
    attach.influence = 0.0
    attach.keyframe_insert(data_path="influence", frame=contact_frame - 1)
    attach.influence = 1.0
    attach.keyframe_insert(data_path="influence", frame=contact_frame + 1)

    # Subtle head tracking keeps the character visually engaged with the action.
    head_name = find_bone(armature, ("Head", "head"))
    head = armature.pose.bones[head_name]
    head.rotation_mode = "XYZ"
    scene.frame_set(walk_end)
    base_head_rotation = head.rotation_euler.copy()
    head.rotation_euler = base_head_rotation
    head.keyframe_insert(data_path="rotation_euler", frame=walk_end)
    head.rotation_euler = (base_head_rotation.x + math.radians(-3), base_head_rotation.y, base_head_rotation.z)
    head.keyframe_insert(data_path="rotation_euler", frame=contact_frame)
    head.rotation_euler = base_head_rotation
    head.keyframe_insert(data_path="rotation_euler", frame=lift_frame + 8)

    floor = add_stage_floor()
    key = add_area_light("LIGHT | warm motivated key", (1.5, -3.2, 4.8), (1.2, -0.2, 0.9), 850, (1.0, 0.73, 0.48), 4.0)
    add_area_light("LIGHT | cool fill", (-3.5, -0.5, 2.8), (1.2, -0.2, 0.9), 520, (0.48, 0.64, 1.0), 3.0)
    add_area_light("LIGHT | hard rim", (0.0, 3.5, 4.2), (1.2, -0.2, 0.9), 1100, (1.0, 0.84, 0.62), 2.2)
    add_camera()
    key.data.keyframe_insert(data_path="energy", frame=1)
    key.keyframe_insert(data_path="location", frame=1)
    key.data.energy = 920
    key.location = (2.0, -2.8, 4.5)
    key.data.keyframe_insert(data_path="energy", frame=END)
    key.keyframe_insert(data_path="location", frame=END)

    # Metadata consumed by the independent hard-gate validator.
    scene["human_asset_id"] = HUMAN_ID
    scene["human_controller_name"] = controller.name
    scene["human_armature_name"] = armature.name
    scene["human_mesh_names"] = json.dumps([obj.name for obj in human_meshes])
    scene["hand_bone_name"] = hand_name
    scene["left_foot_bone_name"] = left_foot_name or ""
    scene["right_foot_bone_name"] = right_foot_name or ""
    scene["hips_bone_name"] = hips_name or ""
    scene["hand_target_name"] = hand_target.name
    scene["crate_root_name"] = grip_root.name
    scene["crate_mesh_names"] = json.dumps([obj.name for obj in crate])
    scene["static_collision_mesh_names"] = json.dumps([obj.name for obj in desk + chair + lamp])
    scene["floor_collision_name"] = floor.name
    scene["walk_start_frame"] = 1
    scene["walk_end_frame"] = walk_end
    scene["pickup_contact_frame"] = contact_frame
    scene["pickup_lift_frame"] = lift_frame
    scene["pickup_hold_frame"] = hold_frame
    scene["benchmark_frame"] = min(END, hold_frame + 8)
    scene["expected_path_x"] = float(walk_start.x)
    scene["expected_path_y_direction"] = 1.0
    scene["expected_character_height_m"] = 1.75
    scene["expected_ground_offset_m"] = float(ground_offset)
    scene["gait_ground_adjustment_m"] = float(gait_ground_adjustment)
    scene["walk_minimum_z_after_correction_m"] = float(corrected_minimum_z)
    scene["expected_walk_speed_mps"] = 1.30
    scene["walk_duration_seconds"] = float(actual_walk_seconds)
    scene["walk_source_duration_seconds"] = float(source_walk_seconds)
    scene["expected_crate_height_m"] = float(crate_height)
    scene["expected_contact_tolerance_m"] = 0.07
    scene["quality_gate_version"] = "3.0"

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
    print(f"[human] Clothed CC0 character: {bone_count} bones, height {measured_height:.3f}m")
    print(f"[walk] Straight path {tuple(walk_start)} -> {tuple(walk_stop)}; frames 1-{walk_end}; speed={walk_distance / actual_walk_seconds:.3f}m/s; source clip={source_walk_seconds:.3f}s; scale={walk_scale:.4f}")
    print(f"[pickup] Crate grip {tuple(grip_position)}; human hand {hand_name}; contact frame {contact_frame}")
    print(f"[pickup] Lift frame {lift_frame}; hold frame {hold_frame}; crate height {crate_height:.3f}m")
    print(f"[render] Duration {SECONDS}s / {END} frames at {FPS} fps, 1280x720")
    print(f"[license] {pack[HUMAN_ID]['attribution']}")

if __name__ == "__main__":
    try:
        build()
    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(1)
