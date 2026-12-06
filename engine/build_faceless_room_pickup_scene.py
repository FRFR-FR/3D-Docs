#!/usr/bin/env python3
"""Separate 5-second faceless interior pickup test.

All visible room, furniture, prop and character geometry is imported from licensed external
assets. This script only assembles those imports, skins an imported clothed figure to an
imported humanoid skeleton, uses imported animation clips, positions the imported object,
and configures the camera/lights/render. It creates no mesh, primitive, texture or model.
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
FIGURE_ID = "innerscene_abstract_white_man"
RIG_ID = "fern_casual_human"
DESK_ID = "metal_office_desk"
PROP_ID = "wooden_crate_01"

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

def create_rig_from_imported_clothed_figure(rig_path: Path, figure_path: Path) -> tuple[bpy.types.Object, list, str]:
    # Import a licensed 65-bone humanoid skeleton and its animation clips.
    rig_objects = import_glb(rig_path)
    armatures = [obj for obj in rig_objects if obj.type == "ARMATURE"]
    if not armatures:
        raise RuntimeError("The imported animation mannequin GLB contains no armature")
    rig = armatures[0]
    log(f"Imported 65-bone animation source: {rig_path.name}; armature={rig.name}")

    # Retain the already-skinned source mesh temporarily as a vertex-weight donor.
    # It is not the final visible character; its face must never appear in the render.
    donor_meshes = [obj for obj in rig_objects if obj.type == "MESH"]
    if len(donor_meshes) != 1:
        raise RuntimeError(
            f"Expected exactly one skinned donor mesh, found {[obj.name for obj in donor_meshes]}"
        )
    donor_mesh = donor_meshes[0]
    if not donor_mesh.vertex_groups:
        raise RuntimeError("Imported donor mesh has no native vertex-group weights")
    donor_mesh.hide_render = True
    original_world = rig.matrix_world.copy()
    if rig.parent is not None:
        rig.parent = None
        rig.matrix_world = original_world
    rig.location = (0.0, 0.0, 0.0)
    rig.rotation_mode = "QUATERNION"
    rig.scale = (1.0, 1.0, 1.0)
    bpy.context.view_layer.update()

    # Retain the GLB import's original orientation, then apply a world-space
    # correction so the source's authored +Z forward axis points along scene -Y.
    source_forward = (rig.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
    if source_forward.length < 0.5:
        raise RuntimeError("Could not determine the imported rig's authored forward axis")
    world_delta = source_forward.rotation_difference(Vector((0.0, -1.0, 0.0)))
    rig.rotation_quaternion = world_delta @ rig.rotation_quaternion
    bpy.context.view_layer.update()
    aligned_forward = (rig.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
    alignment_dot = aligned_forward.dot(Vector((0.0, -1.0, 0.0)))
    if alignment_dot < 0.999:
        raise RuntimeError(
            f"Imported rig forward-axis alignment failed: dot={alignment_dot:.5f}; "
            f"world forward={tuple(aligned_forward)}"
        )
    log(f"Aligned imported rig forward axis to scene -Y; alignment dot={alignment_dot:.5f}")
    rig.data.pose_position = "REST"
    bpy.context.view_layer.update()

    # Import the actual featureless, clothed CC0 architectural figure.
    figure_objects = import_glb(figure_path)
    figure_meshes = mesh_objects(figure_objects)
    if not figure_meshes:
        raise RuntimeError("The imported white clothed figure contains no mesh")
    low, high, center, dims = bounds(figure_meshes)
    if dims.z < 1.2 or dims.z > 2.2:
        raise RuntimeError(f"Unexpected imported figure height: {dims.z:.3f} m")
    height_scale = 1.79 / dims.z

    # Normalize the imported figure to the skeleton's real-world scale and sole-at-zero origin.
    transform = (
        Matrix.Translation(Vector((-center.x * height_scale, -center.y * height_scale, -low.z * height_scale)))
        @ Matrix.Scale(height_scale, 4)
    )
    group_transform(figure_objects, transform)
    bpy.context.view_layer.update()

    # Transfer native weights from the imported skinned donor onto the
    # separate faceless white figure. The donor is a temporary source only.
    source_low, source_high, source_center, source_dims = bounds([donor_mesh])
    target_low, target_high, target_center, target_dims = bounds(figure_meshes)
    if min(source_dims) <= 0.001 or min(target_dims) <= 0.001:
        raise RuntimeError(
            f"Invalid source/target figure dimensions: "
            f"source={tuple(source_dims)}, target={tuple(target_dims)}"
        )
    axis_scale = Vector((
        target_dims.x / source_dims.x,
        target_dims.y / source_dims.y,
        target_dims.z / source_dims.z,
    ))
    if min(axis_scale) < 0.25 or max(axis_scale) > 4.0:
        raise RuntimeError(
            f"Source and faceless target proportions differ too much for skin transfer: "
            f"{tuple(round(v, 4) for v in axis_scale)}"
        )

    source_to_target = (
        Matrix.Translation(target_center)
        @ Matrix.Diagonal((axis_scale.x, axis_scale.y, axis_scale.z, 1.0))
        @ Matrix.Translation(-source_center)
    )
    donor_proxy = donor_mesh.copy()
    donor_proxy.data = donor_mesh.data.copy()
    donor_proxy.name = "TEMP | skinned donor weights only"
    for modifier in list(donor_proxy.modifiers):
        donor_proxy.modifiers.remove(modifier)
    donor_proxy.parent = None
    scene.collection.objects.link(donor_proxy)
    donor_proxy.matrix_world = source_to_target @ donor_mesh.matrix_world.copy()
    donor_proxy.hide_render = True
    donor_proxy.hide_viewport = True

    log(
        f"Weight transfer alignment: source={tuple(round(v, 4) for v in source_dims)}; "
        f"target={tuple(round(v, 4) for v in target_dims)}; "
        f"axis scale={tuple(round(v, 4) for v in axis_scale)}"
    )
    deform_bone_names = {bone.name for bone in rig.data.bones if bone.use_deform}
    if len(deform_bone_names) < 40:
        raise RuntimeError(f"Imported source rig has too few deform bones: {len(deform_bone_names)}")

    skinning_stats = []
    skinning_failures = []
    aggregate_used_bones = set()
    for obj in figure_meshes:
        for old_group in list(obj.vertex_groups):
            obj.vertex_groups.remove(old_group)
        for bone_name in sorted(deform_bone_names):
            obj.vertex_groups.new(name=bone_name)

        transfer = obj.modifiers.new(
            name="DATA TRANSFER | native humanoid vertex weights",
            type="DATA_TRANSFER",
        )
        transfer.object = donor_proxy
        transfer.use_vert_data = True
        transfer.data_types_verts = {"VGROUP_WEIGHTS"}
        transfer.layers_vgroup_select_src = "ALL"
        transfer.layers_vgroup_select_dst = "NAME"
        transfer.vert_mapping = "POLYINTERP_NEAREST"
        transfer.mix_mode = "REPLACE"
        transfer.mix_factor = 1.0
        if hasattr(transfer, "use_object_transform"):
            transfer.use_object_transform = True

        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        try:
            bpy.ops.object.modifier_apply(modifier=transfer.name)
        except Exception as exc:
            raise RuntimeError(
                f"Could not transfer native skin weights to {obj.name}: {exc}"
            ) from exc

        group_by_index = {
            index: group
            for index, group in enumerate(obj.vertex_groups)
            if group.name in deform_bone_names
        }
        weighted_vertices = 0
        unweighted_vertices = 0
        used_groups = set()
        for vertex in obj.data.vertices:
            weights = [
                (assignment.group, float(assignment.weight))
                for assignment in vertex.groups
                if assignment.group in group_by_index and assignment.weight > 0.00001
            ]
            total = sum(weight for _index, weight in weights)
            if total <= 0.00001:
                unweighted_vertices += 1
                continue
            weighted_vertices += 1
            for group_index, weight in weights:
                normalized_weight = weight / total
                group_by_index[group_index].add(
                    [vertex.index], normalized_weight, "REPLACE"
                )
                if normalized_weight > 0.001:
                    used_groups.add(group_by_index[group_index].name)

        vertex_count = len(obj.data.vertices)
        coverage = weighted_vertices / max(1, vertex_count)
        unweighted_ratio = unweighted_vertices / max(1, vertex_count)
        if coverage < 0.985:
            skinning_failures.append(
                f"{obj.name}: transferred weights cover only {coverage:.2%} of vertices"
            )
        if unweighted_ratio > 0.03:
            skinning_failures.append(
                f"{obj.name}: {unweighted_ratio:.2%} of vertices received no deform weights"
            )
        if not used_groups:
            skinning_failures.append(f"{obj.name}: no deform bones received transferred weights")

        aggregate_used_bones.update(used_groups)
        skinning_stats.append({
            "mesh": obj.name,
            "vertices": vertex_count,
            "weighted_fraction": round(coverage, 5),
            "normalized_fraction": round(coverage, 5),
            "used_bone_groups": len(used_groups),
        })
        log(
            f"Transferred skin QA {obj.name}: {coverage:.2%} weighted; "
            f"{len(used_groups)} deform bone groups"
        )

        world_matrix = obj.matrix_world.copy()
        obj.parent = rig
        obj.matrix_world = world_matrix
        armature_modifier = obj.modifiers.new(
            name="ARMATURE | imported 55-bone humanoid",
            type="ARMATURE",
        )
        armature_modifier.object = rig
        armature_modifier.use_vertex_groups = True

    if len(aggregate_used_bones) < 12:
        skinning_failures.append(
            f"only {len(aggregate_used_bones)} deform bones received transferred weights"
        )
    if skinning_failures:
        raise RuntimeError(
            "Faceless figure skin-weight transfer QA failed:\\n- "
            + "\\n- ".join(skinning_failures)
        )

    bpy.data.objects.remove(donor_proxy, do_unlink=True)
    bpy.data.objects.remove(donor_mesh, do_unlink=True)
    log(
        f"Transferred native weights to faceless figure; "
        f"deform bones used={len(aggregate_used_bones)}"
    )

    # Preserve the neutral white architectural-figure materials; do not create new textures.
    for obj in figure_meshes:
        for material in obj.data.materials:
            if material is None:
                continue
            material.diffuse_color = (0.96, 0.97, 0.99, 1.0)
            if material.use_nodes:
                principled = next((n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                if principled:
                    base = principled.inputs.get("Base Color")
                    if base:
                        base.default_value = (0.96, 0.97, 0.99, 1.0)
                    rough = principled.inputs.get("Roughness")
                    if rough:
                        rough.default_value = 0.82

    rig.data.pose_position = "POSE"
    log(f"Imported faceless clothing mesh: {[obj.name for obj in figure_meshes]}; height={1.79:.2f} m; native weights transferred and verified")
    return rig, figure_objects, "white"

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
    data.lens = 48
    data.sensor_width = 36
    data.dof.use_dof = True
    data.dof.aperture_fstop = 5.6
    camera = bpy.data.objects.new("CAMERA | front three-quarter documentary", data)
    bpy.context.scene.collection.objects.link(camera)
    camera.location = camera_front
    camera.rotation_euler = (camera_target - camera.location).to_track_quat("-Z", "Y").to_euler()
    data.dof.focus_distance = (camera_target - camera.location).length
    bpy.context.scene.camera = camera
    return camera

def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    records = load_registry()
    room_record, room_path = verify_asset(records, ROOM_ID, {"CC0 1.0"})
    figure_record, figure_path = verify_asset(records, FIGURE_ID, {"CC0 1.0"})
    rig_record, rig_path = verify_asset(records, RIG_ID, {"CC0 1.0"})
    desk_record, desk_path = verify_asset(records, DESK_ID, {"CC0 1.0"})
    prop_record, prop_path = verify_asset(records, PROP_ID, {"CC0 1.0"})

    if bpy.app.version < (5, 3, 0):
        raise RuntimeError(f"Blender 5.3.0+ required, got {bpy.app.version_string}")

    clear_scene()
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = True
    scene.cycles.preview_samples = 8
    scene.render.use_persistent_data = True
    scene.render.resolution_x, scene.render.resolution_y = 1280, 720
    scene.render.resolution_percentage = 100
    scene.render.fps = FPS
    scene.frame_start, scene.frame_end = 1, FRAMES
    scene.view_settings.view_transform = "AgX"
    scene.render.film_transparent = False
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.25
    scene.render.threads_mode = "FIXED"
    scene.render.threads = max(1, min(4, __import__("os").cpu_count() or 2))
    scene.render.use_stamp = False
    scene.world.color = (0.045, 0.05, 0.06)

    # Import the complete 2K furnished room as the environment. No forest/nature background.
    room_objects = import_glb(room_path)
    room_meshes = mesh_objects(room_objects)
    if not room_meshes:
        raise RuntimeError("The imported hotel-room asset contains no room geometry")
    for obj in room_meshes:
        if any(token in norm(obj.name) for token in ("plant", "monstera", "succulent", "tree", "foliage")):
            obj.hide_render = True
    room_low, room_high, room_center, room_dims = bounds(room_meshes)
    floor_z = room_low.z
    if room_dims.z < 2.0 or room_dims.x < 2.5 or room_dims.y < 2.5:
        raise RuntimeError(f"Unexpected room asset bounds: {tuple(round(v, 3) for v in room_dims)}")
    log(f"Imported room: {room_record['attribution']}; bounds={tuple(round(v, 3) for v in room_dims)}; meshes={len(room_meshes)}")

    # Import an existing desk as an additional piece of furniture inside the imported room.
    desk_objects = import_blend_objects(desk_path)
    desk_meshes = mesh_objects(desk_objects)
    if not desk_meshes:
        raise RuntimeError("The licensed desk asset contains no mesh geometry")
    desk_low, desk_high, desk_center, desk_dims = bounds(desk_meshes)
    desk_size = (round(desk_dims.x, 3), round(desk_dims.y, 3), round(desk_dims.z, 3))
    log(f"Imported 2K Poly Haven desk: {desk_record['attribution']}; dimensions={desk_size}")

    # Import a separate licensed small prop, not a procedural substitute.
    prop_objects = import_blend_objects(prop_path)
    prop_meshes = mesh_objects(prop_objects)
    if not prop_meshes:
        raise RuntimeError("The licensed wooden crate asset contains no mesh geometry")
    prop_low, prop_high, prop_center, prop_dims = bounds(prop_meshes)
    crate_scale = 0.22 / max(prop_dims.z, 0.001)

    # Retarget the imported 65-bone motion source to a separate, faceless clothed CC0 figure.
    rig, figure_objects, role_color = create_rig_from_imported_clothed_figure(rig_path, figure_path)

    # Work in room-local world coordinates; place the figure well inside the room, facing the open front.
    rig.location = (room_center.x, room_center.y + 0.35, floor_z)
    bpy.context.view_layer.update()

    # Use the imported character's native Walk/Idle clips. The pickup reach itself is
    # driven by IK on the imported skeleton; no character geometry or animation mesh is generated.
    walk_action = find_action("Walk")
    idle_action = find_action("Idle")
    animation = rig.animation_data_create()
    for old_track in list(animation.nla_tracks):
        animation.nla_tracks.remove(old_track)
    animation.action = None
    track = animation.nla_tracks.new()
    track.name = "DOCUMENTARY PERFORMANCE | walk, IK reach, grasp, lift, idle"
    walk_strip = add_strip(track, walk_action, 1, repeat=1.0, scale=0.88)
    walk_end = int(math.ceil(walk_strip.frame_end))
    if walk_end >= FRAMES - 24:
        raise RuntimeError(f"Imported Walk action is too long for the 5-second pickup timeline: {walk_end}")
    idle_start = walk_end + 1
    idle_duration = max(1.0, float(idle_action.frame_range[1] - idle_action.frame_range[0]))
    add_strip(track, idle_action, idle_start, repeat=max(1.0, (FRAMES - idle_start + 2) / idle_duration))

    final_location = Vector((room_center.x, room_center.y + 0.35, floor_z))
    start_location = final_location + Vector((0.0, 0.72, 0.0))
    rig.location = start_location
    rig.keyframe_insert(data_path="location", frame=1)
    rig.location = final_location
    rig.keyframe_insert(data_path="location", frame=walk_end)
    # Preserve the source-forward alignment established when the imported rig was loaded.
    # Do not reset rotation_euler here: this armature is intentionally in quaternion mode.
    if rig.rotation_mode != "QUATERNION":
        raise RuntimeError(f"Imported rig lost quaternion orientation mode: {rig.rotation_mode}")
    rig.keyframe_insert(data_path="rotation_quaternion", frame=1)
    rig.keyframe_insert(data_path="rotation_quaternion", frame=walk_end)

    # Build a real hand-to-prop reach using an IK target on the imported humanoid rig.
    scene.frame_set(walk_end)
    bpy.context.view_layer.update()
    hand_name = next((name for name in ("mixamorig:RightHand", "mixamorig:LeftHand") if name in rig.pose.bones), None)
    if hand_name is None:
        raise RuntimeError("Imported humanoid rig has no usable hand bone")
    hand = rig.pose.bones[hand_name]
    hand_start = rig.matrix_world @ Vector(hand.tail)
    forward = (rig.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
    hip = rig.pose.bones.get("mixamorig:Hips")
    if hip is None:
        raise RuntimeError("Imported humanoid rig has no Mixamo hips bone")
    hip_position = (rig.matrix_world @ hip.matrix).translation
    target_position = hand_start + forward * 0.42 + Vector((0.0, 0.0, -0.24))
    target_position.z = max(floor_z + 0.78, min(floor_z + 1.00, target_position.z))

    # The imported desk must sit on the floor without being lifted through it.
    # Keep the hand/grip centre 11cm above the tabletop, matching the imported
    # crate's 22cm normalized height.
    minimum_table_top = floor_z + desk_dims.z + 0.02
    target_desk_top = max(target_position.z - 0.11, minimum_table_top)
    if target_desk_top > floor_z + 1.10:
        raise RuntimeError(
            f"Imported desk is too tall for a natural pickup position: "
            f"required top={target_desk_top-floor_z:.3f}m above floor"
        )
    target_position.z = target_desk_top + 0.11
    forward_reach = (target_position - hip_position).dot(forward)
    if forward_reach < 0.18:
        raise RuntimeError(f"IK pickup target is not in front of the character: {forward_reach:.3f} m")

    hand_target = bpy.data.objects.new("IK TARGET | imported right hand pickup grip", None)
    scene.collection.objects.link(hand_target)
    hand_target.empty_display_type = "SPHERE"
    hand_target.empty_display_size = 0.045
    hand_target.location = hand_start

    pole_target = bpy.data.objects.new("IK POLE | imported right elbow", None)
    scene.collection.objects.link(pole_target)
    pole_target.empty_display_type = "CIRCLE"
    pole_target.empty_display_size = 0.12
    pole_target.location = (rig.location.x + 0.52, rig.location.y + 0.12, floor_z + 0.95)

    ik = hand.constraints.new("IK")
    ik.name = "QUALITY GATE | hand reaches actual crate grip"
    ik.target = hand_target
    ik.pole_target = pole_target
    ik.chain_count = 3
    ik.use_tail = True
    ik.use_stretch = False
    ik.influence = 0.0
    ik.keyframe_insert(data_path="influence", frame=walk_end)
    ik.influence = 1.0
    ik.keyframe_insert(data_path="influence", frame=walk_end + 4)

    contact_frame = min(FRAMES - 24, walk_end + 32)
    lift_frame = min(FRAMES - 10, contact_frame + 14)
    hold_frame = min(FRAMES, lift_frame + 8)
    target_keys = (
        (walk_end, hand_start),
        (walk_end + 4, hand_start),
        (contact_frame, target_position),
        (contact_frame + 2, target_position),
        (lift_frame, target_position + Vector((0.0, 0.0, 0.32))),
        (hold_frame, target_position + Vector((0.0, 0.0, 0.32))),
        (FRAMES, target_position + Vector((0.0, 0.0, 0.32))),
    )
    for frame, position in target_keys:
        hand_target.location = position
        hand_target.keyframe_insert(data_path="location", frame=frame)
    if hand_target.animation_data and hand_target.animation_data.action:
        changed = set_action_interpolation(hand_target.animation_data.action, data_paths=("location",))
        log(f"Pickup target interpolation: adjusted {changed} keyframe points")

    scene.frame_set(contact_frame)
    bpy.context.view_layer.update()
    hand_world = rig.matrix_world @ Vector(hand.tail)
    hand_position = hand_target.matrix_world.translation.copy()
    contact_error = (hand_world - hand_position).length
    if contact_error > 0.16:
        raise RuntimeError(f"IK hand failed to reach pickup target: {contact_error:.3f} m")
    log(f"IK pickup contact frame={contact_frame}; hand={hand_name}; forward reach={forward_reach:.3f} m; contact error={contact_error:.3f} m")

    # The planned tabletop height was constrained against the imported desk's
    # actual vertical dimension before hand-target keyframes were authored.
    measured_desk_top = hand_position.z - 0.11
    if abs(measured_desk_top - target_desk_top) > 0.025:
        raise RuntimeError(
            f"Hand target and planned desk height diverged: "
            f"planned={target_desk_top-floor_z:.3f}m; measured={measured_desk_top-floor_z:.3f}m"
        )
    if not floor_z + 0.55 <= target_desk_top <= floor_z + 1.10:
        raise RuntimeError(f"Rejected unrealistic desk height: {target_desk_top - floor_z:.3f} m above floor")
    set_group_top_to(
        desk_objects,
        (hand_position.x, hand_position.y + 0.20),
        target_desk_top,
        target_width=1.45
    )
    placed_desk_low, placed_desk_high, _desk_c, _desk_d = bounds(desk_meshes)
    if placed_desk_low.z < floor_z - 0.04 or placed_desk_low.z > floor_z + 0.08:
        raise RuntimeError(
            f"Imported desk does not stand on the room floor: "
            f"bottom={placed_desk_low.z-floor_z:.3f}m relative to floor"
        )
    if abs(placed_desk_high.z - target_desk_top) > 0.02:
        raise RuntimeError(
            f"Imported desk tabletop missed planned height: "
            f"actual={placed_desk_high.z-floor_z:.3f}m; planned={target_desk_top-floor_z:.3f}m"
        )

    # Scale and place the imported crate so its base sits on the table and its center meets the hand.
    prop_transform = (
        Matrix.Translation(hand_position)
        @ Matrix.Scale(crate_scale, 4)
        @ Matrix.Translation(-prop_center)
    )
    group_transform(prop_objects, prop_transform)
    placed_prop_low, placed_prop_high, _prop_c, placed_prop_dims = bounds(prop_meshes)
    group_transform(prop_objects, Matrix.Translation(Vector((0.0, 0.0, target_desk_top - placed_prop_low.z))))
    # Explicit center placement avoids a drifting prop origin if the source model origin is not central.
    _plow, _phigh, _pc, _pd = bounds(prop_meshes)
    prop_low2, prop_high2, prop_center2, _prop_dims2 = bounds(prop_meshes)
    desired_prop_center = Vector((hand_position.x, hand_position.y, target_desk_top + 0.11))
    group_transform(prop_objects, Matrix.Translation(desired_prop_center - prop_center2))
    prop_anchor = make_group_anchor(prop_objects, "PROP | imported CC0 wooden crate")

    # Re-evaluate the hand at the exact attach frame and align the object center to its palm.
    scene.frame_set(contact_frame)
    bpy.context.view_layer.update()
    hand_world = rig.matrix_world @ Vector(hand.tail)
    # Keep the crate on the desk until the IK target reaches it; do not offset it to the wrist.
    bpy.context.view_layer.update()

    # Key the object on the imported tabletop before the reach, then attach it to the hand on contact.
    prop_anchor.keyframe_insert(data_path="location", frame=1)
    prop_anchor.keyframe_insert(data_path="location", frame=contact_frame - 2)
    attach = prop_anchor.constraints.new("COPY_LOCATION")
    attach.name = "PROP ATTACH | zero-offset follow of IK hand target"
    attach.target = hand_target
    attach.use_offset = False
    attach.owner_space = "WORLD"
    attach.target_space = "WORLD"
    attach.influence = 0.0
    attach.keyframe_insert(data_path="influence", frame=contact_frame)
    attach.influence = 1.0
    attach.keyframe_insert(data_path="influence", frame=contact_frame + 1)
    # Keep the crate fully stationary through the exact hand-contact frame.
    if prop_anchor.animation_data and prop_anchor.animation_data.action:
        for curve in iter_action_fcurves(prop_anchor.animation_data.action):
            if curve.data_path.endswith(".influence"):
                for point in curve.keyframe_points:
                    point.interpolation = "CONSTANT"

    # The camera is on the character's front side, not behind the figure.
    camera_target = Vector((room_center.x, hand_position.y + 0.2, floor_z + 1.0))
    camera_front = Vector((room_center.x + 2.4, room_low.y - 2.4, floor_z + 2.0))
    forward = (rig.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
    camera_front_dot = (camera_front - rig.location).dot(forward)
    if camera_front_dot <= 0.3:
        raise RuntimeError(f"Camera is not on the character's front side (front dot={camera_front_dot:.3f})")
    camera = add_camera(camera_target, camera_front)

    # Lighting is authored; all visible scene geometry is still imported from the licensed assets.
    target = Vector((room_center.x, hand_position.y, floor_z + 1.0))
    add_area_light("LIGHT | warm key", Vector((room_center.x + 1.5, room_low.y - 1.8, floor_z + 3.0)), target, 850, (1.0, 0.82, 0.68), 3.5)
    add_area_light("LIGHT | cool fill", Vector((room_center.x - 2.5, room_center.y + 1.4, floor_z + 2.2)), target, 420, (0.66, 0.78, 1.0), 3.0)
    add_area_light("LIGHT | soft rim", Vector((room_center.x, room_high.y - 0.4, floor_z + 2.8)), target, 650, (1.0, 0.95, 0.85), 2.6)

    # Final validation: the pickup point is in front, the camera sees the front, and no extra mesh exists.
    scene.frame_set(contact_frame)
    bpy.context.view_layer.update()
    final_hand_world = rig.matrix_world @ Vector(hand.tail)
    final_hip_world = rig.matrix_world @ rig.pose.bones["mixamorig:Hips"].matrix
    final_forward = (rig.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
    final_reach = (final_hand_world - final_hip_world.translation).dot(final_forward)
    final_prop_world = prop_anchor.matrix_world.translation.copy()
    contact_error = (final_hand_world - final_prop_world).length
    if final_reach < 0.18:
        raise RuntimeError(f"Final pickup hand ended behind the actor: {final_reach:.3f} m")
    if contact_error > 0.18:
        raise RuntimeError(f"Final pickup object misses the hand by {contact_error:.3f} m")
    if (final_prop_world - rig.location).dot(final_forward) <= 0.15:
        raise RuntimeError("Pickup prop is not in front of the character")

    # Do not create any new mesh objects. The only meshes must be imported room/desk/prop/figure meshes.
    imported_mesh_names = {obj.name for obj in room_meshes + desk_meshes + prop_meshes + mesh_objects(figure_objects)}
    current_mesh_names = {obj.name for obj in bpy.data.objects if obj.type == "MESH"}
    unexpected = current_mesh_names - imported_mesh_names
    if unexpected:
        raise RuntimeError(f"Unexpected non-imported mesh objects detected: {sorted(unexpected)}")

    # QA stills are rendered by the independent validator after reopening this saved project.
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

    scene["scene_qc_version"] = "1.0"
    scene["character_rig_name"] = rig.name
    scene["figure_mesh_names"] = json.dumps([obj.name for obj in mesh_objects(figure_objects)])
    scene["room_mesh_names"] = json.dumps([obj.name for obj in room_meshes])
    scene["desk_mesh_names"] = json.dumps([obj.name for obj in desk_meshes])
    scene["prop_mesh_names"] = json.dumps([obj.name for obj in prop_meshes])
    scene["hand_bone_name"] = hand_name
    scene["hand_target_name"] = hand_target.name
    scene["prop_anchor_name"] = prop_anchor.name
    scene["camera_name"] = camera.name
    scene["walk_start_frame"] = 1
    scene["walk_end_frame"] = walk_end
    scene["pickup_contact_frame"] = contact_frame
    scene["pickup_lift_frame"] = lift_frame
    scene["pickup_hold_frame"] = hold_frame
    scene["room_floor_z"] = float(floor_z)
    scene["desk_top_z"] = float(target_desk_top)
    scene["expected_forward_world"] = json.dumps([float(v) for v in forward])
    scene["expected_contact_tolerance_m"] = 0.16
    scene["skinning_stats"] = json.dumps(skinning_stats)

    report = {
        "scene": "faceless white clothed figure walks to a furnished interior desk and picks up an imported crate",
        "output": str(VIDEO_PATH.relative_to(ROOT)),
        "resolution": "1280x720",
        "fps": FPS,
        "frames": FRAMES,
        "duration_seconds": FRAMES / FPS,
        "audio": "none",
        "captions": "none",
        "camera": "front three-quarter; validated in front of character",
        "walk_end_frame": walk_end,
        "lift_frame": lift_frame,
        "hold_frame": hold_frame,
        "skinning": skinning_stats,
        "pickup_validation": {
            "contact_frame": contact_frame,
            "hand_bone": hand_name,
            "forward_reach_m": round(final_reach, 4),
            "contact_error_m": round(contact_error, 4),
            "prop_in_front": True,
            "camera_on_front_side": True
        },
        "assets": [
            {"id": ROOM_ID, "source": room_record["source_page"], "license": room_record["license"], "attribution": room_record["attribution"], "description": room_record["description"]},
            {"id": FIGURE_ID, "source": figure_record["source_page"], "license": figure_record["license"], "attribution": figure_record["attribution"], "description": figure_record["description"]},
            {"id": RIG_ID, "source": rig_record["source_page"], "license": rig_record["license"], "attribution": rig_record["attribution"], "description": rig_record.get("description", "")},
            {"id": DESK_ID, "source": desk_record["source_url"], "license": desk_record["license"], "attribution": desk_record["attribution"]},
            {"id": PROP_ID, "source": prop_record["source_url"], "license": prop_record["license"], "attribution": prop_record["attribution"]}
        ],
        "style_rules": {
            "people": "faceless matte-white figure in imported basic T-shirt, jeans and trainers; future roles can use white/red/blue material variants",
            "environment": "indoor furnished 3D room only; no nature or foliage scene",
            "geometry": "all visible mesh geometry comes from imported licensed assets; no procedural or generated meshes",
            "textures": "2K source room/furniture assets; no generated textures"
        },
        "rigging": "Imported mannequin skeleton and motion clips applied to the imported clothed CC0 figure using automatic skin weights; no character mesh generated."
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
