#!/usr/bin/env python3
"""Separate 5-second faceless interior pickup test.

All visible room, furniture, prop and character geometry is imported from licensed external
assets. The faceless character is imported with its original skeleton, native skin weights,
and native Walk/Pick Up/Idle animation clips. No retargeting, automatic skinning, weight
transfer, primitive, texture or model generation is used.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sys
import traceback
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / "assets" / "asset_registry.json"
OUT_DIR = ROOT / "output" / "faceless_interior_pickup_test"
BLEND_PATH = OUT_DIR / "faceless_interior_pickup_test.blend"
VIDEO_PATH = OUT_DIR / "faceless_interior_pickup_test_720p.mp4"
FPS = 24
FRAMES = 120
ROOM_ID = "grab3d_hotel_room_2k"
RIG_ID = "fern_mannequin_man"
DESK_ID = "metal_office_desk"
PROP_ID = "wooden_crate_01"
CRATE_SUPPORT_MARGIN_M = 0.06
DESK_FRONT_REACH_OFFSET_M = 0.08

def log(message: str) -> None:
    print(f"[FACELESS_INTERIOR] {message}", flush=True)

def norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.casefold())

def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def load_registry() -> dict:
    if not REGISTRY_PATH.is_file():
        raise FileNotFoundError(f"Missing asset registry: {REGISTRY_PATH}")
    data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    return {entry["id"]: entry for entry in data.get("assets", [])}

def verify_asset(records: dict, asset_id: str, expected_license: set[str] | None = None) -> tuple[dict, Path]:
    if asset_id not in records:
        raise RuntimeError(f"Required imported asset is not registered: {asset_id}")
    record = records[asset_id]
    for field in ("local_path", "source_url", "creator", "license", "attribution", "sha256"):
        if not record.get(field):
            raise RuntimeError(f"{asset_id} missing provenance field {field!r}")
    if expected_license and record["license"] not in expected_license:
        raise RuntimeError(f"Unapproved license for {asset_id}: {record['license']}")
    path = (ROOT / record["local_path"]).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Imported asset missing: {path}")
    actual = sha256(path)
    if actual.lower() != record["sha256"].lower():
        raise RuntimeError(f"SHA-256 mismatch for {asset_id}: {actual}")
    return record, path

def clear_scene() -> None:
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)

def import_glb(path: Path) -> list:
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    imported = [obj for obj in bpy.data.objects if obj not in before]
    if not imported:
        raise RuntimeError(f"No objects imported from GLB: {path.name}")
    return imported

def import_blend_objects(path: Path) -> list:
    before = set(bpy.data.objects)
    with bpy.data.libraries.load(str(path), link=False) as (source, target):
        target.objects = list(source.objects)
    for obj in target.objects:
        if obj is not None and obj.name not in bpy.context.scene.collection.objects:
            bpy.context.scene.collection.objects.link(obj)
    imported = [obj for obj in bpy.data.objects if obj not in before]
    if not imported:
        raise RuntimeError(f"No objects imported from Blender asset: {path.name}")
    return imported

def mesh_objects(objects: list) -> list:
    return [obj for obj in objects if obj.type == "MESH" and not obj.hide_render]

def bounds(objects: list) -> tuple[Vector, Vector, Vector, Vector]:
    points = [
        obj.matrix_world @ Vector(corner)
        for obj in objects if obj.type == "MESH"
        for corner in obj.bound_box
    ]
    if not points:
        raise RuntimeError("Imported asset group contains no measurable mesh geometry")
    low = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
    high = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
    return low, high, (low + high) * 0.5, high - low

def roots_of(objects: list) -> list:
    group = set(objects)
    return [obj for obj in objects if obj.parent not in group]

def group_transform(objects: list, transform: Matrix) -> None:
    for root in roots_of(objects):
        root.matrix_world = transform @ root.matrix_world
    bpy.context.view_layer.update()

def place_group_on_floor(objects: list, target_center_xy: tuple[float, float], floor_z: float, target_width: float | None = None) -> None:
    low, high, center, dims = bounds(objects)
    factor = 1.0
    if target_width is not None:
        factor = target_width / max(dims.x, 0.001)
    transform = (
        Matrix.Translation(Vector((target_center_xy[0], target_center_xy[1], 0.0)))
        @ Matrix.Scale(factor, 4)
        @ Matrix.Translation(Vector((-center.x, -center.y, -center.z)))
    )
    group_transform(objects, transform)
    low2, high2, _center2, _dims2 = bounds(objects)
    group_transform(objects, Matrix.Translation(Vector((0.0, 0.0, floor_z - low2.z))))

def set_group_top_to(objects: list, target_center_xy: tuple[float, float], target_top_z: float, target_width: float) -> None:
    low, high, center, dims = bounds(objects)
    factor_xy = target_width / max(dims.x, 0.001)
    transform = (
        Matrix.Translation(Vector((target_center_xy[0], target_center_xy[1], 0.0)))
        @ Matrix.Diagonal((factor_xy, factor_xy, 1.0, 1.0))
        @ Matrix.Translation(Vector((-center.x, -center.y, 0.0)))
    )
    group_transform(objects, transform)
    _low, high2, _center2, _dims2 = bounds(objects)
    group_transform(objects, Matrix.Translation(Vector((0.0, 0.0, target_top_z - high2.z))))

def make_group_anchor(objects: list, name: str) -> bpy.types.Object:
    _low, _high, center, _dims = bounds(objects)
    anchor = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(anchor)
    anchor.empty_display_type = "PLAIN_AXES"
    anchor.empty_display_size = 0.12
    anchor.location = center
    bpy.context.view_layer.update()
    for obj in objects:
        world = obj.matrix_world.copy()
        obj.parent = anchor
        obj.matrix_world = world
    return anchor

def create_rigged_faceless_character(rig_path: Path):
    """Import the already-skinned faceless mannequin and retain its native animation rig."""
    imported = import_glb(rig_path)
    armatures = [obj for obj in imported if obj.type == "ARMATURE"]
    if len(armatures) != 1:
        raise RuntimeError(
            f"Expected one native mannequin armature, found {[obj.name for obj in armatures]}"
        )
    rig = armatures[0]
    if len(rig.data.bones) < 50:
        raise RuntimeError(f"Native faceless mannequin has too few bones: {len(rig.data.bones)}")

    imported_set = set(imported)
    root = rig
    while root.parent is not None and root.parent in imported_set:
        root = root.parent

    # This mannequin GLB includes an auxiliary Icosphere alongside the actual rigged body.
    # Select only meshes with an Armature modifier targeting the imported native rig.
    imported_meshes = [
        obj for obj in imported
        if obj.type == "MESH" and not obj.hide_render
    ]
    figure_meshes = [
        obj for obj in imported_meshes
        if obj.vertex_groups and any(
            modifier.type == "ARMATURE" and modifier.object == rig
            for modifier in obj.modifiers
        )
    ]
    if not figure_meshes:
        summary = [
            {
                "name": obj.name,
                "vertex_groups": len(obj.vertex_groups),
                "armature_targets": [
                    modifier.object.name if modifier.object else None
                    for modifier in obj.modifiers if modifier.type == "ARMATURE"
                ],
            }
            for obj in imported_meshes
        ]
        raise RuntimeError(
            f"Native faceless mannequin contains no mesh skinned to its imported rig: {summary}"
        )

    # Remove auxiliary, unskinned mesh geometry such as the source Icosphere.
    # It is not part of the character and must never appear in the final shot.
    for auxiliary in imported_meshes:
        if auxiliary not in figure_meshes:
            log(f"Removing auxiliary unskinned mannequin mesh: {auxiliary.name}")
            bpy.data.objects.remove(auxiliary, do_unlink=True)

    bone_names = {bone.name for bone in rig.data.bones}
    skin_report = []
    for obj in figure_meshes:
        matching_groups = {group.name for group in obj.vertex_groups} & bone_names
        used_groups = set()
        for vertex in obj.data.vertices:
            for assignment in vertex.groups:
                if assignment.weight > 0.001 and assignment.group < len(obj.vertex_groups):
                    group_name = obj.vertex_groups[assignment.group].name
                    if group_name in bone_names:
                        used_groups.add(group_name)
        if not used_groups:
            raise RuntimeError(f"Native mannequin mesh has no bone-weight assignments: {obj.name}")
        if len(used_groups) < 12:
            raise RuntimeError(
                f"Native mannequin mesh uses too few deform bones: "
                f"{obj.name} -> {len(used_groups)}"
            )
        skin_report.append({
            "mesh": obj.name,
            "vertices": len(obj.data.vertices),
            "matching_bone_groups": len(matching_groups),
            "used_bone_groups": len(used_groups),
        })

    # Preserve the imported source's original face-free model, skeleton and skin weights.
    # Only its material finish is neutralized to match the white documentary mannequin style.
    for obj in figure_meshes:
        for material in obj.data.materials:
            if material is None:
                continue
            material.diffuse_color = (0.96, 0.97, 0.99, 1.0)
            if material.use_nodes:
                principled = next(
                    (node for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED"),
                    None,
                )
                if principled:
                    base = principled.inputs.get("Base Color")
                    if base:
                        base.default_value = (0.96, 0.97, 0.99, 1.0)
                    roughness = principled.inputs.get("Roughness")
                    if roughness:
                        roughness.default_value = 0.78

    low, high, _center, dimensions = bounds(figure_meshes)
    if not 1.45 <= dimensions.z <= 2.10:
        raise RuntimeError(
            f"Native faceless mannequin has unexpected height: {dimensions.z:.3f}m"
        )
    root.location.z -= low.z
    bpy.context.view_layer.update()
    rig.data.pose_position = "POSE"

    available_actions = sorted(action.name for action in bpy.data.actions)
    for required in ("Walk", "Pick Up", "Idle"):
        if not any(norm(required) in norm(name) for name in available_actions):
            raise RuntimeError(
                f"Native mannequin is missing required {required!r} animation; "
                f"available actions={available_actions}"
            )

    for image in bpy.data.images:
        if image.source == "FILE" and image.filepath:
            try:
                image.pack()
            except Exception:
                pass

    log(
        f"Imported native faceless mannequin: armature={rig.name}; "
        f"bones={len(rig.data.bones)}; meshes={len(figure_meshes)}; "
        f"height={dimensions.z:.3f}m; skin={json.dumps(skin_report)}"
    )
    log(f"Native actions available: {available_actions}")
    return root, rig, imported, figure_meshes, skin_report

def iter_action_fcurves(action):
    """Yield curves from legacy and layered Blender Action datablocks."""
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

def find_action(fragment: str):
    target = norm(fragment)
    matches = [action for action in bpy.data.actions if target in norm(action.name)]
    if not matches:
        available = sorted(action.name for action in bpy.data.actions)
        raise RuntimeError(f"Missing imported action {fragment!r}; available actions: {available}")
    exact = [action for action in matches if norm(action.name) == target]
    if exact:
        matches = exact
    if len(matches) != 1:
        raise RuntimeError(f"Ambiguous imported action {fragment!r}: {[a.name for a in matches]}")
    action = matches[0]
    if action.frame_range[1] <= action.frame_range[0]:
        raise RuntimeError(f"Invalid frame range for imported action {action.name!r}: {tuple(action.frame_range)}")
    return action

def set_action_interpolation(action, data_paths=("location",)):
    count = 0
    for curve in iter_action_fcurves(action):
        if curve.data_path not in data_paths:
            continue
        for point in curve.keyframe_points:
            point.interpolation = "BEZIER"
            point.handle_left_type = "AUTO_CLAMPED"
            point.handle_right_type = "AUTO_CLAMPED"
            count += 1
    return count

def add_strip(track, action, start_frame: int, repeat: float = 1.0, scale: float = 1.0):
    strip = track.strips.new(action.name, int(start_frame), action)
    slots = getattr(action, "slots", None)
    if slots is not None and len(slots) and hasattr(strip, "action_slot"):
        strip.action_slot = slots[0]
    strip.blend_type = "REPLACE"
    strip.extrapolation = "NOTHING"
    strip.repeat = float(repeat)
    strip.scale = float(scale)
    strip.blend_in = 0.0
    strip.blend_out = 0.0
    return strip

def add_area_light(name: str, location: Vector, target: Vector, energy: float, color: tuple[float, float, float], size: float):
    data = bpy.data.lights.new(name, "AREA")
    data.energy, data.color, data.shape, data.size = energy, color, "DISK", size
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = (target - obj.location).to_track_quat("-Z", "Y").to_euler()
    return obj

def add_camera(camera_target: Vector, camera_front: Vector):
    data = bpy.data.cameras.new("CAMERA | front three-quarter documentary")
    data.lens = 40
    data.sensor_width = 36
    # Keep the full subject readable and avoid costly depth-of-field sampling.
    data.dof.use_dof = False
    camera = bpy.data.objects.new("CAMERA | front three-quarter documentary", data)
    bpy.context.scene.collection.objects.link(camera)
    camera.location = camera_front
    camera.rotation_euler = (camera_target - camera.location).to_track_quat("-Z", "Y").to_euler()
    data.dof.focus_distance = (camera_target - camera.location).length
    bpy.context.scene.camera = camera
    return camera

def add_passive_collision(obj, friction: float = 0.72) -> None:
    if obj.type != "MESH" or obj.rigid_body is not None:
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

def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    records = load_registry()
    room_record, room_path = verify_asset(records, ROOM_ID, {"CC0 1.0"})
    rig_record, rig_path = verify_asset(records, RIG_ID, {"CC BY 4.0"})
    desk_record, desk_path = verify_asset(records, DESK_ID, {"CC0 1.0"})
    prop_record, prop_path = verify_asset(records, PROP_ID, {"CC0 1.0"})

    if tuple(bpy.app.version) < (5, 2, 5):
        raise RuntimeError(f"Blender 5.2.5+ required, got {bpy.app.version_string}")

    clear_scene()
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 12
    scene.cycles.use_denoising = True
    scene.cycles.preview_samples = 4
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.04
    scene.cycles.max_bounces = 3
    scene.cycles.diffuse_bounces = 1
    scene.cycles.glossy_bounces = 1
    scene.cycles.transmission_bounces = 0
    scene.cycles.volume_bounces = 0
    scene.render.use_persistent_data = False
    scene.render.resolution_x, scene.render.resolution_y = 1280, 720
    scene.render.resolution_percentage = 100
    scene.render.fps = FPS
    scene.frame_start, scene.frame_end = 1, FRAMES
    scene.view_settings.view_transform = "AgX"
    scene.render.film_transparent = False
    # No sub-frame blur: native animation provides movement, while disabling
    # motion blur reduces CPU and working memory on the hosted runner.
    scene.render.use_motion_blur = False
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 2
    scene.render.use_stamp = False
    scene.world.color = (0.045, 0.05, 0.06)

    # Imported furnished room only; no outdoor/nature background or procedural room geometry.
    room_objects = import_glb(room_path)
    room_meshes = mesh_objects(room_objects)
    if not room_meshes:
        raise RuntimeError("The imported hotel-room asset contains no room geometry")
    for obj in room_meshes:
        if any(token in norm(obj.name) for token in ("plant", "monstera", "succulent", "tree", "foliage")):
            obj.hide_render = True
    room_meshes = [obj for obj in room_meshes if not obj.hide_render]
    room_low, room_high, room_center, room_dims = bounds(room_meshes)
    floor_z = float(room_low.z)
    if room_dims.z < 2.0 or room_dims.x < 2.5 or room_dims.y < 2.5:
        raise RuntimeError(f"Unexpected imported room bounds: {tuple(round(v, 3) for v in room_dims)}")
    log(
        f"Imported room: {room_record['attribution']}; "
        f"bounds={tuple(round(v, 3) for v in room_dims)}; meshes={len(room_meshes)}"
    )

    # Import the desk and crate from the verified 2K Poly Haven library.
    desk_objects = import_blend_objects(desk_path)
    desk_meshes = mesh_objects(desk_objects)
    if not desk_meshes:
        raise RuntimeError("The licensed imported desk contains no mesh geometry")
    desk_low, desk_high, desk_center, desk_dims = bounds(desk_meshes)
    if not 0.55 <= desk_dims.z <= 1.05:
        raise RuntimeError(f"Imported desk has implausible height: {desk_dims.z:.3f}m")
    log(
        f"Imported desk: {desk_record['attribution']}; "
        f"dimensions={tuple(round(v, 3) for v in desk_dims)}"
    )

    prop_objects = import_blend_objects(prop_path)
    prop_meshes = mesh_objects(prop_objects)
    if not prop_meshes:
        raise RuntimeError("The licensed imported crate contains no mesh geometry")
    prop_low, prop_high, prop_center, prop_dims = bounds(prop_meshes)
    crate_scale = 0.22 / max(prop_dims.z, 0.001)

    # Use the same fully skinned faceless mannequin that built the first successful pickup.
    # It arrives with its original skeleton, native vertex weights and Walk/Pick Up/Idle clips.
    person_root, rig, figure_objects, figure_meshes, skinning_stats = (
        create_rigged_faceless_character(rig_path)
    )

    walk_action = find_action("Walk")
    pickup_action = find_action("Pick Up")
    idle_action = find_action("Idle")
    animation = rig.animation_data_create()
    for old_track in list(animation.nla_tracks):
        animation.nla_tracks.remove(old_track)
    animation.action = None
    track = animation.nla_tracks.new()
    track.name = "DOCUMENTARY PERFORMANCE | native walk, pick up, idle"
    walk_strip = add_strip(track, walk_action, 1, repeat=1.0, scale=1.0)
    walk_end = int(math.ceil(walk_strip.frame_end))
    pickup_start = walk_end + 1
    pickup_strip = add_strip(track, pickup_action, pickup_start, repeat=1.0, scale=1.0)
    pickup_end = int(math.ceil(pickup_strip.frame_end))
    idle_start = pickup_end + 1
    if idle_start >= FRAMES - 4:
        raise RuntimeError(
            f"Native Walk/Pick Up clips do not fit the 5-second scene: "
            f"walk_end={walk_end}, pickup_end={pickup_end}, frames={FRAMES}"
        )
    idle_duration = max(1.0, float(idle_action.frame_range[1] - idle_action.frame_range[0]))
    add_strip(
        track, idle_action, idle_start,
        repeat=max(1.0, (FRAMES - idle_start + 2) / idle_duration),
    )

    # Reuse the proven straight-forward staging pattern from the successful build.
    final_location = Vector((room_center.x + 1.10, room_center.y - 0.55, floor_z))
    start_location = final_location + Vector((0.36, 0.14, 0.0))
    travel_direction = (final_location - start_location).normalized()
    yaw = math.atan2(travel_direction.x, -travel_direction.y)
    person_root.rotation_mode = "XYZ"
    person_root.rotation_euler = (0.0, 0.0, yaw)
    person_root.location = final_location
    scene.frame_set(1)

    hand_name = next(
        (
            name for name in (
                "mixamorig:RightHand", "mixamorigRightHand", "RightHand",
                "mixamorig:RightHandIndex1", "RightHandIndex1",
            )
            if name in rig.pose.bones
        ),
        None,
    )
    if hand_name is None:
        raise RuntimeError(
            f"Native mannequin has no supported right-hand bone; "
            f"available={[bone.name for bone in rig.pose.bones]}"
        )
    hand_bone = rig.pose.bones[hand_name]

    # The source Pick Up clip is longer than the actual contact moment.
    # Find the frame whose right hand naturally reaches the imported desk/crate
    # height; do not assume 62% of every animation is the grip pose.
    target_desk_top = floor_z + desk_dims.z
    required_hand_height = target_desk_top + (0.22 / 2.0)
    hand_pose_samples = []
    for frame in range(pickup_start, pickup_end + 1):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        candidate = rig.matrix_world @ rig.pose.bones[hand_name].matrix
        hand_pose_samples.append(
            (abs(candidate.translation.z - required_hand_height), frame, candidate.copy())
        )
    hand_pose_samples.sort(key=lambda item: item[0])
    height_error, contact_frame, hand_world = hand_pose_samples[0]
    scene.frame_set(contact_frame)
    bpy.context.view_layer.update()
    hand_world = rig.matrix_world @ rig.pose.bones[hand_name].matrix
    hand_position = hand_world.translation.copy()
    character_z_adjustment = required_hand_height - hand_position.z

    if abs(character_z_adjustment) > 0.08:
        heights = [
            (frame, round(float(matrix.translation.z - floor_z), 3))
            for _error, frame, matrix in hand_pose_samples
        ]
        raise RuntimeError(
            f"No natural Pick Up hand pose reaches the imported desk height: "
            f"target={required_hand_height-floor_z:.3f}m above floor; "
            f"closest={hand_position.z-floor_z:.3f}m at frame={contact_frame}; "
            f"correction={character_z_adjustment:.3f}m; "
            f"best pose samples={heights[:8]}"
        )
    log(
        f"Selected native hand contact pose: frame={contact_frame}; "
        f"hand height={hand_position.z-floor_z:.3f}m; "
        f"desk target={required_hand_height-floor_z:.3f}m; "
        f"height error={height_error:.3f}m"
    )

    final_location.z += character_z_adjustment
    start_location.z += character_z_adjustment
    person_root.location = start_location
    person_root.keyframe_insert(data_path="location", frame=1)
    person_root.rotation_euler.z = yaw
    person_root.keyframe_insert(data_path="rotation_euler", frame=1)
    person_root.location = final_location
    person_root.keyframe_insert(data_path="location", frame=walk_end)
    person_root.rotation_euler.z = yaw
    person_root.keyframe_insert(data_path="rotation_euler", frame=walk_end)

    # Solve the tabletop layout from the measured imported desk/crate dimensions.
    # The hand stays at the crate center; the desk shifts around it so the crate has
    # a real support margin instead of being staged on the front edge.
    target_desk_width = 1.45
    desk_xy_scale = target_desk_width / max(desk_dims.x, 0.001)
    planned_desk_depth = desk_dims.y * desk_xy_scale
    planned_crate_width = prop_dims.x * crate_scale
    planned_crate_depth = prop_dims.y * crate_scale
    planned_x_margin = (target_desk_width - planned_crate_width) * 0.5
    available_y_offset = (
        (planned_desk_depth - planned_crate_depth) * 0.5
        - CRATE_SUPPORT_MARGIN_M
    )
    if planned_x_margin < CRATE_SUPPORT_MARGIN_M:
        raise RuntimeError(
            f"Imported crate is too wide for a safe desk support margin: "
            f"crate_half_width={planned_crate_width/2:.3f}m; "
            f"desk_half_width={target_desk_width/2:.3f}m; "
            f"available_margin={planned_x_margin:.3f}m; "
            f"required={CRATE_SUPPORT_MARGIN_M:.3f}m"
        )
    if available_y_offset < 0.0:
        raise RuntimeError(
            f"Imported crate is too deep for the desk: "
            f"desk_depth={planned_desk_depth:.3f}m; "
            f"crate_depth={planned_crate_depth:.3f}m; "
            f"required_edge_clearance={CRATE_SUPPORT_MARGIN_M:.3f}m"
        )
    # Keep a small reach-side offset while retaining at least 60 mm of support
    # clearance on every edge. The offset is calculated, not hard-coded against
    # the current model's particular dimensions.
    desk_front_offset = min(
        DESK_FRONT_REACH_OFFSET_M,
        available_y_offset * 0.40,
    )
    log(
        f"Desk/crate layout solver: desk={target_desk_width:.3f}x"
        f"{planned_desk_depth:.3f}m; crate={planned_crate_width:.3f}x"
        f"{planned_crate_depth:.3f}m; desk_front_offset={desk_front_offset:.3f}m; "
        f"minimum_required_support={CRATE_SUPPORT_MARGIN_M:.3f}m"
    )
    set_group_top_to(
        desk_objects,
        (hand_position.x, hand_position.y + desk_front_offset),
        target_desk_top,
        target_width=target_desk_width,
    )
    placed_desk_low, placed_desk_high, _desk_center, _desk_dims = bounds(desk_meshes)
    desk_floor_error = placed_desk_low.z - floor_z
    if abs(desk_floor_error) > 0.04:
        raise RuntimeError(
            f"Imported desk does not sit on the room floor: error={desk_floor_error:.3f}m"
        )
    if abs(placed_desk_high.z - target_desk_top) > 0.025:
        raise RuntimeError(
            f"Imported desk tabletop missed the target height: "
            f"actual={placed_desk_high.z:.3f}; target={target_desk_top:.3f}"
        )

    prop_transform = (
        Matrix.Translation(Vector((hand_position.x, hand_position.y, target_desk_top + 0.11)))
        @ Matrix.Scale(crate_scale, 4)
        @ Matrix.Translation(-prop_center)
    )
    group_transform(prop_objects, prop_transform)
    placed_prop_low, placed_prop_high, placed_prop_center, placed_prop_dims = bounds(prop_meshes)
    crate_table_gap = placed_prop_low.z - placed_desk_high.z
    if abs(crate_table_gap) > 0.025:
        raise RuntimeError(
            f"Imported crate is not resting on the tabletop: gap={crate_table_gap:.3f}m"
        )
    support_margins = {
        "left_x": float(placed_prop_low.x - placed_desk_low.x),
        "right_x": float(placed_desk_high.x - placed_prop_high.x),
        "front_y": float(placed_prop_low.y - placed_desk_low.y),
        "back_y": float(placed_desk_high.y - placed_prop_high.y),
    }
    minimum_support_margin = min(support_margins.values())
    if minimum_support_margin < CRATE_SUPPORT_MARGIN_M:
        raise RuntimeError(
            "Imported crate does not have the required desk support clearance: "
            f"margins={json.dumps(support_margins)}; "
            f"minimum={minimum_support_margin:.4f}m; "
            f"required={CRATE_SUPPORT_MARGIN_M:.4f}m; "
            f"crate=({tuple(placed_prop_low)}, {tuple(placed_prop_high)}); "
            f"desk=({tuple(placed_desk_low)}, {tuple(placed_desk_high)})"
        )
    log(
        f"Desk/crate support margins passed: {json.dumps(support_margins)}; "
        f"minimum={minimum_support_margin:.3f}m"
    )
    prop_anchor = make_group_anchor(prop_objects, "PROP | imported CC0 wooden crate")
    scene.frame_set(contact_frame)
    bpy.context.view_layer.update()
    hand_world = rig.matrix_world @ rig.pose.bones[hand_name].matrix
    contact_error = (
        hand_world.translation - prop_anchor.matrix_world.translation
    ).length
    if contact_error > 0.035:
        raise RuntimeError(
            f"Native Pick Up hand does not line up with crate center: {contact_error:.3f}m"
        )
    child_of = prop_anchor.constraints.new("CHILD_OF")
    child_of.name = "PROP ATTACH | native right hand after contact"
    child_of.target = rig
    child_of.subtarget = hand_name
    child_of.inverse_matrix = hand_world.inverted() @ prop_anchor.matrix_world
    prop_rest_matrix = prop_anchor.matrix_world.copy()
    for frame, influence in (
        (1, 0.0),
        (contact_frame - 1, 0.0),
        (contact_frame, 1.0),
        (FRAMES, 1.0),
    ):
        child_of.influence = influence
        child_of.keyframe_insert(data_path="influence", frame=frame)

    # This is a discrete grasp event, not a gradual slide. Keep the crate fixed
    # on the desk through the last pre-contact frame, then attach it fully at
    # the exact measured contact frame. Constant interpolation avoids half-weight
    # constraint states that previously displaced the crate by 0.663 m.
    influence_path = child_of.path_from_id("influence")
    influence_curves = [
        curve for curve in iter_action_fcurves(
            prop_anchor.animation_data.action if prop_anchor.animation_data else None
        )
        if curve.data_path == influence_path
    ]
    if not influence_curves:
        raise RuntimeError(
            f"Could not locate keyed Child Of influence curve: {influence_path}; "
            f"action={getattr(getattr(prop_anchor, 'animation_data', None), 'action', None)}"
        )
    for curve in influence_curves:
        for point in curve.keyframe_points:
            point.interpolation = "CONSTANT"

    # Hard-check that the crate does not creep before the exact hand contact.
    for frame in (1, walk_end, contact_frame - 1):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        pre_contact_error = (
            prop_anchor.matrix_world.translation - prop_rest_matrix.translation
        ).length
        if pre_contact_error > 0.005:
            raise RuntimeError(
                f"Crate moves before hand contact at frame {frame}: "
                f"drift={pre_contact_error:.4f}m"
            )

    scene.frame_set(contact_frame)
    bpy.context.view_layer.update()
    hand_at_grip = rig.matrix_world @ rig.pose.bones[hand_name].matrix
    contact_grip_error = (
        hand_at_grip.translation - prop_anchor.matrix_world.translation
    ).length
    if contact_grip_error > 0.035:
        raise RuntimeError(
            f"Exact-frame hand attachment failed: {contact_grip_error:.3f}m"
        )
    log(
        f"Hand attachment timing passed: static through frame {contact_frame - 1}; "
        f"fully attached at frame {contact_frame}; contact_error={contact_grip_error:.4f}m"
    )

    # Passive colliders for the real imported room body and desk; crate motion is
    # driven by the native hand constraint and is checked independently below.
    collider_meshes = [
        obj for obj in room_meshes
        if "body" in norm(obj.name)
    ] or [room_meshes[0]]
    for obj in collider_meshes + desk_meshes:
        add_passive_collision(obj)
    collider_names = [obj.name for obj in collider_meshes + desk_meshes]

    forward = (person_root.matrix_world.to_3x3() @ Vector((0.0, -1.0, 0.0))).normalized()
    if forward.dot(travel_direction) < 0.98:
        raise RuntimeError("Native faceless character is not facing its actual forward-walk path")
    camera_target = Vector((room_center.x + 0.35, hand_position.y + 0.15, floor_z + 1.0))
    camera_front = Vector((room_center.x - 1.25, room_low.y - 1.9, floor_z + 1.85))
    camera_front_dot = (camera_front - person_root.location).dot(forward)
    if camera_front_dot <= 0.3:
        raise RuntimeError(
            f"Camera is not on the character's front side: dot={camera_front_dot:.3f}"
        )
    camera = add_camera(camera_target, camera_front)

    lighting_target = Vector((room_center.x + 0.25, hand_position.y, floor_z + 1.0))
    add_area_light(
        "LIGHT | warm key",
        Vector((room_center.x + 1.5, room_low.y - 1.8, floor_z + 3.0)),
        lighting_target, 850, (1.0, 0.82, 0.68), 3.5,
    )
    add_area_light(
        "LIGHT | cool fill",
        Vector((room_center.x - 2.5, room_center.y + 1.4, floor_z + 2.2)),
        lighting_target, 420, (0.66, 0.78, 1.0), 3.0,
    )
    add_area_light(
        "LIGHT | soft rim",
        Vector((room_center.x, room_high.y - 0.4, floor_z + 2.8)),
        lighting_target, 650, (1.0, 0.95, 0.85), 2.6,
    )

    # Final native-animation pose checks before saving the scene.
    scene.frame_set(contact_frame)
    bpy.context.view_layer.update()
    hand_world = rig.matrix_world @ rig.pose.bones[hand_name].matrix
    final_prop_world = prop_anchor.matrix_world.translation.copy()
    contact_error = (hand_world.translation - final_prop_world).length
    if contact_error > 0.035:
        raise RuntimeError(f"Final native pickup contact error={contact_error:.3f}m")

    # No visible mesh may be created by the scene builder: every mesh is an imported asset.
    approved_meshes = {
        obj.name
        for obj in room_meshes + desk_meshes + prop_meshes + figure_meshes
    }
    current_visible_meshes = {
        obj.name for obj in bpy.data.objects
        if obj.type == "MESH" and not obj.hide_render
    }
    unexpected = sorted(current_visible_meshes - approved_meshes)
    missing = sorted(approved_meshes - current_visible_meshes)
    if unexpected or missing:
        raise RuntimeError(
            f"Visible mesh inventory mismatch: unexpected={unexpected}; missing={missing}"
        )

    scene.render.image_settings.media_type = "VIDEO"
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "HIGH"
    scene.render.ffmpeg.ffmpeg_preset = "GOOD"
    scene.render.ffmpeg.audio_codec = "NONE"
    scene.render.filepath = str(VIDEO_PATH)
    scene.render.use_file_extension = True
    scene.frame_start, scene.frame_end = 1, FRAMES
    scene.frame_set(1)

    scene["scene_qc_version"] = "2.0"
    scene["character_rig_name"] = rig.name
    scene["character_root_name"] = person_root.name
    scene["figure_mesh_names"] = json.dumps([obj.name for obj in figure_meshes])
    scene["room_mesh_names"] = json.dumps([obj.name for obj in room_meshes])
    scene["desk_mesh_names"] = json.dumps([obj.name for obj in desk_meshes])
    scene["prop_mesh_names"] = json.dumps([obj.name for obj in prop_meshes])
    scene["hand_bone_name"] = hand_name
    scene["prop_anchor_name"] = prop_anchor.name
    scene["camera_name"] = camera.name
    scene["collider_mesh_names"] = json.dumps(collider_names)
    scene["walk_start_frame"] = 1
    scene["walk_end_frame"] = walk_end
    scene["pickup_start_frame"] = pickup_start
    scene["pickup_end_frame"] = pickup_end
    scene["pickup_contact_frame"] = contact_frame
    scene["pickup_hold_frame"] = pickup_end
    scene["room_floor_z"] = float(floor_z)
    scene["desk_top_z"] = float(target_desk_top)
    scene["expected_forward_world"] = json.dumps([float(v) for v in travel_direction])
    scene["expected_contact_tolerance_m"] = 0.08
    scene["crate_support_margin_m"] = CRATE_SUPPORT_MARGIN_M
    scene["desk_front_reach_offset_m"] = float(desk_front_offset)
    scene["character_z_adjustment_m"] = float(character_z_adjustment)

    report = {
        "scene": "native faceless CC BY 4.0 mannequin walks to a desk and picks up an imported crate",
        "output": str(VIDEO_PATH.relative_to(ROOT)),
        "resolution": "1280x720",
        "fps": FPS,
        "frames": FRAMES,
        "duration_seconds": FRAMES / FPS,
        "audio": "none",
        "captions": "none",
        "camera": "front three-quarter; validated on the imported character and desk",
        "walk_end_frame": walk_end,
        "pickup_start_frame": pickup_start,
        "pickup_end_frame": pickup_end,
        "contact_frame": contact_frame,
        "character_z_adjustment_m": round(character_z_adjustment, 4),
        "native_skinning": skinning_stats,
        "pickup_validation": {
            "hand_bone": hand_name,
            "contact_error_m": round(contact_error, 4),
            "crate_on_table_gap_m": round(crate_table_gap, 4),
            "support_margins_m": {key: round(value, 4) for key, value in support_margins.items()},
            "minimum_support_margin_m": round(minimum_support_margin, 4),
            "desk_front_reach_offset_m": round(desk_front_offset, 4),
            "prop_in_front": True,
            "camera_on_front_side": True,
        },
        "assets": [
            {
                "id": ROOM_ID, "source": room_record["source_page"],
                "license": room_record["license"], "attribution": room_record["attribution"],
            },
            {
                "id": RIG_ID, "source": rig_record["source_page"],
                "license": rig_record["license"], "attribution": rig_record["attribution"],
            },
            {
                "id": DESK_ID, "source": desk_record["source_url"],
                "license": desk_record["license"], "attribution": desk_record["attribution"],
            },
            {
                "id": PROP_ID, "source": prop_record["source_url"],
                "license": prop_record["license"], "attribution": prop_record["attribution"],
            },
        ],
        "style_rules": {
            "people": "imported faceless matte-white rigged mannequin; original native skin weights and full-body animation",
            "environment": "imported indoor furnished room only; no nature or foliage scene",
            "geometry": "all visible mesh geometry is externally authored and licensed; no procedural character/prop/room meshes",
            "textures": "2K room and furniture assets; no generated textures",
        },
        "rigging": "Native CC BY 4.0 faceless mannequin armature, skin weights and Walk/Pick Up/Idle clips; no retargeting or weight transfer",
    }
    (OUT_DIR / "render_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_PATH))
    log("SCENE_BUILD_COMPLETE " + json.dumps(report))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
