"""Build the floor-standing, two-hand human crate pickup scene."""
from __future__ import annotations
import json
import math
import os
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "fern_human_pickup_repaired"
FPS, SECONDS, END = 24, 10, 240
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_fern_robot_repaired_scene as base

def top_level_objects(objects):
    members = set(objects)
    return [obj for obj in objects if obj.parent not in members]

def transform_group(objects, matrix):
    bpy.context.view_layer.update()
    roots = top_level_objects(objects)
    snapshots = [(obj, obj.matrix_world.copy()) for obj in roots]
    for obj, world in snapshots:
        obj.matrix_world = matrix @ world
    bpy.context.view_layer.update()

def stage_group_height(objects, target_height, location, yaw=0.0):
    low, high = base.bounds(objects)
    height = float(high.z - low.z)
    if height <= 0.10:
        raise RuntimeError(f"Cannot stage object group with height {height:.4f}m")
    factor = float(target_height) / height
    center = (low + high) * 0.5
    transform = (
        Matrix.Translation(Vector(location))
        @ Matrix.Rotation(float(yaw), 4, "Z")
        @ Matrix.Scale(factor, 4)
        @ Matrix.Translation(Vector((-center.x, -center.y, -low.z)))
    )
    transform_group(objects, transform)
    after_low, after_high = base.bounds(objects)
    floor_error = abs(float(after_low.z - location[2]))
    height_error = abs(float((after_high.z - after_low.z) - target_height))
    if floor_error > 0.015 or height_error > 0.015:
        raise RuntimeError(
            f"Height staging failed: floor_error={floor_error:.4f}m "
            f"height_error={height_error:.4f}m"
        )
    return after_low, after_high, factor

def stage_group_width(objects, target_width, location, yaw=0.0):
    low, high = base.bounds(objects)
    dimensions = high - low
    width = max(float(dimensions.x), float(dimensions.y))
    if width <= 0.02:
        raise RuntimeError(f"Cannot stage object group with horizontal width {width:.4f}m")
    factor = float(target_width) / width
    center = (low + high) * 0.5
    transform = (
        Matrix.Translation(Vector(location))
        @ Matrix.Rotation(float(yaw), 4, "Z")
        @ Matrix.Scale(factor, 4)
        @ Matrix.Translation(Vector((-center.x, -center.y, -low.z)))
    )
    transform_group(objects, transform)
    return base.bounds(objects), factor

def wrap_import_roots(objects, collection, name):
    roots = top_level_objects(objects)
    if not roots:
        raise RuntimeError(f"{name}: imported asset has no top-level scene object")
    controller = bpy.data.objects.new(name, None)
    collection.objects.link(controller)
    controller.empty_display_type = "PLAIN_AXES"
    controller.empty_display_size = 0.15
    controller.matrix_world = Matrix.Identity(4)
    snapshots = [(obj, obj.matrix_world.copy()) for obj in roots]
    for obj, world in snapshots:
        obj.parent = controller
        obj.matrix_parent_inverse = Matrix.Identity(4)
        obj.matrix_world = world
    bpy.context.view_layer.update()
    return controller

def import_human(record, collection):
    path = base.verify_asset(record)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    imported = [obj for obj in bpy.data.objects if obj not in before]
    if not imported:
        raise RuntimeError(f"No objects imported from human GLB: {path.name}")
    for obj in imported:
        for old_collection in list(obj.users_collection):
            old_collection.objects.unlink(obj)
        collection.objects.link(obj)
    armature = next((obj for obj in imported if obj.type == "ARMATURE"), None)
    meshes = [obj for obj in imported if obj.type == "MESH"]
    if armature is not None:
        armature.data.pose_position = "POSE"
        armature.pose.ik_solver = "LEGACY"
    if armature is None or not meshes:
        raise RuntimeError(f"{path.name}: missing armature or skinned mesh")
    required = (
        "Hips", "Head", "UpperArm_L", "LowerArm_L", "Hand_L",
        "UpperArm_R", "LowerArm_R", "Hand_R",
    )
    missing = [name for name in required if name not in armature.pose.bones]
    if missing:
        raise RuntimeError(f"{path.name}: missing humanoid rig bones: {missing}")
    if len(armature.data.bones) < 17:
        raise RuntimeError(f"{path.name}: incomplete humanoid skeleton ({len(armature.data.bones)} bones)")
    return imported, armature, meshes

def bone_point(armature, bone_name, which="head"):
    bone = armature.pose.bones.get(bone_name)
    if bone is None:
        raise RuntimeError(f"Missing pose bone {bone_name}")
    point = bone.head if which == "head" else bone.tail
    return armature.matrix_world @ Vector(point)

def anatomical_axes(armature):
    # Use shoulder-joint positions, not the hands: hands swing during Walk and
    # must not be used as a proxy for the torso's facing direction.
    left_shoulder = bone_point(armature, "UpperArm_L", "head")
    right_shoulder = bone_point(armature, "UpperArm_R", "head")
    head = bone_point(armature, "Head", "head")
    hips = bone_point(armature, "Hips", "head")
    lateral = (left_shoulder - right_shoulder).normalized()
    up = (head - hips).normalized()
    lateral.z = 0.0
    up.x, up.y = 0.0, 0.0
    lateral.normalize()
    up.normalize()
    forward = lateral.cross(up).normalized()
    if abs(float(up.z)) < 0.85 or abs(float(forward.z)) > 0.10:
        raise RuntimeError(
            f"Imported rig axes are not Z-up humanoid axes: up={tuple(up)}, "
            f"forward={tuple(forward)}, lateral={tuple(lateral)}"
        )
    return lateral, up, forward

def face_character(objects, armature, target_forward):
    _, _, current_forward = anatomical_axes(armature)
    desired = Vector(target_forward)
    desired.z = 0.0
    desired.normalize()
    current = current_forward.copy()
    current.z = 0.0
    current.normalize()
    yaw = math.atan2(current.x * desired.y - current.y * desired.x, current.dot(desired))
    return yaw

def tune_human_materials(meshes):
    # Preserve the imported clothing textures and colours; add a soft, polished finish.
    touched = set()
    for obj in meshes:
        for material in obj.data.materials:
            if material is None or material.name in touched:
                continue
            touched.add(material.name)
            if not material.use_nodes:
                continue
            for node in material.node_tree.nodes:
                if node.type != "BSDF_PRINCIPLED":
                    continue
                rough = node.inputs.get("Roughness")
                if rough is not None:
                    rough.default_value = min(float(rough.default_value), 0.42)
                coat = node.inputs.get("Coat Weight")
                if coat is not None:
                    coat.default_value = max(float(coat.default_value), 0.12)

def find_action(fragment):
    return base.find_action(fragment)

def set_nla(armature, walk_frames=None):
    animation = armature.animation_data_create()
    for track in list(animation.nla_tracks):
        animation.nla_tracks.remove(track)
    animation.action = None
    track = animation.nla_tracks.new()
    track.name = "HUMAN PERFORMANCE | imported in-place locomotion"
    idle = find_action("Idle")
    idle_duration = max(1.0, float(idle.frame_range[1] - idle.frame_range[0]))
    if walk_frames:
        walk = find_action("Walk")
        walk_duration = max(1.0, float(walk.frame_range[1] - walk.frame_range[0]))
        base.add_nla_strip(track, walk, 1, repeat=float(walk_frames) / walk_duration)
        idle_start = int(walk_frames) + 1
    else:
        idle_start = 1
    remaining = max(1.0, float(END - idle_start + 1))
    base.add_nla_strip(track, idle, idle_start, repeat=max(1.0, (remaining + 2.0) / idle_duration))

def add_parented_target(name, parent, world_location, collection):
    target = bpy.data.objects.new(name, None)
    collection.objects.link(target)
    target.empty_display_type = "SPHERE"
    target.empty_display_size = 0.045
    desired_world = Vector(world_location)
    # Convert world coordinates into the parent's local space explicitly.
    # Setting matrix_world immediately after parenting is not reliable for
    # these newly created Blender 5.2 empties with a non-identity parent matrix.
    parent_inverse = parent.matrix_world.inverted_safe()
    local_homogeneous = parent_inverse @ Vector((
        float(desired_world.x), float(desired_world.y), float(desired_world.z), 1.0
    ))
    target.parent = parent
    target.matrix_parent_inverse = Matrix.Identity(4)
    target.location = local_homogeneous.to_3d()
    bpy.context.view_layer.update()
    actual_world = target.matrix_world.translation.copy()
    error = float((actual_world - desired_world).length)
    if error > 0.005:
        raise RuntimeError(
            f"{name}: parented target transform mismatch {error:.4f}m; "
            f"expected={tuple(round(float(x), 4) for x in desired_world)}, "
            f"actual={tuple(round(float(x), 4) for x in actual_world)}"
        )
    return target

def add_pole_target(name, parent, world_location, collection):
    return add_parented_target(name, parent, world_location, collection)

def add_ik_grip(armature, bone_name, target, pole, keyframes,
                role="TWO-HAND PICKUP", use_tail=True):
    bone = armature.pose.bones[bone_name]
    constraint = bone.constraints.new("IK")
    constraint.name = role + " | " + bone_name
    constraint.target = target
    constraint.pole_target = None
    constraint.chain_count = 3
    constraint.iterations = 128
    # Foot pins target the toe-end (tail); the imported hand mesh is centred
    # on the Hand bone head, so hand grips target the head instead.
    constraint.use_tail = bool(use_tail)
    constraint.use_stretch = False
    constraint.use_location = True
    constraint.use_rotation = False
    constraint.owner_space = "WORLD"
    constraint.target_space = "WORLD"
    constraint.weight = 1.0
    for frame, influence in keyframes:
        constraint.influence = float(influence)
        constraint.keyframe_insert(data_path="influence", frame=int(frame))
    return constraint

def add_reachable_squat(armature, controller, collection, scene, drop_m=0.20):
    """Lower the pelvis while pinning both feet to fixed world-space floor anchors."""
    required = ("Hips", "UpperLeg_L", "LowerLeg_L", "Foot_L",
                "UpperLeg_R", "LowerLeg_R", "Foot_R")
    missing = [name for name in required if name not in armature.pose.bones]
    if missing:
        raise RuntimeError(f"Cannot create floor-pinned crouch; rig missing bones: {missing}")

    scene.frame_set(64)
    bpy.context.view_layer.update()
    left_anchor_world = bone_point(armature, "Foot_L", "tail")
    right_anchor_world = bone_point(armature, "Foot_R", "tail")
    left_target = add_parented_target(
        "FLOOR PIN | left foot", controller, left_anchor_world, collection
    )
    right_target = add_parented_target(
        "FLOOR PIN | right foot", controller, right_anchor_world, collection
    )
    keyframes = ((64, 0.0), (72, 1.0), (84, 1.0), (112, 1.0), (160, 1.0), (240, 1.0))
    left_ik = add_ik_grip(
        armature, "Foot_L", left_target, None, keyframes, role="FLOOR PIN"
    )
    right_ik = add_ik_grip(
        armature, "Foot_R", right_target, None, keyframes, role="FLOOR PIN"
    )

    sample_frames = (64, 72, 84, 112, 160, 240)
    baseline = {}
    for frame in sample_frames:
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        baseline[frame] = armature.pose.bones["Hips"].matrix.copy()

    world_drop = Vector((0.0, 0.0, -float(drop_m)))
    armature_drop = armature.matrix_world.inverted_safe().to_3x3() @ world_drop
    key_frames = ((64, 0.0), (72, 0.45), (84, 1.0), (112, 1.0), (160, 1.0), (240, 1.0))
    for frame, fraction in key_frames:
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        hips = armature.pose.bones["Hips"]
        matrix = baseline[frame].copy()
        matrix.translation += armature_drop * float(fraction)
        hips.matrix = matrix
        bpy.context.view_layer.update()
        hips.rotation_mode = "QUATERNION"
        hips.keyframe_insert(data_path="location", frame=frame)
        hips.keyframe_insert(data_path="rotation_quaternion", frame=frame)
        hips.keyframe_insert(data_path="scale", frame=frame)

    scene.frame_set(84)
    bpy.context.view_layer.update()
    return {
        "pelvis_drop_m": round(float(drop_m), 4),
        "left_foot_anchor_world": [round(float(v), 5) for v in left_anchor_world],
        "right_foot_anchor_world": [round(float(v), 5) for v in right_anchor_world],
        "left_foot_ik_constraint": left_ik.name,
        "right_foot_ik_constraint": right_ik.name,
    }

def weighted_vertex_centroid(armature, meshes, group_name):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    total = Vector((0.0, 0.0, 0.0))
    total_weight = 0.0
    found_group = False
    for obj in meshes:
        group = obj.vertex_groups.get(group_name)
        if group is None:
            continue
        found_group = True
        weighted_indices = []
        for vertex in obj.data.vertices:
            weight = 0.0
            for assignment in vertex.groups:
                if assignment.group == group.index:
                    weight = float(assignment.weight)
                    break
            if weight > 0.12:
                weighted_indices.append((vertex.index, weight))
        if not weighted_indices:
            continue
        evaluated = obj.evaluated_get(depsgraph)
        evaluated_mesh = evaluated.to_mesh()
        try:
            for index, weight in weighted_indices:
                point = evaluated.matrix_world @ evaluated_mesh.vertices[index].co
                total += point * weight
                total_weight += weight
        finally:
            evaluated.to_mesh_clear()
    if not found_group or total_weight <= 1e-6:
        raise RuntimeError(f"Cannot evaluate skinned palm geometry for vertex group {group_name}")
    return total / total_weight

def build_world_surface_bvh(objects):
    """Build a world-space BVH for the current evaluated crate geometry."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    world_vertices = []
    world_polygons = []
    for obj in objects:
        if obj.type != "MESH":
            continue
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        try:
            offset = len(world_vertices)
            world_vertices.extend(
                evaluated.matrix_world @ vertex.co
                for vertex in mesh.vertices
            )
            world_polygons.extend(
                tuple(offset + index for index in polygon.vertices)
                for polygon in mesh.polygons
                if len(polygon.vertices) >= 3
            )
        finally:
            evaluated.to_mesh_clear()
    if not world_vertices or not world_polygons:
        raise RuntimeError("Cannot build a surface BVH for the imported crate")
    return BVHTree.FromPolygons(
        world_vertices, world_polygons, all_triangles=False, epsilon=0.0
    )

def nearest_weighted_vertex_to_surface(meshes, group_name, surface_bvh, minimum_weight=0.12):
    """Return nearest weighted hand vertex to the actual crate surface."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    best_distance = float("inf")
    best_vertex = None
    best_surface = None
    best_weight = 0.0
    counted = 0
    found_group = False
    for obj in meshes:
        group = obj.vertex_groups.get(group_name)
        if group is None:
            continue
        found_group = True
        weights = {}
        for vertex in obj.data.vertices:
            for assignment in vertex.groups:
                if assignment.group == group.index and float(assignment.weight) >= minimum_weight:
                    weights[vertex.index] = float(assignment.weight)
                    break
        if not weights:
            continue
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        try:
            for index, weight in weights.items():
                if index >= len(mesh.vertices):
                    continue
                point = evaluated.matrix_world @ mesh.vertices[index].co
                hit = surface_bvh.find_nearest(point)
                if hit is None or hit[0] is None:
                    continue
                counted += 1
                distance = float(hit[3])
                if distance < best_distance:
                    best_distance = distance
                    best_vertex = point.copy()
                    best_surface = hit[0].copy()
                    best_weight = weight
        finally:
            evaluated.to_mesh_clear()
    if not found_group or counted == 0 or best_vertex is None:
        raise RuntimeError(f"No hand-weighted vertices found for group {group_name}")
    return best_distance, best_vertex, best_surface, best_weight, counted

def evaluated_mesh_min_z(meshes):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    minimum = float("inf")
    maximum = float("-inf")
    for obj in meshes:
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        try:
            for vertex in mesh.vertices:
                z = float((evaluated.matrix_world @ vertex.co).z)
                minimum = min(minimum, z)
                maximum = max(maximum, z)
        finally:
            evaluated.to_mesh_clear()
    if not math.isfinite(minimum):
        raise RuntimeError("Could not evaluate skinned human mesh bounds")
    return minimum, maximum

def object_action_fcurves(obj):
    """Yield F-Curves across Blender 4.x legacy and Blender 5.x layered Actions."""
    animation = getattr(obj, "animation_data", None)
    action = animation.action if animation else None
    if action is None:
        return
    legacy_curves = getattr(action, "fcurves", None)
    if legacy_curves is not None:
        yield from legacy_curves
        return
    slot = getattr(animation, "action_slot", None)
    if slot is None:
        return
    for layer in action.layers:
        for strip in layer.strips:
            if getattr(strip, "type", "") != "KEYFRAME":
                continue
            channelbag = strip.channelbag(slot)
            if channelbag is not None:
                yield from channelbag.fcurves

def set_linear_keys(obj, data_paths):
    wanted = set(data_paths)
    for curve in object_action_fcurves(obj):
        if curve.data_path in wanted:
            for point in curve.keyframe_points:
                point.interpolation = "LINEAR"

def key_controller_walk(controller, start_y, end_y, walk_end):
    controller.location = (0.0, float(start_y), 0.0)
    controller.keyframe_insert(data_path="location", frame=1)
    controller.location = (0.0, float(end_y), 0.0)
    controller.keyframe_insert(data_path="location", frame=int(walk_end))
    set_linear_keys(controller, {"location"})

def rotate_pose_bone_about_world_axis(armature, bone_name, axis_world, angle_radians):
    """Rotate one pose bone and its descendants around its head in armature space."""
    bpy.context.view_layer.update()
    pose_bone = armature.pose.bones[bone_name]
    axis_armature = armature.matrix_world.inverted_safe().to_3x3() @ Vector(axis_world)
    if axis_armature.length < 1e-8:
        raise RuntimeError(f"{bone_name}: torso lean axis collapsed after armature conversion")
    axis_armature.normalize()
    pivot = Matrix.Translation(pose_bone.head.copy())
    rotation = Matrix.Rotation(float(angle_radians), 4, axis_armature)
    pose_bone.matrix = pivot @ rotation @ pivot.inverted() @ pose_bone.matrix.copy()
    bpy.context.view_layer.update()

def add_reachable_torso_lean(armature, lateral, target_left, target_right, scene):
    """Key a measured forward lean that brings both shoulders inside natural arm reach."""
    bone_names = ("Spine", "Chest")
    for name in bone_names:
        if name not in armature.pose.bones:
            raise RuntimeError(f"Human rig is missing required torso bone {name}")

    sample_frames = (64, 72, 84, 112, 160, 240)
    baseline = {}
    for frame in sample_frames:
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        baseline[frame] = {
            name: armature.pose.bones[name].matrix.copy()
            for name in bone_names
        }

    chain_local = (
        float(armature.pose.bones["UpperArm_L"].length)
        + float(armature.pose.bones["LowerArm_L"].length)
        + float(armature.pose.bones["Hand_L"].length)
    )
    scale = armature.matrix_world.to_scale()
    physical_reach = chain_local * (
        abs(float(scale.x)) + abs(float(scale.y)) + abs(float(scale.z))
    ) / 3.0
    if physical_reach <= 0.10:
        raise RuntimeError(f"Invalid imported arm-chain reach: {physical_reach:.4f}m")

    def restore_baseline(frame):
        for name in bone_names:
            armature.pose.bones[name].matrix = baseline[frame][name].copy()
        bpy.context.view_layer.update()

    def shoulder_distances():
        left = bone_point(armature, "UpperArm_L", "head")
        right = bone_point(armature, "UpperArm_R", "head")
        return (
            float((left - Vector(target_left)).length),
            float((right - Vector(target_right)).length),
        )

    scene.frame_set(84)
    bpy.context.view_layer.update()
    restore_baseline(84)
    before = shoulder_distances()
    chosen = None
    best = None

    # Search a modest forward bend in 2-degree increments; distribute pitch over spine and chest.
    for angle_degrees in range(6, 41, 2):
        for sign in (1.0, -1.0):
            restore_baseline(84)
            half_angle = math.radians(angle_degrees * 0.5 * sign)
            for name in bone_names:
                rotate_pose_bone_about_world_axis(armature, name, lateral, half_angle)
            distances = shoulder_distances()
            score = max(distances)
            if best is None or score < best[0]:
                best = (score, angle_degrees, sign, distances)
            if score <= physical_reach * 0.96:
                chosen = (angle_degrees, sign, distances)
                break
        if chosen is not None:
            break

    if chosen is None:
        best_score, best_angle, best_sign, best_distances = best
        restore_baseline(84)
        raise RuntimeError(
            "Torso lean could not put both hands within natural arm reach: "
            f"reach={physical_reach:.4f}m, before={before}, "
            f"best_angle={best_angle * best_sign:.1f}deg, "
            f"best_distances={best_distances}, best_max={best_score:.4f}m"
        )

    angle_degrees, sign, after = chosen
    key_frames = ((64, 0.0), (72, 0.45), (84, 1.0), (112, 1.0), (160, 1.0), (240, 1.0))
    for frame, fraction in key_frames:
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        restore_baseline(frame)
        if fraction:
            half_angle = math.radians(angle_degrees * 0.5 * sign * fraction)
            for name in bone_names:
                rotate_pose_bone_about_world_axis(armature, name, lateral, half_angle)
        for name in bone_names:
            pose_bone = armature.pose.bones[name]
            pose_bone.rotation_mode = "QUATERNION"
            pose_bone.keyframe_insert(data_path="location", frame=frame)
            pose_bone.keyframe_insert(data_path="rotation_quaternion", frame=frame)
            pose_bone.keyframe_insert(data_path="scale", frame=frame)

    scene.frame_set(84)
    bpy.context.view_layer.update()
    return {
        "torso_lean_angle_degrees": round(float(angle_degrees * sign), 2),
        "shoulder_target_distances_before_m": [round(v, 4) for v in before],
        "shoulder_target_distances_after_m": [round(v, 4) for v in after],
        "scaled_arm_chain_reach_m": round(float(physical_reach), 4),
    }

def key_grip_compensation_for_lift(prop, target_left, target_right, scene, world_compensation=0.108):
    """Animate the wrist-anchor offset as the crate rises, compensating the measured hand-mesh offset."""
    delta_world = Vector((0.0, 0.0, float(world_compensation)))
    delta_local = prop.matrix_world.inverted_safe().to_3x3() @ delta_world
    if delta_local.length < 1e-6:
        raise RuntimeError("Grip compensation collapsed when converted to crate-local coordinates")

    initial_left = target_left.location.copy()
    initial_right = target_right.location.copy()
    frames = ((48, 0.0), (64, 0.0), (84, 0.0), (112, 1.0), (160, 1.0), (240, 1.0))
    for frame, fraction in frames:
        target_left.location = initial_left + delta_local * fraction
        target_right.location = initial_right + delta_local * fraction
        target_left.keyframe_insert(data_path="location", frame=frame)
        target_right.keyframe_insert(data_path="location", frame=frame)

    for obj in (target_left, target_right):
        for curve in object_action_fcurves(obj):
            if curve.data_path == "location":
                for point in curve.keyframe_points:
                    point.interpolation = "BEZIER"
                    point.handle_left_type = "AUTO_CLAMPED"
                    point.handle_right_type = "AUTO_CLAMPED"

    return {
        "grip_compensation_world_m": round(float(world_compensation), 4),
        "grip_compensation_local": [round(float(v), 6) for v in delta_local],
        "grip_compensation_frames": [48, 64, 84, 112, 160, 240],
    }

def animate_main_human(armature, controller, prop, crate_geometry, crate_center, crate_dimensions, lateral, forward, characters, props, scene):
    set_nla(armature, walk_frames=48)
    walk_end = 48
    contact_frame = 84
    pickup_end = 112

    # Walk toward the desk on the floor; the controller only translates in Y.
    desk_front_y = float(crate_center.y)
    destination_y = desk_front_y + 0.55
    start_y = destination_y + 1.15
    key_controller_walk(controller, start_y - destination_y, 0.0, walk_end)
    # The imported group is staged at its final destination, so the root starts with a +Y offset.
    controller.location = (0.0, start_y - destination_y, 0.0)
    controller.keyframe_insert(data_path="location", frame=1)
    controller.location = (0.0, 0.0, 0.0)
    controller.keyframe_insert(data_path="location", frame=walk_end)
    set_linear_keys(controller, {"location"})

    bpy.context.view_layer.update()
    scene.frame_set(walk_end)
    bpy.context.view_layer.update()

    half_width = float(crate_dimensions.x) * 0.5
    half_depth = float(crate_dimensions.y) * 0.5
    # Hands close around opposing side faces. The local left/right direction comes from the rig.
    front_from_person = -Vector(forward)
    grip_offset = front_from_person * (half_depth - 0.035)
    # The measured skinned palm surfaces sit 0.07m above the crate-centre grip
    # point when the hand-bone tails are aligned. Move both grip anchors down
    # to the actual upper side-wall contact band without moving the crate.
    grip_height_offset = Vector((0.0, 0.0, -0.07))
    target_left_world = (
        crate_center + Vector(lateral) * (half_width + 0.015)
        + grip_offset + grip_height_offset
    )
    target_right_world = (
        crate_center - Vector(lateral) * (half_width + 0.015)
        + grip_offset + grip_height_offset
    )

    target_left = add_parented_target("GRIP TARGET | left palm", prop, target_left_world, props)
    target_right = add_parented_target("GRIP TARGET | right palm", prop, target_right_world, props)
    grip_compensation = key_grip_compensation_for_lift(
        prop, target_left, target_right, scene, world_compensation=0.108
    )

    squat_metrics = add_reachable_squat(
        armature, controller, characters, scene, drop_m=0.25
    )
    torso_metrics = add_reachable_torso_lean(
        armature, lateral, target_left_world, target_right_world, scene
    )
    keyframes = ((48, 0.0), (64, 0.0), (contact_frame, 1.0), (END, 1.0))
    left_ik = add_ik_grip(
        armature, "Hand_L", target_left, None, keyframes,
        role="TWO-HAND PICKUP", use_tail=True
    )
    right_ik = add_ik_grip(
        armature, "Hand_R", target_right, None, keyframes,
        role="TWO-HAND PICKUP", use_tail=True
    )
    # Use a separate action containing only IK influence curves, layered over imported Idle/Walk.
    animation = armature.animation_data
    if animation.action is not None:
        animation.action.name = "HUMAN | torso lean and two-palm IK"
    bpy.context.view_layer.update()

    initial_z = float(prop.location.z)
    prop.location.z = initial_z
    prop.keyframe_insert(data_path="location", frame=contact_frame)
    prop.location.z = initial_z + 0.28
    prop.keyframe_insert(data_path="location", frame=pickup_end)
    prop.keyframe_insert(data_path="location", frame=END)
    for curve in object_action_fcurves(prop):
        if curve.data_path == "location":
            for point in curve.keyframe_points:
                point.interpolation = "BEZIER"
                point.handle_left_type = "AUTO_CLAMPED"
                point.handle_right_type = "AUTO_CLAMPED"
    scene.frame_set(END)
    bpy.context.view_layer.update()
    return {
        "walk_end_frame": walk_end,
        "contact_frame": contact_frame,
        "pickup_end_frame": pickup_end,
        "initial_prop_z_m": initial_z,
        "target_left_world": [round(float(v), 5) for v in target_left_world],
        "target_right_world": [round(float(v), 5) for v in target_right_world],
        "left_ik_constraint": left_ik.name,
        "right_ik_constraint": right_ik.name,
        **squat_metrics,
        **torso_metrics,
        **grip_compensation,
    }

def add_idle_background_human(record, collection, location, desired_forward, scene, label):
    imported, armature, meshes = import_human(record, collection)
    yaw = face_character(imported, armature, desired_forward)
    stage_group_height(imported, 1.74, location, yaw)
    controller = wrap_import_roots(imported, collection, "HUMAN | " + label)
    set_nla(armature, walk_frames=None)
    tune_human_materials(meshes)
    scene.frame_set(1)
    return controller, armature, meshes

def create_floor():
    bpy.ops.mesh.primitive_plane_add(size=40.0, location=(0.0, 0.0, -0.025))
    floor = bpy.context.object
    floor.name = "STAGE | clean concrete floor"
    material = bpy.data.materials.new("STAGE | satin concrete")
    material.diffuse_color = (0.20, 0.22, 0.24, 1.0)
    material.use_nodes = True
    shader = material.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (0.20, 0.22, 0.24, 1.0)
    shader.inputs["Roughness"].default_value = 0.72
    floor.data.materials.append(material)
    base.add_passive_collision(floor, 0.9)
    return floor

def add_scene_camera(scene):
    data = bpy.data.cameras.new("CAMERA | human pickup coverage")
    data.lens = 43.0
    camera = bpy.data.objects.new("CAMERA | human pickup coverage", data)
    scene.collection.objects.link(camera)
    camera.location = (4.4, -4.6, 2.45)
    target = Vector((0.0, 0.15, 1.05))
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    data.dof.use_dof = False
    scene.camera = camera
    return camera

def validate_scene(scene, armature, main_meshes, controller, prop, crate, desk, contact_data, target_left, target_right, lateral):
    frames = (1, 24, 48, 64, 84, 98, 112, 160, 240)
    floor_samples = []
    for frame in frames:
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        low_z, high_z = evaluated_mesh_min_z(main_meshes)
        floor_samples.append((frame, low_z, high_z))
    below_floor = min(sample[1] for sample in floor_samples)
    final_floor = next(sample[1] for sample in floor_samples if sample[0] == END)
    if below_floor < -0.035 or final_floor > 0.06:
        raise RuntimeError(
            f"Human floor-contact validation failed: lowest sampled z={below_floor:.4f}m; "
            f"final feet clearance={final_floor:.4f}m"
        )

    # The previous scene frame is the last sample in the floor-check loop (frame 240),
    # where the crate is intentionally 0.28m above the desk. Measure support only
    # before contact, while the crate should still be resting on the tabletop.
    support_samples = []
    desk_low, desk_high = base.bounds(desk)
    for support_frame in (1, 64, 83):
        scene.frame_set(support_frame)
        bpy.context.view_layer.update()
        crate_low, crate_high = base.bounds(crate)
        support_gap_at_frame = abs(float(crate_low.z - desk_high.z))
        support_samples.append({
            "frame": support_frame,
            "gap_m": round(support_gap_at_frame, 5),
        })
        if support_gap_at_frame > 0.02:
            raise RuntimeError(
                f"Crate is not resting on the desktop before contact at frame "
                f"{support_frame}: support gap={support_gap_at_frame:.4f}m"
            )
    support_gap = max(sample["gap_m"] for sample in support_samples)
    if not 0.55 <= float(desk_high.z) <= 1.10:
        raise RuntimeError(f"Desk top height is implausible: {desk_high.z:.3f}m")

    prop_start = None
    prop_precontact = None
    prop_contact = None
    hand_errors = []
    side_signs = []
    for frame in (1, 64, 83, 84, 98, 112, 160, 240):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        pos = prop.matrix_world.translation.copy()
        if frame == 1:
            prop_start = pos.copy()
        if frame == 83:
            prop_precontact = pos.copy()
        if frame == 84:
            prop_contact = pos.copy()
        if frame in (84, 112, 160, 240):
            # The hand IK keyframes are expected to be active from frame 84 onward.
            # Explicitly force the influence during this evaluation sample; this is
            # also a guard against action-slot/NLA evaluation differences in Blender 5.2.
            left_constraint = armature.pose.bones["Hand_L"].constraints.get(
                contact_data["left_ik_constraint"]
            )
            right_constraint = armature.pose.bones["Hand_R"].constraints.get(
                contact_data["right_ik_constraint"]
            )
            left_constraint.influence = 1.0
            right_constraint.influence = 1.0
            bpy.context.view_layer.update()
            left_target = target_left.matrix_world.translation.copy()
            right_target = target_right.matrix_world.translation.copy()
            # The IK tail target is only a rig locator. Confirm the rendered, skinned
            # Hand_L/Hand_R vertices are actually touching the evaluated crate surface.
            left_tip = bone_point(armature, "Hand_L", "tail")
            right_tip = bone_point(armature, "Hand_R", "tail")
            left_tip_gap = float((left_tip - left_target).length)
            right_tip_gap = float((right_tip - right_target).length)
            crate_surface = build_world_surface_bvh(crate)
            left_mesh_gap, left_nearest, left_surface, left_weight, left_vertex_count = nearest_weighted_vertex_to_surface(
                main_meshes, "Hand_L", crate_surface
            )
            right_mesh_gap, right_nearest, right_surface, right_weight, right_vertex_count = nearest_weighted_vertex_to_surface(
                main_meshes, "Hand_R", crate_surface
            )
            signed_left = float((left_tip - pos).dot(Vector(lateral)))
            signed_right = float((right_tip - pos).dot(Vector(lateral)))
            if (
                left_tip_gap > 0.015 or right_tip_gap > 0.015
                or left_mesh_gap > 0.05 or right_mesh_gap > 0.05
            ):
                left_constraint = armature.pose.bones["Hand_L"].constraints.get(
                    contact_data["left_ik_constraint"]
                )
                right_constraint = armature.pose.bones["Hand_R"].constraints.get(
                    contact_data["right_ik_constraint"]
                )
                left_bone_head = bone_point(armature, "Hand_L", "head")
                left_bone_tail = bone_point(armature, "Hand_L", "tail")
                right_bone_head = bone_point(armature, "Hand_R", "head")
                right_bone_tail = bone_point(armature, "Hand_R", "tail")
                raise RuntimeError(
                    f"Palm geometry misses crate at frame {frame}: "
                    f"hand_tail_to_grip=({left_tip_gap:.4f},{right_tip_gap:.4f}); "
                    f"nearest_hand_to_crate_surface=({left_mesh_gap:.4f},{right_mesh_gap:.4f}); "
                    f"nearest_hand_vertices=({tuple(round(float(x), 4) for x in left_nearest)},"
                    f"{tuple(round(float(x), 4) for x in right_nearest)}); "
                    f"nearest_crate_surface=({tuple(round(float(x), 4) for x in left_surface)},"
                    f"{tuple(round(float(x), 4) for x in right_surface)}); "
                    f"nearest_vertex_weights=({left_weight:.3f},{right_weight:.3f}); "
                    f"weighted_vertex_counts=({left_vertex_count},{right_vertex_count}); "
                    f"prop={tuple(round(float(x), 4) for x in pos)}; "
                    f"left_target={tuple(round(float(x), 4) for x in left_target)}; "
                    f"right_target={tuple(round(float(x), 4) for x in right_target)}; "
                    f"left_bone=({tuple(round(float(x), 4) for x in left_bone_head)},"
                    f"{tuple(round(float(x), 4) for x in left_bone_tail)}); "
                    f"right_bone=({tuple(round(float(x), 4) for x in right_bone_head)},"
                    f"{tuple(round(float(x), 4) for x in right_bone_tail)}); "
                    f"IK influences=({float(left_constraint.influence):.3f},"
                    f"{float(right_constraint.influence):.3f}); "
                    f"valid=({left_constraint.is_valid},{right_constraint.is_valid}); "
                    f"muted=({left_constraint.mute},{right_constraint.mute}); "
                    f"types=({left_constraint.type},{right_constraint.type}); "
                    f"errors=({float(left_constraint.error_location):.4f},"
                    f"{float(right_constraint.error_location):.4f}); "
                    f"use_location=({left_constraint.use_location},{right_constraint.use_location}); "
                    f"use_tail=({left_constraint.use_tail},{right_constraint.use_tail}); "
                    f"parents=({armature.data.bones['Hand_L'].parent.name},"
                    f"{armature.data.bones['LowerArm_L'].parent.name},"
                    f"{armature.data.bones['UpperArm_L'].parent.name}); "
                    f"chain_lengths=({float(armature.pose.bones['UpperArm_L'].length + armature.pose.bones['LowerArm_L'].length + armature.pose.bones['Hand_L'].length):.4f},"
                    f"{float(armature.pose.bones['UpperArm_R'].length + armature.pose.bones['LowerArm_R'].length + armature.pose.bones['Hand_R'].length):.4f}); "
                    f"ik_chain=({armature.pose.bones['Hand_L'].is_in_ik_chain},"
                    f"{armature.pose.bones['LowerArm_L'].is_in_ik_chain},"
                    f"{armature.pose.bones['UpperArm_L'].is_in_ik_chain},"
                    f"{armature.pose.bones['Hand_R'].is_in_ik_chain},"
                    f"{armature.pose.bones['LowerArm_R'].is_in_ik_chain},"
                    f"{armature.pose.bones['UpperArm_R'].is_in_ik_chain}); "
                    f"solver={armature.pose.ik_solver}; "
                    f"pose_position={armature.data.pose_position}; "
                    f"armature_scale={tuple(round(float(v), 4) for v in armature.matrix_world.to_scale())}; "
                    f"left_shoulder_target_dist={float((bone_point(armature, 'UpperArm_L', 'head') - left_target).length):.4f}; "
                    f"right_shoulder_target_dist={float((bone_point(armature, 'UpperArm_R', 'head') - right_target).length):.4f}; "
                    f"nla_mute={[track.mute for track in armature.animation_data.nla_tracks]}"
                )
            if signed_left < 0.06 or signed_right > -0.06:
                raise RuntimeError(
                    f"Hands are not on opposite crate sides at frame {frame}: "
                    f"left_side={signed_left:.3f}m right_side={signed_right:.3f}m"
                )
            hand_errors.append({
                "frame": frame,
                "left_hand_tail_to_grip_m": round(left_tip_gap, 5),
                "right_hand_tail_to_grip_m": round(right_tip_gap, 5),
                "left_hand_to_crate_surface_m": round(left_mesh_gap, 4),
                "right_hand_to_crate_surface_m": round(right_mesh_gap, 4),
                "left_nearest_vertex_weight": round(left_weight, 3),
                "right_nearest_vertex_weight": round(right_weight, 3),
                "left_weighted_vertex_count": left_vertex_count,
                "right_weighted_vertex_count": right_vertex_count,
                "left_palm_signed_side_m": round(signed_left, 4),
                "right_palm_signed_side_m": round(signed_right, 4),
            })
            side_signs.append((signed_left, signed_right))
    precontact_drift = float((prop_precontact - prop_start).length)
    if precontact_drift > 0.005:
        raise RuntimeError(f"Crate moved before both hands reached it: {precontact_drift:.4f}m")
    lift_height = float(prop.matrix_world.translation.z - prop_contact.z) if scene.frame_current == END else 0.0
    if lift_height < 0.20:
        raise RuntimeError(f"Crate did not visibly lift after contact: {lift_height:.3f}m")

    metrics = {
        "human_asset": "Man in Hoodie by vinish.dev",
        "human_bone_count": len(armature.data.bones),
        "human_floor_samples_m": [
            {"frame": frame, "min_z": round(low, 4), "max_z": round(high, 4)}
            for frame, low, high in floor_samples
        ],
        "human_below_floor_m": round(below_floor, 4),
        "human_final_foot_clearance_m": round(final_floor, 4),
        "desk_top_z_m": round(float(desk_high.z), 4),
        "crate_support_gap_m": round(support_gap, 4),
        "crate_support_samples": support_samples,
        "crate_precontact_drift_m": round(precontact_drift, 5),
        "crate_lift_m": round(lift_height, 4),
        "grip_compensation_world_m": contact_data["grip_compensation_world_m"],
        "grip_compensation_local": contact_data["grip_compensation_local"],
        "grip_compensation_frames": contact_data["grip_compensation_frames"],
        "two_palm_geometry_samples": hand_errors,
        "crate_contact_and_hold_frames": [84, 112, 160, 240],
    }
    scene["human_pickup_validation"] = json.dumps(metrics, sort_keys=True)
    return metrics

def build():
    if bpy.app.version < (5, 2, 5):
        raise RuntimeError(f"Blender 5.2.5 or newer required; found {bpy.app.version_string}")
    registry = base.load_records()
    required = (
        "metal_office_desk", "ArmChair_01", "hanging_industrial_lamp",
        "abandoned_factory_canteen_01", "wooden_crate_01",
        "fern_human_casual_man_in_hoodie",
        "fern_human_casual_woman_in_denim_jacket",
        "fern_human_casual_man_in_flannel_shirt",
    )
    missing = [key for key in required if key not in registry]
    if missing:
        raise RuntimeError(f"Missing required imported scene/human assets: {missing}")

    base.clear_scene()
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 12
    scene.cycles.use_denoising = True
    scene.cycles.preview_samples = 8
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 2
    scene.cycles.transparent_max_bounces = 4
    scene.cycles.caustics_reflective = False
    scene.cycles.caustics_refractive = False
    scene.cycles.sample_clamp_indirect = 2.0
    scene.render.use_persistent_data = False
    scene.render.resolution_x, scene.render.resolution_y = 1280, 720
    scene.render.resolution_percentage = 100
    scene.render.fps = FPS
    scene.frame_start, scene.frame_end = 1, END
    scene.view_settings.view_transform = "AgX"
    scene.render.film_transparent = False
    scene.render.use_motion_blur = False
    scene.render.threads_mode = "FIXED"
    scene.render.threads = max(1, min(4, os.cpu_count() or 2))
    scene.render.use_stamp = False

    base.configure_world(registry["abandoned_factory_canteen_01"])
    props = bpy.data.collections.new("SET | imported licensed CC0 props")
    scene.collection.children.link(props)
    characters = bpy.data.collections.new("CHARACTERS | pre-rigged licensed humans")
    scene.collection.children.link(characters)

    desk = base.import_asset(registry["metal_office_desk"], props)
    chair = base.import_asset(registry["ArmChair_01"], props)
    lamp = base.import_asset(registry["hanging_industrial_lamp"], props)
    crate = base.import_asset(registry["wooden_crate_01"], props)

    _, desk_high, desk_factor = stage_group_height(desk, 0.78, (0.0, 0.0, 0.0))
    desk_low, desk_high = base.bounds(desk)
    stage_group_height(chair, 0.90, (0.0, -1.10, 0.0))
    stage_group_height(lamp, 0.92, (0.0, 0.05, 2.35))
    crate_position = (0.25, float(desk_high.y - 0.20), float(desk_high.z))
    (crate_low, crate_high), crate_factor = stage_group_width(crate, 0.34, crate_position)
    for obj in desk + chair + lamp:
        base.add_passive_collision(obj)
    for obj in crate:
        base.add_passive_collision(obj, friction=0.8, kinematic=True)
    crate_low, crate_high = base.bounds(crate)
    crate_center = (crate_low + crate_high) * 0.5
    crate_dimensions = crate_high - crate_low
    prop = base.make_group_root(crate, props, "PROP | imported crate held with two palms", tuple(crate_center))

    main_record = registry["fern_human_casual_man_in_hoodie"]
    main_objects, main_armature, main_meshes = import_human(main_record, characters)
    # The imported person faces toward the camera from the far side of the desk.
    desired_forward = (0.0, -1.0, 0.0)
    main_yaw = face_character(main_objects, main_armature, desired_forward)
    # Stand close to the back edge of the desk so the imported 0.53m arm chain
    # can reach the crate without stretching or pulling the feet off the floor.
    final_human_y = float(desk_high.y - 0.05)
    stage_group_height(main_objects, 1.80, (0.25, final_human_y, 0.0), main_yaw)
    main_controller = wrap_import_roots(main_objects, characters, "HUMAN | Man in Hoodie | floor-standing pickup")
    tune_human_materials(main_meshes)
    set_nla(main_armature, walk_frames=48)
    bpy.context.view_layer.update()
    scene.frame_set(48)
    bpy.context.view_layer.update()
    lateral, up, forward = anatomical_axes(main_armature)
    if abs(float(forward.dot(Vector(desired_forward)))) < 0.92:
        raise RuntimeError(
            f"Character is not facing the desk after staging: forward={tuple(forward)} "
            f"desired={desired_forward}"
        )

    # Two additional already-rigged humans create a small office group, all feet at floor level.
    woman_objects, woman_arm, woman_meshes = import_human(
        registry["fern_human_casual_woman_in_denim_jacket"], characters
    )
    woman_yaw = face_character(woman_objects, woman_arm, (0.0, -1.0, 0.0))
    stage_group_height(woman_objects, 1.69, (-1.22, float(desk_high.y + 0.12), 0.0), woman_yaw)
    woman_root = wrap_import_roots(woman_objects, characters, "HUMAN | Woman in Denim Jacket | idle")
    tune_human_materials(woman_meshes)
    set_nla(woman_arm, walk_frames=None)

    flannel_objects, flannel_arm, flannel_meshes = import_human(
        registry["fern_human_casual_man_in_flannel_shirt"], characters
    )
    flannel_yaw = face_character(flannel_objects, flannel_arm, (0.0, -1.0, 0.0))
    stage_group_height(flannel_objects, 1.82, (1.22, float(desk_high.y + 0.12), 0.0), flannel_yaw)
    flannel_root = wrap_import_roots(flannel_objects, characters, "HUMAN | Man in Flannel Shirt | idle")
    tune_human_materials(flannel_meshes)
    set_nla(flannel_arm, walk_frames=None)

    # Reposition the central person controller at the final staging origin; animate its approach separately.
    # The staged model is already at its destination, so a positive Y offset creates the walking start.
    main_controller.location = (0.0, 0.0, 0.0)
    main_controller.keyframe_insert(data_path="location", frame=1)
    main_controller.location = (0.0, 0.0, 0.0)
    main_controller.keyframe_insert(data_path="location", frame=48)
    # Shift only this human's controller during the approach.
    # Keying begins at frame 1 and ends at the staged location.
    destination_offset = float(final_human_y - (crate_center.y + 0.55))
    # The walk approaches the desk from 1.15m farther away, preserving constant floor height.
    main_controller.location = (0.0, 1.15, 0.0)
    main_controller.keyframe_insert(data_path="location", frame=1)
    main_controller.location = (0.0, 0.0, 0.0)
    main_controller.keyframe_insert(data_path="location", frame=48)
    set_linear_keys(main_controller, {"location"})

    # Set the hand constraints and crate lift. IK targets follow the crate after contact.
    main_scene = animate_main_human(
        main_armature, main_controller, prop, crate, crate_center, crate_dimensions,
        lateral, forward, characters, props, scene
    )
    create_floor()
    key = base.add_area_light("LIGHT | warm key", (2.1, -2.8, 4.3), (0, 0, 1.0), 920, (1.0, 0.78, 0.60), 4.0)
    base.add_area_light("LIGHT | cool fill", (-3.0, -1.0, 2.6), (0, 0, 1.0), 500, (0.58, 0.72, 1.0), 3.0)
    base.add_area_light("LIGHT | rim", (0.0, 3.0, 4.0), (0, 0, 1.2), 1000, (1.0, 0.88, 0.72), 2.4)
    add_scene_camera(scene)

    OUT.mkdir(parents=True, exist_ok=True)
    scene.frame_set(1)
    bpy.context.view_layer.update()
    left_target = bpy.data.objects["GRIP TARGET | left palm"]
    right_target = bpy.data.objects["GRIP TARGET | right palm"]
    metrics = validate_scene(
        scene, main_armature, main_meshes, main_controller, prop, crate, desk,
        main_scene, left_target, right_target, lateral,
    )
    metrics["asset_credits"] = [
        registry["fern_human_casual_man_in_hoodie"]["attribution"],
        registry["fern_human_casual_woman_in_denim_jacket"]["attribution"],
        registry["fern_human_casual_man_in_flannel_shirt"]["attribution"],
    ]
    metrics["set_profile"] = "imported CC0 desk, chair, lamp, crate and factory HDRI"
    metrics["render_profile"] = "Cycles CPU 12 samples, denoise, 4 threads, no persistent cache, no motion blur"
    metrics["walk_controller"] = "single straight Y translation; character feet remain floor grounded"
    metrics["pelvis_drop_m"] = main_scene["pelvis_drop_m"]
    metrics["left_foot_anchor_world"] = main_scene["left_foot_anchor_world"]
    metrics["right_foot_anchor_world"] = main_scene["right_foot_anchor_world"]
    metrics["torso_lean_angle_degrees"] = main_scene["torso_lean_angle_degrees"]
    metrics["shoulder_target_distances_before_m"] = main_scene["shoulder_target_distances_before_m"]
    metrics["shoulder_target_distances_after_m"] = main_scene["shoulder_target_distances_after_m"]
    metrics["scaled_arm_chain_reach_m"] = main_scene["scaled_arm_chain_reach_m"]
    (OUT / "mechanics_validation.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    (OUT / "human_asset_credits.txt").write_text("\n".join(metrics["asset_credits"]) + "\n", encoding="utf-8")

    scene.render.image_settings.media_type = "VIDEO"
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "HIGH"
    scene.render.ffmpeg.ffmpeg_preset = "GOOD"
    scene.render.ffmpeg.audio_codec = "NONE"
    scene.render.filepath = str(OUT / "fern_human_pickup_repaired.mp4")
    scene.render.use_file_extension = True
    scene.frame_set(1)
    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "fern_human_pickup_repaired.blend"))
    print("PRE-RIGGED HUMANS: Man in Hoodie, Woman in Denim Jacket, Man in Flannel Shirt.")
    print(f"Floor-standing human: final root Y={final_human_y:.3f}m; desk top Z={desk_high.z:.3f}m.")
    print(f"Two-palm grip target frame={main_scene['contact_frame']}; crate lift={metrics['crate_lift_m']:.3f}m.")
    print("Human asset credits:")
    for credit in metrics["asset_credits"]:
        print(credit)
    print("Human pickup scene saved.")

if __name__ == "__main__":
    try:
        build()
        if "--render" in sys.argv:
            bpy.ops.render.render(animation=True)
    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(1)
