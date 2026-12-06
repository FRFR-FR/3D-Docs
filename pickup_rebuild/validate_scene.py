"""Independent aggregate gates for the fresh 720p pickup scene."""
from __future__ import annotations

import json
import math
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "fern_pickup_rebuild"


def obj(name):
    result = bpy.data.objects.get(str(name))
    if result is None:
        raise RuntimeError(f"Required scene object missing: {name}")
    return result


def surface_bounds(objects):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points = []
    for source in objects:
        if source.type != "MESH":
            continue
        evaluated = source.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        try:
            used = {index for polygon in mesh.polygons for index in polygon.vertices}
            if not used:
                used = set(range(len(mesh.vertices)))
            points.extend(evaluated.matrix_world @ mesh.vertices[index].co for index in used)
        finally:
            evaluated.to_mesh_clear()
    if not points:
        raise RuntimeError("No rendered surface vertices available for bounds")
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


def overlaps(a, b, tolerance=0.012):
    depths = (
        min(a[1].x, b[1].x) - max(a[0].x, b[0].x),
        min(a[1].y, b[1].y) - max(a[0].y, b[0].y),
        min(a[1].z, b[1].z) - max(a[0].z, b[0].z),
    )
    return all(depth > tolerance for depth in depths), depths


def bone_world_point(armature, bone_name, endpoint="tail"):
    bone = armature.pose.bones.get(bone_name)
    if bone is None:
        raise RuntimeError(f"Pose bone missing: {bone_name}")
    local = bone.tail if endpoint == "tail" else bone.head
    return armature.matrix_world @ Vector(local)


def report(scene, checks, metrics):
    OUT.mkdir(parents=True, exist_ok=True)
    failed = [check for check in checks if not check["passed"]]
    data = {
        "status": "passed" if not failed else "failed",
        "schema": "fern-pickup-rebuild-validation-v1",
        "scene": "fern_pickup_rebuild",
        "frame_count": scene.frame_end - scene.frame_start + 1,
        "fps": scene.render.fps,
        "resolution": [scene.render.resolution_x, scene.render.resolution_y],
        "checks": checks,
        "metrics": metrics,
        "failure_count": len(failed),
    }
    target = OUT / "scene_validation.json"
    target.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    for check in checks:
        print(f"[{'PASS' if check['passed'] else 'FAIL'}] {check['name']}: {check['detail']}", flush=True)
    print(f"[REBUILD VALIDATION] {data['status'].upper()} — {len(checks)-len(failed)}/{len(checks)} checks passed", flush=True)
    print(f"[REBUILD VALIDATION] Report: {target}", flush=True)
    return failed


def main():
    scene = bpy.context.scene
    checks = []
    metrics = {}

    def add(name, passed, detail, values=None):
        checks.append({"name": name, "passed": bool(passed), "detail": str(detail)})
        if values is not None:
            metrics[name] = values

    controller = obj(scene["human_controller_name"])
    armature = obj(scene["human_armature_name"])
    human_meshes = [obj(name) for name in json.loads(scene["human_mesh_names"])]
    crate_root = obj(scene["crate_grip_root_name"])
    crate_meshes = [obj(name) for name in json.loads(scene["crate_mesh_names"])]
    static_meshes = [obj(name) for name in json.loads(scene["static_mesh_names"])]
    floor = obj(scene["floor_name"])
    camera = obj(scene["camera_name"])
    hand_target = obj(scene["hand_target_name"])
    hand_name = str(scene["right_hand_bone_name"])

    walk_start = int(scene["walk_start_frame"])
    walk_end = int(scene["walk_end_frame"])
    contact = int(scene["contact_frame"])
    lift = int(scene["lift_frame"])
    hold = int(scene["hold_frame"])
    timing_ok = 1 < walk_end < contact < lift < hold < scene.frame_end

    render_config_ok = (
        scene.frame_start == 1
        and scene.frame_end == 240
        and scene.render.fps == 24
        and scene.render.resolution_percentage == 100
        and scene.render.resolution_x == 1280
        and scene.render.resolution_y == 720
        and scene.render.engine == "CYCLES"
        and scene.cycles.samples >= 32
        and scene.cycles.use_denoising
    )
    add(
        "render_resolution_quality_and_timing",
        render_config_ok,
        f"{scene.render.resolution_x}x{scene.render.resolution_y}, "
        f"{scene.render.fps}fps, frames={scene.frame_start}-{scene.frame_end}, "
        f"samples={scene.cycles.samples}, denoising={scene.cycles.use_denoising}"
    )

    encoding_ok = (
        scene.render.image_settings.file_format == "FFMPEG"
        and scene.render.ffmpeg.format == "MPEG4"
        and scene.render.ffmpeg.codec == "H264"
        and scene.render.ffmpeg.audio_codec == "NONE"
        and str(scene.render.filepath).endswith("fern_pickup_rebuild_720p.mp4")
    )
    add(
        "h264_silent_mp4_configuration",
        encoding_ok,
        f"path={scene.render.filepath}; format={scene.render.ffmpeg.format}; "
        f"codec={scene.render.ffmpeg.codec}; audio={scene.render.ffmpeg.audio_codec}"
    )

    mesh_skin_ok = (
        len(human_meshes) >= 1
        and len(armature.data.bones) >= 50
        and all(
            any(mod.type == "ARMATURE" and mod.object == armature for mod in mesh.modifiers)
            for mesh in human_meshes
        )
        and not any(mesh.hide_render for mesh in human_meshes)
    )
    add(
        "imported_clothed_human_and_full_skin",
        mesh_skin_ok,
        f"bones={len(armature.data.bones)}; visible meshes={len(human_meshes)}; "
        f"all meshes bound to imported armature={mesh_skin_ok}"
    )

    native_clips = set(json.loads(str(scene.get("human_source_native_animations", "[]"))))
    prerigged_source_ok = (
        scene.get("human_rig_source_type") == "pre_rigged_imported_asset"
        and int(scene.get("human_source_rig_bones", 0)) >= 50
        and {"walk", "idle"}.issubset(native_clips)
        and len(armature.data.bones) >= 50
        and mesh_skin_ok
    )
    add(
        "pre_rigged_human_asset_only",
        prerigged_source_ok,
        f"source={scene.get('human_rig_source_type')}; source bones={scene.get('human_source_rig_bones')}; "
        f"native clips={sorted(native_clips)}; imported bones={len(armature.data.bones)}"
    )

    scene.frame_set(walk_start)
    bpy.context.view_layer.update()
    human_low, human_high = surface_bounds(human_meshes)
    height = float(human_high.z - human_low.z)
    expected_height = float(scene["expected_height_m"])
    # Arms may be extended in the source rest pose. Body height is measured
    # vertically and is intentionally not rejected on arm-span/body-width ratio.
    height_ok = abs(height - expected_height) <= 0.025
    add(
        "human_normalized_vertical_height",
        height_ok,
        f"vertical surface height={height:.3f}m; target={expected_height:.3f}m; "
        f"rest-pose arm span is not treated as torso width",
        {"height_m": round(height, 4), "expected_height_m": expected_height}
    )

    expected_x = float(scene["expected_path_x"])
    path_direction = Vector((0.0, 1.0, 0.0))
    path_frames = (walk_start, (walk_start + walk_end) // 2, walk_end)
    root_positions = []
    body_positions = []
    heading_dots = []
    hips_name = str(scene.get("hips_bone_name", ""))
    hips = armature.pose.bones.get(hips_name) if hips_name else None
    for frame in path_frames:
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        root_positions.append(controller.matrix_world.translation.copy())
        if hips:
            body_positions.append(armature.matrix_world @ Vector(hips.head))
        else:
            low, high = surface_bounds(human_meshes)
            body_positions.append((low + high) * 0.5)
        facing = (armature.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
        heading_dots.append(float(facing.dot(path_direction)))

    root_travel = float((root_positions[-1] - root_positions[0]).dot(path_direction))
    x_drift = max(abs(float(p.x) - expected_x) for p in root_positions)
    z_drift = max(abs(float(p.z) - float(root_positions[0].z)) for p in root_positions)
    monotonic = all(
        (root_positions[i + 1] - root_positions[i]).dot(path_direction) >= -0.01
        for i in range(len(root_positions) - 1)
    )
    heading_ok = min(heading_dots) >= 0.95
    expected_distance = float(scene["expected_walk_distance_m"])
    path_ok = (
        abs(root_travel - expected_distance) <= 0.06
        and x_drift <= 0.008
        and z_drift <= 0.012
        and monotonic
        and heading_ok
    )
    add(
        "straight_forward_root_path",
        path_ok,
        f"forward travel={root_travel:.3f}m; lateral drift={x_drift:.4f}m; "
        f"vertical drift={z_drift:.4f}m; heading dot min={min(heading_dots):.3f}; monotonic={monotonic}",
        {"forward_travel_m": round(root_travel, 4), "x_drift_m": round(x_drift, 4),
         "z_drift_m": round(z_drift, 4), "heading_dot_min": round(min(heading_dots), 4)}
    )

    body_travel = float((body_positions[-1] - body_positions[0]).dot(path_direction))
    body_x_drift = max(abs(float(p.x) - float(body_positions[0].x)) for p in body_positions)
    body_monotonic = all(
        (body_positions[i + 1] - body_positions[i]).dot(path_direction) >= -0.03
        for i in range(len(body_positions) - 1)
    )
    visible_motion_ok = body_travel >= expected_distance - 0.12 and body_x_drift <= 0.12 and body_monotonic
    add(
        "visible_human_body_follows_root",
        visible_motion_ok,
        f"hips/body forward travel={body_travel:.3f}m; lateral drift={body_x_drift:.3f}m; "
        f"monotonic={body_monotonic}",
        {"body_forward_travel_m": round(body_travel, 4), "body_x_drift_m": round(body_x_drift, 4)}
    )

    walk_duration = (walk_end - walk_start) / float(scene.render.fps)
    measured_speed = root_travel / max(walk_duration, 1.0 / float(scene.render.fps))
    expected_speed = float(scene["expected_walk_speed_mps"])
    speed_ok = abs(measured_speed - expected_speed) <= 0.18
    add(
        "walk_cycle_and_root_speed_sync",
        speed_ok,
        f"root speed={measured_speed:.3f}m/s; target={expected_speed:.3f}m/s; "
        f"walk duration={walk_duration:.3f}s",
        {"root_speed_mps": round(measured_speed, 4), "expected_speed_mps": expected_speed}
    )

    floor_low, floor_high = surface_bounds([floor])
    floor_z = (float(floor_low.z) + float(floor_high.z)) * 0.5
    foot_samples = []
    sample_frames = list(range(walk_start, walk_end + 1, 3)) + [walk_end, contact, lift, hold]
    for frame in sorted(set(sample_frames)):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        low, high = surface_bounds(human_meshes)
        foot_samples.append(float(low.z - floor_z))
    min_clearance = min(foot_samples)
    max_penetration = max(0.0, -min_clearance)
    grounded_ok = max_penetration <= 0.025
    add(
        "feet_and_body_ground_clearance",
        grounded_ok,
        f"maximum mesh penetration={max_penetration:.3f}m; "
        f"floor z={floor_z:.3f}m; sampled frames={len(foot_samples)}",
        {"minimum_clearance_m": round(min_clearance, 4), "maximum_penetration_m": round(max_penetration, 4)}
    )

    camera_frames = sorted(set((walk_start, (walk_start + walk_end) // 2, contact, lift, hold)))
    camera_bounds = []
    camera_ok = camera is not None and camera.type == "CAMERA"
    if camera_ok:
        for frame in camera_frames:
            scene.frame_set(frame)
            bpy.context.view_layer.update()
            low_h, high_h = surface_bounds(human_meshes)
            low_c, high_c = surface_bounds(crate_meshes)
            projected = [
                world_to_camera_view(scene, camera, point)
                for point in corners(low_h, high_h) + corners(low_c, high_c)
            ]
            xs = [float(p.x) for p in projected]
            ys = [float(p.y) for p in projected]
            depths = [float(p.z) for p in projected]
            camera_bounds.append({
                "frame": frame,
                "min_x": round(min(xs), 4), "max_x": round(max(xs), 4),
                "min_y": round(min(ys), 4), "max_y": round(max(ys), 4),
                "min_depth": round(min(depths), 4),
            })
    framing_ok = camera_ok and all(
        item["min_x"] >= 0.015 and item["max_x"] <= 0.985
        and item["min_y"] >= 0.015 and item["max_y"] <= 0.985
        and item["min_depth"] > 0.0
        for item in camera_bounds
    )
    add(
        "camera_full_body_and_crate_framing",
        framing_ok,
        f"full human and prop projection bounds at frames={camera_frames}: {camera_bounds}",
        {"projected_bounds": camera_bounds}
    )

    collision_objects = static_meshes + crate_meshes + [floor]
    missing_colliders = [
        item.name for item in collision_objects
        if item.rigid_body is None
        or item.rigid_body.type != "PASSIVE"
        or item.rigid_body.collision_shape != "MESH"
    ]
    non_kinematic_crate = [
        item.name for item in crate_meshes
        if item.rigid_body is None or not item.rigid_body.kinematic
    ]
    colliders_ok = not missing_colliders and not non_kinematic_crate
    add(
        "passive_mesh_colliders_and_animated_crate",
        colliders_ok,
        f"passive mesh colliders={len(collision_objects)}; missing={missing_colliders}; "
        f"crate non-kinematic={non_kinematic_crate}"
    )

    # Ensure the crate starts at the floor grip and does not intersect the
    # furniture before the pickup begins.
    scene.frame_set(contact - 1)
    bpy.context.view_layer.update()
    crate_low, crate_high = surface_bounds(crate_meshes)
    crate_floor_gap = abs(float(crate_low.z - floor_z))
    static_intersections = []
    crate_bounds = (crate_low, crate_high)
    for item in static_meshes:
        bounds = surface_bounds([item])
        intersects, depth = overlaps(crate_bounds, bounds)
        if intersects:
            static_intersections.append({"object": item.name, "overlap_m": [round(float(v), 4) for v in depth]})
    clearance_ok = crate_floor_gap <= 0.008 and not static_intersections
    add(
        "crate_floor_placement_and_set_clearance",
        clearance_ok,
        f"crate-floor gap={crate_floor_gap:.4f}m; furniture intersections={static_intersections}",
        {"crate_floor_gap_m": round(crate_floor_gap, 4), "crate_top_z_m": round(float(crate_high.z), 4)}
    )

    # Prop translation must be effectively zero until the hand reaches the grip.
    stationary_frames = sorted(set((walk_start, walk_end, (walk_end + contact) // 2, contact - 1)))
    stationary_positions = []
    for frame in stationary_frames:
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        stationary_positions.append(crate_root.matrix_world.translation.copy())
    origin = stationary_positions[0]
    precontact_drift = max((position - origin).length for position in stationary_positions)
    add(
        "crate_stationary_before_contact",
        precontact_drift <= 0.005,
        f"maximum prop-root drift={precontact_drift:.4f}m across frames={stationary_frames}",
        {"maximum_drift_m": round(precontact_drift, 5)}
    )

    contact_positions = []
    for frame in sorted(set((contact, contact + 5, lift - 1))):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        contact_positions.append(crate_root.matrix_world.translation.copy())
    prelift_drift = max((position - contact_positions[0]).length for position in contact_positions)
    add(
        "crate_does_not_lift_before_lift_beat",
        prelift_drift <= 0.005,
        f"maximum drift after contact but before lift={prelift_drift:.4f}m",
        {"maximum_pre_lift_drift_m": round(prelift_drift, 5)}
    )

    scene.frame_set(contact)
    bpy.context.view_layer.update()
    hand_gap = (hand_target.matrix_world.translation - bone_world_point(armature, hand_name, "tail")).length
    crate_target_gap = (crate_root.matrix_world.translation - hand_target.matrix_world.translation).length
    contact_ok = hand_gap <= 0.075 and crate_target_gap <= 0.015
    add(
        "right_hand_exact_crate_contact",
        contact_ok,
        f"hand-to-IK target={hand_gap:.3f}m; crate-grip root to target={crate_target_gap:.3f}m",
        {"hand_target_gap_m": round(hand_gap, 4), "crate_target_gap_m": round(crate_target_gap, 4)}
    )
    contact_crate_position = crate_root.matrix_world.translation.copy()

    follow_gaps = []
    follow_frames = sorted(set((contact, contact + 5, lift, hold)))
    for frame in follow_frames:
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        target_gap = (crate_root.matrix_world.translation - hand_target.matrix_world.translation).length
        bone_gap = (hand_target.matrix_world.translation - bone_world_point(armature, hand_name, "tail")).length
        follow_gaps.append((target_gap, bone_gap))
    max_prop_gap = max(item[0] for item in follow_gaps)
    max_hand_gap = max(item[1] for item in follow_gaps)
    follow_ok = max_prop_gap <= 0.02 and max_hand_gap <= 0.075
    add(
        "continuous_hand_prop_attachment",
        follow_ok,
        f"maximum crate-to-hand-target gap={max_prop_gap:.3f}m; "
        f"maximum hand-to-target gap={max_hand_gap:.3f}m; frames={follow_frames}",
        {"maximum_prop_gap_m": round(max_prop_gap, 4), "maximum_hand_gap_m": round(max_hand_gap, 4)}
    )

    scene.frame_set(hold)
    bpy.context.view_layer.update()
    held_crate_position = crate_root.matrix_world.translation.copy()
    lift_amount = float(held_crate_position.z - contact_crate_position.z)
    lift_ok = 0.40 <= lift_amount <= 0.50
    add(
        "crate_lift_distance",
        lift_ok,
        f"crate lift={lift_amount:.3f}m; target=0.46m",
        {"crate_lift_m": round(lift_amount, 4)}
    )

    hold_positions = []
    for frame in sorted(set((hold, min(scene.frame_end, hold + 24), scene.frame_end))):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        hold_positions.append(crate_root.matrix_world.translation.copy())
    hold_drift = max((position - hold_positions[0]).length for position in hold_positions)
    add(
        "crate_stable_during_hold",
        hold_drift <= 0.005,
        f"post-lift hold drift={hold_drift:.4f}m",
        {"maximum_hold_drift_m": round(hold_drift, 5)}
    )

    scene.frame_set(1)
    bpy.context.view_layer.update()
    failed = report(scene, checks, metrics)
    if failed:
        raise RuntimeError("Scene validation failed: " + ", ".join(item["name"] for item in failed))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        raise
