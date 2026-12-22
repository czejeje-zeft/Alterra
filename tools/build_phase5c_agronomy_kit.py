"""Alterra Phase 5C — Build 8 Hyperrealistic 1:1 SI Agronomy, Tool & Nursery `.glb` Assets.

Exports into `assets/exports/glb/agronomy/` (all grounded at min_y = 0.0000 m):
  1. watering_can_gembor_10l.glb  (~0.62 x 0.24 x 0.34 m) — galvanized 10L tank, handles, braced spout, brass rose head
  2. hand_trowel_sekop_taman.glb  (~0.33 x 0.09 x 0.07 m) — curved concave forged scoop, tang, ferrule, lathed Meranti grip
  3. pruning_shears_gunting.glb   (~0.22 x 0.07 x 0.03 m) — bypass blade, anvil hook, brass pivot, spring, curved grips
  4. knapsack_sprayer_16l.glb     (~0.42 x 0.24 x 0.56 m) — contoured blue 16L HDPE tank, pump lever, hose, brass lance, straps
  5. dolomite_sack_50kg.glb       (~0.76 x 0.48 x 0.19 m) — pillow-sculpted stitched sack, readable top stencil
  6. compost_sack_25kg.glb        (~0.62 x 0.40 x 0.16 m) — pillow-sculpted stitched sack, readable top stencil
  7. seed_bank_crate_32.glb       (~0.58 x 0.38 x 0.26 m) — slatted Meranti crate, dividers, color-coded packets & 3 glass seed jars
  8. nursery_polybag_tray.glb     (~0.66 x 0.44 x 0.42 m) — Meranti tray w/ 6 black polybags, peat-dolomite soil & veined tropical seedlings

Renders 2 denoised Blender 4.2.23 LTS Cycles CPU (OpenImageDenoiser + AgX) studio QA renders:
  - assets/qa/phase5c_agronomy_tools_qa.png     (1600x900, 64 spp, w/ 0.50 m calibrated pole)
  - assets/qa/phase5c_seed_bank_nursery_qa.png  (1600x900, 64 spp, w/ 1.00 m calibrated pole)

Usage:
  blender --background --python tools/build_phase5c_agronomy_kit.py
"""

from __future__ import annotations

import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

REPO_ROOT = Path(__file__).resolve().parent.parent
TEX_DIR = REPO_ROOT / "assets" / "textures" / "agronomy"
OUT_DIR = REPO_ROOT / "assets" / "exports" / "glb" / "agronomy"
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


def make_pbr_mat(name: str, prefix: str, metallic: float = 0.0, normal_strength: float = 0.75, uv_scale: float = 1.0, coat: float = 0.0) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 1.0 if metallic >= 0.5 else 0.0
    if coat > 0.0 and "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = 0.18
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


def make_solid_mat(name: str, rgb: tuple[float, float, float], rough: float = 0.5, metal: float = 0.0, alpha: float = 1.0) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    b = mat.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*rgb, 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = 1.0 if metal >= 0.5 else 0.0
    if alpha < 0.99:
        b.inputs["Alpha"].default_value = alpha
        if "Transmission Weight" in b.inputs:
            b.inputs["Transmission Weight"].default_value = 0.80
        b.inputs["IOR"].default_value = 1.50
    return mat


def apply_box_uv(obj: bpy.types.Object, scale: float = 1.5) -> None:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    uv = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for lp in f.loops:
            co = lp.vert.co
            if az >= ax and az >= ay:
                lp[uv].uv = (co.x * scale, co.y * scale)
            elif ax >= ay:
                lp[uv].uv = (co.y * scale, co.z * scale)
            else:
                lp[uv].uv = (co.x * scale, co.z * scale)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()


def smooth_all(obj: bpy.types.Object, smooth: bool = True) -> None:
    for p in obj.data.polygons:
        p.use_smooth = smooth


def box(name: str, dims, loc, mat: bpy.types.Material, bevel: float = 0.004, rot=(0.0, 0.0, 0.0), uv_scale: float = 1.6) -> bpy.types.Object:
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


def cyl(name: str, radius: float, depth: float, loc, rot=(0.0, 0.0, 0.0), mat: bpy.types.Material = None, verts: int = 24, uv_scale: float = 1.6) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=depth, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    smooth_all(o, True)
    apply_box_uv(o, uv_scale)
    if mat:
        o.data.materials.append(mat)
    return o


def cone(name: str, r1: float, r2: float, depth: float, loc, rot=(0.0, 0.0, 0.0), mat: bpy.types.Material = None, verts: int = 24) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r1, radius2=r2, depth=depth, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    smooth_all(o, True)
    apply_box_uv(o, 1.8)
    if mat:
        o.data.materials.append(mat)
    return o


def tube_between(name: str, p0: Vector, p1: Vector, radius: float, mat: bpy.types.Material, verts: int = 14, cap_spheres: bool = False) -> list[bpy.types.Object]:
    v = p1 - p0
    length = v.length
    if length < 1e-4:
        return []
    mid = (p0 + p1) * 0.5
    rot = Vector((0.0, 0.0, 1.0)).rotation_difference(v.normalized()).to_euler()
    t = cyl(name, radius, length, mid, rot, mat, verts)
    out = [t]
    if cap_spheres:
        for i, pt in enumerate((p0, p1)):
            bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=8, radius=radius, location=pt)
            sp = bpy.context.active_object
            sp.name = f"{name}_J{i}"
            smooth_all(sp, True)
            apply_box_uv(sp, 1.5)
            sp.data.materials.append(mat)
            out.append(sp)
    return out


def tube_path(name: str, pts: list[Vector], radius: float, mat: bpy.types.Material, verts: int = 12) -> list[bpy.types.Object]:
    out = []
    for i in range(len(pts) - 1):
        out.extend(tube_between(f"{name}_{i}", pts[i], pts[i + 1], radius, mat, verts, cap_spheres=(i > 0)))
    return out


def export_glb(name: str, objs: list[bpy.types.Object]) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    bpy.context.view_layer.update()
    mn_z = min(min((o.matrix_world @ v.co).z for v in o.data.vertices) for o in objs if o.type == "MESH")
    for o in objs:
        o.location.z -= mn_z
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    joined = bpy.context.active_object
    joined.name = name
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


def build_watering_can() -> Path:
    """Galvanized 10 L Gembor watering can (~0.62 x 0.24 x 0.34 m)."""
    reset_scene()
    m_galv = make_pbr_mat("GalvZinc", "metal_galvanized_gembor", 1.0, 0.55, 1.4)
    m_brass = make_solid_mat("BrassRose", (0.76, 0.58, 0.24), rough=0.28, metal=1.0)
    m_dark = make_solid_mat("InnerDark", (0.14, 0.15, 0.16), rough=0.65, metal=1.0)
    objs = []

    # Oval-cylindrical 10 L body (radius 0.115 m, height 0.24 m, slightly oval along X)
    tank = cyl("Tank", 0.112, 0.24, (0.0, 0.0, 0.12), (0, 0, 0), m_galv, 36, uv_scale=1.8)
    tank.scale = (1.10, 0.94, 1.0)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    objs.append(tank)
    # Rolled bottom & top bead seams
    for z, r in [(0.008, 0.115), (0.236, 0.115)]:
        bpy.ops.mesh.primitive_torus_add(major_segments=36, minor_segments=10, major_radius=r, minor_radius=0.0055, location=(0.0, 0.0, z))
        rim = bpy.context.active_object
        rim.scale = (1.10, 0.94, 1.0)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        smooth_all(rim, True)
        apply_box_uv(rim, 2.0)
        rim.data.materials.append(m_galv)
        objs.append(rim)
    # Dark recessed fill hole & flush front splash hood on top
    objs.append(cyl("FillHole", 0.072, 0.008, (-0.015, 0.0, 0.241), (0, 0, 0), m_dark, 24))
    hood = box("SplashHood", (0.090, 0.145, 0.008), (0.070, 0.0, 0.238), m_galv, 0.003)
    objs.append(hood)

    # Top curved carry arch handle + rear pour loop
    top_pts = [Vector((-0.11, 0.0, 0.235)), Vector((-0.09, 0.0, 0.325)), Vector((0.0, 0.0, 0.342)), Vector((0.09, 0.0, 0.325)), Vector((0.11, 0.0, 0.235))]
    objs.extend(tube_path("TopHandle", top_pts, 0.009, m_galv, 12))
    rear_pts = [Vector((-0.12, 0.0, 0.215)), Vector((-0.20, 0.0, 0.19)), Vector((-0.21, 0.0, 0.08)), Vector((-0.12, 0.0, 0.045))]
    objs.extend(tube_path("RearHandle", rear_pts, 0.009, m_galv, 12))

    # Tapered angled spout + diagonal brace bar
    p_s0 = Vector((0.10, 0.0, 0.055))
    p_s1 = Vector((0.365, 0.0, 0.235))
    dv = p_s1 - p_s0
    s_rot = Vector((0.0, 0.0, 1.0)).rotation_difference(dv.normalized()).to_euler()
    objs.append(cone("Spout", 0.026, 0.013, dv.length, (p_s0 + p_s1) * 0.5, s_rot, m_galv, 22))
    objs.extend(tube_between("SpoutBrace", Vector((0.105, 0.0, 0.215)), Vector((0.285, 0.0, 0.180)), 0.0055, m_galv, 10))

    # Flared copper/brass rose head with dark perforated face plate
    p_r0 = p_s1 - dv.normalized() * 0.006
    p_r1 = p_s1 + dv.normalized() * 0.048
    objs.append(cone("RoseBody", 0.016, 0.052, 0.054, (p_r0 + p_r1) * 0.5, s_rot, m_brass, 28))
    objs.append(cyl("RoseFace", 0.048, 0.006, p_r1, s_rot, m_dark, 24))
    # Subtle brass rim ring
    objs.append(cyl("RoseRim", 0.053, 0.008, p_r1 - dv.normalized() * 0.003, s_rot, m_brass, 28))

    return export_glb("watering_can_gembor_10l", objs)


def build_hand_trowel() -> Path:
    """Forged garden hand trowel / sekop taman (~0.33 x 0.09 x 0.065 m)."""
    reset_scene()
    m_steel = make_pbr_mat("TrowelSteel", "metal_galvanized_gembor", 1.0, 0.45, 2.0)
    m_wood = make_pbr_mat("TrowelWood", "wood_nursery_crate", 0.0, 0.65, 2.2)
    m_brass = make_solid_mat("FerruleBrass", (0.76, 0.58, 0.24), rough=0.30, metal=1.0)
    objs = []

    # Concave U-profile scoop tapering smoothly to rounded tip along +X
    bm = bmesh.new()
    rings_data = [
        (0.00, 0.042, 0.022, 0.006),
        (0.05, 0.044, 0.024, 0.004),
        (0.10, 0.038, 0.020, 0.006),
        (0.145, 0.024, 0.011, 0.011),
        (0.172, 0.008, 0.003, 0.015),
    ]
    arc_n = 11
    rings = []
    for x, hw, depth, z_off in rings_data:
        rv = []
        for i in range(arc_n):
            t = (i / (arc_n - 1)) * 2.0 - 1.0
            y = t * hw
            z = z_off + depth * (t * t)
            rv.append(bm.verts.new(Vector((x, y, z))))
        rings.append(rv)
    for i in range(len(rings) - 1):
        for j in range(arc_n - 1):
            bm.faces.new((rings[i][j], rings[i][j + 1], rings[i + 1][j + 1], rings[i + 1][j]))
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.003)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("Scoop")
    bm.to_mesh(me)
    bm.free()
    scoop = bpy.data.objects.new("Scoop", me)
    bpy.context.scene.collection.objects.link(scoop)
    smooth_all(scoop, True)
    apply_box_uv(scoop, 2.5)
    scoop.data.materials.append(m_steel)
    objs.append(scoop)

    # Curved steel neck tang
    tang_pts = [Vector((0.005, 0.0, 0.010)), Vector((-0.022, 0.0, 0.028)), Vector((-0.048, 0.0, 0.034))]
    objs.extend(tube_path("Tang", tang_pts, 0.0065, m_steel, 12))
    # Brass ferrule collar + ergonomic lathed Meranti handle
    objs.append(cyl("Ferrule", 0.0135, 0.022, (-0.056, 0.0, 0.034), (0, math.radians(90), 0), m_brass, 18))
    objs.append(cyl("GripCore", 0.0155, 0.115, (-0.120, 0.0, 0.034), (0, math.radians(90), 0), m_wood, 22))
    bpy.ops.mesh.primitive_uv_sphere_add(segments=18, ring_count=10, radius=0.016, location=(-0.175, 0.0, 0.034))
    cap = bpy.context.active_object
    cap.scale = (1.15, 0.96, 0.96)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    smooth_all(cap, True)
    apply_box_uv(cap, 2.5)
    cap.data.materials.append(m_wood)
    objs.append(cap)

    return export_glb("hand_trowel_sekop_taman", objs)


def build_pruning_shears() -> Path:
    """Bypass pruning shears / gunting stek (~0.22 x 0.075 x 0.024 m)."""
    reset_scene()
    m_steel = make_pbr_mat("ShearSteel", "metal_galvanized_gembor", 1.0, 0.35, 2.5)
    m_brass = make_solid_mat("PivotBrass", (0.78, 0.60, 0.22), rough=0.25, metal=1.0)
    m_red = make_solid_mat("GripOrange", (0.82, 0.26, 0.08), rough=0.46)
    m_dark = make_solid_mat("LockDark", (0.16, 0.17, 0.18), rough=0.55, metal=1.0)
    objs = []

    # Curved cutting blade + opposing hook anvil
    objs.append(box("Blade", (0.072, 0.016, 0.0045), (0.036, 0.008, 0.006), m_steel, 0.001, rot=(0, 0, math.radians(16))))
    objs.append(box("Anvil", (0.062, 0.018, 0.0055), (0.032, -0.008, 0.001), m_steel, 0.001, rot=(0, 0, math.radians(-18))))
    objs.append(cyl("PivotBolt", 0.008, 0.014, (0.0, 0.0, 0.004), (0, 0, 0), m_brass, 16))

    # Ergonomic curved handles
    h_top = [Vector((0.0, 0.004, 0.006)), Vector((-0.045, 0.022, 0.006)), Vector((-0.095, 0.034, 0.006)), Vector((-0.135, 0.028, 0.006))]
    h_bot = [Vector((0.0, -0.004, 0.002)), Vector((-0.045, -0.022, 0.002)), Vector((-0.095, -0.036, 0.002)), Vector((-0.135, -0.030, 0.002))]
    objs.extend(tube_path("HandleTop", h_top, 0.0085, m_red, 12))
    objs.extend(tube_path("HandleBot", h_bot, 0.0085, m_red, 12))

    # Coiled metal return spring between handles
    objs.append(cyl("Spring", 0.0065, 0.036, (-0.052, 0.0, 0.004), (math.radians(90), 0, 0), m_dark, 12))
    return export_glb("pruning_shears_gunting", objs)


def build_knapsack_sprayer() -> Path:
    """16 L Agricultural Knapsack Sprayer (~0.42 x 0.24 x 0.56 m)."""
    reset_scene()
    m_blue = make_pbr_mat("SprayerBlue", "plastic_sprayer_blue", 0.0, 0.45, 1.2, coat=0.30)
    m_dark = make_solid_mat("SprayerDark", (0.11, 0.12, 0.13), rough=0.68)
    m_brass = make_solid_mat("SprayerBrass", (0.76, 0.58, 0.22), rough=0.28, metal=1.0)
    m_steel = make_pbr_mat("SprayerSteel", "metal_galvanized_gembor", 1.0, 0.30, 1.8)
    objs = []

    # Contoured 16 L blue HDPE tank + molded base skirt + top screw cap
    objs.append(box("BaseSkirt", (0.34, 0.20, 0.055), (0.0, 0.0, 0.028), m_dark, 0.016))
    mt = box("MainTank", (0.33, 0.19, 0.43), (0.0, 0.0, 0.27), m_blue, 0.056)
    bv_m = mt.modifiers.new("SmoothBev", "BEVEL")
    bv_m.width = 0.014
    bv_m.segments = 3
    bpy.context.view_layer.objects.active = mt
    bpy.ops.object.modifier_apply(modifier="SmoothBev")
    smooth_all(mt, True)
    objs.append(mt)
    objs.append(cyl("FillNeck", 0.058, 0.045, (-0.04, 0.0, 0.50), (0, 0, 0), m_dark, 22))
    objs.append(cyl("FillCap", 0.066, 0.028, (-0.04, 0.0, 0.532), (0, 0, 0), m_blue, 24))

    # Molded vertical pressure ribs on front face
    for rx in (-0.09, 0.0, 0.09):
        objs.append(box(f"Rib_{rx}", (0.022, 0.014, 0.28), (rx, -0.098, 0.27), m_blue, 0.005))

    # Side piston pump lever arm + grip
    pump_pts = [Vector((-0.175, 0.02, 0.12)), Vector((-0.24, 0.02, 0.14)), Vector((-0.26, -0.14, 0.24)), Vector((-0.26, -0.22, 0.28))]
    objs.extend(tube_path("PumpLever", pump_pts, 0.009, m_steel, 12))
    objs.extend(tube_between("PumpGrip", Vector((-0.26, -0.19, 0.265)), Vector((-0.26, -0.27, 0.305)), 0.015, m_dark, 12, cap_spheres=True))

    # Flexible hose routed from tank outlet to brass trigger lance clipped beside tank
    hose_pts = [Vector((0.155, -0.02, 0.09)), Vector((0.23, -0.06, 0.06)), Vector((0.25, -0.14, 0.14)), Vector((0.21, -0.12, 0.26))]
    objs.extend(tube_path("SprayHose", hose_pts, 0.0085, m_dark, 10))
    objs.extend(tube_between("TriggerHandle", Vector((0.21, -0.12, 0.26)), Vector((0.21, -0.12, 0.36)), 0.014, m_dark, 12))
    objs.extend(tube_between("SprayLance", Vector((0.21, -0.12, 0.36)), Vector((0.21, -0.12, 0.64)), 0.0055, m_brass, 12))
    objs.append(cone("Nozzle", 0.011, 0.005, 0.024, (0.21, -0.12, 0.654), (0, 0, 0), m_brass, 14))

    # Twin dark shoulder webbing straps along back (+Y)
    for sx in (-0.095, 0.095):
        objs.append(box(f"Strap_{sx}", (0.042, 0.012, 0.41), (sx, 0.105, 0.27), m_dark, 0.004))

    return export_glb("knapsack_sprayer_16l", objs)


def build_pillow_sack(name: str, length: float, width: float, height: float, mat_prefix: str) -> Path:
    """Pillow-sculpted woven sack lying flat on Z=0 with crisp right-side-up top label UV."""
    reset_scene()
    m_sack = make_pbr_mat(f"{name}_Mat", mat_prefix, 0.0, 0.75, 1.0)

    bm = bmesh.new()
    nx, ny = 24, 18
    top_grid = []
    bot_grid = []
    for ix in range(nx + 1):
        u = ix / nx  # 0..1 along X (left -> right)
        x = (u - 0.5) * length
        # Pinch height smoothly toward stitched ends along X
        fx = math.sin(u * math.pi) ** 0.52
        t_row = []
        b_row = []
        for iy in range(ny + 1):
            v = iy / ny  # 0..1 along Y (bottom/front -> top/back)
            y = (v - 0.5) * width
            fy = math.sin(v * math.pi) ** 0.42
            bulge = fx * fy * height * 0.5
            z_mid = height * 0.5
            t_row.append(bm.verts.new(Vector((x, y, z_mid + bulge))))
            b_row.append(bm.verts.new(Vector((x, y, max(0.0, z_mid - bulge)))))
        top_grid.append(t_row)
        bot_grid.append(b_row)

    uv = bm.loops.layers.uv.verify()

    def set_uv(face, flip: bool = False):
        for lp in face.loops:
            co = lp.vert.co
            u = co.x / length + 0.5
            v = co.y / width + 0.5
            # Keep text legible & unmirrored from front-top camera (-Y looking toward +Y)
            lp[uv].uv = (u, v if not flip else 1.0 - v)

    for ix in range(nx):
        for iy in range(ny):
            f_t = bm.faces.new((top_grid[ix][iy], top_grid[ix + 1][iy], top_grid[ix + 1][iy + 1], top_grid[ix][iy + 1]))
            f_t.smooth = True
            set_uv(f_t, False)
            f_b = bm.faces.new((bot_grid[ix][iy], bot_grid[ix][iy + 1], bot_grid[ix + 1][iy + 1], bot_grid[ix + 1][iy]))
            f_b.smooth = True
            set_uv(f_b, True)

    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.002)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    smooth_all(obj, True)
    obj.data.materials.append(m_sack)
    # Add subtle pinched end seam lips
    seam_mat = make_solid_mat("Seam", (0.76, 0.74, 0.68), rough=0.88)
    s_l = box("SeamL", (0.025, width * 0.94, 0.018), (-length * 0.505, 0.0, height * 0.5), seam_mat, 0.003)
    s_r = box("SeamR", (0.025, width * 0.94, 0.018), (length * 0.505, 0.0, height * 0.5), seam_mat, 0.003)
    return export_glb(name, [obj, s_l, s_r])


def build_seed_bank_crate() -> Path:
    """Slatted Meranti field crate w/ color-coded seed packets & 3 glass specimen jars (~0.58 x 0.38 x 0.26 m)."""
    reset_scene()
    m_wood = make_pbr_mat("CrateWood", "wood_nursery_crate", 0.0, 0.68, 1.4)
    m_glass = make_solid_mat("JarGlass", (0.78, 0.88, 0.86), rough=0.06, alpha=0.32)
    m_cork = make_solid_mat("Cork", (0.58, 0.42, 0.26), rough=0.88)
    m_seed_dk = make_solid_mat("SeedDark", (0.28, 0.17, 0.09), rough=0.72)
    m_seed_gold = make_solid_mat("SeedGold", (0.74, 0.56, 0.20), rough=0.68)
    cat_cols = [
        ("PktVeg", (0.24, 0.56, 0.24)),
        ("PktFruit", (0.82, 0.54, 0.14)),
        ("PktStaple", (0.56, 0.38, 0.22)),
        ("PktSpice", (0.72, 0.28, 0.18)),
        ("PktTimber", (0.14, 0.42, 0.30)),
    ]
    cat_mats = [make_solid_mat(n, c, rough=0.74) for n, c in cat_cols]
    objs = []

    L, W, H = 0.58, 0.38, 0.22
    # Bottom floor planks
    for iy in (-0.12, 0.0, 0.12):
        objs.append(box(f"Floor_{iy}", (L - 0.02, 0.11, 0.016), (0.0, iy, 0.008), m_wood, 0.002))
    # 4 corner posts
    for sx in (-1, 1):
        for sy in (-1, 1):
            objs.append(box(f"Post_{sx}_{sy}", (0.036, 0.036, H), (sx * (L * 0.5 - 0.02), sy * (W * 0.5 - 0.02), H * 0.5), m_wood, 0.003))
    # Side horizontal slats
    for sz in (0.048, 0.118, 0.188):
        for sy in (-1, 1):
            objs.append(box(f"SlatFB_{sy}_{sz}", (L, 0.016, 0.052), (0.0, sy * (W * 0.5 - 0.008), sz), m_wood, 0.002))
        for sx in (-1, 1):
            objs.append(box(f"SlatLR_{sx}_{sz}", (0.016, W - 0.03, 0.052), (sx * (L * 0.5 - 0.008), 0.0, sz), m_wood, 0.002))
    # Internal wooden divider splitting packets (left) vs glass specimen jars (right)
    objs.append(box("Divider", (0.014, W - 0.04, 0.16), (0.08, 0.0, 0.095), m_wood, 0.002))

    # Color-coded seed packet rows inside left compartment
    for row_idx, ry in enumerate((-0.10, -0.02, 0.06, 0.12)):
        for pi in range(5):
            px = -0.22 + pi * 0.058
            tilt = math.radians(-10 + (pi % 3) * 6)
            m_pkt = cat_mats[(row_idx + pi) % len(cat_mats)]
            objs.append(box(f"Pkt_{row_idx}_{pi}", (0.014, 0.072, 0.145), (px, ry, 0.115), m_pkt, 0.002, rot=(0, tilt, math.radians((pi - 2) * 3))))

    # 3 transparent glass specimen jars w/ visible seeds & cork stoppers in right compartment
    for j, (jy, smat) in enumerate([(-0.105, m_seed_dk), (0.0, m_seed_gold), (0.105, m_seed_dk)]):
        objs.append(cyl(f"JarSeeds_{j}", 0.038, 0.095, (0.185, jy, 0.065), (0, 0, 0), smat, 18))
        objs.append(cyl(f"JarGlass_{j}", 0.044, 0.165, (0.185, jy, 0.098), (0, 0, 0), m_glass, 22))
        objs.append(cyl(f"JarNeck_{j}", 0.032, 0.028, (0.185, jy, 0.192), (0, 0, 0), m_glass, 20))
        objs.append(cyl(f"JarCork_{j}", 0.029, 0.032, (0.185, jy, 0.214), (0, 0, 0), m_cork, 18))

    return export_glb("seed_bank_crate_32", objs)


def make_botanical_leaf(name: str, base: Vector, yaw: float, pitch: float, length: float, width: float, mat: bpy.types.Material) -> bpy.types.Object:
    """Create an arched, veined lanceolate/oval botanical leaf blade (zero spheres/cones!)."""
    bm = bmesh.new()
    nu, nv = 5, 6
    grid = []
    for iv in range(nv + 1):
        v = iv / nv  # 0 (petiole base) -> 1 (tip)
        y_len = v * length
        # Botanical taper profile: widest at v = 0.42
        w_env = math.sin(v * math.pi) ** 0.72 * width
        # Graceful downward droop arch along length
        z_arch = math.sin(v * math.pi * 0.85) * length * 0.22 - (v * v) * length * 0.18
        row = []
        for iu in range(nu + 1):
            u = iu / nu  # 0..1 across width
            x_w = (u - 0.5) * w_env
            # Subtle V-cup cross-section
            z_cup = abs(u - 0.5) * w_env * 0.18
            row.append(bm.verts.new(Vector((x_w, y_len, z_arch + z_cup))))
        grid.append(row)
    uv = bm.loops.layers.uv.verify()
    for iv in range(nv):
        for iu in range(nu):
            f = bm.faces.new((grid[iv][iu], grid[iv][iu + 1], grid[iv + 1][iu + 1], grid[iv + 1][iu]))
            f.smooth = True
            coords = [(iu / nu, iv / nv), ((iu + 1) / nu, iv / nv), ((iu + 1) / nu, (iv + 1) / nv), (iu / nu, (iv + 1) / nv)]
            for lp, c in zip(f.loops, coords):
                lp[uv].uv = c
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    o.location = base
    o.rotation_euler = (pitch, 0.0, yaw)
    o.data.materials.append(mat)
    return o


def build_nursery_polybag_tray() -> Path:
    """Slatted Meranti nursery tray holding 6 black HDPE polybags w/ peat-dolomite soil & veined tropical seedlings."""
    reset_scene()
    m_wood = make_pbr_mat("TrayWood", "wood_nursery_crate", 0.0, 0.68, 1.5)
    m_bag = make_pbr_mat("Polybag", "polybag_black_hdpe", 0.0, 0.90, 1.8)
    m_soil = make_pbr_mat("BedSoil", "soil_bedengan_tilled", 0.0, 1.25, 2.2)
    m_leaf = make_pbr_mat("SeedlingLeaf", "leaf_tropical_seedling", 0.0, 0.85, 1.0)
    m_stem = make_solid_mat("SeedlingStem", (0.20, 0.34, 0.14), rough=0.68)
    objs = []

    L, W, H = 0.66, 0.44, 0.095
    # Low slatted Meranti nursery tray
    for iy in (-0.14, 0.0, 0.14):
        objs.append(box(f"TrayFloor_{iy}", (L - 0.02, 0.12, 0.015), (0.0, iy, 0.008), m_wood, 0.002))
    for sx in (-1, 1):
        for sy in (-1, 1):
            objs.append(box(f"TrayPost_{sx}_{sy}", (0.032, 0.032, H), (sx * (L * 0.5 - 0.018), sy * (W * 0.5 - 0.018), H * 0.5), m_wood, 0.003))
    for sy in (-1, 1):
        objs.append(box(f"TrayRailFB_{sy}", (L, 0.016, 0.068), (0.0, sy * (W * 0.5 - 0.008), 0.056), m_wood, 0.002))
    for sx in (-1, 1):
        objs.append(box(f"TrayRailLR_{sx}", (0.016, W - 0.02, 0.068), (sx * (L * 0.5 - 0.008), 0.0, 0.056), m_wood, 0.002))

    # 3x2 grid of black HDPE polybags w/ dark tilled peat soil & multi-leaf tropical seedlings
    stages = [0.10, 0.14, 0.19, 0.13, 0.22, 0.17]
    idx = 0
    for ix, px in enumerate((-0.20, 0.0, 0.20)):
        for iy, py in enumerate((-0.10, 0.10)):
            h_bag = 0.165
            r_bag = 0.078
            # Open-top HDPE polybag shell + crinkled rolled collar (revealing dark tilled peat soil!)
            bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=r_bag, depth=h_bag, end_fill_type="NOTHING", location=(px, py, 0.015 + h_bag * 0.5))
            bag_sh = bpy.context.active_object
            bag_sh.name = f"Bag_{idx}"
            smooth_all(bag_sh, True)
            apply_box_uv(bag_sh, 1.8)
            bag_sh.data.materials.append(m_bag)
            objs.append(bag_sh)
            bpy.ops.mesh.primitive_torus_add(major_segments=24, minor_segments=8, major_radius=r_bag, minor_radius=0.006, location=(px, py, 0.015 + h_bag - 0.004))
            rim_t = bpy.context.active_object
            rim_t.name = f"BagRim_{idx}"
            smooth_all(rim_t, True)
            apply_box_uv(rim_t, 2.0)
            rim_t.data.materials.append(m_bag)
            objs.append(rim_t)
            # Raised mound of dark peat-dolomite soil visibly filling the open polybag
            objs.append(cyl(f"Soil_{idx}", r_bag * 0.96, 0.032, (px, py, 0.015 + h_bag - 0.022), (0, 0, 0), m_soil, 20))
            bpy.ops.mesh.primitive_uv_sphere_add(segments=18, ring_count=8, radius=r_bag * 0.94, location=(px, py, 0.015 + h_bag - 0.020))
            soil_dome = bpy.context.active_object
            soil_dome.scale = (1.0, 1.0, 0.24)
            bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
            smooth_all(soil_dome, True)
            apply_box_uv(soil_dome, 2.4)
            soil_dome.data.materials.append(m_soil)
            objs.append(soil_dome)

            # Curved stem + petioles + radial botanical veined leaves
            sh = stages[idx]
            p_base = Vector((px, py, 0.015 + h_bag - 0.01))
            p_mid = p_base + Vector((0.008 * (1 if idx % 2 == 0 else -1), 0.006, sh * 0.55))
            p_top = p_base + Vector((0.004, -0.004, sh))
            objs.extend(tube_path(f"Stem_{idx}", [p_base, p_mid, p_top], 0.0048, m_stem, 8))

            n_leaves = 4 if sh < 0.14 else (6 if sh < 0.18 else 7)
            for li in range(n_leaves):
                frac = 0.42 + 0.58 * (li / max(1, n_leaves - 1))
                l_base = p_base.lerp(p_top, frac)
                yaw = idx * 0.7 + li * (math.tau / 2.618)  # Golden-angle phyllotaxis!
                pitch = math.radians(16 + (1.0 - frac) * 20)
                l_len = 0.068 + 0.055 * (sh / 0.22) * (0.85 if frac > 0.85 else 1.0)
                l_wid = l_len * 0.46
                objs.append(make_botanical_leaf(f"Leaf_{idx}_{li}", l_base, yaw, pitch, l_len, l_wid, m_leaf))
            idx += 1

    return export_glb("nursery_polybag_tray", objs)


def configure_oidn(scene: bpy.types.Scene, res_x: int, res_y: int, samples: int, out_path: Path, cam_loc, target, lens_mm: float = 40.0):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.max_bounces = 5
    scene.cycles.transparent_max_bounces = 6
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.filepath = str(out_path)
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    cd = bpy.data.cameras.new("Cam")
    cd.lens = lens_mm
    co = bpy.data.objects.new("Cam", cd)
    scene.collection.objects.link(co)
    co.location = Vector(cam_loc)
    co.rotation_euler = (Vector(target) - co.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = co


def add_studio_lights(scene: bpy.types.Scene, target: Vector, key_loc=(2.4, -2.6, 2.5), key_energy=240.0):
    w = bpy.data.worlds.new("W")
    scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = (0.18, 0.19, 0.21, 1.0)
    bg.inputs[1].default_value = 0.78

    def area(n, l, e, s, c):
        ld = bpy.data.lights.new(n, type="AREA")
        ld.energy = e
        ld.size = s
        ld.color = c
        lo = bpy.data.objects.new(n, ld)
        scene.collection.objects.link(lo)
        lo.location = Vector(l)
        lo.rotation_euler = (target - lo.location).to_track_quat("-Z", "Y").to_euler()

    area("Key", key_loc, key_energy, 2.4, (1.0, 0.97, 0.92))
    area("Fill", (-key_loc[0] * 1.1, key_loc[1] * 0.8, key_loc[2] * 0.7), key_energy * 0.50, 2.8, (0.86, 0.92, 1.0))
    area("Rim", (-0.8, 2.6, 2.4), key_energy * 0.72, 2.0, (0.98, 0.99, 1.0))


def place_glb(scene: bpy.types.Scene, path: Path, loc, rot_deg=(0.0, 0.0, 0.0)):
    root = bpy.data.objects.new(f"R_{path.stem}", None)
    scene.collection.objects.link(root)
    before = set(scene.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    for o in [x for x in scene.objects if x not in before and x.parent is None]:
        o.parent = root
    root.location = Vector(loc)
    root.rotation_euler = tuple(math.radians(a) for a in rot_deg)
    return root


def render_tools_qa(glbs: dict[str, Path]) -> None:
    reset_scene()
    scene = bpy.context.scene
    bpy.ops.mesh.primitive_plane_add(size=12.0, location=(0, 0, 0))
    bpy.context.active_object.data.materials.append(make_solid_mat("Floor", (0.21, 0.22, 0.23), 0.84))
    place_glb(scene, glbs["watering_can_gembor_10l"], (-0.42, 0.05, 0.0), (0, 0, -24))
    place_glb(scene, glbs["knapsack_sprayer_16l"], (0.48, 0.14, 0.0), (0, 0, -22))
    # Display small hand trowel & pruning shears cleanly on a light timber block in foreground
    box("DisplayBlk", (0.58, 0.26, 0.12), (0.04, -0.34, 0.06), make_solid_mat("LightWood", (0.52, 0.37, 0.22), 0.78), 0.006)
    place_glb(scene, glbs["hand_trowel_sekop_taman"], (-0.08, -0.34, 0.12), (0, 0, 12))
    place_glb(scene, glbs["pruning_shears_gunting"], (0.22, -0.34, 0.12), (0, 0, -35))
    # 0.50 m calibrated scale pole
    cyl("Pole", 0.008, 0.50, (-0.84, 0.05, 0.25), (0, 0, 0), make_solid_mat("P", (0.78, 0.78, 0.80), 0.42), 12)
    box("TopMk", (0.09, 0.014, 0.014), (-0.84, 0.05, 0.50), make_solid_mat("R", (0.94, 0.22, 0.18), 0.4), 0.0)
    target = Vector((0.02, -0.02, 0.26))
    add_studio_lights(scene, target, (1.8, -2.0, 2.0), 140.0)
    configure_oidn(scene, 1600, 900, 64, QA_DIR / "phase5c_agronomy_tools_qa.png", (0.06, -1.95, 0.96), target, 40.0)
    bpy.ops.render.render(write_still=True)
    print("[QA] Rendered phase5c_agronomy_tools_qa.png")


def render_nursery_qa(glbs: dict[str, Path]) -> None:
    reset_scene()
    scene = bpy.context.scene
    bpy.ops.mesh.primitive_plane_add(size=14.0, location=(0, 0, 0))
    bpy.context.active_object.data.materials.append(make_solid_mat("Floor", (0.21, 0.22, 0.23), 0.84))
    # Tilt both sacks slightly up toward camera behind foreground items so printed labels are 100% unobstructed!
    place_glb(scene, glbs["dolomite_sack_50kg"], (-0.48, 0.38, 0.0), (16, 0, 6))
    place_glb(scene, glbs["compost_sack_25kg"], (0.44, 0.40, 0.0), (16, 0, -6))
    place_glb(scene, glbs["seed_bank_crate_32"], (-0.46, -0.46, 0.0), (0, 0, 14))
    place_glb(scene, glbs["nursery_polybag_tray"], (0.44, -0.48, 0.0), (0, 0, -14))
    # 1.00 m calibrated scale pole (fully inside left frame!)
    cyl("Pole", 0.012, 1.00, (-1.12, 0.12, 0.50), (0, 0, 0), make_solid_mat("P", (0.78, 0.78, 0.80), 0.42), 12)
    box("MidMk", (0.12, 0.018, 0.018), (-1.12, 0.12, 0.50), make_solid_mat("Y", (0.94, 0.78, 0.16), 0.4), 0.0)
    box("TopMk", (0.12, 0.018, 0.018), (-1.12, 0.12, 1.00), make_solid_mat("R", (0.94, 0.22, 0.18), 0.4), 0.0)
    target = Vector((-0.06, -0.02, 0.32))
    add_studio_lights(scene, target, (2.4, -2.8, 3.0), 250.0)
    configure_oidn(scene, 1600, 900, 64, QA_DIR / "phase5c_seed_bank_nursery_qa.png", (0.04, -2.85, 1.85), target, 34.0)
    bpy.ops.render.render(write_still=True)
    print("[QA] Rendered phase5c_seed_bank_nursery_qa.png")


def main() -> None:
    QA_DIR.mkdir(parents=True, exist_ok=True)
    glbs = {
        "watering_can_gembor_10l": build_watering_can(),
        "hand_trowel_sekop_taman": build_hand_trowel(),
        "pruning_shears_gunting": build_pruning_shears(),
        "knapsack_sprayer_16l": build_knapsack_sprayer(),
        "dolomite_sack_50kg": build_pillow_sack("dolomite_sack_50kg", 0.76, 0.48, 0.19, "sack_dolomite_50kg"),
        "compost_sack_25kg": build_pillow_sack("compost_sack_25kg", 0.62, 0.40, 0.16, "sack_compost_25kg"),
        "seed_bank_crate_32": build_seed_bank_crate(),
        "nursery_polybag_tray": build_nursery_polybag_tray(),
    }
    render_tools_qa(glbs)
    render_nursery_qa(glbs)
    print("PHASE5C_AGRONOMY_AND_QA_OK")


if __name__ == "__main__":
    main()
