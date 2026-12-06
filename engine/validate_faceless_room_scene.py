#!/usr/bin/env python3
"""Independent hard-gate QA for the native faceless mannequin room pickup."""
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
    "grab3d_hotel_room_2k": "CC0 1.0",
    "fern_mannequin_man": "CC BY 4.0",
    "metal_office_desk": "CC0 1.0",
    "wooden_crate_01": "CC0 1.0",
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
            matrix_world = eval_obj.matrix_world
        else:
            mesh = obj.data
            matrix_world = obj.matrix_world
        try:
            used = {index for polygon in mesh.polygons for index in polygon.vertices}
            if not used:
                used = set(range(len(mesh.vertices)))
            points.extend(matrix_world @ mesh.vertices[index].co for index in used)
        finally:
            if evaluated:
                eval_obj.to_mesh_clear()
    if not points:
        raise RuntimeError("QA could not measure any imported mesh geometry")
    low = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
    high = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
    return low, high

def corners(low, high):
    return [
        Vector((x, y, z))
        for x in (low.x, high.x)
        for y in (low.y, high.y)
        for z in (low.z, high.z)
    ]

def record(checks, name, passed, detail, metrics=None):
    item = {"name": name, "passed": bool(passed), "detail": str(detail)}
    if metrics is not None:
        item["metrics"] = metrics
    checks.append(item)
    print(f"[{'PASS' if passed else 'FAIL'}] {name}: {detail}", flush=True)
    if not passed:
        raise RuntimeError(f"FACELESS ROOM QUALITY GATE FAILED — {name}: {detail}")

def hand_matrix(armature, bone_name: str):
    bone = armature.pose.bones.get(bone_name)
    if bone is None:
        raise RuntimeError(f"Native hand bone is missing: {bone_name}")
    return armature.matrix_world @ bone.matrix

def matrix_position_error(a, b):
    return (a.translation - b.translation).length

def main():
    scene = bpy.context.scene
    checks = []

    if tuple(bpy.app.version) < (5, 2, 5):
        raise RuntimeError(f"Blender 5.2.5+ required, got {bpy.app.version_string}")

    record(
        checks, "delivery_format",
        scene.frame_start == 1 and scene.frame_end == 120 and scene.render.fps == 24
        and scene.render.resolution_x == 1280 and scene.render.resolution_y == 720
        and scene.render.resolution_percentage == 100
        and scene.render.engine == "CYCLES" and scene.cycles.use_denoising,
        f"frames={scene.frame_start}-{scene.frame_end}; fps={scene.render.fps}; "
        f"resolution={scene.render.resolution_x}x{scene.render.resolution_y}; "
        f"engine={scene.render.engine}; samples={scene.cycles.samples}"
    )
    record(
        checks, "silent_video_configuration",
        scene.render.ffmpeg.audio_codec == "NONE",
        "FFmpeg audio codec is disabled"
    )

    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    assets = {item["id"]: item for item in registry.get("assets", [])}
    checked_assets = []
    for asset_id, required_license in REQUIRED_ASSETS.items():
        if asset_id not in assets:
            raise RuntimeError(f"Required asset registry entry is missing: {asset_id}")
        item = assets[asset_id]
        if item.get("license") != required_license:
            raise RuntimeError(
                f"License mismatch for {asset_id}: {item.get('license')} != {required_license}"
            )
        for field in ("local_path", "source_url", "creator", "attribution", "sha256"):
            if not item.get(field):
                raise RuntimeError(f"{asset_id} is missing provenance field {field}")
        path = (ROOT / item["local_path"]).resolve()
        if not path.is_file():
            raise RuntimeError(f"Imported asset file is missing: {asset_id} -> {path}")
        digest = sha256(path)
        if digest.lower() != str(item["sha256"]).lower():
            raise RuntimeError(f"SHA-256 mismatch for {asset_id}: {digest}")
        checked_assets.append({
            "id": asset_id,
            "license": required_license,
            "bytes": path.stat().st_size,
            "sha256": digest,
        })
    record(
        checks, "licensed_imported_asset_provenance", True,
        f"{len(checked_assets)} required assets exist, have approved licenses and match SHA-256",
        {"assets": checked_assets}
    )

    room = named_objects(scene["room_mesh_names"])
    figure = named_objects(scene["figure_mesh_names"])
    desk = named_objects(scene["desk_mesh_names"])
    prop = named_objects(scene["prop_mesh_names"])
    root = get_object(scene["character_root_name"])
    armature = get_object(scene["character_rig_name"])
    prop_anchor = get_object(scene["prop_anchor_name"])
    camera = get_object(scene["camera_name"])
    hand_name = str(scene["hand_bone_name"])
    colliders = named_objects(scene["collider_mesh_names"])

    if armature.type != "ARMATURE" or root.type not in {"ARMATURE", "EMPTY"}:
        raise RuntimeError("Native character root or armature has the wrong Blender object type")
    if camera.type != "CAMERA":
        raise RuntimeError("Saved scene camera has the wrong Blender object type")
    if not all(group and all(obj.type == "MESH" for obj in group)
               for group in (room, figure, desk, prop)):
        raise RuntimeError("A required imported mesh group is empty or contains a non-mesh")

    record(
        checks, "imported_scene_inventory", True,
        f"room={len(room)} meshes; native faceless character={len(figure)}; "
        f"desk={len(desk)}; crate={len(prop)}"
    )

    if len(armature.data.bones) < 50:
        raise RuntimeError(f"Native mannequin is not a full humanoid rig: {len(armature.data.bones)} bones")
    unskinned = []
    for obj in figure:
        linked = [
            mod for mod in obj.modifiers
            if mod.type == "ARMATURE" and mod.object == armature
        ]
        if not linked or not obj.vertex_groups:
            unskinned.append(obj.name)
    if unskinned:
        raise RuntimeError(f"Native mannequin contains unskinned visible meshes: {unskinned}")

    if armature.animation_data is None or not armature.animation_data.nla_tracks:
        raise RuntimeError("Native mannequin has no NLA animation tracks")
    action_names = [
        strip.action.name
        for track in armature.animation_data.nla_tracks
        for strip in track.strips
        if getattr(strip, "action", None) is not None
    ]
    required_clips = ("walk", "pick up", "idle")
    missing_clips = [
        clip for clip in required_clips
        if not any(clip in name.casefold() for name in action_names)
    ]
    if missing_clips:
        raise RuntimeError(f"Native NLA track is missing clips {missing_clips}: {action_names}")
    record(
        checks, "native_rig_and_animation",
        True,
        f"{len(armature.data.bones)} imported bones; {len(figure)} native skinned meshes; "
        f"native actions={action_names}"
    )

    walk_start = int(scene["walk_start_frame"])
    walk_end = int(scene["walk_end_frame"])
    pickup_start = int(scene["pickup_start_frame"])
    pickup_end = int(scene["pickup_end_frame"])
    contact = int(scene["pickup_contact_frame"])
    floor_z = float(scene["room_floor_z"])
    desk_top_z = float(scene["desk_top_z"])
    tolerance = float(scene["expected_contact_tolerance_m"])
    if not (
        walk_start == 1 and walk_start < walk_end < pickup_start < contact
        < pickup_end <= scene.frame_end
    ):
        raise RuntimeError(
            f"Invalid native action timing: walk={walk_start}-{walk_end}; "
            f"pickup={pickup_start}-{pickup_end}; contact={contact}"
        )
    record(
        checks, "native_performance_timing", True,
        f"Walk {walk_start}-{walk_end}; Pick Up {pickup_start}-{pickup_end}; "
        f"contact={contact}; Idle follows the pickup"
    )

    expected_forward = Vector(json.loads(str(scene["expected_forward_world"]))).normalized()
    path_positions = []
    heading_dots = []
    path_frames = (walk_start, (walk_start + walk_end) // 2, walk_end)
    for frame in path_frames:
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        path_positions.append(root.matrix_world.translation.copy())
        forward = (root.matrix_world.to_3x3() @ Vector((0.0, -1.0, 0.0))).normalized()
        heading_dots.append(float(forward.dot(expected_forward)))
    deltas = [path_positions[i + 1] - path_positions[i] for i in range(2)]
    progress = [delta.dot(expected_forward) for delta in deltas]
    travel = (path_positions[-1] - path_positions[0]).dot(expected_forward)
    cross_track = max(
        (point - path_positions[0]
         - expected_forward * (point - path_positions[0]).dot(expected_forward)).length
        for point in path_positions[1:]
    )
    if travel < 0.30 or travel > 0.50 or min(progress) < -0.01:
        raise RuntimeError(f"Character's walk path is not a clean forward movement: {travel:.3f}m")
    if cross_track > 0.02 or min(heading_dots) < 0.98:
        raise RuntimeError(
            f"Character path or heading is not straight: cross-track={cross_track:.3f}m; "
            f"heading={heading_dots}"
        )
    record(
        checks, "straight_forward_walk", True,
        f"travel={travel:.3f}m; cross-track={cross_track:.3f}m; "
        f"minimum heading dot={min(heading_dots):.3f}",
        {"travel_m": round(travel, 4), "cross_track_m": round(cross_track, 4),
         "heading_dots": [round(value, 4) for value in heading_dots]}
    )

    room_low, room_high = mesh_bounds(room)
    desk_low, desk_high = mesh_bounds(desk)
    prop_low, prop_high = mesh_bounds(prop)
    if abs(desk_low.z - floor_z) > 0.05:
        raise RuntimeError(
            f"Imported desk does not contact the room floor: {desk_low.z-floor_z:.3f}m"
        )
    if abs(desk_high.z - desk_top_z) > 0.025:
        raise RuntimeError("Desk tabletop differs from the height used for pickup placement")
    crate_gap = prop_low.z - desk_high.z
    if abs(crate_gap) > 0.025:
        raise RuntimeError(f"Crate is not resting on the tabletop: gap={crate_gap:.3f}m")
    support_margin = float(scene["crate_support_margin_m"])
    support_margins = {
        "left_x": float(prop_low.x - desk_low.x),
        "right_x": float(desk_high.x - prop_high.x),
        "front_y": float(prop_low.y - desk_low.y),
        "back_y": float(desk_high.y - prop_high.y),
    }
    minimum_support_margin = min(support_margins.values())
    if minimum_support_margin < support_margin - 0.002:
        raise RuntimeError(
            "Crate support clearance is below the required minimum: "
            f"margins={json.dumps(support_margins)}; "
            f"minimum={minimum_support_margin:.4f}m; "
            f"required={support_margin:.4f}m"
        )
    if (
        desk_low.x < room_low.x + 0.05 or desk_high.x > room_high.x - 0.05
        or desk_low.y < room_low.y + 0.05 or desk_high.y > room_high.y - 0.05
    ):
        raise RuntimeError("Imported desk extends outside the usable room bounds")
    record(
        checks, "desk_crate_support_and_placement", True,
        f"desk bottom={desk_low.z:.3f}m; tabletop={desk_high.z:.3f}m; "
        f"crate/table gap={crate_gap:.3f}m; "
        f"minimum support margin={minimum_support_margin:.3f}m; "
        f"edge margins={json.dumps(support_margins)}"
    )

    collider_failures = [
        obj.name for obj in colliders
        if obj.rigid_body is None or obj.rigid_body.type != "PASSIVE"
    ]
    if collider_failures:
        raise RuntimeError(f"Static scene colliders are missing or not passive: {collider_failures}")
    record(
        checks, "imported_room_and_desk_colliders", True,
        f"{len(colliders)} imported room/desk meshes have passive mesh colliders"
    )

    # The object must remain on the desktop until the native Pick Up clip reaches contact.
    static_samples = []
    for frame in (walk_start, walk_end, contact - 2):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        static_samples.append(prop_anchor.matrix_world.translation.copy())
    pre_contact_drift = max(
        (point - static_samples[0]).length for point in static_samples
    )
    if pre_contact_drift > 0.005:
        raise RuntimeError(
            f"Crate moves before the hand reaches it: drift={pre_contact_drift:.4f}m"
        )
    record(
        checks, "crate_stationary_until_contact", True,
        f"pre-contact crate-root drift={pre_contact_drift:.4f}m"
    )

    scene.frame_set(contact)
    bpy.context.view_layer.update()
    hand_at_contact = hand_matrix(armature, hand_name)
    prop_at_contact = prop_anchor.matrix_world.copy()
    contact_error = matrix_position_error(hand_at_contact, prop_at_contact)
    if contact_error > tolerance:
        raise RuntimeError(
            f"Native hand misses the crate at contact: {contact_error:.3f}m > {tolerance:.3f}m"
        )
    relative_to_hand = hand_at_contact.inverted() @ prop_at_contact

    # After contact, the crate must retain the same hand-relative transform throughout the lift.
    follow_samples = []
    for frame in (contact + 2, contact + 4, pickup_end, min(scene.frame_end, pickup_end + 5)):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        current_hand = hand_matrix(armature, hand_name)
        current_prop = prop_anchor.matrix_world.copy()
        expected_prop = current_hand @ relative_to_hand
        follow_error = matrix_position_error(expected_prop, current_prop)
        follow_samples.append({
            "frame": frame,
            "hand_relative_error_m": round(follow_error, 4),
        })
    maximum_follow_error = max(item["hand_relative_error_m"] for item in follow_samples)
    if maximum_follow_error > 0.035:
        raise RuntimeError(f"Crate does not continuously follow the hand: {follow_samples}")
    scene.frame_set(pickup_end)
    bpy.context.view_layer.update()
    lifted_z = prop_anchor.matrix_world.translation.z - static_samples[0].z
    if not 0.10 <= lifted_z <= 0.55:
        raise RuntimeError(f"Native Pick Up clip does not visibly lift the crate: {lifted_z:.3f}m")
    record(
        checks, "native_hand_attachment_and_lift", True,
        f"contact error={contact_error:.3f}m; lift={lifted_z:.3f}m; "
        f"maximum hand-relative follow error={maximum_follow_error:.3f}m",
        {"contact_error_m": round(contact_error, 4), "lift_m": round(lifted_z, 4),
         "follow_samples": follow_samples}
    )

    # Evaluate the real deformed character surface at walk and pickup beats for floor contact.
    ground_samples = []
    for frame in (walk_start, (walk_start + walk_end) // 2, walk_end, contact):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        figure_low, figure_high = mesh_bounds(figure, evaluated=True)
        ground_error = figure_low.z - floor_z
        if ground_error < -0.08 or ground_error > 0.12:
            raise RuntimeError(
                f"Character penetrates/floats above the floor at frame {frame}: {ground_error:.3f}m"
            )
        ground_samples.append({"frame": frame, "ground_error_m": round(ground_error, 4)})
    record(
        checks, "character_ground_contact", True,
        f"evaluated faceless mannequin stays within -0.08m/+0.12m floor tolerance",
        {"samples": ground_samples}
    )

    # Camera framing is checked against evaluated imported figure, desk and crate bounds.
    camera_samples = []
    for frame in (walk_start, contact, pickup_end):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        test_points = []
        for obj in figure + desk + prop:
            test_low, test_high = mesh_bounds([obj], evaluated=True)
            test_points.extend(corners(test_low, test_high))
        projected = [
            world_to_camera_view(scene, camera, point)
            for point in test_points
        ]
        xs = [float(point.x) for point in projected]
        ys = [float(point.y) for point in projected]
        depths = [float(point.z) for point in projected]
        item = {
            "frame": frame,
            "min_x": min(xs), "max_x": max(xs),
            "min_y": min(ys), "max_y": max(ys),
            "min_depth": min(depths),
        }
        camera_samples.append(item)
        if (
            min(xs) < -0.02 or max(xs) > 1.02
            or min(ys) < -0.02 or max(ys) > 1.02
            or min(depths) <= 0
        ):
            raise RuntimeError(f"Character/desk/crate are clipped by the camera: {item}")
    record(
        checks, "camera_framing", True,
        f"imported character, desk and crate remain in frame: {camera_samples}",
        {"samples": camera_samples}
    )

    approved_mesh_names = {obj.name for obj in room + figure + desk + prop}
    unexpected = sorted(
        obj.name for obj in bpy.data.objects
        if obj.type == "MESH" and not obj.hide_render and obj.name not in approved_mesh_names
    )
    if unexpected:
        raise RuntimeError(f"Found visible non-imported/generated mesh objects: {unexpected}")
    record(
        checks, "imported_geometry_only", True,
        f"all {len(approved_mesh_names)} visible mesh objects originate from licensed imported assets"
    )

    # QA frames are previews, not deliverables. Reduce their per-frame cost
    # while keeping the scene's final 720p delivery settings intact.
    delivery_resolution_percentage = scene.render.resolution_percentage
    delivery_samples = scene.cycles.samples
    delivery_adaptive_threshold = scene.cycles.adaptive_threshold
    scene.render.resolution_percentage = 50
    scene.cycles.samples = min(delivery_samples, 4)
    scene.cycles.adaptive_threshold = 0.10

    # IMPORTANT: switch the image media type before changing FFmpeg to PNG for QA stills.
    scene.render.image_settings.media_type = "IMAGE"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    qa_frames = sorted(set((walk_start, walk_end, contact - 2, contact, pickup_end, scene.frame_end)))
    qa_files = []
    for frame in qa_frames:
        scene.frame_set(frame)
        scene.render.filepath = str(OUT / f"qa_frame_{frame:03d}.png")
        bpy.ops.render.render(write_still=True)
        path = OUT / f"qa_frame_{frame:03d}.png"
        if not path.is_file() or path.stat().st_size < 10_000:
            raise RuntimeError(f"QA frame missing or unexpectedly small: {path}")
        qa_files.append({"path": path.name, "bytes": path.stat().st_size})

    scene.render.resolution_percentage = delivery_resolution_percentage
    scene.cycles.samples = delivery_samples
    scene.cycles.adaptive_threshold = delivery_adaptive_threshold
    scene.render.image_settings.media_type = "VIDEO"
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.audio_codec = "NONE"
    scene.render.filepath = str(VIDEO_PATH)
    scene.render.use_file_extension = True
    scene.frame_start, scene.frame_end = 1, 120
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(
        filepath=str(OUT / "faceless_interior_pickup_test.blend")
    )

    report = {
        "status": "passed",
        "validator_version": "2.0",
        "blender_version": bpy.app.version_string,
        "resolution": [scene.render.resolution_x, scene.render.resolution_y],
        "fps": scene.render.fps,
        "frames": scene.frame_end,
        "checks": checks,
        "qa_frames": qa_files,
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("[FACELESS ROOM QA] PASS", flush=True)
    print(json.dumps(report, indent=2), flush=True)

if __name__ == "__main__":
    main()
