#!/usr/bin/env python3
"""Independent hard-gate audit and QA-frame render for the faceless interior pickup scene."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "faceless_interior_pickup_test"
VIDEO_PATH = OUT / "faceless_interior_pickup_test_720p.mp4"
REPORT_PATH = OUT / "faceless_room_qa_report.json"
REGISTRY = ROOT / "assets" / "asset_registry.json"
REQUIRED_ASSETS = {
    "grab3d_hotel_room_2k",
    "innerscene_abstract_white_man",
    "fern_casual_human",
    "metal_office_desk",
    "wooden_crate_01",
}

def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def get_object(name: str):
    obj = bpy.data.objects.get(str(name))
    if obj is None:
        raise RuntimeError(f"QA object is missing: {name}")
    return obj

def named_objects(raw: str):
    return [get_object(name) for name in json.loads(str(raw))]

def mesh_bounds(objects, evaluated: bool = False):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points = []
    for obj in objects:
        if obj.type != "MESH":
            continue
        if evaluated:
            eval_obj = obj.evaluated_get(depsgraph)
            mesh = eval_obj.to_mesh()
            try:
                points.extend(eval_obj.matrix_world @ vertex.co for vertex in mesh.vertices)
            finally:
                eval_obj.to_mesh_clear()
        else:
            points.extend(obj.matrix_world @ Vector(corner) for corner in obj.bound_box)
    if not points:
        raise RuntimeError("QA could not measure any mesh vertices")
    low = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
    high = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
    return low, high

def record(checks, name, passed, detail, metrics=None):
    item = {"name": name, "passed": bool(passed), "detail": str(detail)}
    if metrics is not None:
        item["metrics"] = metrics
    checks.append(item)
    print(f"[{'PASS' if passed else 'FAIL'}] {name}: {detail}", flush=True)
    if not passed:
        raise RuntimeError(f"FACELESS ROOM QUALITY GATE FAILED — {name}: {detail}")

def world_hand_tail(armature, bone_name: str) -> Vector:
    bone = armature.pose.bones.get(bone_name)
    if bone is None:
        raise RuntimeError(f"Missing imported hand pose bone: {bone_name}")
    return armature.matrix_world @ Vector(bone.tail)

def main():
    scene = bpy.context.scene
    checks = []
    metrics = {}

    if tuple(bpy.app.version) < (5, 3, 0):
        raise RuntimeError(f"Blender 5.3.0+ required, got {bpy.app.version_string}")

    record(
        checks, "delivery_format",
        scene.frame_start == 1 and scene.frame_end == 120 and scene.render.fps == 24
        and scene.render.resolution_x == 1280 and scene.render.resolution_y == 720
        and scene.render.resolution_percentage == 100,
        f"frames={scene.frame_start}-{scene.frame_end}; fps={scene.render.fps}; "
        f"size={scene.render.resolution_x}x{scene.render.resolution_y}"
    )
    record(checks, "silent_output", scene.render.ffmpeg.audio_codec == "NONE",
           "MP4 audio codec is disabled")

    registry_data = json.loads(REGISTRY.read_text(encoding="utf-8"))
    registry_records = {item["id"]: item for item in registry_data.get("assets", [])}
    missing = sorted(REQUIRED_ASSETS - set(registry_records))
    if missing:
        raise RuntimeError(f"Asset registry is missing required IDs: {missing}")
    checked_assets = []
    for asset_id in sorted(REQUIRED_ASSETS):
        entry = registry_records[asset_id]
        if entry.get("license") != "CC0 1.0":
            raise RuntimeError(f"Unapproved license for {asset_id}: {entry.get('license')}")
        for key in ("local_path", "source_url", "creator", "attribution", "sha256"):
            if not entry.get(key):
                raise RuntimeError(f"Asset {asset_id} is missing provenance field {key}")
        path = (ROOT / entry["local_path"]).resolve()
        if not path.is_file():
            raise RuntimeError(f"Asset file missing for {asset_id}: {path}")
        digest = sha256(path)
        if digest.lower() != str(entry["sha256"]).lower():
            raise RuntimeError(f"Asset checksum mismatch for {asset_id}: {digest}")
        checked_assets.append({"id": asset_id, "bytes": path.stat().st_size, "sha256": digest})
    record(checks, "licensed_asset_provenance", True,
           f"{len(checked_assets)} CC0 assets exist and match registered SHA-256 hashes",
           {"assets": checked_assets})

    room = named_objects(scene["room_mesh_names"])
    figure = named_objects(scene["figure_mesh_names"])
    desk = named_objects(scene["desk_mesh_names"])
    prop = named_objects(scene["prop_mesh_names"])
    armature = get_object(scene["character_rig_name"])
    hand_target = get_object(scene["hand_target_name"])
    prop_anchor = get_object(scene["prop_anchor_name"])
    camera = get_object(scene["camera_name"])
    hand_name = str(scene["hand_bone_name"])
    if armature.type != "ARMATURE" or camera.type != "CAMERA":
        raise RuntimeError("Character rig or camera has the wrong object type")
    if not all(items and all(obj.type == "MESH" for obj in items) for items in (room, figure, desk, prop)):
        raise RuntimeError("A required imported mesh group is empty or contains a non-mesh")
    record(checks, "imported_scene_assets", True,
           f"room={len(room)} meshes; faceless figure={len(figure)}; desk={len(desk)}; prop={len(prop)}")

    if armature.animation_data is None or not armature.animation_data.nla_tracks:
        raise RuntimeError("Imported character has no NLA performance tracks")
    strip_actions = [
        strip.action.name
        for track in armature.animation_data.nla_tracks
        for strip in track.strips
        if getattr(strip, "action", None) is not None
    ]
    if not any("walk" in name.casefold() for name in strip_actions):
        raise RuntimeError(f"Imported Walk animation is not assigned to the armature: {strip_actions}")
    if not any("idle" in name.casefold() for name in strip_actions):
        raise RuntimeError(f"Imported Idle animation is not assigned to the armature: {strip_actions}")
    record(checks, "native_animation_clips", True, f"NLA actions assigned: {strip_actions}")

    deform_bone_names = {bone.name for bone in armature.data.bones if bone.use_deform}
    skin_details = []
    skin_failures = []
    aggregate_used_bones = set()
    for obj in figure:
        modifiers = [
            mod for mod in obj.modifiers
            if mod.type == "ARMATURE" and mod.object == armature and mod.use_vertex_groups
        ]
        if not modifiers:
            skin_failures.append(f"{obj.name}: missing vertex-group armature modifier")
        if not obj.data.vertices:
            skin_failures.append(f"{obj.name}: mesh has no vertices")
            continue

        weighted = 0
        normalized = 0
        used_groups = set()
        for vertex in obj.data.vertices:
            bone_weights = []
            for assignment in vertex.groups:
                if assignment.weight <= 0.001 or assignment.group >= len(obj.vertex_groups):
                    continue
                group_name = obj.vertex_groups[assignment.group].name
                if group_name in deform_bone_names:
                    used_groups.add(group_name)
                    bone_weights.append(assignment.weight)
            total = sum(bone_weights)
            if total > 0.001:
                weighted += 1
            if 0.90 <= total <= 1.10:
                normalized += 1

        coverage = weighted / len(obj.data.vertices)
        normalization = normalized / len(obj.data.vertices)
        if coverage < 0.985:
            skin_failures.append(f"{obj.name}: {coverage:.2%} of vertices have no deform-bone weight")
        if normalization < 0.97:
            skin_failures.append(f"{obj.name}: only {normalization:.2%} of vertices have normalized weights")
        if not used_groups:
            skin_failures.append(f"{obj.name}: no deform bones actually influence the mesh")
        aggregate_used_bones.update(used_groups)
        skin_details.append({
            "mesh": obj.name,
            "weighted_fraction": round(coverage, 5),
            "normalized_fraction": round(normalization, 5),
            "used_bone_groups": len(used_groups),
        })

    if len(aggregate_used_bones) < 12:
        skin_failures.append(
            f"only {len(aggregate_used_bones)} deform bones influence the complete figure"
        )
    if skin_failures:
        raise RuntimeError("Skin-weight audit failed:\\n- " + "\\n- ".join(skin_failures))
    record(checks, "skin_weight_coverage", True,
           f"all {len(figure)} imported clothing meshes have normalized weights; "
           f"{len(aggregate_used_bones)} deform bones influence the complete figure",
           {"meshes": skin_details, "aggregate_used_bones": sorted(aggregate_used_bones)})

    walk_start = int(scene["walk_start_frame"])
    walk_end = int(scene["walk_end_frame"])
    contact = int(scene["pickup_contact_frame"])
    lift = int(scene["pickup_lift_frame"])
    hold = int(scene["pickup_hold_frame"])
    floor_z = float(scene["room_floor_z"])
    tolerance = float(scene["expected_contact_tolerance_m"])
    if not (walk_start == 1 and walk_start < walk_end < contact < lift < hold <= scene.frame_end):
        raise RuntimeError(
            f"Invalid action timing: walk={walk_start}-{walk_end}, contact={contact}, lift={lift}, hold={hold}"
        )
    record(checks, "performance_timing", True,
           f"walk ends {walk_end}; contact {contact}; lift {lift}; hold {hold}")

    expected_forward = Vector(json.loads(str(scene["expected_forward_world"]))).normalized()
    path_positions = []
    heading_dots = []
    for frame in (walk_start, (walk_start + walk_end) // 2, walk_end):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        position = armature.matrix_world.translation.copy()
        forward = (armature.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
        path_positions.append(position)
        heading_dots.append(float(forward.dot(expected_forward)))
    deltas = [path_positions[i + 1] - path_positions[i] for i in range(2)]
    progress = [delta.dot(expected_forward) for delta in deltas]
    total_travel = (path_positions[-1] - path_positions[0]).dot(expected_forward)
    cross_track = max(
        (path_positions[i] - path_positions[0]
         - expected_forward * (path_positions[i] - path_positions[0]).dot(expected_forward)).length
        for i in range(1, len(path_positions))
    )
    if total_travel < 0.55 or total_travel > 0.95 or min(progress) < -0.01:
        raise RuntimeError(f"Character does not complete a clean forward walk: travel={total_travel:.3f}m, segments={progress}")
    if cross_track > 0.02 or min(heading_dots) < 0.97:
        raise RuntimeError(f"Character path/heading is not straight: cross-track={cross_track:.3f}m, heading={heading_dots}")
    record(checks, "straight_forward_walk", True,
           f"forward travel={total_travel:.3f}m; cross-track={cross_track:.3f}m; min heading dot={min(heading_dots):.3f}",
           {"travel_m": round(total_travel, 4), "cross_track_m": round(cross_track, 4),
            "heading_dots": [round(v, 4) for v in heading_dots]})

    room_low, room_high = mesh_bounds(room)
    desk_low, desk_high = mesh_bounds(desk)
    prop_low, prop_high = mesh_bounds(prop)
    if not (floor_z - 0.03 <= desk_low.z <= floor_z + 0.25):
        raise RuntimeError(f"Desk does not sit plausibly on the room floor: desk bottom={desk_low.z:.3f}, floor={floor_z:.3f}")
    if abs(desk_high.z - float(scene["desk_top_z"])) > 0.035:
        raise RuntimeError("Desk was moved after its validated target height was calculated")
    crate_gap = prop_low.z - desk_high.z
    prop_center = (prop_low + prop_high) * 0.5
    if abs(crate_gap) > 0.035:
        raise RuntimeError(f"Crate is not resting on the desktop: bottom-to-top gap={crate_gap:.3f}m")
    support_margin = 0.015
    if (prop_low.x < desk_low.x + support_margin or prop_high.x > desk_high.x - support_margin
            or prop_low.y < desk_low.y + support_margin or prop_high.y > desk_high.y - support_margin):
        raise RuntimeError(
            "Crate overhangs the supporting desk surface: "
            f"crate=({tuple(prop_low)}, {tuple(prop_high)}); "
            f"desk=({tuple(desk_low)}, {tuple(desk_high)})"
        )
    if (desk_low.x < room_low.x + 0.15 or desk_high.x > room_high.x - 0.15
            or desk_low.y < room_low.y + 0.15 or desk_high.y > room_high.y - 0.15):
        raise RuntimeError("Desk extends outside the imported room's usable bounds")
    if (prop_low.x < room_low.x + 0.15 or prop_high.x > room_high.x - 0.15
            or prop_low.y < room_low.y + 0.15 or prop_high.y > room_high.y - 0.15):
        raise RuntimeError("Crate extends outside the imported room's bounds")
    record(checks, "desk_and_prop_placement", True,
           f"desk bottom={desk_low.z:.3f}m; crate rests on desktop with {crate_gap:.3f}m gap",
           {"desk_bottom_z": round(desk_low.z, 4), "desk_top_z": round(desk_high.z, 4),
            "crate_bottom_z": round(prop_low.z, 4), "crate_top_z": round(prop_high.z, 4)})

    stationary = []
    stationary_frames = (walk_start, walk_end, contact - 2, contact - 1, contact, contact + 1)
    for frame in stationary_frames:
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        stationary.append(prop_anchor.matrix_world.translation.copy())
    drift = max((point - stationary[0]).length for point in stationary)
    if drift > 0.005:
        raise RuntimeError(
            f"Crate moves before/at initial contact: drift={drift:.4f}m; "
            f"frames={stationary_frames}"
        )
    record(checks, "crate_stationary_through_contact", True,
           f"crate root drift={drift:.4f}m through frames={stationary_frames}")

    scene.frame_set(contact)
    bpy.context.view_layer.update()
    hand_gap = (world_hand_tail(armature, hand_name) - hand_target.matrix_world.translation).length
    prop_target_gap = (prop_anchor.matrix_world.translation - hand_target.matrix_world.translation).length
    if hand_gap > tolerance or prop_target_gap > 0.025:
        raise RuntimeError(
            f"Contact alignment failed: hand-to-target={hand_gap:.3f}m; prop-to-target={prop_target_gap:.3f}m"
        )
    record(checks, "actual_hand_contact", True,
           f"hand-to-target={hand_gap:.3f}m; prop-to-target={prop_target_gap:.3f}m",
           {"hand_gap_m": round(hand_gap, 4), "prop_gap_m": round(prop_target_gap, 4)})

    follow = []
    for frame in (contact + 2, lift, hold, min(scene.frame_end, hold + 8)):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        hand_error = (world_hand_tail(armature, hand_name) - hand_target.matrix_world.translation).length
        prop_error = (prop_anchor.matrix_world.translation - hand_target.matrix_world.translation).length
        follow.append({"frame": frame, "hand_gap_m": round(hand_error, 4), "prop_gap_m": round(prop_error, 4)})
    if max(item["hand_gap_m"] for item in follow) > tolerance:
        raise RuntimeError(f"Hand loses the prop during the lift: {follow}")
    if max(item["prop_gap_m"] for item in follow) > 0.025:
        raise RuntimeError(f"Prop does not follow the hand target: {follow}")
    scene.frame_set(lift)
    bpy.context.view_layer.update()
    lift_delta = (prop_anchor.matrix_world.translation - stationary[0]).z
    if lift_delta < 0.25 or lift_delta > 0.40:
        raise RuntimeError(f"Prop lift is outside the planned 0.32m range: {lift_delta:.3f}m")
    record(checks, "continuous_hand_to_prop_follow", True,
           f"lift={lift_delta:.3f}m; maximum follow gaps: {follow}",
           {"lift_m": round(lift_delta, 4), "samples": follow})

    ground_samples = []
    for frame in (walk_start, (walk_start + walk_end) // 2, walk_end, contact):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        low, high = mesh_bounds(figure, evaluated=True)
        if low.z < floor_z - 0.07:
            raise RuntimeError(f"Character penetrates the room floor at frame {frame}: {low.z-floor_z:.3f}m")
        if low.z > floor_z + 0.25:
            raise RuntimeError(f"Character floats above the floor at frame {frame}: {low.z-floor_z:.3f}m")
        ground_samples.append({"frame": frame, "minimum_z": round(low.z, 4)})
    record(checks, "character_ground_contact", True,
           "evaluated character mesh remains within 0.07m penetration / 0.25m float tolerance",
           {"samples": ground_samples})

    camera = scene.camera
    if camera is None or camera.name != str(scene["camera_name"]):
        raise RuntimeError("Saved scene camera is missing or unexpected")
    projection_samples = []
    for frame in (contact, lift):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        in_frame = 0
        total = 0
        depsgraph = bpy.context.evaluated_depsgraph_get()
        for obj in figure + prop:
            if obj.hide_render:
                continue
            eval_obj = obj.evaluated_get(depsgraph)
            eval_mesh = eval_obj.to_mesh()
            try:
                stride = max(1, len(eval_mesh.vertices) // 1200)
                for index in range(0, len(eval_mesh.vertices), stride):
                    world = eval_obj.matrix_world @ eval_mesh.vertices[index].co
                    projected = world_to_camera_view(scene, camera, world)
                    total += 1
                    if projected.z > 0 and 0.015 <= projected.x <= 0.985 and 0.015 <= projected.y <= 0.985:
                        in_frame += 1
            finally:
                eval_obj.to_mesh_clear()
        ratio = in_frame / max(1, total)
        projection_samples.append({"frame": frame, "in_frame_fraction": round(ratio, 4)})
        if ratio < 0.90:
            raise RuntimeError(f"Character/prop is clipped at frame {frame}: {ratio:.1%} corners in frame")
    record(checks, "camera_composition", True,
           f"character and prop bounds remain in frame at contact and lift: {projection_samples}",
           {"samples": projection_samples})

    approved = {obj.name for obj in room + figure + desk + prop}
    unexpected = sorted(
        obj.name for obj in bpy.data.objects
        if obj.type == "MESH" and not obj.hide_render and obj.name not in approved
    )
    if unexpected:
        raise RuntimeError(f"Found unapproved/generated render meshes: {unexpected}")
    record(checks, "imported_geometry_only", True,
           f"all {len(approved)} visible meshes belong to the five licensed imported assets")

    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    qa_frames = sorted(set((walk_start, walk_end, contact - 2, contact, lift, scene.frame_end)))
    qa_files = []
    for frame in qa_frames:
        scene.frame_set(frame)
        scene.render.filepath = str(OUT / f"qa_frame_{frame:03d}.png")
        bpy.ops.render.render(write_still=True)
        path = OUT / f"qa_frame_{frame:03d}.png"
        if not path.is_file() or path.stat().st_size < 10_000:
            raise RuntimeError(f"QA frame missing or unexpectedly small: {path}")
        qa_files.append({"path": path.name, "bytes": path.stat().st_size})
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.audio_codec = "NONE"
    scene.render.filepath = str(VIDEO_PATH)
    scene.render.use_file_extension = True
    scene.frame_start, scene.frame_end = 1, 120
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "faceless_interior_pickup_test.blend"))

    report = {
        "status": "passed",
        "validator_version": "1.0",
        "blender_version": bpy.app.version_string,
        "resolution": [scene.render.resolution_x, scene.render.resolution_y],
        "fps": scene.render.fps,
        "frames": scene.frame_end,
        "checks": checks,
        "metrics": metrics,
        "qa_frames": qa_files,
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("[FACELESS ROOM QA] PASS", flush=True)
    print(json.dumps(report, indent=2), flush=True)

if __name__ == "__main__":
    main()
