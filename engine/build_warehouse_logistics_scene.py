#!/usr/bin/env python3
"""Build a new isometric warehouse logistics scene from verified external assets.

The imported animated mannequin pushes the separately imported hand truck from its handles. No constraints, retargeting, auto-skinning or generated
visible mesh geometry are used.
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
REGISTRY_PATH = ROOT / "assets" / "warehouse_logistics" / "asset_registry.json"
OUT_DIR = ROOT / "output" / "warehouse_logistics_style"
BLEND_PATH = OUT_DIR / "warehouse_logistics_style.blend"
VIDEO_PATH = OUT_DIR / "warehouse_logistics_style_720p.mp4"
HAND_TRUCK_ID = "grab3d_hand_truck"
FPS = 30
TOTAL_FRAMES = 150
TARGET_CHARACTER_HEIGHT = 1.70
MAX_CONTACT_ERROR_M = 0.18
MIN_PUSH_DISTANCE_M = 0.35
MAX_PUSH_DISTANCE_M = 1.25

def log(message: str) -> None:
    print(f"[WAREHOUSE_STYLE] {message}", flush=True)

def normalise(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.casefold())

def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def load_registry() -> dict:
    payload = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    records = {item["id"]: item for item in payload.get("assets", [])}
    for asset_id in ("grab3d_warehouse_interior", HAND_TRUCK_ID, "quaternius_ual1_pushing_mannequin"):
        item = records.get(asset_id)
        if not item:
            raise RuntimeError(f"Missing researched asset record: {asset_id}")
        if item.get("license") not in {"CC0-1.0", "CC0 1.0"}:
            raise RuntimeError(f"Unapproved asset license: {asset_id} / {item.get('license')}")
        if not item.get("source_page") or not item.get("license_evidence_url"):
            raise RuntimeError(f"Missing source/license provenance: {asset_id}")
        path = (ROOT / item["local_path"]).resolve()
        if not path.is_file() or sha256(path) != item["sha256"]:
            raise RuntimeError(f"Asset file/hash verification failed before import: {asset_id}")
        item["_resolved_path"] = path
    return records

def clear_scene() -> None:
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)

def import_glb(path: Path) -> list:
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    imported = [obj for obj in bpy.data.objects if obj not in before]
    if not imported:
        raise RuntimeError(f"GLB import produced no objects: {path.name}")
    return imported

def roots_of(objects: list) -> list:
    group = set(objects)
    return [obj for obj in objects if obj.parent not in group]

def create_anchor(objects: list, name: str) -> bpy.types.Object:
    anchor = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(anchor)
    anchor.empty_display_type = "PLAIN_AXES"
    anchor.empty_display_size = 0.10
    anchor.matrix_world = Matrix.Identity(4)
    for root in roots_of(objects):
        world = root.matrix_world.copy()
        root.parent = anchor
        root.matrix_world = world
    bpy.context.view_layer.update()
    return anchor

def mesh_bounds(objects: list) -> tuple[Vector, Vector, Vector, Vector]:
    points = [
        obj.matrix_world @ Vector(corner)
        for obj in objects
        if obj.type == "MESH"
        for corner in obj.bound_box
    ]
    if not points:
        raise RuntimeError("Asset group has no visible mesh bounds")
    low = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
    high = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
    return low, high, (low + high) * 0.5, high - low

def object_group_vertices(objects: list) -> list[Vector]:
    points = []
    for obj in objects:
        if obj.type != "MESH":
            continue
        mw = obj.matrix_world
        points.extend(mw @ vertex.co for vertex in obj.data.vertices)
    if len(points) < 20:
        raise RuntimeError("Selected logistics equipment has insufficient measurable mesh geometry")
    return points

def find_equipment(environment_objects: list) -> tuple[list, str]:
    meshes = [obj for obj in environment_objects if obj.type == "MESH" and not obj.hide_render]
    hand_matches = [obj for obj in meshes if any(token in normalise(obj.name) for token in ("handtruck", "handcart"))]
    pallet_matches = [obj for obj in meshes if "palletjack" in normalise(obj.name)]
    matches = hand_matches or pallet_matches
    if not matches:
        names = [obj.name for obj in meshes]
        raise RuntimeError("Could not identify the imported hand truck or pallet jack by source object name; imported mesh names=" + repr(names[:100]))
    # Select the named object(s) with the largest combined mesh bounds, then include descendants.
    group = set(matches)
    for matched in matches:
        group.update(child for child in matched.children_recursive if child in environment_objects)
    selected = sorted(group, key=lambda obj: obj.name)
    kind = "hand truck" if hand_matches else "pallet jack"
    log(f"Selected imported {kind}: {[obj.name for obj in selected]}")
    return selected, kind

def get_character(rig_objects: list):
    armatures = [obj for obj in rig_objects if obj.type == "ARMATURE"]
    if not armatures:
        raise RuntimeError("KinemIQ GLB did not import a humanoid armature")
    rig = max(armatures, key=lambda obj: len(obj.data.bones))
    bone_count = len(rig.data.bones)
    if bone_count < 50:
        raise RuntimeError(f"Imported character skeleton is incomplete: {bone_count} bones")
    skinned = [
        obj for obj in rig_objects
        if obj.type == "MESH" and any(
            mod.type == "ARMATURE" and mod.object == rig
            for mod in obj.modifiers
        )
    ]
    if not skinned:
        raise RuntimeError("Imported character has no mesh skinned to its native armature")
    weighted = [
        {"mesh": obj.name, "vertices": len(obj.data.vertices), "groups": len(obj.vertex_groups)}
        for obj in skinned
    ]
    if sum(x["vertices"] for x in weighted) < 5000:
        raise RuntimeError(f"Imported character geometry is unexpectedly small: {weighted}")
    return rig, skinned

def find_hand_bones(rig):
    left = right = None
    for bone in rig.pose.bones:
        name = normalise(bone.name)
        if left is None and (("lefthand" in name) or name.endswith("handl") or ("leftwrist" in name) or name.endswith("wristl")):
            left = bone
        if right is None and (("righthand" in name) or name.endswith("handr") or ("rightwrist" in name) or name.endswith("wristr")):
            right = bone
    if left is None or right is None:
        names = [bone.name for bone in rig.pose.bones]
        raise RuntimeError(f"Could not identify both wrist/hand bones in the imported push rig; bones={names}")
    return left, right

def bone_world(rig, bone) -> Vector:
    return rig.matrix_world @ bone.matrix.translation

def current_hands(rig, left_bone, right_bone) -> tuple[Vector, Vector]:
    bpy.context.view_layer.update()
    return bone_world(rig, left_bone), bone_world(rig, right_bone)

def top_handle_points(objects: list) -> tuple[Vector, Vector | None]:
    points = object_group_vertices(objects)
    low_z = min(p.z for p in points)
    high_z = max(p.z for p in points)
    height = max(high_z - low_z, 0.1)
    top = [p for p in points if p.z >= high_z - max(0.045, height * 0.07)]
    if len(top) < 4:
        top = sorted(points, key=lambda p: p.z)[-max(4, len(points)//100):]
    x_span = max(p.x for p in top) - min(p.x for p in top)
    y_span = max(p.y for p in top) - min(p.y for p in top)
    axis = 0 if x_span >= y_span else 1
    values = [p.x if axis == 0 else p.y for p in top]
    spread = max(values) - min(values)
    if spread < 0.075:
        center = sum(top, Vector()) / len(top)
        return center, None
    ordered = sorted(top, key=lambda p: p.x if axis == 0 else p.y)
    half = len(ordered) // 2
    a = sum(ordered[:half], Vector()) / half
    b = sum(ordered[half:], Vector()) / (len(ordered) - half)
    return a, b

def horizontal_angle(vector: Vector) -> float:
    return math.atan2(vector.y, vector.x)

def rotation_z(angle: float) -> Matrix:
    return Matrix.Rotation(angle, 4, "Z")

def scene_floor_z(environment_objects: list) -> float:
    lows = []
    for obj in environment_objects:
        if obj.type == "MESH" and "floor" in normalise(obj.name):
            lows.extend((obj.matrix_world @ Vector(corner)).z for corner in obj.bound_box)
    if lows:
        return max(lows) + 0.002
    low, _high, _center, _dims = mesh_bounds(environment_objects)
    # The source manifest specifies a 0.2 m floor plate; its top is the walking surface.
    return low.z + 0.2

def configure_character_transform(char_anchor, rig, left_bone, right_bone,
                                   action_start: int, action_end: int,
                                   target_a: Vector, target_b: Vector | None,
                                   scale: float, floor_z: float):
    bpy.context.scene.frame_set(action_start)
    l0, r0 = current_hands(rig, left_bone, right_bone)
    bpy.context.scene.frame_set(action_end)
    l1, r1 = current_hands(rig, left_bone, right_bone)
    inv = char_anchor.matrix_world.inverted()
    l0l, r0l = inv @ l0, inv @ r0
    l1l, r1l = inv @ l1, inv @ r1
    hand_mid = (l0l + r0l) * 0.5
    push_delta = ((l1l + r1l) * 0.5) - hand_mid
    if Vector((push_delta.x, push_delta.y)).length < MIN_PUSH_DISTANCE_M:
        raise RuntimeError(f"Native pushing animation has insufficient measured root/hand travel: {push_delta.length:.3f}m")
    if Vector((push_delta.x, push_delta.y)).length > MAX_PUSH_DISTANCE_M:
        raise RuntimeError(f"Native pushing animation travel is outside expected bounds: {push_delta.length:.3f}m")

    cart_mid = (target_a + target_b) * 0.5 if target_b else target_a
    if target_b:
        hand_span = r0l - l0l
        cart_span = target_b - target_a
        if Vector((hand_span.x, hand_span.y)).length < 0.08:
            raise RuntimeError(f"Push clip hand separation is too small: {hand_span}")
        if Vector((cart_span.x, cart_span.y)).length < 0.08:
            raise RuntimeError(f"Equipment handle span is too small: {cart_span}")
        # Test both handle assignments and select the orientation that pushes into the room (+Y).
        choices = []
        for point_left, point_right in ((target_a, target_b), (target_b, target_a)):
            desired_span = point_right - point_left
            yaw = horizontal_angle(desired_span) - horizontal_angle(hand_span)
            moved = rotation_z(yaw).to_3x3() @ (push_delta * scale)
            moved_xy = Vector((moved.x, moved.y))
            direction = Vector((0.0, 1.0))
            score = moved_xy.normalized().dot(direction)
            choices.append((score, abs((yaw + math.pi) % (2 * math.pi) - math.pi), yaw, point_left, point_right))
        choices.sort(key=lambda item: (item[0], -item[1]), reverse=True)
        score, _abs_yaw, yaw, point_left, point_right = choices[0]
        if score < 0.15:
            raise RuntimeError(f"Could not orient worker to push into the warehouse bay: forward score={score:.3f}")
        target_mid = (point_left + point_right) * 0.5
        translated = target_mid - (rotation_z(yaw).to_3x3() @ (hand_mid * scale))
        matrix = Matrix.Translation(translated) @ rotation_z(yaw) @ Matrix.Scale(scale, 4)
        char_anchor.matrix_world = matrix
        bpy.context.view_layer.update()
        bpy.context.scene.frame_set(action_start)
        l, r = current_hands(rig, left_bone, right_bone)
        contact = max((l-point_left).length, (r-point_right).length)
        if contact > MAX_CONTACT_ERROR_M:
            # Re-evaluate alternate pair mapping; names can be mirrored in source skeletons.
            alt_left, alt_right = point_right, point_left
            yaw = horizontal_angle(alt_right-alt_left) - horizontal_angle(hand_span)
            translated = ((alt_left+alt_right)*0.5) - rotation_z(yaw).to_3x3() @ (hand_mid*scale)
            char_anchor.matrix_world = Matrix.Translation(translated) @ rotation_z(yaw) @ Matrix.Scale(scale, 4)
            bpy.context.view_layer.update()
            l, r = current_hands(rig, left_bone, right_bone)
            contact = max((l-alt_left).length, (r-alt_right).length)
            if contact > MAX_CONTACT_ERROR_M:
                raise RuntimeError(f"Cannot align both hands to the imported handle geometry: contact={contact:.3f}m")
            point_left, point_right = alt_left, alt_right
        assigned = (point_left, point_right)
    else:
        yaw = horizontal_angle(Vector((0.0, 1.0))) - horizontal_angle(push_delta)
        translated = target_a - rotation_z(yaw).to_3x3() @ (hand_mid * scale)
        char_anchor.matrix_world = Matrix.Translation(translated) @ rotation_z(yaw) @ Matrix.Scale(scale, 4)
        assigned = (target_a, None)
    bpy.context.view_layer.update()
    c_low, c_high, _c, c_dims = mesh_bounds([obj for obj in bpy.context.scene.objects if obj.get("warehouse_character_mesh")])
    foot_error = abs(c_low.z - floor_z)
    if foot_error > 0.23:
        raise RuntimeError(f"Character would not stand naturally on warehouse floor: foot error={foot_error:.3f}m; bounds={c_low}, {c_high}, dims={c_dims}")
    return assigned, foot_error, push_delta.length

def keyframe_equipment_to_hands(equipment_anchor, local_a: Vector, local_b: Vector | None,
                                rig, left_bone, right_bone, action_start: int, action_end: int):
    max_error = 0.0
    initial = None
    for frame in range(action_start, action_end + 1):
        bpy.context.scene.frame_set(frame)
        left, right = current_hands(rig, left_bone, right_bone)
        if local_b is not None:
            local_span = local_b - local_a
            world_span = right - left
            yaw = horizontal_angle(world_span) - horizontal_angle(local_span)
            local_mid = (local_a + local_b) * 0.5
            world_mid = (left + right) * 0.5
            translation = world_mid - (rotation_z(yaw).to_3x3() @ local_mid)
            equipment_anchor.location = translation
            equipment_anchor.rotation_euler = (0.0, 0.0, yaw)
            equipment_anchor.keyframe_insert(data_path="location", frame=frame, group="Hand-contact driven cart")
            equipment_anchor.keyframe_insert(data_path="rotation_euler", frame=frame, group="Hand-contact driven cart")
            bpy.context.view_layer.update()
            world_a = equipment_anchor.matrix_world @ local_a
            world_b = equipment_anchor.matrix_world @ local_b
            err = max((world_a-left).length, (world_b-right).length)
        else:
            hand_mid = (left + right) * 0.5
            translation = hand_mid - local_a
            equipment_anchor.location = translation
            equipment_anchor.keyframe_insert(data_path="location", frame=frame, group="Hand-contact driven cart")
            bpy.context.view_layer.update()
            err = (equipment_anchor.matrix_world @ local_a - hand_mid).length
        max_error = max(max_error, err)
        if initial is None:
            initial = equipment_anchor.location.copy()
        if err > MAX_CONTACT_ERROR_M:
            raise RuntimeError(f"Hand-to-handle contact drift at frame {frame}: {err:.3f}m")
    # Hold the final cart transform through the final shot frames.
    bpy.context.scene.frame_set(action_end)
    final_location = equipment_anchor.location.copy()
    final_rotation = equipment_anchor.rotation_euler.copy()
    equipment_anchor.location = final_location
    equipment_anchor.rotation_euler = final_rotation
    equipment_anchor.keyframe_insert(data_path="location", frame=TOTAL_FRAMES, group="Hand-contact driven cart")
    equipment_anchor.keyframe_insert(data_path="rotation_euler", frame=TOTAL_FRAMES, group="Hand-contact driven cart")
    anim = equipment_anchor.animation_data
    if anim and anim.action and hasattr(anim.action, "fcurves"):
        for curve in anim.action.fcurves:
            for key in curve.keyframe_points:
                key.interpolation = "LINEAR"
    return max_error, initial, final_location

def animate_hand_truck_wheels(wheel_objects: list, equipment_anchor, action_start: int,
                              action_end: int, wheel_radius_m: float = 0.13) -> float:
    """Roll the separately pivoted imported wheels from measured equipment travel."""
    if len(wheel_objects) != 2:
        raise RuntimeError(f"Expected two separately imported hand-truck wheels, found {[o.name for o in wheel_objects]}")
    if wheel_radius_m <= 0.03 or wheel_radius_m >= 0.30:
        raise RuntimeError(f"Implausible hand-truck wheel radius: {wheel_radius_m}")
    initial = {obj.name: obj.rotation_euler.copy() for obj in wheel_objects}
    previous = None
    roll_angle = 0.0
    for frame in range(action_start, action_end + 1):
        bpy.context.scene.frame_set(frame)
        bpy.context.view_layer.update()
        position = equipment_anchor.matrix_world.translation.copy()
        if previous is not None:
            delta = Vector((position.x - previous.x, position.y - previous.y, 0.0)).length
            roll_angle += delta / wheel_radius_m
        for wheel in wheel_objects:
            base = initial[wheel.name]
            wheel.rotation_euler = (base.x + roll_angle, base.y, base.z)
            wheel.keyframe_insert(data_path="rotation_euler", frame=frame, group="Hand-truck wheel roll")
        previous = position
    for wheel in wheel_objects:
        anim = wheel.animation_data
        if anim and anim.action and hasattr(anim.action, "fcurves"):
            for curve in anim.action.fcurves:
                for key in curve.keyframe_points:
                    key.interpolation = "LINEAR"
    log(f"Animated both imported wheel pivots; measured roll={roll_angle:.3f} radians.")
    return roll_angle

def create_camera_and_lighting(scene, environment_objects: list):
    low, high, center, dims = mesh_bounds(environment_objects)
    target = center + Vector((0.0, 0.0, 0.40))
    camera_data = bpy.data.cameras.new("Warehouse Isometric Camera")
    camera = bpy.data.objects.new("Warehouse Isometric Camera", camera_data)
    scene.collection.objects.link(camera)
    camera.location = target + Vector((6.2, -7.6, 5.4))
    direction = target - camera.location
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = max(5.2, max(dims.x, dims.y) * 1.35)
    camera.data.lens = 50
    scene.camera = camera

    def area_light(name, location, energy, size, color):
        data = bpy.data.lights.new(name, "AREA")
        data.energy = energy
        data.shape = "DISK"
        data.size = size
        data.color = color
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        obj.location = Vector(location)
        obj.rotation_euler = (target - obj.location).to_track_quat("-Z", "Y").to_euler()
        return obj

    area_light("Soft warm key", (-3.5, -4.2, 5.0), 850, 4.0, (1.0, 0.78, 0.56))
    area_light("Cool warehouse fill", (4.2, -0.2, 3.8), 560, 3.5, (0.55, 0.72, 1.0))
    area_light("Back edge light", (-1.8, 3.0, 4.2), 650, 3.0, (1.0, 0.88, 0.66))

    world = bpy.data.worlds.new("Warehouse soft ambient") if not bpy.data.worlds else bpy.data.worlds[0]
    scene.world = world
    world.use_nodes = True
    background = world.node_tree.nodes.get("Background")
    if background:
        background.inputs["Color"].default_value = (0.18, 0.21, 0.26, 1.0)
        background.inputs["Strength"].default_value = 0.28

def configure_render(scene):
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.fps = FPS
    scene.frame_start = 1
    scene.frame_end = TOTAL_FRAMES
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "MEDIUM"
    scene.render.ffmpeg.ffmpeg_preset = "GOOD"
    scene.render.ffmpeg.video_bitrate = 6000
    scene.render.ffmpeg.audio_codec = "NONE"
    scene.render.filepath = str(VIDEO_PATH)
    scene.render.use_file_extension = True
    scene.render.film_transparent = False
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 2
    if hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 24
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    scene.display.shading.light = "STUDIO"
    scene.render.use_motion_blur = False

def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    records = load_registry()
    clear_scene()
    scene = bpy.context.scene
    scene.render.fps = FPS

    warehouse_record = records["grab3d_warehouse_interior"]
    environment = import_glb(warehouse_record["_resolved_path"])
    env_meshes = [obj for obj in environment if obj.type == "MESH" and not obj.hide_render]
    if len(env_meshes) < 3:
        raise RuntimeError(f"Imported warehouse environment is incomplete: {len(env_meshes)} meshes")
    for mesh in env_meshes:
        mesh["warehouse_environment_mesh"] = True
    env_low, env_high, env_center, env_dims = mesh_bounds(env_meshes)
    floor_z = scene_floor_z(env_meshes)
    log(f"Imported new CC0 warehouse: {len(env_meshes)} visible meshes; bounds={tuple(round(v,3) for v in env_dims)}; floor_z={floor_z:.3f}m")

    # Import a separately authored hand-truck GLB with independent wheel pivots.
    truck_record = records[HAND_TRUCK_ID]
    equipment_objects = import_glb(truck_record["_resolved_path"])
    equipment_meshes = [obj for obj in equipment_objects if obj.type == "MESH" and not obj.hide_render]
    if len(equipment_meshes) < 3:
        raise RuntimeError(f"Separate hand truck did not import its frame and two wheel meshes: {[o.name for o in equipment_objects]}")
    normalized_equipment_names = {normalise(obj.name): obj for obj in equipment_objects}
    wheel_left = next((obj for key, obj in normalized_equipment_names.items() if "wheelleft" in key), None)
    wheel_right = next((obj for key, obj in normalized_equipment_names.items() if "wheelright" in key), None)
    wheel_objects = [wheel_left, wheel_right]
    if any(obj is None or obj.type != "MESH" for obj in wheel_objects):
        raise RuntimeError(f"Separate wheel pivots missing from imported hand truck: {[o.name for o in equipment_objects]}")
    equipment_anchor = create_anchor(equipment_objects, "ANIMATED_HAND_TRUCK_ANCHOR")
    equipment_anchor["warehouse_equipment"] = "hand truck"
    equipment_anchor["asset_origin"] = "Grab3D Hand Truck (CC0 1.0)"
    equipment_anchor["wheel_radius_m"] = float(truck_record.get("wheel_radius_m", 0.13))
    for mesh in equipment_meshes:
        mesh["warehouse_equipment_mesh"] = True
    for wheel in wheel_objects:
        wheel["warehouse_wheel"] = True
    # Place the imported hand truck on the warehouse floor near the open bay.
    truck_low, truck_high, truck_center, truck_dims = mesh_bounds(equipment_meshes)
    target_xy = Vector((0.0, -0.72, 0.0))
    equipment_anchor.location = Vector((target_xy.x - truck_center.x, target_xy.y - truck_center.y, floor_z - truck_low.z))
    bpy.context.view_layer.update()
    handle_world_a, handle_world_b = top_handle_points(equipment_meshes)
    local_a = equipment_anchor.matrix_world.inverted() @ handle_world_a
    local_b = equipment_anchor.matrix_world.inverted() @ handle_world_b if handle_world_b else None
    log(f"Imported separate 2K hand truck: {len(equipment_meshes)} meshes; bounds={tuple(round(v,3) for v in truck_dims)}; wheels={[o.name for o in wheel_objects]}")
    log(f"Measured imported hand-truck handle: A={tuple(round(v,3) for v in handle_world_a)}; B={tuple(round(v,3) for v in handle_world_b) if handle_world_b else 'single'}")

    character_record = records["quaternius_ual1_pushing_mannequin"]
    rig_objects = import_glb(character_record["_resolved_path"])
    rig, skinned_meshes = get_character(rig_objects)
    left_bone, right_bone = find_hand_bones(rig)
    new_actions = [a for a in bpy.data.actions if a.name]
    action = rig.animation_data.action if rig.animation_data and rig.animation_data.action else None
    if action is None:
        candidates = [a for a in new_actions if getattr(a, "frame_range", None) is not None]
        candidates = [a for a in candidates if (a.frame_range[1] - a.frame_range[0]) >= 30]
        if len(candidates) == 1:
            action = candidates[0]
            rig.animation_data_create()
            rig.animation_data.action = action
    if action is None:
        raise RuntimeError("The imported pushing character has no assigned, usable native animation")
    action_start = int(math.ceil(action.frame_range[0]))
    action_end = int(math.floor(action.frame_range[1]))
    if action_end - action_start < 60 or action_end - action_start > 100:
        raise RuntimeError(f"Unexpected pushing clip frame range: {tuple(action.frame_range)}")
    rig.animation_data_create()
    rig.animation_data.action = action

    char_anchor = create_anchor(rig_objects, "ANIMATED_KINEMIQ_CHARACTER_ROOT")
    char_anchor["warehouse_character"] = True
    char_anchor["asset_origin"] = "KinemIQ / LENOX IT / Quaternius, CC0 1.0"
    for mesh in skinned_meshes:
        mesh["warehouse_character_mesh"] = True
    char_low, char_high, _char_center, char_dims = mesh_bounds(skinned_meshes)
    if char_dims.z < 0.5:
        raise RuntimeError(f"Character mesh dimensions are invalid: {char_dims}")
    scale = TARGET_CHARACTER_HEIGHT / char_dims.z
    # Anchor starts at identity; its scale is applied as part of the final matrix below.
    target_a, target_b = handle_world_a, handle_world_b
    assignment, foot_error, measured_push = configure_character_transform(
        char_anchor, rig, left_bone, right_bone, action_start, action_end,
        target_a, target_b, scale, floor_z
    )
    assigned_a, assigned_b = assignment
    char_anchor["left_hand_bone"] = left_bone.name
    char_anchor["right_hand_bone"] = right_bone.name
    char_anchor["action_name"] = action.name
    char_anchor["action_start"] = action_start
    char_anchor["action_end"] = action_end
    equipment_anchor["handle_local_a"] = list(local_a)
    equipment_anchor["handle_local_b"] = list(local_b) if local_b else []
    equipment_anchor["contact_left_point"] = "A" if (assigned_a - target_a).length < 0.01 else "B"
    equipment_anchor["contact_right_point"] = "B" if equipment_anchor["contact_left_point"] == "A" else "A"
    # Keep the character on the original imported skeleton; equipment follows the
    # evaluated hand trajectory through ordinary per-frame keyframes (no constraints).
    if local_b is not None and (assigned_a - target_a).length > 0.01:
        local_a, local_b = local_b, local_a
        equipment_anchor["handle_local_a"] = list(local_a)
        equipment_anchor["handle_local_b"] = list(local_b)
    max_contact, initial_location, final_location = keyframe_equipment_to_hands(
        equipment_anchor, local_a, local_b, rig, left_bone, right_bone, action_start, action_end
    )
    wheel_roll_radians = animate_hand_truck_wheels(
        wheel_objects, equipment_anchor, action_start, action_end,
        float(truck_record.get("wheel_radius_m", 0.13))
    )
    equipment_anchor["wheel_roll_radians"] = float(wheel_roll_radians)
    move_distance = (final_location - initial_location).length
    if move_distance < MIN_PUSH_DISTANCE_M or move_distance > MAX_PUSH_DISTANCE_M:
        raise RuntimeError(f"Animated logistics equipment movement outside expected range: {move_distance:.3f}m")
    log(f"Native action: {action.name}; frames={action_start}-{action_end}; joints={len(rig.data.bones)}; measured push={measured_push:.3f}m.")
    log(f"Hand contact keyed at {action_end-action_start+1} frames; max measured error={max_contact:.3f}m; equipment travel={move_distance:.3f}m; foot error={foot_error:.3f}m.")

    # Remove any imported helper camera/lights from the source asset; the warehouse mesh set remains untouched.
    for obj in list(bpy.data.objects):
        if obj.type in {"CAMERA", "LIGHT"} and obj not in environment:
            bpy.data.objects.remove(obj, do_unlink=True)
    create_camera_and_lighting(scene, env_meshes)
    configure_render(scene)
    scene["render_style"] = "isometric warehouse logistics diorama"
    scene["asset_count"] = 3
    scene["visible_geometry_policy"] = "All visible mesh geometry imported from the three verified CC0 assets."
    scene["character_action"] = action.name
    scene["equipment_kind"] = "hand truck"
    scene["max_hand_contact_error_m"] = float(max_contact)
    scene["equipment_travel_m"] = float(move_distance)
    scene["floor_z_m"] = float(floor_z)
    # Pack downloaded textures so the project remains portable.
    try:
        bpy.ops.file.pack_all()
    except Exception as exc:
        log(f"Texture packing warning (scene still contains linked image data): {exc}")
    bpy.context.scene.frame_set(action_start)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_PATH))
    log(f"Saved editable scene: {BLEND_PATH}")
    log(f"Planned video: {VIDEO_PATH}; 1280x720; {FPS} fps; {TOTAL_FRAMES} frames; EEVEE Next; 2 CPU threads.")

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        traceback.print_exc()
        raise
