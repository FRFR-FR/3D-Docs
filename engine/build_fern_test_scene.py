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
    return {item["id"]: item for item in data.get("assets", [])}

def verify_asset(record):
    required = ("local_path", "source_url", "creator", "license", "attribution", "sha256")
    missing = [field for field in required if not record.get(field)]
    if missing:
        raise ValueError(f"{record.get('id')} missing provenance fields: {missing}")
    if record["license"] not in {"CC0 1.0", "CC BY 4.0"}:
        raise ValueError(f"Unapproved asset license: {record['license']}")
    path = (ROOT / record["local_path"]).resolve()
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

def stage_asset(objects, target_width, location):
    low, high = world_bounds(objects)
    dimensions = high - low
    factor = target_width / max(dimensions.x, dimensions.y, 0.001)
    center = (low + high) * 0.5
    offset = Vector(location)
    for obj in objects:
        matrix = obj.matrix_world.copy()
        matrix.translation = (matrix.translation - center) * factor
        matrix.translation.z += -low.z * factor
        matrix.translation += offset
        obj.matrix_world = matrix
        obj.scale = obj.scale * factor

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

    for obj in desk + chair + lamp + crate:
        add_passive_collision(obj)
    grip_root, grip_position, crate_height = make_grip_root(crate, props)
    if not 0.20 <= crate_height <= 0.65:
        raise RuntimeError(f"Pickup prop dimensions are implausible: height={crate_height:.3f}m")

    (
        controller, armature, human_meshes, bone_count, hand_name,
        left_foot_name, right_foot_name, measured_height
    ) = import_human(pack[HUMAN_ID], characters)

    walk_action = find_action("walk")
    idle_action = find_action("idle")
    animation_data = armature.animation_data_create()
    for old_track in list(animation_data.nla_tracks):
        animation_data.nla_tracks.remove(old_track)
    animation_data.action = None
    track = animation_data.nla_tracks.new()
    track.name = "HUMAN PERFORMANCE | walk to pickup and idle"
    walk_strip = add_nla_strip(track, walk_action, 1, repeat=3.0, scale=FPS / 30.0)
    walk_end = int(math.ceil(walk_strip.frame_end))
    # Blender NLA tracks reject overlapping strips on the same track.
    # Start idle on the first frame after walk; blend_in provides a short transition.
    idle_start = walk_end + 1
    remaining = END - idle_start + 1
    idle_length = max(1.0, float(idle_action.frame_range[1] - idle_action.frame_range[0]))
    add_nla_strip(track, idle_action, idle_start, repeat=max(1.0, (remaining / (idle_length * (FPS / 30.0))) + 1.0), scale=FPS / 30.0)

    walk_start = Vector((1.48, -1.72, 0.0))
    walk_stop = Vector((1.48, -0.42, 0.0))
    path_direction = (walk_stop - walk_start).normalized()
    controller.location = walk_start
    controller.keyframe_insert(data_path="location", frame=1)
    controller.location = walk_stop
    controller.keyframe_insert(data_path="location", frame=walk_end)
    set_smooth_interpolation(controller, ("location",))

    # Check the actual imported forward vector before the animation is saved.
    scene.frame_set(walk_end)
    bpy.context.view_layer.update()
    hand_bone = armature.pose.bones.get(hand_name)
    if hand_bone is None:
        raise RuntimeError(f"Right hand pose bone is missing: {hand_name}")
    hand_start = armature.matrix_world @ Vector(hand_bone.tail)
