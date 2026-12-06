"""Hard-gate validation for human movement, pickup alignment, placement and collision."""
from __future__ import annotations
import json
import math
from pathlib import Path
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "fern_character_pickup_test"
TOL = 1e-4

def get_object(name):
    obj = bpy.data.objects.get(str(name))
    if obj is None:
        raise RuntimeError(f"Quality gate object is missing: {name}")
    return obj

def get_mesh_bounds(objects, evaluated=False):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points = []
    for obj in objects:
        if obj.type != "MESH":
            continue
        if evaluated:
            eval_obj = obj.evaluated_get(depsgraph)
            mesh = eval_obj.to_mesh()
            matrix = eval_obj.matrix_world
            try:
                points.extend(matrix @ vertex.co for vertex in mesh.vertices)
            finally:
                eval_obj.to_mesh_clear()
        else:
            points.extend(obj.matrix_world @ Vector(corner) for corner in obj.bound_box)
    if not points:
        raise RuntimeError("Could not measure mesh bounds")
    low = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
    high = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
    return low, high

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

def min_evaluated_z(meshes):
    low, _ = get_mesh_bounds(meshes, evaluated=True)
    return float(low.z)

def main():
    scene = bpy.context.scene
    checks = []
    metrics = {}

    def record(name, passed, detail, values=None):
        checks.append({"name": name, "passed": bool(passed), "detail": str(detail)})
        if values:
            metrics[name] = values
        if not passed:
            raise RuntimeError(f"QUALITY GATE FAILED — {name}: {detail}")

    record(
        "output_format",
        scene.frame_end == 240 and scene.render.fps == 24
        and scene.render.resolution_x == 1280 and scene.render.resolution_y == 720,
        f"frames={scene.frame_start}-{scene.frame_end}, fps={scene.render.fps}, "
        f"resolution={scene.render.resolution_x}x{scene.render.resolution_y}"
    )

    if str(scene.get("human_asset_id", "")) != "fern_casual_human":
        raise RuntimeError("Visible character is not the approved clothed CC0 human")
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
        raise RuntimeError("The rendered human is missing a full skinned humanoid rig")
    if any(obj.hide_render for obj in human_meshes):
        raise RuntimeError("Visible human mesh is hidden from render")
    if any("mannequin_man" in obj.name.casefold() for obj in scene.objects):
        raise RuntimeError("Old robotic mannequin is still present in the scene")
    record("clothed_human_rig", True, f"{len(armature.data.bones)} bones; {len(human_meshes)} visible skinned mesh objects")

    walk_start = int(scene["walk_start_frame"])
    walk_end = int(scene["walk_end_frame"])
    contact = int(scene["pickup_contact_frame"])
    lift = int(scene["pickup_lift_frame"])
    hold = int(scene["pickup_hold_frame"])
    tolerance = float(scene.get("expected_contact_tolerance_m", 0.07))
    if not (1 < walk_end < contact < lift < hold <= scene.frame_end):
        raise RuntimeError(f"Invalid performance timing: walk={walk_end}, contact={contact}, lift={lift}, hold={hold}")

    expected_x = float(scene["expected_path_x"])
    path_direction = Vector((0.0, float(scene["expected_path_y_direction"]), 0.0)).normalized()
    path_positions = []
    heading_dots = []
    for frame in (walk_start, (walk_start + walk_end) // 2, walk_end):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        position = controller.matrix_world.translation.copy()
        forward = (armature.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
        path_positions.append(position)
        heading_dots.append(float(forward.dot(path_direction)))
        if abs(position.x - expected_x) > 0.015:
            raise RuntimeError(f"Walk deviates from straight path at frame {frame}: x={position.x:.4f}")
        if heading_dots[-1] < 0.96:
            raise RuntimeError(
                f"Human body is not facing its travel direction at frame {frame}: dot={heading_dots[-1]:.4f}"
            )
    traveled = (path_positions[-1] - path_positions[0]).dot(path_direction)
    if traveled < 0.85:
        raise RuntimeError(f"Human did not move forward enough: {traveled:.3f}m")
    if any((path_positions[i + 1] - path_positions[i]).dot(path_direction) < -0.01 for i in range(2)):
        raise RuntimeError("Human root reverses direction during the walk")
    record(
        "straight_forward_walk",
        True,
        f"forward travel={traveled:.3f}m; x drift<1.5cm; heading dot min={min(heading_dots):.3f}",
        {"forward_travel_m": round(traveled, 4), "heading_dots": [round(v, 4) for v in heading_dots]}
    )

    # Evaluate the deformed body, not just the root, for ground penetration.
    floor_min_z = 0.0
    penetration_samples = []
    foot_support_samples = []
    foot_names = [
        str(scene.get("left_foot_bone_name", "")),
        str(scene.get("right_foot_bone_name", "")),
    ]
    foot_names = [name for name in foot_names if name and armature.pose.bones.get(name)]
    for frame in range(walk_start, walk_end + 1, 6):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        lowest = min_evaluated_z(human_meshes)
        penetration_samples.append(lowest)
        if foot_names:
            foot_z = [world_bone_tail(armature, name).z for name in foot_names]
            foot_support_samples.append(min(foot_z))
        else:
            foot_support_samples.append(lowest)
    worst_penetration = min(penetration_samples)
    grounded_ratio = sum(z <= 0.20 for z in foot_support_samples) / max(1, len(foot_support_samples))
    if worst_penetration < -0.035:
        raise RuntimeError(f"Human mesh penetrates floor by {-worst_penetration:.3f}m")
    if grounded_ratio < 0.45:
        raise RuntimeError(f"Foot-ground contact looks unstable: grounded samples={grounded_ratio:.1%}")
    record(
        "feet_ground_contact",
        True,
        f"max penetration={max(0.0, -worst_penetration):.3f}m; grounded support samples={grounded_ratio:.1%}",
        {"minimum_mesh_z_m": round(worst_penetration, 4), "grounded_support_ratio": round(grounded_ratio, 3)}
    )

    # All set pieces and the floor must have explicit, passive mesh collision bodies.
    collision_objects = static_meshes + crate_meshes + [floor]
    missing_collision = [
        obj.name for obj in collision_objects
        if obj.rigid_body is None
        or obj.rigid_body.type != "PASSIVE"
        or obj.rigid_body.collision_shape != "MESH"
    ]
    if missing_collision:
        raise RuntimeError(f"Missing passive mesh colliders: {missing_collision}")
    record("physical_collision_bodies", True, f"{len(collision_objects)} passive mesh colliders verified")

    scene.frame_set(contact - 2)
    bpy.context.view_layer.update()
    crate_low, crate_high = get_mesh_bounds(crate_meshes)
    if abs(crate_low.z) > 0.035:
        raise RuntimeError(f"Crate is not resting on the floor before pickup: bottom z={crate_low.z:.3f}m")
    crate_bounds = (crate_low, crate_high)
    static_bounds = [(obj.name, get_mesh_bounds([obj])) for obj in static_meshes]
    collisions = []
    for name, bounds in static_bounds:
        penetrating, overlap = has_aabb_penetration(crate_bounds, bounds)
        if penetrating:
            collisions.append({"object": name, "overlap": [round(v, 4) for v in overlap]})
    if collisions:
        raise RuntimeError(f"Crate intersects static set geometry before pickup: {collisions}")
    record(
        "crate_floor_and_clearance",
        True,
        f"crate base z={crate_low.z:.3f}m; no AABB penetration into desk/chair/lamp",
        {"crate_bottom_z_m": round(crate_low.z, 4), "crate_top_z_m": round(crate_high.z, 4)}
    )

    # The crate must stay put while the character is still approaching it.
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
    precontact_drift = max(
        (position - reference_position).length for position in stationary_positions
    )
    if precontact_drift > 0.005:
        raise RuntimeError(
            f"Crate moves before hand contact: drift={precontact_drift:.4f}m "
            f"at frames={stationary_frames}"
        )
    record(
        "crate_stationary_until_contact",
        True,
        f"pre-contact root drift={precontact_drift:.4f}m across frames={stationary_frames}",
        {"precontact_max_drift_m": round(precontact_drift, 5)}
    )

    # Contact must be made at the actual hand end-effector; the object may not
    # preserve a remote Child-Of offset or jump toward the hand.
    scene.frame_set(contact)
    bpy.context.view_layer.update()
    grip_gap = (hand_target.matrix_world.translation - world_bone_tail(armature, hand_name)).length
    object_gap = (crate_root.matrix_world.translation - hand_target.matrix_world.translation).length
    if grip_gap > tolerance:
        raise RuntimeError(f"Hand misses crate grip by {grip_gap:.3f}m (limit {tolerance:.3f}m)")
    if object_gap > 0.02:
        raise RuntimeError(f"Crate grip root misses IK target by {object_gap:.3f}m")
    record(
        "hand_crate_contact",
        True,
        f"hand-to-grip={grip_gap:.3f}m; prop-to-target={object_gap:.3f}m",
        {"hand_to_grip_m": round(grip_gap, 4), "prop_to_target_m": round(object_gap, 4)}
    )

    follow_errors = []
    for frame in (contact + 3, contact + 8, lift, hold, min(scene.frame_end, hold + 20)):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        target_to_hand = (hand_target.matrix_world.translation - world_bone_tail(armature, hand_name)).length
        prop_to_target = (crate_root.matrix_world.translation - hand_target.matrix_world.translation).length
        follow_errors.append((target_to_hand, prop_to_target))
    max_hand_error = max(pair[0] for pair in follow_errors)
    max_prop_error = max(pair[1] for pair in follow_errors)
    if max_hand_error > tolerance:
        raise RuntimeError(f"Hand does not stay on the prop during the lift: max gap={max_hand_error:.3f}m")
    if max_prop_error > 0.02:
        raise RuntimeError(f"Crate slips away from the hand target: max gap={max_prop_error:.3f}m")
    record(
        "continuous_pickup_attachment",
        True,
        f"max hand gap={max_hand_error:.3f}m; max prop gap={max_prop_error:.3f}m",
        {"max_hand_to_target_m": round(max_hand_error, 4), "max_prop_to_target_m": round(max_prop_error, 4)}
    )

    scene.frame_set(1)
    bpy.context.view_layer.update()
    OUT.mkdir(parents=True, exist_ok=True)
    report = {
        "status": "passed",
        "validator_version": "2.0",
        "scene": "fern_character_pickup_test",
        "frames": scene.frame_end,
        "fps": scene.render.fps,
        "resolution": [scene.render.resolution_x, scene.render.resolution_y],
        "checks": checks,
        "metrics": metrics,
    }
    (OUT / "scene_validation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("[QUALITY GATES] PASS")
    for item in checks:
        print(f"[PASS] {item['name']}: {item['detail']}")
    print(f"[QUALITY GATES] Report: {OUT / 'scene_validation.json'}")

if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        raise
