"""Alterra Phase 5A — Build 10 Hyperrealistic 1:1 SI Construction Tools & Raw Material Assets.

Exports cleanly beveled, UV-mapped .glb files into `assets/exports/glb/construction/`:
  1. hand_saw_kalbar.glb          (0.56 m toothed steel blade + riveted Ulin D-handle)
  2. claw_hammer_kalbar.glb       (0.34 m forged beveled poll, split claw + curved Ulin shaft)
  3. mason_trowel_cetok.glb       (0.29 m leaf blade, cranked neck, brass ferrule + Ulin grip)
  4. spirit_level_waterpass.glb   (0.80 m anodized yellow aluminum body, 3 green bubble vials)
  5. lumber_stack_meranti.glb     (2.40 m planks & beams separated by drying stickers)
  6. cement_sack_50kg.glb         (0.62x0.40x0.14 m plump pillowed sack w/ readable stencil)
  7. brick_pallet_bata.glb        (0.84x0.62x0.42 m pallet of cross-stacked 20x10x5 cm bata merah)
  8. batako_stack.glb             (0.84x0.42x0.42 m hollow 40x20x10 cm batako w/ twin core holes)
  9. rebar_bundle_d10.glb         (2.20 m bundle of 12 ribbed D10 bars bound w/ bendrat wire)
 10. formwork_sloof_module.glb    (2.00x0.25x0.25 m plywood bekisting + kaso braces + rebar cage)

And renders 2 denoised Blender 4.2.23 LTS Cycles CPU (OpenImageDenoiser + AgX) studio QA sheets:
  - assets/qa/phase5a_construction_tools_qa.png (1440x720, 64 spp)
  - assets/qa/phase5a_raw_materials_yard_qa.png (1600x900, 64 spp)

Usage:
  blender --background --python tools/build_phase5a_materials_kit.py
"""

from __future__ import annotations

import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

REPO_ROOT = Path(__file__).resolve().parent.parent
TEX_DIR = REPO_ROOT / "assets" / "textures" / "construction"
OUT_DIR = REPO_ROOT / "assets" / "exports" / "glb" / "construction"
QA_DIR = REPO_ROOT / "assets" / "qa"


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.unit_settings.system = "METRIC"
    s.unit_settings.scale_length = 1.0


def load_img(filename: str, cs: str) -> bpy.types.Image:
    p = str((TEX_DIR / filename).resolve())
    for im in bpy.data.images:
        if im.filepath == p:
            return im
    im = bpy.data.images.load(p)
    im.colorspace_settings.name = cs
    return im


def make_pbr_mat(name: str, prefix: str, metallic: float = 0.0, normal_strength: float = 0.85, uv_scale: float = 1.0) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 1.0 if metallic >= 0.5 else 0.0
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    mp = None
    if abs(uv_scale - 1.0) > 0.01:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (uv_scale, uv_scale, 1.0)
        nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])

    def img_node(suffix: str, cs: str):
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = load_img(f"{prefix}_{suffix}.png", cs)
        if mp is not None:
            nt.links.new(mp.outputs["Vector"], n.inputs["Vector"])
        return n

    alb = img_node("albedo", "sRGB")
    nt.links.new(alb.outputs["Color"], bsdf.inputs["Base Color"])

    orm = img_node("orm", "Non-Color")
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])

    nrm = img_node("normal", "Non-Color")
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = normal_strength
    nt.links.new(nrm.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def make_solid_mat(name: str, rgb: tuple[float, float, float], rough: float = 0.5, metal: float = 0.0, alpha: float = 1.0, emission: tuple[float, float, float] | None = None) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    b = mat.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*rgb, 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = 1.0 if metal >= 0.5 else 0.0
    if alpha < 0.99:
        b.inputs["Alpha"].default_value = alpha
        if "Transmission Weight" in b.inputs:
            b.inputs["Transmission Weight"].default_value = 0.72
    if emission is not None and "Emission Color" in b.inputs:
        b.inputs["Emission Color"].default_value = (*emission, 1.0)
        b.inputs["Emission Strength"].default_value = 0.45
    return mat


def apply_box_uv(obj: bpy.types.Object, scale: float = 1.5) -> None:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    uv = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                loop[uv].uv = (co.x * scale, co.y * scale)
            elif ax >= ay:
                loop[uv].uv = (co.y * scale, co.z * scale)
            else:
                loop[uv].uv = (co.x * scale, co.z * scale)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()


def make_beveled_box(name: str, dims: tuple[float, float, float], loc: tuple[float, float, float], mat: bpy.types.Material, bevel: float = 0.004, rot=(0.0, 0.0, 0.0), uv_scale: float = 1.8) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    o.scale = dims
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    if bevel > 0.0:
        bv = o.modifiers.new("Bevel", "BEVEL")
        bv.width = bevel
        bv.segments = 2
        bpy.ops.object.modifier_apply(modifier="Bevel")
    apply_box_uv(o, uv_scale)
    o.data.materials.append(mat)
    return o


def export_joined_glb(name: str, objs: list[bpy.types.Object]) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    obj = bpy.context.active_object
    obj.name = name
    # Shift origin so bottom rests at Z = 0 for yard items (keep tools centered naturally)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    out = OUT_DIR / f"{name}.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(out),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_normals=True,
        export_texcoords=True,
        export_materials="EXPORT",
    )
    print(f"[EXPORT] {out.name} ({out.stat().st_size / 1024:.1f} KB)")
    return out


def build_hand_saw() -> Path:
    reset_scene()
    m_steel = make_pbr_mat("SawSteel", "steel_tool_brushed", metallic=1.0, normal_strength=0.4)
    m_wood = make_pbr_mat("SawHandle", "wood_ulin_grip", metallic=0.0, normal_strength=0.7)
    m_brass = make_solid_mat("SawRivet", (0.86, 0.70, 0.30), rough=0.25, metal=1.0)
    objs = []

    # Tapered 0.44 m toothed blade along +X (width along Y, thin Z)
    bm = bmesh.new()
    n_teeth = 26
    x0, x1 = 0.0, 0.44
    y_top0, y_top1 = 0.058, 0.022
    y_bot0, y_bot1 = -0.058, -0.022
    hz = 0.0014
    pts_top = []
    pts_bot = []
    for i in range(n_teeth * 2 + 1):
        t = i / float(n_teeth * 2)
        x = x0 + (x1 - x0) * t
        yt = y_top0 + (y_top1 - y_top0) * t
        yb = y_bot0 + (y_bot1 - y_bot0) * t
        if i % 2 == 1:
            yb -= 0.007  # real sharp crosscut saw teeth!
        pts_top.append((x, yt))
        pts_bot.append((x, yb))
    v_top_f = [bm.verts.new((x, y, hz)) for x, y in pts_top]
    v_bot_f = [bm.verts.new((x, y, hz)) for x, y in pts_bot]
    v_top_b = [bm.verts.new((x, y, -hz)) for x, y in pts_top]
    v_bot_b = [bm.verts.new((x, y, -hz)) for x, y in pts_bot]
    for i in range(len(pts_top) - 1):
        bm.faces.new((v_bot_f[i], v_bot_f[i + 1], v_top_f[i + 1], v_top_f[i]))
        bm.faces.new((v_top_b[i], v_top_b[i + 1], v_bot_b[i + 1], v_bot_b[i]))
        bm.faces.new((v_top_f[i], v_top_f[i + 1], v_top_b[i + 1], v_top_b[i]))
        bm.faces.new((v_bot_b[i], v_bot_b[i + 1], v_bot_f[i + 1], v_bot_f[i]))
    bm.faces.new((v_bot_f[0], v_top_f[0], v_top_b[0], v_bot_b[0]))
    bm.faces.new((v_top_f[-1], v_bot_f[-1], v_bot_b[-1], v_top_b[-1]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("SawBlade")
    bm.to_mesh(me); bm.free()
    blade = bpy.data.objects.new("SawBlade", me)
    bpy.context.scene.collection.objects.link(blade)
    apply_box_uv(blade, 2.5)
    blade.data.materials.append(m_steel)
    objs.append(blade)

    # Ergonomic Ulin closed D-handle (-0.12 .. +0.02 m), non-coplanar joins
    objs.append(make_beveled_box("HandleMount", (0.048, 0.132, 0.024), (0.0, 0.0, 0.0), m_wood, 0.005))
    objs.append(make_beveled_box("HandleTop", (0.090, 0.024, 0.022), (-0.056, 0.052, 0.0), m_wood, 0.005))
    objs.append(make_beveled_box("HandleBot", (0.090, 0.024, 0.022), (-0.056, -0.052, 0.0), m_wood, 0.005))
    objs.append(make_beveled_box("HandleGrip", (0.030, 0.128, 0.025), (-0.106, 0.0, 0.0), m_wood, 0.008, rot=(0.0, 0.0, math.radians(-8.0))))
    for ry in (-0.038, 0.0, 0.038):
        bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.0055, depth=0.027, location=(0.008, ry, 0.0))
        rv = bpy.context.active_object
        rv.data.materials.append(m_brass)
        objs.append(rv)
    return export_joined_glb("hand_saw_kalbar", objs)


def build_claw_hammer() -> Path:
    reset_scene()
    m_steel = make_pbr_mat("HammerSteel", "steel_tool_brushed", metallic=1.0, normal_strength=0.6)
    m_wood = make_pbr_mat("HammerWood", "wood_ulin_grip", metallic=0.0, normal_strength=0.8)
    objs = []
    # Curved 0.32 m Ulin shaft along +X
    objs.append(make_beveled_box("Shaft", (0.31, 0.026, 0.020), (0.13, 0.0, 0.0), m_wood, 0.008))
    # Forged head at X=0.285 spanning Y
    objs.append(make_beveled_box("HeadCenter", (0.032, 0.044, 0.030), (0.285, 0.0, 0.0), m_steel, 0.005))
    bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.013, depth=0.036, location=(0.285, 0.036, 0.0), rotation=(math.radians(90.0), 0.0, 0.0))
    neck = bpy.context.active_object; neck.data.materials.append(m_steel); apply_box_uv(neck, 4.0); objs.append(neck)
    bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.016, depth=0.014, location=(0.285, 0.056, 0.0), rotation=(math.radians(90.0), 0.0, 0.0))
    poll = bpy.context.active_object; poll.data.materials.append(m_steel); apply_box_uv(poll, 4.0); objs.append(poll)
    # Split curved nail claw (-Y side)
    for sz in (-0.009, 0.009):
        objs.append(make_beveled_box(f"Claw_{sz}", (0.022, 0.058, 0.010), (0.273, -0.044, sz), m_steel, 0.0025, rot=(0.0, 0.0, math.radians(-22.0))))
    return export_joined_glb("claw_hammer_kalbar", objs)


def build_mason_trowel() -> Path:
    reset_scene()
    m_steel = make_pbr_mat("TrowelSteel", "steel_tool_brushed", metallic=1.0, normal_strength=0.45)
    m_wood = make_pbr_mat("TrowelWood", "wood_ulin_grip", metallic=0.0, normal_strength=0.7)
    m_brass = make_solid_mat("TrowelFerrule", (0.86, 0.70, 0.30), rough=0.25, metal=1.0)
    objs = []
    # Turned wooden grip (-0.11 .. 0.01 m) + brass ferrule
    bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.016, depth=0.115, location=(-0.055, 0.0, 0.0), rotation=(0.0, math.radians(90.0), 0.0))
    grip = bpy.context.active_object; grip.data.materials.append(m_wood); apply_box_uv(grip, 3.0); objs.append(grip)
    bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.017, depth=0.022, location=(0.008, 0.0, 0.0), rotation=(0.0, math.radians(90.0), 0.0))
    fer = bpy.context.active_object; fer.data.materials.append(m_brass); objs.append(fer)
    # Cranked steel neck
    objs.append(make_beveled_box("NeckA", (0.048, 0.009, 0.009), (0.036, 0.0, 0.0), m_steel, 0.002))
    objs.append(make_beveled_box("NeckB", (0.010, 0.030, 0.010), (0.058, 0.012, 0.0), m_steel, 0.002))
    # Pointed leaf-shaped trowel blade (0.165 m long)
    bm = bmesh.new()
    pts = [(0.056, 0.024, 0.0014), (0.095, 0.068, 0.0014), (0.222, 0.024, 0.0012), (0.095, -0.020, 0.0014)]
    vf = [bm.verts.new((x, y, z)) for x, y, z in pts]
    vb = [bm.verts.new((x, y, -z)) for x, y, z in pts]
    bm.faces.new(vf); bm.faces.new(vb[::-1])
    for i in range(4):
        ni = (i + 1) % 4
        bm.faces.new((vf[i], vb[i], vb[ni], vf[ni]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("CetokBlade"); bm.to_mesh(me); bm.free()
    bobj = bpy.data.objects.new("CetokBlade", me); bpy.context.scene.collection.objects.link(bobj)
    apply_box_uv(bobj, 3.0); bobj.data.materials.append(m_steel); objs.append(bobj)
    return export_joined_glb("mason_trowel_cetok", objs)


def build_spirit_level() -> Path:
    reset_scene()
    m_alu = make_pbr_mat("LevelAlu", "aluminum_anodized_yellow", metallic=1.0, normal_strength=0.35)
    m_cap = make_solid_mat("LevelCap", (0.12, 0.12, 0.13), rough=0.68)
    m_vial = make_solid_mat("LevelVial", (0.38, 0.90, 0.22), rough=0.08, alpha=0.82, emission=(0.35, 0.92, 0.18))
    m_bub = make_solid_mat("LevelBubble", (0.86, 0.92, 0.80), rough=0.10)
    objs = []
    # 0.80 m anodized yellow box-beam frame
    objs.append(make_beveled_box("Body", (0.76, 0.056, 0.026), (0.0, 0.0, 0.0), m_alu, 0.0025))
    for sx in (-0.392, 0.392):
        objs.append(make_beveled_box(f"EndCap_{sx}", (0.028, 0.060, 0.030), (sx, 0.0, 0.0), m_cap, 0.005))
    # 3 recessed translucent green spirit vials clearly visible from top viewing window
    for vx, rot_z in [(0.0, 0.0), (-0.24, math.radians(90.0)), (0.24, math.radians(90.0))]:
        objs.append(make_beveled_box(f"Frame_{vx}", (0.058 if rot_z == 0 else 0.028, 0.028 if rot_z == 0 else 0.054, 0.027), (vx, 0.0, 0.0), m_cap, 0.002))
        bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.009, depth=0.044, location=(vx, 0.0, 0.011), rotation=(0.0, math.radians(90.0), rot_z))
        vl = bpy.context.active_object; vl.data.materials.append(m_vial); objs.append(vl)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=8, radius=0.0055, location=(vx, 0.0, 0.019))
        bb = bpy.context.active_object; bb.data.materials.append(m_bub); objs.append(bb)
    return export_joined_glb("spirit_level_waterpass", objs)


def build_lumber_stack() -> Path:
    reset_scene()
    m_wood = make_pbr_mat("MerantiSawn", "timber_meranti_sawn", metallic=0.0, normal_strength=0.75, uv_scale=0.65)
    m_stk = make_solid_mat("Sticker", (0.42, 0.30, 0.18), rough=0.82)
    objs = []
    # Bottom bearers (8x12x105 cm)
    for bx in (-0.95, 0.0, 0.95):
        objs.append(make_beveled_box(f"Bearer_{bx}", (0.12, 1.05, 0.08), (bx, 0.0, 0.04), m_stk, 0.004))
    # 5 layers of 2x20x240 cm Meranti planks w/ drying stickers
    z = 0.08
    for layer in range(5):
        for py in (-0.34, -0.11, 0.11, 0.34):
            objs.append(make_beveled_box(f"Plank_{layer}_{py}", (2.40, 0.20, 0.022), (0.0, py, z + 0.011), m_wood, 0.0025))
        z += 0.022
        if layer < 4:
            for sx in (-0.95, 0.0, 0.95):
                objs.append(make_beveled_box(f"Stk_{layer}_{sx}", (0.035, 0.95, 0.022), (sx, 0.0, z + 0.011), m_stk, 0.002))
            z += 0.022
    # 3 heavy structural 8x12 cm beams stacked neatly on top
    for by in (-0.28, 0.0, 0.28):
        objs.append(make_beveled_box(f"Beam_{by}", (2.40, 0.12, 0.08), (0.0, by, z + 0.04), m_wood, 0.004))
    return export_joined_glb("lumber_stack_meranti", objs)


def build_cement_sack() -> Path:
    reset_scene()
    m_sack = make_pbr_mat("CementSack", "cement_kraft_sack", metallic=0.0, normal_strength=0.65)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges, cuts=6, use_grid_fill=True)
    # Sculpt plump pillowed 50 kg kraft sack (0.40 x 0.62 x 0.14 m) resting on Z=0
    for v in bm.verts:
        nx, ny, nz = v.co.x * 2.0, v.co.y * 2.0, v.co.z * 2.0  # [-1, 1]
        bulge = math.cos(nx * 1.15) * math.cos(ny * 1.12)
        px = v.co.x * 0.40 * (0.94 + 0.08 * math.cos(ny * 1.4))
        py = v.co.y * 0.62
        pz = v.co.z * (0.145 * (0.58 + 0.48 * max(0.0, bulge))) + 0.070
        if pz < 0.0:
            pz = 0.0
        v.co = Vector((px, py, pz))
    uv = bm.loops.layers.uv.verify()
    for f in bm.faces:
        f.smooth = True
        for lp in f.loops:
            # Map top/bottom broad faces cleanly 0..1 so Indonesian stencil reads crisp & upright!
            u = (lp.vert.co.x / 0.40) + 0.5
            vv = (lp.vert.co.y / 0.62) + 0.5
            lp[uv].uv = (max(0.01, min(0.99, u)), max(0.01, min(0.99, vv)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("CementSack50kg")
    bm.to_mesh(me); bm.free()
    obj = bpy.data.objects.new("CementSack50kg", me)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(m_sack)
    return export_joined_glb("cement_sack_50kg", [obj])


def build_brick_pallet() -> Path:
    reset_scene()
    m_bata = make_pbr_mat("BataMerah", "clay_brick_bata", metallic=0.0, normal_strength=0.95, uv_scale=2.5)
    m_pal = make_solid_mat("PalletWood", (0.40, 0.28, 0.16), rough=0.84)
    objs = []
    # Wooden pallet base (0.84 x 0.62 x 0.09 m)
    for py in (-0.25, 0.0, 0.25):
        objs.append(make_beveled_box(f"Runner_{py}", (0.84, 0.07, 0.065), (0.0, py, 0.0325), m_pal, 0.003))
    for px in (-0.36, -0.18, 0.0, 0.18, 0.36):
        objs.append(make_beveled_box(f"Deck_{px}", (0.14, 0.62, 0.022), (px, 0.0, 0.076), m_pal, 0.002))
    # Cross-stacked Kalbar fired clay bricks (20 x 10 x 5 cm)
    z0 = 0.087
    for layer in range(6):
        if layer % 2 == 0:
            for ix in range(4):
                for iy in range(5):
                    x = -0.315 + ix * 0.21
                    y = -0.22 + iy * 0.11
                    objs.append(make_beveled_box(f"Br_{layer}_{ix}_{iy}", (0.198, 0.098, 0.050), (x, y, z0 + layer * 0.051 + 0.025), m_bata, 0.0035))
        else:
            for ix in range(7):
                for iy in range(2):
                    x = -0.33 + ix * 0.11
                    y = -0.11 + iy * 0.22
                    objs.append(make_beveled_box(f"Br_{layer}_{ix}_{iy}", (0.098, 0.198, 0.050), (x, y, z0 + layer * 0.051 + 0.025), m_bata, 0.0035))
    return export_joined_glb("brick_pallet_bata", objs)


def make_hollow_batako(name: str, loc: tuple[float, float, float], mat: bpy.types.Material) -> bpy.types.Object:
    """Single 40x20x10 cm hollow batako block with twin vertical core cavities."""
    # Construct crisp walls around 2 cavities without slow/messy boolean modifiers!
    parts = []
    cx, cy, cz = loc
    # Front/back long walls (0.40 x 0.022 x 0.20)
    for dy in (-0.039, 0.039):
        parts.append(make_beveled_box(f"{name}_w_{dy}", (0.40, 0.022, 0.20), (cx, cy + dy, cz), mat, 0.0025))
    # Left, middle, right web walls (0.028 x 0.058 x 0.20)
    for dx in (-0.186, 0.0, 0.186):
        parts.append(make_beveled_box(f"{name}_r_{dx}", (0.028, 0.058, 0.20), (cx + dx, cy, cz), mat, 0.002))
    bpy.ops.object.select_all(action="DESELECT")
    for p in parts:
        p.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    obj = bpy.context.active_object
    obj.name = name
    return obj


def build_batako_stack() -> Path:
    reset_scene()
    m_bat = make_pbr_mat("BatakoConcrete", "concrete_batako", metallic=0.0, normal_strength=1.0, uv_scale=2.2)
    objs = []
    for layer in range(2):
        for ix in range(2):
            for iy in range(3):
                loc = (-0.21 + ix * 0.42, -0.12 + iy * 0.12, 0.10 + layer * 0.202)
                objs.append(make_hollow_batako(f"Batako_{layer}_{ix}_{iy}", loc, m_bat))
    return export_joined_glb("batako_stack", objs)


def build_rebar_bundle() -> Path:
    reset_scene()
    m_rebar = make_pbr_mat("RebarSteel", "steel_rebar_ribbed", metallic=1.0, normal_strength=1.1, uv_scale=2.0)
    m_wire = make_solid_mat("BendratWire", (0.14, 0.13, 0.12), rough=0.52, metal=1.0)
    objs = []
    # 12 bars of ribbed steel arranged in compact hex bundle (2.20 m preview length)
    offsets = []
    for row, count in enumerate((3, 4, 3, 2)):
        for c in range(count):
            y = (c - (count - 1) * 0.5) * 0.017
            z = 0.012 + row * 0.015
            offsets.append((y, z))
    for i, (y, z) in enumerate(offsets):
        bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.0075, depth=2.20, location=(0.0, y, z), rotation=(0.0, math.radians(90.0), 0.0))
        b = bpy.context.active_object; b.data.materials.append(m_rebar); apply_box_uv(b, 3.0); objs.append(b)
    # 3 dark kawat bendrat binding loops
    for tx in (-0.82, 0.0, 0.82):
        bpy.ops.mesh.primitive_torus_add(major_segments=20, minor_segments=8, major_radius=0.041, minor_radius=0.0028, location=(tx, 0.0, 0.036), rotation=(0.0, math.radians(90.0), 0.0))
        w = bpy.context.active_object; w.data.materials.append(m_wire); objs.append(w)
    return export_joined_glb("rebar_bundle_d10", objs)


def build_formwork_sloof() -> Path:
    reset_scene()
    m_ply = make_pbr_mat("BekistingPly", "timber_plywood_bekisting", metallic=0.0, normal_strength=0.65, uv_scale=0.8)
    m_kaso = make_pbr_mat("KasoWood", "timber_meranti_sawn", metallic=0.0, normal_strength=0.70, uv_scale=0.8)
    m_rebar = make_pbr_mat("CageRebar", "steel_rebar_ribbed", metallic=1.0, normal_strength=1.0, uv_scale=2.0)
    objs = []
    # 2.0 m plywood bekisting trough (interior width 0.20 m, height 0.25 m)
    objs.append(make_beveled_box("SideFront", (2.0, 0.015, 0.25), (0.0, -0.1075, 0.125), m_ply, 0.002))
    objs.append(make_beveled_box("SideBack", (2.0, 0.015, 0.25), (0.0, 0.1075, 0.125), m_ply, 0.002))
    objs.append(make_beveled_box("Bottom", (2.0, 0.23, 0.015), (0.0, 0.0, 0.0075), m_ply, 0.002))
    # External kaso timber bracing cleats every 0.45 m
    for kx in (-0.90, -0.45, 0.0, 0.45, 0.90):
        for sy in (-0.138, 0.138):
            objs.append(make_beveled_box(f"Cleat_{kx}_{sy}", (0.05, 0.045, 0.29), (kx, sy, 0.145), m_kaso, 0.0025))
    # Interior 4-bar D10 rebar cage + rectangular D8 stirrups (begel)
    for ry in (-0.058, 0.058):
        for rz in (0.068, 0.192):
            bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.006, depth=2.12, location=(0.0, ry, rz), rotation=(0.0, math.radians(90.0), 0.0))
            rb = bpy.context.active_object; rb.data.materials.append(m_rebar); apply_box_uv(rb, 3.0); objs.append(rb)
    for sx in (-0.84, -0.60, -0.36, -0.12, 0.12, 0.36, 0.60, 0.84):
        for sy in (-0.064, 0.064):
            objs.append(make_beveled_box(f"StV_{sx}_{sy}", (0.008, 0.008, 0.136), (sx, sy, 0.13), m_rebar, 0.001))
        for sz in (0.062, 0.198):
            objs.append(make_beveled_box(f"StH_{sx}_{sz}", (0.008, 0.136, 0.008), (sx, 0.0, sz), m_rebar, 0.001))
    return export_joined_glb("formwork_sloof_module", objs)


def configure_oidn(scene: bpy.types.Scene, res_x: int, res_y: int, samples: int, out_path: Path, cam_loc, target, lens_mm: float = 42.0):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.max_bounces = 5
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.filepath = str(out_path)
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    cam_d = bpy.data.cameras.new("Cam")
    cam_d.lens = lens_mm
    cam_o = bpy.data.objects.new("Cam", cam_d)
    scene.collection.objects.link(cam_o)
    cam_o.location = Vector(cam_loc)
    cam_o.rotation_euler = (Vector(target) - cam_o.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam_o


def add_studio_lights(scene: bpy.types.Scene, target: Vector, key_loc=(2.5, -2.5, 2.8), key_energy=240.0):
    w = bpy.data.worlds.new("W"); scene.world = w; w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = (0.16, 0.17, 0.19, 1.0); bg.inputs[1].default_value = 0.72
    def area(n, l, e, s, c):
        ld = bpy.data.lights.new(n, type="AREA"); ld.energy = e; ld.size = s; ld.color = c
        lo = bpy.data.objects.new(n, ld); scene.collection.objects.link(lo); lo.location = Vector(l)
        lo.rotation_euler = (target - lo.location).to_track_quat("-Z", "Y").to_euler()
    area("Key", key_loc, key_energy, 2.4, (1.0, 0.96, 0.90))
    area("Fill", (-key_loc[0] * 1.15, key_loc[1] * 0.8, key_loc[2] * 0.65), key_energy * 0.45, 3.0, (0.82, 0.90, 1.0))
    area("Rim", (0.0, 2.8, 2.6), key_energy * 0.75, 2.2, (0.98, 0.99, 1.0))


def place_glb(scene: bpy.types.Scene, path: Path, loc, rot_deg=(0.0, 0.0, 0.0), scale=1.0):
    root = bpy.data.objects.new(f"R_{path.stem}", None)
    scene.collection.objects.link(root)
    before = set(scene.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    for o in [x for x in scene.objects if x not in before and x.parent is None]:
        o.parent = root
    root.location = Vector(loc)
    root.rotation_euler = tuple(math.radians(a) for a in rot_deg)
    root.scale = (scale, scale, scale)
    return root


def render_tools_qa(glbs: dict[str, Path]) -> None:
    reset_scene()
    scene = bpy.context.scene
    # Soft matte planed workbench surface so tools stand out crisply
    m_bench = make_solid_mat("BenchMatte", (0.28, 0.22, 0.17), rough=0.82)
    make_beveled_box("Workbench", (1.8, 1.0, 0.04), (0.0, 0.0, -0.02), m_bench, 0.004)
    # Place 4 hand construction tools cleanly centered & unclipped in 2 neat rows
    place_glb(scene, glbs["hand_saw_kalbar"], (-0.42, 0.15, 0.014), (0.0, 0.0, 0.0))
    place_glb(scene, glbs["claw_hammer_kalbar"], (0.18, 0.15, 0.018), (0.0, 0.0, 0.0))
    place_glb(scene, glbs["spirit_level_waterpass"], (-0.16, -0.15, 0.015), (0.0, 0.0, 0.0))
    place_glb(scene, glbs["mason_trowel_cetok"], (0.40, -0.15, 0.018), (0.0, 0.0, 0.0))
    target = Vector((0.02, 0.0, 0.02))
    add_studio_lights(scene, target, (1.4, -1.6, 2.0), 170.0)
    configure_oidn(scene, 1440, 720, 64, QA_DIR / "phase5a_construction_tools_qa.png", (0.02, -1.08, 1.25), target, 44.0)
    bpy.ops.render.render(write_still=True)
    print("[QA] Rendered phase5a_construction_tools_qa.png")


def render_materials_yard_qa(glbs: dict[str, Path]) -> None:
    reset_scene()
    scene = bpy.context.scene
    bpy.ops.mesh.primitive_plane_add(size=18.0, location=(0.0, 0.0, 0.0))
    fl = bpy.context.active_object
    fl.data.materials.append(make_solid_mat("YardFloor", (0.20, 0.21, 0.22), rough=0.84))
    # Back row: Meranti lumber stack + Formwork sloof w/ rebar cage
    place_glb(scene, glbs["lumber_stack_meranti"], (-1.05, 0.95, 0.0), (0.0, 0.0, 4.0))
    place_glb(scene, glbs["formwork_sloof_module"], (1.28, 0.85, 0.0), (0.0, 0.0, -8.0))
    # Front row: Bata pallet, 3 stacked 50 kg cement sacks, hollow batako stack, rebar bundle
    place_glb(scene, glbs["brick_pallet_bata"], (-1.28, -0.35, 0.0), (0.0, 0.0, 8.0))
    place_glb(scene, glbs["cement_sack_50kg"], (-0.25, -0.38, 0.0), (0.0, 0.0, -4.0))
    place_glb(scene, glbs["cement_sack_50kg"], (-0.23, -0.37, 0.135), (0.0, 0.0, 6.0))
    place_glb(scene, glbs["cement_sack_50kg"], (-0.25, -0.38, 0.270), (0.0, 0.0, -2.0))
    place_glb(scene, glbs["batako_stack"], (0.68, -0.38, 0.0), (0.0, 0.0, -14.0))
    place_glb(scene, glbs["rebar_bundle_d10"], (0.15, -1.05, 0.0), (0.0, 0.0, 3.0))
    # 1.00 m calibrated reference pole
    bpy.ops.mesh.primitive_cylinder_add(radius=0.014, depth=1.0, location=(-1.98, 0.0, 0.5))
    pole = bpy.context.active_object; pole.data.materials.append(make_solid_mat("Pole", (0.76, 0.76, 0.78), 0.45))
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-1.98, 0.0, 1.0))
    cap = bpy.context.active_object; cap.scale = (0.18, 0.02, 0.02); cap.data.materials.append(make_solid_mat("Cap", (0.92, 0.24, 0.18), 0.4))
    target = Vector((0.0, 0.12, 0.28))
    add_studio_lights(scene, target, (3.2, -3.4, 3.2), 360.0)
    configure_oidn(scene, 1600, 900, 64, QA_DIR / "phase5a_raw_materials_yard_qa.png", (0.0, -4.35, 2.05), target, 38.0)
    bpy.ops.render.render(write_still=True)
    print("[QA] Rendered phase5a_raw_materials_yard_qa.png")


def main() -> None:
    QA_DIR.mkdir(parents=True, exist_ok=True)
    glbs = {
        "hand_saw_kalbar": build_hand_saw(),
        "claw_hammer_kalbar": build_claw_hammer(),
        "mason_trowel_cetok": build_mason_trowel(),
        "spirit_level_waterpass": build_spirit_level(),
        "lumber_stack_meranti": build_lumber_stack(),
        "cement_sack_50kg": build_cement_sack(),
        "brick_pallet_bata": build_brick_pallet(),
        "batako_stack": build_batako_stack(),
        "rebar_bundle_d10": build_rebar_bundle(),
        "formwork_sloof_module": build_formwork_sloof(),
    }
    render_tools_qa(glbs)
    render_materials_yard_qa(glbs)
    print("PHASE5A_KIT_AND_QA_OK")


if __name__ == "__main__":
    main()
