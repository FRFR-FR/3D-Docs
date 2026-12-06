"""Aggregate quality gates for the imported human walk-and-pickup scene."""
from __future__ import annotations
import json
import math
from pathlib import Path
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "fern_character_pickup_test"


def get_object(name):
    obj = bpy.data.objects.get(str(name))
    if obj is None:
        raise RuntimeError(f"Quality gate object is missing: {name}")
    return obj


def get_mesh_bounds(objects, evaluated=False):
    """Measure rendered polygon vertices, excluding loose/unreferenced records."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points = []
    for obj in objects:
        if obj.type != "MESH":
            continue
        if evaluated:
            eval_obj = obj.evaluated_get(depsgraph)
            mesh = eval_obj.to_mesh()
            matrix_world = eval_obj.matrix_world
            clear_mesh = True
        else:
            mesh = obj.data
            matrix_world = obj.matrix_world
            clear_mesh = False
        try:
            used = {index for polygon in mesh.polygons for index in polygon.vertices}
            if not used:
                used = set(range(len(mesh.vertices)))
            points.extend(matrix_world @ mesh.vertices[index].co for index in used)
        finally:
            if clear_mesh:
                eval_obj.to_mesh_clear()
    if not points:
        raise RuntimeError("Could not measure rendered mesh bounds")
    low = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
    high = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
    return low, high


def bounds_corners(low, high):
    return [
        Vector((x, y, z))
        for x in (low.x, high.x)
        for y in (low.y, high.y)
        for z in (low.z, high.z)
    ]


def has_aabb_penetration(a, b, epsilon=0.012):
    overlap = (
        min(a[1].x, b[1].x) - max(a[0].x, b[0].x),
        min(a[1].y, b[1].y) - max(a[0].y, b[0].y),
        min(a[1].z, b[1].z) - max(a[0].z, b[0].z),
    )
    return all(value > epsilon for value in overlap), overlap


def world_bone_tail(armature, bone_name):
    pose_bone = armature.pose.bones.get(bone_name)
    if pose_bone is None:
        raise RuntimeError(f"Mapped pose bone is missing: {bone_name}")
    return armature.matrix_world @ Vector(pose_bone.tail)


def write_report(scene, checks, metrics):
    OUT.mkdir(parents=True, exist_ok=True)
    failures = [item for item in checks if not item["passed"]]
    report = {
        "status": "passed" if not failures else "failed",
        "validator_version": "3.0",
        "scene": "fern_character_pickup_test",
        "frames": scene.frame_end,
        "fps": scene.render.fps,
        "resolution": [scene.render.resolution_x, scene.render.resolution_y],
        "checks": checks,
        "metrics": metrics,
        "failure_count": len(failures),
    }
    (OUT / "scene_validation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for item in checks:
        prefix = "PASS" if item["passed"] else "FAIL"
        print(f"[{prefix}] {item['name']}: {item['detail']}")
    print(f"[QUALITY GATES] {report['status'].upper()}: {len(checks) - len(failures)}/{len(checks)} passed")
    print(f"[QUALITY GATES] Report: {OUT / 'scene_validation.json'}")
    return failures


def main():
    scene = bpy.context.scene
    checks = []
    metrics = {}

    def record(name, passed, detail, values=None):
        checks.append({"name": name, "passed": bool(passed), "detail": str(detail)})
        if values is not None:
            metrics[name] = values

    # Scene inventory is a prerequisite for all subsequent tests.
    record(
        "output_format",
        scene.frame_start == 1 and scene.frame_end == 240 and scene.render.fps == 24
        and scene.render.resolution_x == 1280 and scene.render.resolution_y == 720
        and scene.render.resolution_percentage == 100
        and scene.render.engine == "CYCLES" and scene.cycles.samples >= 16
        and scene.cycles.use_denoising,
        f"frames={scene.frame_start}-{scene.frame_end}, fps={scene.render.fps}, "
        f"resolution={scene.render.resolution_x}x{scene.render.resolution_y}@{scene.render.resolution_percentage}%, "
        f"engine={scene.render.engine}, samples={scene.cycles.samples}, denoising={scene.cycles.use_denoising}"
    )

    output_path_ok = str(scene.render.filepath).endswith("fern_character_pickup_test.mp4")
    encoding_ok = (
        scene.render.image_settings.file_format == "FFMPEG"
        and scene.render.image_settings.color_mode == "RGB"
        and scene.render.ffmpeg.format == "MPEG4"
        and scene.render.ffmpeg.codec == "H264"
        and scene.render.ffmpeg.audio_codec == "NONE"
        and scene.render.use_file_extension
        and scene.render.use_motion_blur
    )
    record(
        "render_encoding_configuration",
        output_path_ok and encoding_ok,
        f"path={scene.render.filepath}; file_format={scene.render.image_settings.file_format}; "
        f"container={scene.render.ffmpeg.format}; video_codec={scene.render.ffmpeg.codec}; "
        f"audio_codec={scene.render.ffmpeg.audio_codec}; motion_blur={scene.render.use_motion_blur}"
    )

    if str(scene.get("human_asset_id", "")) != "fern_casual_human":
        raise RuntimeError("Visible character is not the approved CC0 Casual Walker")

    controller = get_object(scene["human_controller_name"])
    armature = get_object(scene["human_armature_name"])
    hand_target = get_object(scene["hand_target_name"])
    crate_root = get_object(scene["crate_root_name"])
    human_meshes = [get_object(name) for name in json.loads(scene["human_mesh_names"])]
    crate_meshes = [get_object(name) for name in json.loads(scene["crate_mesh_names"])]
    static_meshes = [get_object(name) for name in json.loads(scene["static_collision_mesh_names"])]
    floor = get_object(scene["floor_collision_name"])
    hand_name = str(scene["hand_bone_name"])
    hand_bone = armature.pose.bones.get(hand_name)
    if hand_bone is None:
        raise RuntimeError(f"Right-hand bone '{hand_name}' is unavailable")
    if len(armature.data.bones) < 50 or not human_meshes:
        raise RuntimeError("The visible human is missing a full skinned humanoid rig")
    if any(obj.hide_render for obj in human_meshes):
        raise RuntimeError("Visible human mesh is hidden from render")
    if any("mannequin_man" in obj.name.casefold() for obj in scene.objects):
        raise RuntimeError("Old robotic mannequin is still present in the scene")

    skin_failures = [
        obj.name for obj in human_meshes
        if not any(mod.type == "ARMATURE" and mod.object == armature for mod in obj.modifiers)
    ]
    record(
        "clothed_human_rig_and_skinning",
        len(armature.data.bones) >= 50 and not skin_failures,
        f"{len(armature.data.bones)} bones; {len(human_meshes)} visible mesh objects; "
        f"unskinned meshes={skin_failures}",
        {"bone_count": len(armature.data.bones), "mesh_count": len(human_meshes), "unskinned_meshes": skin_failures}
    )

    camera_ok = scene.camera is not None and scene.camera.type == "CAMERA"
    light_count = sum(1 for obj in scene.objects if obj.type == "LIGHT")
    record("camera_and_lighting", camera_ok and light_count >= 3, f"camera_present={camera_ok}; area/scene lights={light_count}")

    walk_start = int(scene["walk_start_frame"])
    walk_end = int(scene["walk_end_frame"])
    contact = int(scene["pickup_contact_frame"])
    lift = int(scene["pickup_lift_frame"])
    hold = int(scene["pickup_hold_frame"])
    tolerance = float(scene.get("expected_contact_tolerance_m", 0.07))
    timing_valid = 1 < walk_end < contact < lift < hold <= scene.frame_end
    record(
        "performance_timing",
        timing_valid,
        f"walk={walk_start}-{walk_end}; contact={contact}; lift={lift}; hold={hold}"
    )
    if not timing_valid:
        raise RuntimeError("Performance timing is invalid; dependent animation checks cannot run")

    # Check normalized size at the initial frame after all import transforms.
    scene.frame_set(walk_start)
    bpy.context.view_layer.update()
    human_low, human_high = get_mesh_bounds(human_meshes, evaluated=True)
    human_dimensions = human_high - human_low
    expected_height = float(scene.get("expected_character_height_m", 1.75))
    height_error = abs(float(human_dimensions.z) - expected_height)
    horizontal_depth = min(float(human_dimensions.x), float(human_dimensions.y))
    record(
        "normalized_human_geometry",
        height_error <= 0.025 and horizontal_depth <= expected_height * 0.65,
        f"dimensions={tuple(round(float(v), 3) for v in human_dimensions)}m; "
        f"height error={height_error:.3f}m; narrow horizontal dimension={horizontal_depth:.3f}m",
        {"dimensions_m": [round(float(v), 4) for v in human_dimensions], "height_error_m": round(height_error, 4)}
    )

    # Project full-body and crate bounds through the actual camera at the
    # approach, contact and hold beats. A technically valid render is useless
    # if the acting subject or prop is cropped out of frame.
    camera_ranges = []
    framing_frames = sorted(set((walk_start, (walk_start + walk_end) // 2, contact, hold)))
    if camera_ok:
        for frame in framing_frames:
            scene.frame_set(frame)
            bpy.context.view_layer.update()
            human_low, human_high = get_mesh_bounds(human_meshes, evaluated=True)
            crate_low, crate_high = get_mesh_bounds(crate_meshes, evaluated=True)
            points = bounds_corners(human_low, human_high) + bounds_corners(crate_low, crate_high)
            projected = [world_to_camera_view(scene, scene.camera, point) for point in points]
            xs = [float(point.x) for point in projected]
            ys = [float(point.y) for point in projected]
            depths = [float(point.z) for point in projected]
            camera_ranges.append({
                "frame": frame, "min_x": min(xs), "max_x": max(xs),
                "min_y": min(ys), "max_y": max(ys), "min_depth": min(depths),
            })
    frame_coverage_ok = camera_ok and all(
        item["min_x"] >= -0.02 and item["max_x"] <= 1.02
        and item["min_y"] >= -0.02 and item["max_y"] <= 1.02
        and item["min_depth"] > 0.0
        for item in camera_ranges
    )
    record(
        "camera_subject_and_prop_framing",
        frame_coverage_ok,
        f"projected full-body and crate bounds at frames={framing_frames}: {camera_ranges}",
        {"projected_bounds": camera_ranges}
    )

    expected_x = float(scene["expected_path_x"])
    expected_z = float(scene.get("expected_ground_offset_m", 0.0))
    path_direction = Vector((0.0, float(scene["expected_path_y_direction"]), 0.0)).normalized()
    path_positions = []
    body_positions = []
    heading_dots = []
    hips_name = str(scene.get("hips_bone_name", ""))
    hips_bone = armature.pose.bones.get(hips_name) if hips_name else None
    path_frames = (walk_start, (walk_start + walk_end) // 2, walk_end)
    for frame in path_frames:
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        position = controller.matrix_world.translation.copy()
        forward = (armature.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
        path_positions.append(position)
        if hips_bone:
            body_positions.append(armature.matrix_world @ Vector(hips_bone.head))
        else:
            body_low, body_high = get_mesh_bounds(human_meshes, evaluated=True)
            body_positions.append((body_low + body_high) * 0.5)
        heading_dots.append(float(forward.dot(path_direction)))

    x_drift = max(abs(position.x - expected_x) for position in path_positions)
    z_drift = max(abs(position.z - expected_z) for position in path_positions)
    traveled = (path_positions[-1] - path_positions[0]).dot(path_direction)
    monotonic = all(
        (path_positions[index + 1] - path_positions[index]).dot(path_direction) >= -0.01
        for index in range(len(path_positions) - 1)
    )
    heading_ok = min(heading_dots) >= 0.96
    record(
        "straight_forward_walk",
        traveled >= 0.85 and x_drift <= 0.015 and z_drift <= 0.015 and monotonic and heading_ok,
        f"forward travel={traveled:.3f}m; x drift={x_drift:.3f}m; z drift={z_drift:.3f}m; "
        f"heading dot min={min(heading_dots):.3f}; monotonic={monotonic}",
        {"forward_travel_m": round(traveled, 4), "x_drift_m": round(x_drift, 4),
         "z_drift_m": round(z_drift, 4), "heading_dots": [round(v, 4) for v in heading_dots]}
    )

    body_travel = (body_positions[-1] - body_positions[0]).dot(path_direction)
    body_x_drift = max(abs(position.x - body_positions[0].x) for position in body_positions)
    body_monotonic = all(
        (body_positions[index + 1] - body_positions[index]).dot(path_direction) >= -0.03
        for index in range(len(body_positions) - 1)
    )
    body_tracks_root = abs(body_travel - traveled) <= 0.25
    record(
        "visible_character_forward_motion",
        body_travel >= 0.75 and body_x_drift <= 0.10 and body_monotonic and body_tracks_root,
        f"visible body travel={body_travel:.3f}m; lateral drift={body_x_drift:.3f}m; "
        f"monotonic={body_monotonic}; root/body travel difference={abs(body_travel - traveled):.3f}m",
        {"visible_body_travel_m": round(body_travel, 4),
         "visible_body_lateral_drift_m": round(body_x_drift, 4),
         "body_root_travel_difference_m": round(abs(body_travel - traveled), 4)}
    )

    walk_seconds = (walk_end - walk_start) / float(scene.render.fps)
    walk_speed = traveled / max(walk_seconds, 1.0 / float(scene.render.fps))
    expected_speed = float(scene.get("expected_walk_speed_mps", 1.30))
    speed_error = abs(walk_speed - expected_speed)
    record(
        "walk_cycle_speed_sync",
        speed_error <= 0.15,
        f"root speed={walk_speed:.3f}m/s; source clip target={expected_speed:.3f}m/s; "
        f"walk duration={walk_seconds:.3f}s",
        {"root_speed_mps": round(walk_speed, 4), "expected_speed_mps": expected_speed,
         "walk_duration_s": round(walk_seconds, 4)}
    )

    # Evaluate deformed vertices across every third frame of the walk clip.
    floor_low, floor_high = get_mesh_bounds([floor], evaluated=True)
    floor_z = (floor_low.z + floor_high.z) * 0.5
    penetration_samples = []
    foot_support_samples = []
    foot_names = [
        str(scene.get("left_foot_bone_name", "")),
        str(scene.get("right_foot_bone_name", "")),
    ]
    foot_names = [name for name in foot_names if name and armature.pose.bones.get(name)]
    for frame in range(walk_start, walk_end + 1, 3):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        lowest, _ = get_mesh_bounds(human_meshes, evaluated=True)
        penetration_samples.append(float(lowest.z - floor_z))
        if foot_names:
            foot_z = [world_bone_tail(armature, name).z - floor_z for name in foot_names]
            foot_support_samples.append(min(foot_z))
        else:
            foot_support_samples.append(float(lowest.z - floor_z))
    worst_clearance = min(penetration_samples)
    grounded_ratio = sum(z <= 0.20 for z in foot_support_samples) / max(1, len(foot_support_samples))
    record(
        "feet_ground_contact",
        worst_clearance >= -0.035 and grounded_ratio >= 0.45,
        f"max penetration={max(0.0, -worst_clearance):.3f}m; "
        f"grounded support samples={grounded_ratio:.1%}; floor z={floor_z:.3f}m",
        {"minimum_mesh_clearance_m": round(worst_clearance, 4),
         "grounded_support_ratio": round(grounded_ratio, 3), "floor_z_m": round(float(floor_z), 4)}
    )

    # The character must remain standing after the walk clip transitions to
    # idle and throughout the reach/lift/hold beats.
    post_walk_frames = sorted(set((
        min(scene.frame_end, walk_end + 6),
        max(walk_end, contact - 2),
        contact,
        lift,
        hold,
        min(scene.frame_end, hold + 20),
    )))
    post_walk_clearances = []
    post_walk_support = []
    for frame in post_walk_frames:
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        body_low, _ = get_mesh_bounds(human_meshes, evaluated=True)
        post_walk_clearances.append(float(body_low.z - floor_z))
        if foot_names:
            post_walk_support.append(min(
                world_bone_tail(armature, name).z - floor_z for name in foot_names
            ))
        else:
            post_walk_support.append(float(body_low.z - floor_z))
    post_walk_penetration = min(post_walk_clearances)
    post_walk_grounded_ratio = sum(z <= 0.20 for z in post_walk_support) / max(1, len(post_walk_support))
    record(
        "standing_ground_contact_through_pickup",
        post_walk_penetration >= -0.035 and post_walk_grounded_ratio >= 0.45,
        f"max penetration={max(0.0, -post_walk_penetration):.3f}m; "
        f"grounded support={post_walk_grounded_ratio:.1%}; frames={post_walk_frames}",
        {"minimum_mesh_clearance_m": round(post_walk_penetration, 4),
         "grounded_support_ratio": round(post_walk_grounded_ratio, 3),
         "sample_frames": post_walk_frames}
    )

    collision_objects = static_meshes + crate_meshes + [floor]
    missing_collision = [
        obj.name for obj in collision_objects
        if obj.rigid_body is None
        or obj.rigid_body.type != "PASSIVE"
        or obj.rigid_body.collision_shape != "MESH"
    ]
    non_kinematic_crate = [
        obj.name for obj in crate_meshes
        if obj.rigid_body is not None and not obj.rigid_body.kinematic
    ]
    record(
        "physical_collision_bodies",
        not missing_collision and not non_kinematic_crate,
        f"{len(collision_objects)} passive mesh colliders; missing={missing_collision}; "
        f"crate colliders not animation-driven={non_kinematic_crate}"
    )

    scene.frame_set(contact - 2)
    bpy.context.view_layer.update()
    crate_low, crate_high = get_mesh_bounds(crate_meshes, evaluated=True)
    crate_bottom_gap = abs(float(crate_low.z - floor_z))
    crate_bounds = (crate_low, crate_high)
    static_bounds = [(obj.name, get_mesh_bounds([obj], evaluated=True)) for obj in static_meshes]
    collisions = []
    for name, bounds in static_bounds:
        penetrating, overlap = has_aabb_penetration(crate_bounds, bounds)
        if penetrating:
            collisions.append({"object": name, "overlap": [round(v, 4) for v in overlap]})
    record(
        "crate_floor_and_clearance",
        crate_bottom_gap <= 0.006 and not collisions,
        f"crate-floor gap={crate_bottom_gap:.3f}m; static AABB penetrations={collisions}",
        {"crate_bottom_z_m": round(float(crate_low.z), 4),
         "crate_floor_gap_m": round(crate_bottom_gap, 4),
         "crate_top_z_m": round(float(crate_high.z), 4)}
    )

    # The prop must remain still for the complete approach and reach phase.
    stationary_frames = sorted(set((
        walk_start,
        (walk_start + walk_end) // 2,
        walk_end,
        max(walk_end, contact - 2),
    )))
    stationary_positions = []
    for frame in stationary_frames:
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        stationary_positions.append(crate_root.matrix_world.translation.copy())
    reference_position = stationary_positions[0]
    precontact_drift = max((position - reference_position).length for position in stationary_positions)
    record(
        "crate_stationary_until_contact",
        precontact_drift <= 0.005,
        f"pre-contact root drift={precontact_drift:.4f}m across frames={stationary_frames}",
        {"precontact_max_drift_m": round(precontact_drift, 5)}
    )

    # Contact is tested against the actual IK end-effector and crate grip origin.
    scene.frame_set(contact)
    bpy.context.view_layer.update()
    hand_gap = (hand_target.matrix_world.translation - world_bone_tail(armature, hand_name)).length
    object_gap = (crate_root.matrix_world.translation - hand_target.matrix_world.translation).length
    record(
        "hand_crate_contact",
        hand_gap <= tolerance and object_gap <= 0.02,
        f"hand-to-target={hand_gap:.3f}m (limit {tolerance:.3f}m); "
        f"crate-root-to-target={object_gap:.3f}m",
        {"hand_to_target_m": round(hand_gap, 4), "crate_root_to_target_m": round(object_gap, 4)}
    )
    contact_crate_position = crate_root.matrix_world.translation.copy()

    # The crate must not begin moving merely because the hand is nearby:
    # it stays planted through the reach and only rises at the lift phase.
    pre_lift_positions = []
    pre_lift_frames = sorted(set((contact, contact + 3, contact + 8, lift - 1)))
    for frame in pre_lift_frames:
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        pre_lift_positions.append(crate_root.matrix_world.translation.copy())
    pre_lift_drift = max(
        (position - contact_crate_position).length for position in pre_lift_positions
    )
    record(
        "crate_stationary_after_contact_before_lift",
        pre_lift_drift <= 0.005,
        f"pre-lift drift={pre_lift_drift:.4f}m across frames={pre_lift_frames}",
        {"pre_lift_max_drift_m": round(pre_lift_drift, 5)}
    )

    follow_errors = []
    follow_positions = []
    follow_frames = (contact + 3, contact + 8, lift, hold, min(scene.frame_end, hold + 20))
    for frame in follow_frames:
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        target_to_hand = (hand_target.matrix_world.translation - world_bone_tail(armature, hand_name)).length
        prop_to_target = (crate_root.matrix_world.translation - hand_target.matrix_world.translation).length
        follow_errors.append((target_to_hand, prop_to_target))
        follow_positions.append(crate_root.matrix_world.translation.copy())
    max_hand_error = max(pair[0] for pair in follow_errors)
    max_prop_error = max(pair[1] for pair in follow_errors)
    crate_lift = follow_positions[3].z - contact_crate_position.z
    record(
        "continuous_pickup_attachment",
        max_hand_error <= tolerance and max_prop_error <= 0.02,
        f"max hand gap={max_hand_error:.3f}m; max prop gap={max_prop_error:.3f}m",
        {"max_hand_to_target_m": round(max_hand_error, 4), "max_prop_to_target_m": round(max_prop_error, 4)}
    )
    record(
        "crate_lift_distance",
        0.38 <= crate_lift <= 0.50,
        f"crate rises {crate_lift:.3f}m from contact to hold",
        {"crate_lift_m": round(crate_lift, 4)}
    )

    hold_positions = []
    hold_frames = sorted(set((hold, min(scene.frame_end, hold + 20), scene.frame_end)))
    for frame in hold_frames:
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        hold_positions.append(crate_root.matrix_world.translation.copy())
    hold_drift = max(
        (position - hold_positions[0]).length for position in hold_positions
    )
    record(
        "crate_stable_during_hold",
        hold_drift <= 0.005,
        f"post-lift hold drift={hold_drift:.4f}m across frames={hold_frames}",
        {"hold_max_drift_m": round(hold_drift, 5)}
    )

    scene.frame_set(1)
    bpy.context.view_layer.update()
    failures = write_report(scene, checks, metrics)
    if failures:
        names = ", ".join(item["name"] for item in failures)
        raise RuntimeError(f"QUALITY GATES FAILED ({len(failures)}): {names}")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        raise
