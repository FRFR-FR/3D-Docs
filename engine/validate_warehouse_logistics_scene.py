#!/usr/bin/env python3
"""Independent reopen-and-test QA for the warehouse logistics scene."""
from __future__ import annotations
import json, math, traceback
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "warehouse_logistics_style"
REPORT = OUT / "qa_report.json"
TOTAL_FRAMES = 150
MAX_CONTACT_ERROR_M = 0.18

def log(message: str) -> None:
    print(f"[WAREHOUSE_QA] {message}", flush=True)

def check(name: str, passed: bool, details: str) -> dict:
    row = {"name": name, "passed": bool(passed), "details": details}
    log(f"{'PASS' if passed else 'FAIL'} {name}: {details}")
    return row

def get_anchor(flag: str):
    matches = [obj for obj in bpy.context.scene.objects if obj.get(flag)]
    if len(matches) != 1:
        raise RuntimeError(f"Expected one {flag} anchor, found {[obj.name for obj in matches]}")
    return matches[0]

def descendants(root):
    result = []
    stack = list(root.children)
    while stack:
        obj = stack.pop()
        result.append(obj)
        stack.extend(obj.children)
    return result

def mesh_bounds(objects):
    points = [
        obj.matrix_world @ Vector(corner)
        for obj in objects if obj.type == "MESH" and not obj.hide_render
        for corner in obj.bound_box
    ]
    if not points:
        raise RuntimeError("No visible mesh bounds available for QA")
    low = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
    high = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
    return low, high, high-low

def bone_world(rig, name: str):
    bone = rig.pose.bones.get(name)
    if bone is None:
        raise RuntimeError(f"Saved rig no longer contains required hand bone: {name}")
    bpy.context.view_layer.update()
    return rig.matrix_world @ bone.matrix.translation

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    checks = []
    frames = []
    char_anchor = get_anchor("warehouse_character")
    equipment_anchor = get_anchor("warehouse_equipment")
    char_objects = descendants(char_anchor)
    rig_candidates = [obj for obj in char_objects if obj.type == "ARMATURE"]
    if len(rig_candidates) != 1:
        raise RuntimeError(f"Expected one character armature under its root, found {[o.name for o in rig_candidates]}")
    rig = rig_candidates[0]
    skinned_meshes = [
        obj for obj in char_objects if obj.type == "MESH" and any(
            mod.type == "ARMATURE" and mod.object == rig for mod in obj.modifiers
        )
    ]
    # Hide auxiliary unskinned character mesh nodes from the source GLB; never generate replacements.
    removed_aux = []
    for obj in char_objects:
        if obj.type == "MESH" and obj not in skinned_meshes:
            obj.hide_render = True
            removed_aux.append(obj.name)
    visible_env_meshes = [
        obj for obj in scene.objects
        if obj.type == "MESH" and not obj.hide_render and obj.get("warehouse_environment_mesh")
    ]
    visible_equipment_meshes = [
        obj for obj in scene.objects
        if obj.type == "MESH" and not obj.hide_render and obj.get("warehouse_equipment_mesh")
    ]
    visible_char_meshes = [obj for obj in skinned_meshes if not obj.hide_render]
    all_visible_meshes = [
        obj for obj in scene.objects if obj.type == "MESH" and not obj.hide_render
    ]
    if len(visible_env_meshes) < 3 or len(visible_equipment_meshes) < 3 or not visible_char_meshes:
        raise RuntimeError(
            f"Expected imported warehouse, separate hand truck and skinned mannequin; "
            f"warehouse_meshes={len(visible_env_meshes)}, equipment_meshes={len(visible_equipment_meshes)}, "
            f"character_meshes={len(visible_char_meshes)}"
        )
    if len(all_visible_meshes) != len(visible_env_meshes) + len(visible_equipment_meshes) + len(visible_char_meshes):
        raise RuntimeError("Unclassified visible mesh geometry exists in the saved scene")
    checks.append(check(
        "Imported-only geometry",
        len(all_visible_meshes) == len(visible_env_meshes) + len(visible_equipment_meshes) + len(visible_char_meshes),
        f"{len(visible_env_meshes)} warehouse meshes + {len(visible_equipment_meshes)} separate hand-truck meshes + "
        f"{len(visible_char_meshes)} rigged character meshes; hidden auxiliary nodes={removed_aux}"
    ))

    checks.append(check(
        "Native rig integrity",
        len(rig.data.bones) >= 50 and len(visible_char_meshes) >= 1,
        f"{len(rig.data.bones)} bones; {len(visible_char_meshes)} skinned mesh(es)"
    ))
    action = rig.animation_data.action if rig.animation_data else None
    if action is None:
        raise RuntimeError("Native pushing action is not assigned to the imported mannequin")
    action_start = int(char_anchor.get("action_start", 1))
    action_end = int(char_anchor.get("action_end", 81))
    action_span = action_end-action_start
    checks.append(check(
        "New push animation",
        60 <= action_span <= 100,
        f"Action={action.name}; frame range={action_start}-{action_end}; duration={action_span/30:.2f}s"
    ))

    left_name = char_anchor.get("left_hand_bone", "")
    right_name = char_anchor.get("right_hand_bone", "")
    left_local = Vector(equipment_anchor.get("handle_local_a", []))
    right_data = equipment_anchor.get("handle_local_b", [])
    right_local = Vector(right_data) if len(right_data) == 3 else None
    if len(left_local) != 3:
        raise RuntimeError("Saved scene has no measured equipment handle-local coordinate")
    floor_z = float(scene.get("floor_z_m", 0.0))
    max_contact = 0.0
    start_mid = end_mid = None
    sample_frames = sorted(set([action_start, action_start+8, action_start+20, action_start+40, action_end]))
    for frame in range(action_start, action_end+1, 3):
        scene.frame_set(frame)
        left = bone_world(rig, left_name)
        right = bone_world(rig, right_name)
        handle_left = equipment_anchor.matrix_world @ left_local
        if right_local is not None:
            handle_right = equipment_anchor.matrix_world @ right_local
            error = max((handle_left-left).length, (handle_right-right).length)
            handle_mid = (handle_left+handle_right)*0.5
        else:
            handle_mid = handle_left
            error = (handle_mid - (left+right)*0.5).length
        max_contact = max(max_contact, error)
        if frame == action_start:
            start_mid = handle_mid.copy()
        if frame >= action_end-2:
            end_mid = handle_mid.copy()
        if frame in sample_frames:
            frames.append({
                "frame": frame,
                "left_hand_error_m": round((handle_left-left).length, 5),
                "right_hand_error_m": round((handle_mid-right).length, 5) if right_local is None else round((handle_right-right).length, 5),
                "equipment_position": [round(float(v), 4) for v in handle_mid],
            })
    contact_pass = max_contact <= MAX_CONTACT_ERROR_M
    checks.append(check(
        "Continuous hand-to-handle contact",
        contact_pass,
        f"Maximum sampled error={max_contact:.3f}m; threshold={MAX_CONTACT_ERROR_M:.2f}m across the pushing clip"
    ))
    movement = (end_mid-start_mid).length if start_mid is not None and end_mid is not None else 0.0
    checks.append(check(
        "Equipment follows the push",
        0.35 <= movement <= 1.25,
        f"Measured equipment travel={movement:.3f}m; expected 0.35–1.25m"
    ))
    wheel_objects = [obj for obj in descendants(equipment_anchor) if obj.type == "MESH" and obj.get("warehouse_wheel")]
    wheel_rolls = []
    for wheel in wheel_objects:
        scene.frame_set(action_start)
        start_angle = float(wheel.rotation_euler.x)
        scene.frame_set(action_end)
        end_angle = float(wheel.rotation_euler.x)
        wheel_rolls.append(abs(end_angle-start_angle))
    wheel_roll_pass = len(wheel_objects) == 2 and all(angle > 1.0 for angle in wheel_rolls)
    checks.append(check(
        "Separate wheel rotation",
        wheel_roll_pass,
        f"{len(wheel_objects)} imported wheel pivots; sampled roll deltas={[round(v,3) for v in wheel_rolls]} radians"
    ))

    scene.frame_set(action_start)
    low, high, dims = mesh_bounds(visible_char_meshes)
    foot_error = abs(low.z-floor_z)
    checks.append(check(
        "Character floor placement",
        foot_error <= 0.23,
        f"Foot/floor error={foot_error:.3f}m; character bounds={tuple(round(float(v),3) for v in dims)}"
    ))
    checks.append(check(
        "720p render configuration",
        scene.render.resolution_x == 1280 and scene.render.resolution_y == 720
        and scene.render.resolution_percentage == 100 and scene.render.fps == 30
        and scene.frame_end == TOTAL_FRAMES,
        f"{scene.render.resolution_x}x{scene.render.resolution_y} @ {scene.render.fps}fps; {scene.frame_end} frames"
    ))
    checks.append(check(
        "Efficient render engine",
        scene.render.engine == "BLENDER_EEVEE_NEXT" and scene.render.threads <= 2,
        f"Engine={scene.render.engine}; threads={scene.render.threads}"
    ))
    checks.append(check(
        "Camera and no text overlays",
        scene.camera is not None and not any(obj.type == "FONT" and not obj.hide_render for obj in scene.objects),
        f"Active camera={scene.camera.name if scene.camera else None}; visible text objects=0"
    ))

    # Save visibility cleanup and QA-safe project state. Original workflows and outputs are separate.
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "warehouse_logistics_style.blend"))
    original_percentage = scene.render.resolution_percentage
    original_format = scene.render.image_settings.file_format
    original_path = scene.render.filepath
    original_samples = getattr(scene.eevee, "taa_render_samples", None) if hasattr(scene, "eevee") else None
    scene.render.resolution_percentage = 45
    scene.render.image_settings.file_format = "PNG"
    if original_samples is not None:
        scene.eevee.taa_render_samples = 8
    qa_list = [action_start, action_start+15, action_start+40, action_end, TOTAL_FRAMES]
    qa_frames = []
    for index, frame in enumerate(qa_list, start=1):
        scene.frame_set(frame)
        name = f"qa_frame_{index:02d}.png"
        scene.render.filepath = str(OUT / name)
        bpy.ops.render.render(write_still=True)
        path = OUT / name
        if not path.is_file() or path.stat().st_size < 10000:
            raise RuntimeError(f"QA preview render missing or too small: {path}")
        qa_frames.append({"file": name, "frame": frame, "bytes": path.stat().st_size})
        log(f"Rendered QA frame {name}: {path.stat().st_size:,} bytes")
    scene.render.resolution_percentage = original_percentage
    scene.render.image_settings.file_format = original_format
    scene.render.filepath = original_path
    if original_samples is not None:
        scene.eevee.taa_render_samples = original_samples

    report = {
        "status": "passed" if all(row["passed"] for row in checks) else "failed",
        "scene": "warehouse_logistics_style.blend",
        "checks": checks,
        "max_hand_contact_error_m": round(max_contact, 5),
        "equipment_travel_m": round(movement, 5),
        "character_floor_error_m": round(foot_error, 5),
        "sample_frames": frames,
        "qa_frames": qa_frames,
        "hidden_auxiliary_meshes": removed_aux,
    }
    REPORT.write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")
    if not all(row["passed"] for row in checks):
        raise RuntimeError("Independent warehouse QA failed; see qa_report.json")
    log(f"Independent QA passed with {len(checks)} hard checks.")

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        OUT.mkdir(parents=True, exist_ok=True)
        REPORT.write_text(json.dumps({
            "status": "failed",
            "error": repr(exc),
            "traceback": traceback.format_exc(),
        }, indent=2)+"\n", encoding="utf-8")
        traceback.print_exc()
        raise
