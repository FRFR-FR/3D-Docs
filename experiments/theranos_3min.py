"""
THERANOS: THE RISE AND FALL — FIRST 3 MINUTES (Scenes 1–18)
Styled in Fern's PLASTIC MANNEQUIN WORLD (Fern.txt master brief)

Run in Blender 4.0+ Scripting workspace.
Alt+P to execute. Then Render > Render Animation.

Output: 1080x1920 vertical, 24fps, 16:9 window with
        white inner border + royal blue outer border + black bars.

STYLE DECISION (documented for team):
  Theranos PDF calls for "semi-realistic characters", but Fern.txt
  says "Use this exact brief for EVERY clip" — so this script
  follows Fern's faceless plastic-mannequin style.
  Role color mapping:
    YELLOW = executives/authority (Holmes, Balwani, board)
    BLUE   = scientists/technicians/analysts
    RED    = patients/customers
    BLACK  = investors/press/crowd
    GREEN  = journalist/revealer

Scenes covered: 01–18, exactly 0:00–3:00 of the production bible.
"""

import bpy
import math
from mathutils import Vector, Matrix

# ============================================================
# CONFIG
# ============================================================
FPS             = 24
FRAMES_PER_SC   = 240          # 10s per scene
NUM_SCENES      = 18           # 3 minutes
SCENE_GAP       = 100.0        # world-unit Y offset between scenes
ORTHO_SCALE     = 19.2         # 1080x1920 => 1 unit = 100 px
BLUE            = (0.05, 0.15, 0.55)
WHITE           = (0.95, 0.95, 0.95)
BG_COLOR        = (0.92, 0.94, 0.97)   # pale blue-grey void

# Role colors (glossy plastic)
C_YELLOW = (1.00, 0.82, 0.00)  # #FFD400
C_RED    = (0.91, 0.31, 0.16)  # #E94E2A
C_BLUE   = (0.12, 0.42, 1.00)  # #1E6BFF
C_GREEN  = (0.10, 0.55, 0.29)  # #1A8C4A
C_BLACK  = (0.10, 0.10, 0.10)
C_WHITE  = (0.95, 0.95, 0.95)
C_NAVY   = (0.05, 0.08, 0.22)  # FBI-style jacket
C_GREY   = (0.50, 0.50, 0.50)
C_HOLO   = (0.00, 0.83, 1.00)  # cyan UI

# ============================================================
# UTILITIES
# ============================================================
def wipe():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for coll in [bpy.data.meshes, bpy.data.materials, bpy.data.lights,
                 bpy.data.cameras, bpy.data.images, bpy.data.curves]:
        for b in list(coll):
            if b.users == 0:
                coll.remove(b)

def new_mat(name, color, roughness=0.15, metallic=0.0,
            emission=None, emission_str=1.0, alpha=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if "Alpha" in bsdf.inputs:
        bsdf.inputs["Alpha"].default_value = alpha
        if alpha < 1.0:
            if hasattr(m, 'surface_render_method'):
                m.surface_render_method = 'BLENDED'
            elif hasattr(m, 'blend_method'):
                m.blend_method = 'BLEND'
    if emission:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_str
    return m

def emission_mat(name, color, strength=1.5):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em  = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*color, 1.0)
    em.inputs["Strength"].default_value = strength
    nt.links.new(em.outputs[0], out.inputs[0])
    return m

def link(obj):
    bpy.context.scene.collection.objects.link(obj)
    return obj

def scene_y(scene_num):
    """World Y position for scene `scene_num` (1-indexed)."""
    return -SCENE_GAP * (scene_num - 1)

def scene_frame_start(scene_num):
    return 1 + (scene_num - 1) * FRAMES_PER_SC

def scene_frame_end(scene_num):
    return scene_num * FRAMES_PER_SC

# ============================================================
# CAMERA + BORDERS
# ============================================================
def setup_camera():
    cam_data = bpy.data.cameras.new("MasterCam")
    cam_data.type = 'ORTHO'
    cam_data.ortho_scale = ORTHO_SCALE
    cam_data.clip_start = 0.01
    cam_data.clip_end   = 50.0  # isolate the current scene along the camera's -Y axis
    cam = bpy.data.objects.new("MasterCam", cam_data)
    link(cam)
    cam.location = (0, 0, 0)
    cam.rotation_euler = (math.radians(-90), 0, 0)  # look down -Y
    bpy.context.scene.camera = cam
    return cam

def make_borders(cam):
    mat_black = emission_mat("BarBlack", (0, 0, 0), 1.0)
    mat_blue  = emission_mat("BorderBlue", BLUE, 1.0)
    mat_white = emission_mat("BorderWhite", (1, 1, 1), 1.0)

    def plane(name, x, y, w, h, mat, z=-0.5):
        bpy.ops.mesh.primitive_plane_add(size=1)
        o = bpy.context.active_object
        o.name = name
        o.parent = cam
        o.matrix_parent_inverse = Matrix.Identity(4)
        o.location = (x, y, z)
        o.scale    = (w, h, 1)
        o.rotation_euler = (0, 0, 0)
        o.data.materials.append(mat)
        # hide from ray visibility to avoid shadow impact on scene
        if hasattr(o, 'visible_shadow'):
            o.visible_shadow = False
        return o

    HW = 5.4                 # half of window width
    HH = 3.0375              # half of window height (6.075)
    TOP = ORTHO_SCALE / 2    # 9.6 top of render
    bar_h = TOP - HH
    bar_cy = HH + bar_h / 2

    # Black bars
    plane("BarTop",    0,  bar_cy, 10.8, bar_h, mat_black, z=-0.5)
    plane("BarBottom", 0, -bar_cy, 10.8, bar_h, mat_black, z=-0.5)

    # Blue border (0.08 thick inside window)
    bt = 0.08
    plane("BlueTop",    0,  HH - bt/2, 10.8, bt, mat_blue, z=-0.45)
    plane("BlueBottom", 0, -HH + bt/2, 10.8, bt, mat_blue, z=-0.45)
    plane("BlueLeft",  -HW + bt/2, 0, bt, 6.075, mat_blue, z=-0.45)
    plane("BlueRight",  HW - bt/2, 0, bt, 6.075, mat_blue, z=-0.45)

    # White border (0.02 inside blue)
    wt = 0.02
    iH = HH - bt
    iW = HW - bt
    plane("WhiteTop",    0,  iH - wt/2, 10.8 - 2*bt, wt, mat_white, z=-0.4)
    plane("WhiteBottom", 0, -iH + wt/2, 10.8 - 2*bt, wt, mat_white, z=-0.4)
    plane("WhiteLeft",  -iW + wt/2, 0, wt, 6.075 - 2*bt, mat_white, z=-0.4)
    plane("WhiteRight",  iW - wt/2, 0, wt, 6.075 - 2*bt, mat_white, z=-0.4)

# ============================================================
# LIGHTING + WORLD
# ============================================================
def setup_world():
    w = bpy.data.worlds.new("FernWorld")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (*BG_COLOR, 1.0)
    bg.inputs["Strength"].default_value = 1.1
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(bg.outputs[0], out.inputs[0])

def add_key_light(location, energy=800, size=15.0):
    ld = bpy.data.lights.new("Key", type='AREA')
    ld.energy = energy
    ld.size = size
    ld.color = (1.0, 1.0, 1.0)
    lo = bpy.data.objects.new("Key", ld)
    link(lo)
    lo.location = location
    lo.rotation_euler = (0, 0, 0)
    return lo

# ============================================================
# ASSET BUILDERS
# ============================================================
def build_mannequin(name, color, body_location, clothes_color=None,
                    clothes_type="torso", scale=1.0, fbi=False):
    """Build a single faceless glossy plastic mannequin.
    Returns the root empty. body_location is the world XYZ of the mannequin root."""
    body_mat = new_mat(f"{name}_body", color, roughness=0.10, metallic=0.05)
    body_mat.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 1.0 \
        if "Specular IOR Level" in body_mat.node_tree.nodes["Principled BSDF"].inputs else None

    root = bpy.data.objects.new(name, None)
    link(root)
    root.location = body_location
    root.scale = (scale, scale, scale)

    parts = []

    # Head (egg)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=0.13,
                                        location=(0, 0, 1.68))
    head = bpy.context.active_object
    head.name = f"{name}_head"
    head.scale = (0.95, 0.85, 1.15)
    head.data.materials.append(body_mat)
    parts.append(head)

    # Nose bump (only facial feature)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=6, radius=0.022,
                                        location=(0, -0.10, 1.66))
    nose = bpy.context.active_object
    nose.name = f"{name}_nose"
    nose.data.materials.append(body_mat)
    parts.append(nose)

    # Ears (simple)
    for s in (-1, 1):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=0.03,
                                            location=(s*0.12, 0, 1.68))
        ear = bpy.context.active_object
        ear.scale = (0.5, 0.8, 0.8)
        ear.data.materials.append(body_mat)
        parts.append(ear)

    # Neck
    bpy.ops.mesh.primitive_cylinder_add(radius=0.05, depth=0.10, location=(0, 0, 1.53))
    neck = bpy.context.active_object
    neck.data.materials.append(body_mat)
    parts.append(neck)

    # Torso (egg-shaped capsule)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=0.19,
                                        location=(0, 0, 1.26))
    torso = bpy.context.active_object
    torso.scale = (1.0, 0.65, 1.35)
    torso.data.materials.append(body_mat)
    parts.append(torso)

    # Arms + hands
    for s in (-1, 1):
        bpy.ops.mesh.primitive_cylinder_add(radius=0.045, depth=0.68,
                                            location=(s*0.225, 0, 1.22))
        arm = bpy.context.active_object
        arm.rotation_euler = (0, math.radians(s*8), 0)
        arm.data.materials.append(body_mat)
        parts.append(arm)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.05,
                                            location=(s*0.245, 0, 0.86))
        hand = bpy.context.active_object
        hand.scale = (0.8, 0.7, 1.1)
        hand.data.materials.append(body_mat)
        parts.append(hand)

    # Legs
    for s in (-1, 1):
        bpy.ops.mesh.primitive_cylinder_add(radius=0.065, depth=0.90,
                                            location=(s*0.085, 0, 0.45))
        leg = bpy.context.active_object
        leg.data.materials.append(body_mat)
        parts.append(leg)

    # Clothes
    if clothes_color and clothes_type != "none":
        cm = new_mat(f"{name}_cloth", clothes_color, roughness=0.45, metallic=0.0)
        if clothes_type in ("torso", "jacket", "fbi"):
            bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16,
                                                radius=0.20, location=(0, 0, 1.24))
            coat = bpy.context.active_object
            coat.scale = (1.05, 0.72, 1.32)
            coat.data.materials.append(cm)
            parts.append(coat)

    for p in parts:
        # Convert the mannequin's local body-part coordinates into its requested world position.
        p.location = Vector(body_location) + Vector(p.location) * scale
        p.scale = Vector(p.scale) * scale
        p.parent = root
        p.matrix_parent_inverse = root.matrix_world.inverted()

    return root

def build_droplet(location, radius=0.15, color=(0.85, 0.10, 0.05)):
    mat = new_mat("DropletMat", color, roughness=0.05, metallic=0.0,
                  emission=color, emission_str=0.3)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=24, radius=radius,
                                         location=location)
    o = bpy.context.active_object
    o.name = "Droplet"
    o.scale = (1, 1, 1.15)
    o.data.materials.append(mat)
    return o

def build_analyzer(location, name="Edison"):
    """Stylized black Edison-style box on a table."""
    mat_black = new_mat("AnalyzerBody", (0.02, 0.02, 0.03), roughness=0.35)
    mat_glow  = emission_mat("AnalyzerGlow", C_HOLO, 4.0)

    # Body
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    box = bpy.context.active_object
    box.name = name
    box.scale = (0.9, 0.55, 1.0)
    box.data.materials.append(mat_black)

    # Status light strip
    bpy.ops.mesh.primitive_cube_add(size=1,
                                    location=(location[0], location[1]-0.29, location[2]))
    strip = bpy.context.active_object
    strip.scale = (0.6, 0.02, 0.04)
    strip.data.materials.append(mat_glow)

    # Display panel
    bpy.ops.mesh.primitive_cube_add(size=1,
                                    location=(location[0], location[1]-0.29, location[2]+0.35))
    disp = bpy.context.active_object
    disp.scale = (0.5, 0.02, 0.35)
    disp.data.materials.append(mat_glow)

    return box

def build_hologram_plane(name, location, size=(1.5, 1.0), color=C_HOLO, alpha=0.45):
    mat = new_mat(name+"_mat", color, roughness=0.3, alpha=alpha,
                  emission=color, emission_str=1.5)
    bpy.ops.mesh.primitive_plane_add(size=1, location=location)
    o = bpy.context.active_object
    o.name = name
    o.scale = (size[0], size[1], 1)
    o.rotation_euler = (math.radians(90), 0, 0)
    o.data.materials.append(mat)
    return o

def build_text(name, body, location, size=0.25, color=(1, 1, 1),
               emission=True, rotation=(math.radians(90), 0, 0)):
    curve = bpy.data.curves.new(name, type='FONT')
    curve.body = body
    curve.size = size
    curve.align_x = 'CENTER'
    curve.align_y = 'CENTER'
    if emission:
        mat = emission_mat(name+"_mat", color, 2.0)
    else:
        mat = new_mat(name+"_mat", color, roughness=0.5)
    o = bpy.data.objects.new(name, curve)
    link(o)
    o.location = location
    # Text faces the camera at +Y, which looks toward -Y.
    if abs(rotation[0] - math.radians(90)) < 1e-6:
        rotation = (math.radians(-90), rotation[1], rotation[2])
    o.rotation_euler = rotation
    o.data.materials.append(mat)
    return o

def build_floor(location, size=(40, 40), color=(0.96, 0.97, 1.0)):
    m = new_mat("FloorMat", color, roughness=0.7)
    bpy.ops.mesh.primitive_plane_add(size=1, location=location)
    o = bpy.context.active_object
    o.name = "Floor"
    o.scale = (size[0], size[1], 1)
    o.rotation_euler = (0, 0, 0)
    o.data.materials.append(m)
    return o

def iter_animation_fcurves(anim_data):
    """Yield F-curves from both legacy actions and Blender 4.4+ layered actions."""
    if not anim_data or not anim_data.action:
        return
    action = anim_data.action
    # Legacy action API (Blender 4.3 and earlier).
    if hasattr(action, "fcurves"):
        yield from action.fcurves
        return

    # Layered action API (Blender 4.4+): F-curves live in the active slot's channel bag.
    slot = getattr(anim_data, "action_slot", None)
    if slot is None:
        return
    for layer in getattr(action, "layers", []):
        for strip in layer.strips:
            channelbag_fn = getattr(strip, "channelbag", None)
            if not callable(channelbag_fn):
                continue
            try:
                channelbag = channelbag_fn(slot)
            except TypeError:
                channelbag = channelbag_fn(slot, ensure=False)
            if channelbag is not None:
                yield from channelbag.fcurves


def build_caption(scene_num, text, color_bar=(0.05, 0.05, 0.05)):
    """Black pill caption inside window (bottom-center)."""
    sy = scene_y(scene_num)
    # Pill (flat rectangle acting as bar) - place at world coordinates
    pill_y = sy - 4.0
    pill_z = 2.4
    # Rounded-ish rectangle via scaled plane
    m = new_mat(f"CapBar_{scene_num}", color_bar, roughness=0.8, alpha=0.85)
    bpy.ops.mesh.primitive_plane_add(size=1,
                                     location=(0, pill_y, pill_z))
    bar = bpy.context.active_object
    bar.name = f"Caption_{scene_num}_Bar"
    bar.scale = (7.0, 0.55, 1)
    bar.rotation_euler = (math.radians(90), 0, 0)
    bar.data.materials.append(m)

    # Text
    txt = build_text(f"Caption_{scene_num}_Txt", text,
                     (0, pill_y - 0.02, pill_z),
                     size=0.20, color=(1, 1, 1), emission=True,
                     rotation=(0, 0, 0))
    # Text faces -Y so camera at Y+ looks toward -Y... need correct facing.
    txt.rotation_euler = (math.radians(-90), 0, 0)

    # Only visible during its scene's frames
    f0 = scene_frame_start(scene_num)
    f1 = scene_frame_end(scene_num)
    for ob in (bar, txt):
        ob.hide_render = True
        ob.keyframe_insert(data_path="hide_render", frame=f0-1)
        ob.hide_render = False
        ob.keyframe_insert(data_path="hide_render", frame=f0)
        ob.hide_render = False
        ob.keyframe_insert(data_path="hide_render", frame=f1)
        ob.hide_render = True
        ob.keyframe_insert(data_path="hide_render", frame=f1+1)
        # Constant interpolation
        if ob.animation_data and ob.animation_data.action:
            for fc in iter_animation_fcurves(ob.animation_data):
                for kp in fc.keyframe_points:
                    kp.interpolation = 'CONSTANT'

# ============================================================
# CAMERA KEYFRAMING HELPER
# ============================================================
def set_cam(cam, frame, loc, rot_deg=(math.radians(-90), 0, 0), ortho=None,
            interp='CONSTANT'):
    cam.location = Vector(loc)
    cam.rotation_euler = rot_deg
    cam.keyframe_insert(data_path="location", frame=frame)
    cam.keyframe_insert(data_path="rotation_euler", frame=frame)
    if ortho is not None:
        cam.data.ortho_scale = ortho
        cam.data.keyframe_insert(data_path="ortho_scale", frame=frame)

def set_ortho_interp(cam, interp='BEZIER'):
    if cam.data.animation_data and cam.data.animation_data.action:
        for fc in iter_animation_fcurves(cam.data.animation_data):
            for kp in fc.keyframe_points:
                kp.interpolation = interp

def finalize_cam_interp(cam):
    """Use hard cuts for camera transforms and smooth push-ins for lens scale."""
    if cam.animation_data and cam.animation_data.action:
        for fc in iter_animation_fcurves(cam.animation_data):
            for kp in fc.keyframe_points:
                kp.interpolation = 'CONSTANT'
    set_ortho_interp(cam, 'BEZIER')

# ============================================================
# SCENE BUILDERS (18 total)
# ============================================================
def clear_for_scene():
    for obj in list(bpy.data.objects):
        if obj.type == 'CAMERA' or obj.name.startswith(("MasterCam", "Bar", "Border", "White")):
            continue
        bpy.data.objects.remove(obj, do_unlink=True)

# -------------- SCENE 01: Red droplet in dark void --------------
def build_scene_01():
    sy = scene_y(1)
    # Dark backdrop
    bg = new_mat("S1_bg", (0.02, 0.02, 0.03), roughness=1.0)
    bpy.ops.mesh.primitive_plane_add(size=40, location=(0, sy - 6, 5))
    b = bpy.context.active_object
    b.rotation_euler = (math.radians(90), 0, 0)
    b.data.materials.append(bg)

    # Glass surface
    glass = new_mat("S1_glass", (0.9, 0.95, 1.0), roughness=0.1, alpha=0.6)
    bpy.ops.mesh.primitive_plane_add(size=6, location=(0, sy, -1.5))
    g = bpy.context.active_object
    g.rotation_euler = (math.radians(-90), 0, 0)
    g.data.materials.append(glass)

    # Droplet
    build_droplet((0, sy, 0), radius=0.35)

    # Key light above
    add_key_light((0, sy, 8), energy=1200, size=6)

    build_caption(1, "What if a tiny sample could unlock every test?")

# -------------- SCENE 02: Edison analyzer orbit --------------
def build_scene_02():
    sy = scene_y(2)
    build_floor((0, sy, -1.8), size=(20, 20))

    # Table
    tm = new_mat("S2_table", C_WHITE, roughness=0.4)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, sy, -0.9))
    t = bpy.context.active_object
    t.scale = (3.5, 1.8, 0.9)
    t.data.materials.append(tm)

    build_analyzer((0, sy, 0.3))
    add_key_light((3, sy, 6), energy=900, size=8)

    build_caption(2, "Theranos called it the Edison.")

# -------------- SCENE 03: Test cards grid --------------
def build_scene_03():
    sy = scene_y(3)
    build_floor((0, sy, -1.8), size=(30, 30))
    # Central vial
    m = new_mat("S3_vial", C_RED, roughness=0.1, emission=C_RED, emission_str=0.4)
    bpy.ops.mesh.primitive_cylinder_add(radius=0.12, depth=0.55,
                                         location=(0, sy, -0.6))
    v = bpy.context.active_object
    v.data.materials.append(m)

    # Orbiting "test cards" (planes with holo color)
    for i in range(10):
        angle = (i / 10.0) * math.tau
        r = 2.5
        x = math.cos(angle) * r
        z = math.sin(angle) * r * 0.6 + 0.3
        build_hologram_plane(f"S3_card_{i}", (x, sy - 0.4, z),
                             size=(0.7, 0.45), alpha=0.6)

    add_key_light((0, sy, 8), energy=700, size=10)
    build_caption(3, "One drop. Hundreds of tests.")

# -------------- SCENE 04: $9B --------------
def build_scene_04():
    sy = scene_y(4)
    build_floor((0, sy, -1.8), size=(40, 40))
    # Simple tower silhouettes
    for i, x in enumerate([-4, -2.5, 2.5, 4]):
        m = new_mat(f"S4_tower{i}", (0.7, 0.75, 0.85), roughness=0.6)
        bpy.ops.mesh.primitive_cube_add(size=1, location=(x, sy - 2, -1.8 + 2.5))
        t = bpy.context.active_object
        t.scale = (1.0, 1.0, 2.5 + i*0.4)
        t.data.materials.append(m)
    # $9B text
    build_text("S4_9B", "$9B", (0, sy, 1.5), size=2.4, color=(1, 1, 1),
               emission=True, rotation=(math.radians(90), 0, 0))
    build_text("S4_lbl", "PEAK VALUATION", (0, sy - 1.5, 0.2), size=0.28,
               color=C_HOLO, emission=True, rotation=(math.radians(90), 0, 0))

    add_key_light((0, sy - 5, 6), energy=800, size=12)
    build_caption(4, "Valued at nine billion dollars.")

# -------------- SCENE 05: Glass corridor --------------
def build_scene_05():
    sy = scene_y(5)
    build_floor((0, sy, -1.8), size=(30, 30))
    # Side walls (glass)
    for x in (-4, 4):
        m = new_mat(f"S5_wall_{x}", (0.9, 0.95, 1.0), roughness=0.1, alpha=0.4)
        bpy.ops.mesh.primitive_cube_add(size=1, location=(x, sy - 4, 1.5))
        w = bpy.context.active_object
        w.scale = (0.05, 8, 3)
        w.data.materials.append(m)
    # Technician at monitor
    build_mannequin("S5_tech", C_BLUE, (0, sy - 3, -1.8), clothes_color=C_NAVY,
                    clothes_type="torso", scale=1.0)
    # Monitor with graph
    build_hologram_plane("S5_monitor", (0, sy - 4.2, -0.2),
                         size=(1.5, 1.0), color=C_HOLO, alpha=0.7)
    add_key_light((0, sy - 2, 6), energy=700, size=10)
    build_caption(5, "But could it actually work?")

# -------------- SCENE 06: 2003 office --------------
def build_scene_06():
    sy = scene_y(6)
    build_floor((0, sy, -1.8), size=(20, 20))
    # Walls (warm white)
    wall_m = new_mat("S6_wall", (0.95, 0.93, 0.90), roughness=0.8)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, sy - 6, 1.5))
    back = bpy.context.active_object
    back.scale = (10, 0.05, 3.5)
    back.data.materials.append(wall_m)

    # Desk
    desk_m = new_mat("S6_desk", C_GREY, roughness=0.6)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, sy - 2, -1.0))
    d = bpy.context.active_object
    d.scale = (3, 1.2, 0.1)
    d.data.materials.append(desk_m)

    # Holmes (yellow)
    build_mannequin("S6_holmes", C_YELLOW, (-0.8, sy - 3, -1.8),
                    clothes_color=C_NAVY, clothes_type="torso", scale=1.0)

    # Notebook
    nb = new_mat("S6_notebook", (0.85, 0.85, 0.80), roughness=0.6)
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, sy - 1.9, -0.95))
    n = bpy.context.active_object
    n.scale = (0.5, 0.35, 1)
    n.data.materials.append(nb)

    add_key_light((-3, sy - 4, 5), energy=800, size=8)
    build_caption(6, "Rewind to 2003. She was 19.")

# -------------- SCENE 07: Founder with mission --------------
def build_scene_07():
    sy = scene_y(7)
    build_floor((0, sy, -1.8), size=(20, 20))
    wall_m = new_mat("S7_wall", C_WHITE, roughness=0.7)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, sy - 5, 1.5))
    w = bpy.context.active_object
    w.scale = (12, 0.05, 3.5)
    w.data.materials.append(wall_m)

    # Whiteboard
    bpy.ops.mesh.primitive_plane_add(size=1, location=(2, sy - 4.95, 0.2))
    wb = bpy.context.active_object
    wb.scale = (2.5, 1.5, 1)
    wb.rotation_euler = (math.radians(90), 0, 0)
    wb.data.materials.append(new_mat("S7_board", (0.98, 0.98, 0.98), roughness=0.3))

    build_mannequin("S7_holmes", C_YELLOW, (-1.0, sy - 3, -1.8),
                    clothes_color=C_NAVY, clothes_type="torso")
    build_mannequin("S7_emp1", C_BLUE, (0.8, sy - 2.5, -1.8),
                    clothes_color=C_GREY, clothes_type="torso")
    build_mannequin("S7_emp2", C_BLUE, (1.8, sy - 3.5, -1.8),
                    clothes_color=C_NAVY, clothes_type="torso")

    add_key_light((0, sy - 2, 6), energy=700, size=10)
    build_caption(7, "The goal: smaller samples, easier access.")

# -------------- SCENE 08: College leap --------------
def build_scene_08():
    sy = scene_y(8)
    build_floor((0, sy, -1.8), size=(30, 30))
    # Campus-ish backdrop: simple arc buildings
    bm = new_mat("S8_bld", (0.85, 0.87, 0.92), roughness=0.6)
    for x in (-5, 5):
        bpy.ops.mesh.primitive_cube_add(size=1, location=(x, sy - 6, 1.0))
        b = bpy.context.active_object
        b.scale = (3, 2, 3)
        b.data.materials.append(bm)

    build_mannequin("S8_holmes", C_YELLOW, (0, sy - 3, -1.8),
                    clothes_color=C_GREY, clothes_type="torso")

    add_key_light((4, sy - 4, 6), energy=800, size=10)
    build_caption(8, "She left Stanford in her second year.")

# -------------- SCENE 09: Early employees --------------
def build_scene_09():
    sy = scene_y(9)
    build_floor((0, sy, -1.8), size=(20, 20))
    build_mannequin("S9_h", C_YELLOW, (0, sy - 3, -1.8),
                    clothes_color=C_NAVY, clothes_type="torso")
    build_mannequin("S9_e1", C_BLUE, (-1.8, sy - 3.5, -1.8),
                    clothes_color=C_GREY, clothes_type="torso")
    build_mannequin("S9_e2", C_BLUE, (1.8, sy - 3.5, -1.8),
                    clothes_color=C_NAVY, clothes_type="torso")
    build_mannequin("S9_e3", C_BLUE, (2.8, sy - 4, -1.8),
                    clothes_color=C_GREY, clothes_type="torso")
    # Prototype bench
    bm = new_mat("S9_bench", C_GREY, roughness=0.6)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, sy - 2, -0.9))
    b = bpy.context.active_object
    b.scale = (4, 1.2, 0.9)
    b.data.materials.append(bm)
    add_key_light((0, sy - 2, 7), energy=800, size=10)
    build_caption(9, "Building prototypes in a rented office.")

# -------------- SCENE 10: Edison build --------------
def build_scene_10():
    sy = scene_y(10)
    build_floor((0, sy, -1.8), size=(20, 20))
    build_mannequin("S10_tech", C_BLUE, (-1.2, sy - 3, -1.8),
                    clothes_color=C_WHITE, clothes_type="torso")
    build_analyzer((1.0, sy, 0.0))
    build_hologram_plane("S10_holo", (1.0, sy - 0.35, 0.7),
                         size=(0.9, 0.55), alpha=0.5)
    add_key_light((0, sy - 2, 6), energy=900, size=8)
    build_caption(10, "The Edison prototype takes shape.")

# -------------- SCENE 11: Walgreens promise --------------
def build_scene_11():
    sy = scene_y(11)
    build_floor((0, sy, -1.8), size=(20, 20))
    build_mannequin("S11_h", C_YELLOW, (-1.0, sy - 3, -1.8),
                    clothes_color=C_NAVY, clothes_type="torso")
    build_mannequin("S11_w", C_BLACK, (1.2, sy - 3.5, -1.8),
                    clothes_color=C_GREY, clothes_type="torso")
    # Store sign
    build_text("S11_sign", "WELLNESS", (0, sy - 5, 1.8), size=0.6,
               color=C_HOLO, emission=True,
               rotation=(math.radians(90), 0, 0))
    add_key_light((0, sy - 2, 6), energy=700, size=10)
    build_caption(11, "A partnership with Walgreens is announced.")

# -------------- SCENE 12: Walgreens reality --------------
def build_scene_12():
    sy = scene_y(12)
    build_floor((0, sy, -1.8), size=(20, 20))
    # Red patients (crowd of 3)
    for i, x in enumerate([-2.5, -1.0, 0.5]):
        build_mannequin(f"S12_pt{i}", C_RED, (x, sy - 2.5, -1.8),
                        clothes_color=C_GREY, clothes_type="torso", scale=0.95)
    # Yellow authority figure
    build_mannequin("S12_auth", C_YELLOW, (2.5, sy - 3.5, -1.8),
                    clothes_color=C_NAVY, clothes_type="torso")
    # Testing kiosk
    km = new_mat("S12_kiosk", C_WHITE, roughness=0.4)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, sy - 4, -0.5))
    k = bpy.context.active_object
    k.scale = (2, 0.8, 2)
    k.data.materials.append(km)
    add_key_light((0, sy - 2, 6), energy=800, size=10)
    build_caption(12, "Customers arrive. Real samples. Real risk.")

# -------------- SCENE 13: Scaling / assembly --------------
def build_scene_13():
    sy = scene_y(13)
    build_floor((0, sy, -1.8), size=(30, 30))
    # Row of blue technicians
    for i, x in enumerate([-3, -1.5, 0, 1.5, 3]):
        build_mannequin(f"S13_t{i}", C_BLUE, (x, sy - 3 - i*0.3, -1.8),
                        clothes_color=C_WHITE, clothes_type="torso", scale=0.9)
    # Background analyzers
    for x in (-4, 4):
        build_analyzer((x, sy - 5, 0))
    add_key_light((0, sy - 3, 7), energy=900, size=12)
    build_caption(13, "The company scales up, fast.")

# -------------- SCENE 14: Press / promotion --------------
def build_scene_14():
    sy = scene_y(14)
    build_floor((0, sy, -1.8), size=(20, 20))
    build_mannequin("S14_h", C_YELLOW, (0, sy - 3, -1.8),
                    clothes_color=C_NAVY, clothes_type="torso")
    # Black "camera" crowd
    for i, x in enumerate([-3, -1.5, 1.5, 3]):
        build_mannequin(f"S14_p{i}", C_BLACK, (x, sy - 2 - i*0.2, -1.8),
                        clothes_color=C_BLACK, clothes_type="torso", scale=0.9)
    add_key_light((0, sy - 2, 6), energy=900, size=10)
    build_caption(14, "Media attention grows.")

# -------------- SCENE 15: Investors / board --------------
def build_scene_15():
    sy = scene_y(15)
    build_floor((0, sy, -1.8), size=(20, 20))
    # Boardroom table
    tm = new_mat("S15_table", C_WHITE, roughness=0.3)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, sy - 3, -0.9))
    t = bpy.context.active_object
    t.scale = (5, 2.5, 0.1)
    t.data.materials.append(tm)
    # Yellow executives
    build_mannequin("S15_h", C_YELLOW, (-1.5, sy - 4, -1.8),
                    clothes_color=C_NAVY, clothes_type="torso")
    build_mannequin("S15_b", C_YELLOW, (1.5, sy - 4, -1.8),
                    clothes_color=C_NAVY, clothes_type="torso")
    # Black investors
    build_mannequin("S15_i1", C_BLACK, (-3.5, sy - 2.5, -1.8),
                    clothes_color=C_GREY, clothes_type="torso")
    build_mannequin("S15_i2", C_BLACK, (3.5, sy - 2.5, -1.8),
                    clothes_color=C_NAVY, clothes_type="torso")
    add_key_light((0, sy - 2, 7), energy=800, size=12)
    build_caption(15, "Investors buy in. Board seats fill up.")

# -------------- SCENE 16: Retail rollout --------------
def build_scene_16():
    sy = scene_y(16)
    build_floor((0, sy, -1.8), size=(20, 20))
    # Store counter
    cm = new_mat("S16_counter", C_WHITE, roughness=0.4)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, sy - 3.5, -1.0))
    c = bpy.context.active_object
    c.scale = (5, 1, 1)
    c.data.materials.append(cm)
    # Red patients queuing
    for i, x in enumerate([-2, 0, 2]):
        build_mannequin(f"S16_p{i}", C_RED, (x, sy - 1.5, -1.8),
                        clothes_color=C_GREY, clothes_type="torso", scale=0.95)
    # Yellow clerk behind counter
    build_mannequin("S16_c", C_YELLOW, (0, sy - 4.5, -1.8),
                    clothes_color=C_NAVY, clothes_type="torso", scale=0.95)
    add_key_light((0, sy - 2, 6), energy=800, size=10)
    build_caption(16, "Wellness centers open across the country.")

# -------------- SCENE 17: Proprietary vs conventional --------------
def build_scene_17():
    sy = scene_y(17)
    build_floor((0, sy, -1.8), size=(30, 30))
    # Left: Edison (small)
    build_analyzer((-3, sy, 0.0))
    # Right: conventional lab analyzer (taller box)
    m = new_mat("S17_conv", C_WHITE, roughness=0.5)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(3, sy, 0.0))
    b = bpy.context.active_object
    b.scale = (1.0, 0.7, 1.6)
    b.data.materials.append(m)

    # Labels
    build_text("S17_lbl1", "EDISON", (-3, sy - 1.2, -1.2), size=0.25,
               color=C_HOLO, emission=True,
               rotation=(math.radians(90), 0, 0))
    build_text("S17_lbl2", "CONVENTIONAL", (3, sy - 1.2, -1.2), size=0.25,
               color=C_HOLO, emission=True,
               rotation=(math.radians(90), 0, 0))

    add_key_light((0, sy - 2, 7), energy=800, size=12)
    build_caption(17, "Proprietary vs. conventional. Which was used?")

# -------------- SCENE 18: Journalist / first reporting --------------
def build_scene_18():
    sy = scene_y(18)
    build_floor((0, sy, -1.8), size=(20, 20))
    # Journalist (green) at desk with papers
    build_mannequin("S18_j", C_GREEN, (0, sy - 3, -1.8),
                    clothes_color=C_GREY, clothes_type="torso")
    # Desk with papers
    dm = new_mat("S18_desk", C_WHITE, roughness=0.5)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, sy - 2, -0.9))
    d = bpy.context.active_object
    d.scale = (3, 1, 0.9)
    d.data.materials.append(dm)
    for i, x in enumerate([-0.6, 0, 0.6]):
        pm = new_mat(f"S18_paper{i}", (0.95, 0.95, 0.90), roughness=0.6)
        bpy.ops.mesh.primitive_plane_add(size=1, location=(x, sy - 1.9, -0.9))
        p = bpy.context.active_object
        p.scale = (0.35, 0.5, 1)
        p.rotation_euler = (math.radians(-90), 0, i*0.1)
        p.data.materials.append(pm)
    # Headline hologram
    build_hologram_plane("S18_headline", (0, sy - 5, 1.5),
                         size=(3.0, 0.9), color=C_HOLO, alpha=0.6)
    add_key_light((0, sy - 2, 6), energy=800, size=10)
    build_caption(18, "A journalist starts asking questions.")

# ============================================================
# RENDER / COMPOSITOR
# ============================================================
def setup_render():
    scn = bpy.context.scene
    scn.render.resolution_x = 1080
    scn.render.resolution_y = 1920
    scn.render.resolution_percentage = 100
    scn.render.fps = FPS
    scn.render.fps_base = 1.0
    scn.render.image_settings.file_format = 'PNG'
    scn.render.filepath = "//renders/theranos_"
    scn.frame_start = 1
    scn.frame_end = NUM_SCENES * FRAMES_PER_SC
    # Prefer EEVEE for speed
    try:
        scn.render.engine = 'BLENDER_EEVEE_NEXT'
    except Exception:
        try:
            scn.render.engine = 'BLENDER_EEVEE'
        except Exception:
            scn.render.engine = 'CYCLES'
    if scn.render.engine == 'CYCLES':
        scn.cycles.samples = 64

def setup_compositor(cam):
    """Ortho camera approach: borders are 3D planes parented to camera,
    so no compositor letterboxing is needed. Output is already 1080x1920."""
    bpy.context.scene.use_nodes = False

# ============================================================
# MAIN CAMERA ANIMATION (hard cuts between scenes)
# ============================================================
def animate_camera(cam):
    builders = [
        build_scene_01, build_scene_02, build_scene_03, build_scene_04,
        build_scene_05, build_scene_06, build_scene_07, build_scene_08,
        build_scene_09, build_scene_10, build_scene_11, build_scene_12,
        build_scene_13, build_scene_14, build_scene_15, build_scene_16,
        build_scene_17, build_scene_18,
    ]

    for i, builder in enumerate(builders, start=1):
        builder()  # retain each scene; the camera clip range isolates the active scene

        sy = scene_y(i)
        f0 = scene_frame_start(i)
        f1 = scene_frame_end(i)

        # Camera start position for scene
        cam.location = (0, sy + 10.0, 5.0)  # keep current-scene geometry safely in front of the near clip
        cam.rotation_euler = (math.radians(-90), 0, 0)
        cam.data.ortho_scale = ORTHO_SCALE
        cam.keyframe_insert("location", frame=f0)
        cam.keyframe_insert("rotation_euler", frame=f0)
        cam.data.keyframe_insert("ortho_scale", frame=f0)

        # A tiny camera move during the scene (ortho push-in = ortho_scale change)
        cam.data.ortho_scale = ORTHO_SCALE * 0.92
        cam.data.keyframe_insert("ortho_scale", frame=f1)

    # Set transform keys to CONSTANT and lens keys to BEZIER.
    finalize_cam_interp(cam)

# ============================================================
# MAIN
# ============================================================
def main():
    wipe()
    setup_world()
    setup_render()
    cam = setup_camera()
    make_borders(cam)

    # Rebuild each scene one at a time as camera moves through (hard cuts).
    # NOTE: clear_for_scene() removes ALL non-camera objects each pass,
    # so only one scene's content exists at a time — but we still keyframe
    # camera per scene. In Blender, objects deleted after keyframing the
    # camera will leave camera keys intact.
    #
    # Because we're clearing between scenes, this loop must live-key the
    # camera, then rebuild. The final scene's objects remain in the file
    # for the last frame; earlier scenes will be empty if user scrubs back.
    #
    # For a render-everything workflow, use "Render > Render Animation" —
    # it evaluates the full timeline. Alternatively, save one .blend per
    # scene using the scene builders individually (recommended by the PDF
    # for scene independence).
    animate_camera(cam)

    import os
    os.makedirs(os.path.abspath("output/theranos_experiment/renders"), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath("output/theranos_experiment/theranos_3min.blend"))
    print("✓ Script complete. File saved. Render with Ctrl+F12.")

# ============================================================
# RUN
# ============================================================
if __name__ == "__main__":
    main()
# Isolated-branch execution trigger commit; original source is preserved beside this file.
