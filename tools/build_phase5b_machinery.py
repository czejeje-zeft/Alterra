"""Alterra Phase 5B — Build 5 Hyperrealistic 1:1 SI Heavy Machinery & Earthworks `.glb` Assets.

Exports into `assets/exports/glb/machinery/`:
  1. mini_excavator_3500kg.glb   (~4.3x1.56x2.55 m, crawler tracks, curved dozer blade, ROPS cab w/ lights & mirror, external non-clipping chrome pistons, J-curved 4-tooth bucket)
  2. molen_cor_350l.glb          (~1.85x0.95x1.38 m, tubular chassis, pneumatic tires, diesel box, smooth 44-seg tilted open 350L drum w/ 3 internal paddles, ring gear & tilt handwheel)
  3. gerobak_arco_90l.glb        (~1.42x0.62x0.65 m, continuous tubular handles w/ coaxial rubber grips, front bumper hoop, braced A-frame legs, beveled red 90L tray)
  4. stamper_kodok_90kg.glb      (~0.96x0.46x0.92 m, upturned ski plate, 4 rubber isolators, round vibrator housing, Honda-GX-style engine w/ shroud & muffler, stadium belt guard, U-handle)
  5. chainsaw_pro_62cc.glb       (~0.90x0.24x0.27 m, contoured powerhead, recoil disc, rear handle loop, curved wrap handle, brake flag, 0.50 m brushed bar w/ tip sprocket & chain teeth)

Renders 2 denoised Blender 4.2.23 LTS Cycles CPU (OpenImageDenoiser + AgX) studio QA renders:
  - assets/qa/phase5b_mini_excavator_qa.png        (1600x900, 64 spp, w/ unobstructed 2.00 m calibrated pole)
  - assets/qa/phase5b_site_machinery_lineup_qa.png (1600x900, 64 spp, w/ 1.00 m calibrated pole)

Usage:
  blender --background --python tools/build_phase5b_machinery.py
"""

from __future__ import annotations

import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

REPO_ROOT = Path(__file__).resolve().parent.parent
TEX_DIR = REPO_ROOT / "assets" / "textures" / "machinery"
OUT_DIR = REPO_ROOT / "assets" / "exports" / "glb" / "machinery"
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


def make_pbr_mat(name: str, prefix: str, metallic: float = 0.0, normal_strength: float = 0.70, uv_scale: float = 1.0, coat: float = 0.0) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 1.0 if metallic >= 0.5 else 0.0
    if coat > 0.0 and "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = 0.16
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


def make_solid_mat(name: str, rgb: tuple[float, float, float], rough: float = 0.5, metal: float = 0.0, alpha: float = 1.0, emission: float = 0.0) -> bpy.types.Material:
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
        b.inputs["IOR"].default_value = 1.50
    if emission > 0.0 and "Emission Strength" in b.inputs:
        b.inputs["Emission Color"].default_value = (*rgb, 1.0)
        b.inputs["Emission Strength"].default_value = emission
    return mat


def apply_box_uv(obj: bpy.types.Object, scale: float = 1.2) -> None:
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


def box(name: str, dims, loc, mat: bpy.types.Material, bevel: float = 0.008, rot=(0.0, 0.0, 0.0), uv_scale: float = 1.2) -> bpy.types.Object:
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


def cyl(name: str, radius: float, depth: float, loc, rot=(0.0, 0.0, 0.0), mat: bpy.types.Material = None, verts: int = 24, uv_scale: float = 1.5) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=depth, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    smooth_all(o, True)
    apply_box_uv(o, uv_scale)
    if mat:
        o.data.materials.append(mat)
    return o


def tube_between(name: str, p0: Vector, p1: Vector, radius: float, mat: bpy.types.Material, verts: int = 16, cap_spheres: bool = False) -> list[bpy.types.Object]:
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
            bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=radius, location=pt)
            sp = bpy.context.active_object
            sp.name = f"{name}_J{i}"
            smooth_all(sp, True)
            apply_box_uv(sp, 1.5)
            sp.data.materials.append(mat)
            out.append(sp)
    return out


def tube_path(name: str, pts: list[Vector], radius: float, mat: bpy.types.Material, verts: int = 14) -> list[bpy.types.Object]:
    out = []
    for i in range(len(pts) - 1):
        out.extend(tube_between(f"{name}_{i}", pts[i], pts[i + 1], radius, mat, verts, cap_spheres=(i > 0)))
    return out


def piston(name: str, p0: Vector, p1: Vector, barrel_r: float, rod_r: float, m_barrel: bpy.types.Material, m_chrome: bpy.types.Material, m_pin: bpy.types.Material) -> list[bpy.types.Object]:
    """External hydraulic cylinder from exact pin p0 to pin p1 with end eyes."""
    v = p1 - p0
    length = v.length
    d = v.normalized()
    rot = Vector((0.0, 0.0, 1.0)).rotation_difference(d).to_euler()
    b_len = length * 0.54
    r_len = length * 0.54
    objs = [
        cyl(f"{name}_Barrel", barrel_r, b_len, p0 + d * (b_len * 0.5), rot, m_barrel, 20),
        cyl(f"{name}_Collar", barrel_r * 1.18, 0.045, p0 + d * b_len, rot, m_pin, 20),
        cyl(f"{name}_Rod", rod_r, r_len, p1 - d * (r_len * 0.5), rot, m_chrome, 18),
        cyl(f"{name}_Eye0", barrel_r * 0.92, barrel_r * 2.2, p0, (math.radians(90), 0, 0), m_pin, 16),
        cyl(f"{name}_Eye1", rod_r * 1.35, barrel_r * 1.8, p1, (math.radians(90), 0, 0), m_pin, 16),
    ]
    return objs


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


def loft_extruded_profile(name: str, profile_xz: list[tuple[float, float]], half_width: float, thickness: float, mat: bpy.types.Material, smooth: bool = True) -> bpy.types.Object:
    """Create a curved sheet along an XZ curve extruded across Y in [-half_width, half_width], then solidified."""
    bm = bmesh.new()
    rings = []
    for x, z in profile_xz:
        v0 = bm.verts.new(Vector((x, -half_width, z)))
        v1 = bm.verts.new(Vector((x, half_width, z)))
        rings.append((v0, v1))
    for i in range(len(rings) - 1):
        f = bm.faces.new((rings[i][0], rings[i][1], rings[i + 1][1], rings[i + 1][0]))
        f.smooth = smooth
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=thickness)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    smooth_all(o, smooth)
    apply_box_uv(o, 1.4)
    o.data.materials.append(mat)
    return o


def build_mini_excavator() -> Path:
    """3.5-ton Crawler Mini-Excavator (forward = +X, width = Y, up = +Z)."""
    reset_scene()
    m_yel = make_pbr_mat("ExcYellow", "paint_excavator_yellow", 0.0, 0.45, 0.70, coat=0.35)
    m_dk = make_pbr_mat("ExcDarkSteel", "steel_dark_chassis", 1.0, 0.65, 0.90)
    m_chr = make_pbr_mat("ExcChrome", "steel_chrome_piston", 1.0, 0.12, 1.0)
    m_rub = make_pbr_mat("ExcRubber", "rubber_heavy_track", 0.0, 1.15, 1.6)
    m_glass = make_solid_mat("ExcGlass", (0.56, 0.72, 0.80), rough=0.05, alpha=0.32)
    m_seat = make_solid_mat("ExcSeat", (0.11, 0.11, 0.12), rough=0.80)
    m_led = make_solid_mat("ExcLED", (0.98, 0.96, 0.86), rough=0.18, emission=2.2)
    objs: list[bpy.types.Object] = []

    # 1. Twin crawler rubber tracks (contact length 1.72 m, width 0.30 m, spacing ±0.62 m)
    for sy in (-0.62, 0.62):
        objs.append(box(f"TrackCore_{sy}", (1.36, 0.30, 0.42), (0.0, sy, 0.24), m_rub, 0.02))
        objs.append(cyl(f"Idler_{sy}", 0.21, 0.30, (0.68, sy, 0.24), (math.radians(90), 0, 0), m_rub, 26))
        objs.append(cyl(f"Sprocket_{sy}", 0.21, 0.30, (-0.68, sy, 0.24), (math.radians(90), 0, 0), m_rub, 26))
        objs.append(cyl(f"HubF_{sy}", 0.11, 0.325, (0.68, sy, 0.24), (math.radians(90), 0, 0), m_dk, 18))
        objs.append(cyl(f"HubR_{sy}", 0.13, 0.325, (-0.68, sy, 0.24), (math.radians(90), 0, 0), m_dk, 18))
        objs.append(box(f"TrackFrame_{sy}", (1.38, 0.18, 0.19), (0.0, sy, 0.24), m_dk, 0.015))
        for gx in (-0.58, -0.38, -0.18, 0.02, 0.22, 0.42, 0.60):
            objs.append(box(f"ClT_{sy}_{gx}", (0.075, 0.31, 0.026), (gx, sy, 0.455), m_rub, 0.004))
            objs.append(box(f"ClB_{sy}_{gx}", (0.075, 0.31, 0.026), (gx, sy, 0.020), m_rub, 0.004))
        # Bottom track rollers
        for rx in (-0.36, 0.0, 0.36):
            objs.append(cyl(f"Roller_{sy}_{rx}", 0.068, 0.24, (rx, sy, 0.105), (math.radians(90), 0, 0), m_dk, 14))

    objs.append(box("HFrame", (0.78, 1.10, 0.18), (0.0, 0.0, 0.32), m_dk, 0.015))
    objs.append(cyl("SlewRing", 0.39, 0.14, (0.0, 0.0, 0.48), (0, 0, 0), m_dk, 32))

    # Curved front hydraulic dozer backfill blade (1.55 m wide)
    for sy in (-0.34, 0.34):
        objs.extend(tube_between(f"BladeArm_{sy}", Vector((0.40, sy, 0.26)), Vector((1.12, sy, 0.17)), 0.048, m_dk, 10))
    blade_curve = [(1.14, 0.05), (1.18, 0.12), (1.16, 0.22), (1.13, 0.32), (1.17, 0.40)]
    objs.append(loft_extruded_profile("DozerBlade", blade_curve, 0.775, 0.045, m_yel, smooth=True))
    objs.append(box("DozerEdge", (0.045, 1.56, 0.055), (1.14, 0.0, 0.055), m_dk, 0.005))
    objs.extend(piston("DozerCyl", Vector((0.42, 0.0, 0.38)), Vector((1.10, 0.0, 0.31)), 0.038, 0.022, m_dk, m_chr, m_dk))

    # 2. Revolving upper house, sculpted engine hood, counterweight & exhaust
    objs.append(box("Deck", (1.66, 1.44, 0.15), (-0.12, 0.0, 0.61), m_dk, 0.02))
    objs.append(box("EngineHood", (0.98, 1.38, 0.68), (-0.42, 0.0, 1.01), m_yel, 0.075))
    objs.append(box("EngineVent", (0.34, 0.02, 0.32), (-0.48, -0.695, 1.02), m_dk, 0.006))
    objs.append(box("EngineVentR", (0.34, 0.02, 0.32), (-0.48, 0.695, 1.02), m_dk, 0.006))
    objs.append(box("Counterweight", (0.36, 1.42, 0.64), (-0.90, 0.0, 0.96), m_dk, 0.085))
    objs.append(box("CounterStripe", (0.04, 1.24, 0.09), (-1.08, 0.0, 1.06), m_yel, 0.008))
    objs.append(box("SidePanelL", (0.80, 0.14, 0.42), (0.32, 0.64, 0.89), m_yel, 0.035))
    objs.append(box("SidePanelR", (0.80, 0.14, 0.42), (0.32, -0.64, 0.89), m_yel, 0.035))
    objs.append(cyl("Exhaust", 0.038, 0.54, (-0.70, -0.44, 1.56), (0, math.radians(-10), 0), m_dk, 16))
    objs.append(cyl("ExhaustTip", 0.040, 0.10, (-0.76, -0.44, 1.83), (0, math.radians(-26), 0), m_dk, 16))

    # 3. ROPS/FOPS Operator Cabin w/ tinted glass, seat, joysticks, worklights & mirror
    objs.append(box("CabBase", (0.94, 0.94, 0.12), (0.16, 0.06, 0.75), m_dk, 0.015))
    objs.append(box("CabRoof", (1.12, 1.00, 0.075), (0.15, 0.06, 2.38), m_yel, 0.025))
    for px, py in [(0.60, -0.36), (0.60, 0.48), (-0.28, -0.36), (-0.28, 0.48)]:
        objs.append(box(f"Pillar_{px}_{py}", (0.062, 0.062, 1.62), (px, py, 1.57), m_dk, 0.012))
    objs.append(box("GlassFront", (0.016, 0.78, 1.46), (0.60, 0.06, 1.57), m_glass, 0.0))
    objs.append(box("GlassBack", (0.016, 0.78, 1.46), (-0.28, 0.06, 1.57), m_glass, 0.0))
    objs.append(box("GlassSideL", (0.82, 0.016, 1.46), (0.16, 0.48, 1.57), m_glass, 0.0))
    # Front twin LED worklights on cab roof
    for ly in (-0.22, 0.34):
        objs.append(box(f"LightPod_{ly}", (0.075, 0.11, 0.065), (0.71, ly, 2.35), m_dk, 0.008))
        objs.append(box(f"LightLens_{ly}", (0.015, 0.088, 0.044), (0.748, ly, 2.35), m_led, 0.002))
    # Rearview mirror on right front pillar
    objs.extend(tube_between("MirrorArm", Vector((0.61, -0.38, 1.98)), Vector((0.69, -0.58, 1.98)), 0.009, m_dk, 8))
    objs.append(box("MirrorHead", (0.032, 0.11, 0.18), (0.70, -0.60, 1.92), m_dk, 0.006))
    # Seat & dual control joysticks
    objs.append(box("SeatCushion", (0.44, 0.44, 0.10), (0.04, 0.06, 1.06), m_seat, 0.02))
    objs.append(box("SeatBack", (0.10, 0.42, 0.56), (-0.14, 0.06, 1.38), m_seat, 0.02, rot=(0, math.radians(-10), 0)))
    for jy in (-0.20, 0.32):
        objs.append(cyl(f"Joy_{jy}", 0.016, 0.34, (0.34, jy, 1.18), (0, math.radians(14), 0), m_seat, 10))

    # 4. Swing bracket & tapered gooseneck boom -> dipper stick -> NON-CLIPPING external pistons!
    objs.append(box("SwingBracket", (0.28, 0.30, 0.42), (0.64, 0.0, 0.78), m_dk, 0.02))
    p_boom_base = Vector((0.70, 0.0, 0.90))
    p_boom_knee = Vector((1.62, 0.0, 2.36))
    p_boom_tip = Vector((2.58, 0.0, 2.18))
    p_stick_tip = Vector((2.96, 0.0, 0.92))

    def arm_beam(n: str, a: Vector, b: Vector, wy: float, wz: float, mat: bpy.types.Material):
        dv = b - a
        rot = Vector((1.0, 0.0, 0.0)).rotation_difference(dv.normalized()).to_euler()
        return box(n, (dv.length, wy, wz), (a + b) * 0.5, mat, 0.022, rot)

    objs.append(arm_beam("BoomLower", p_boom_base, p_boom_knee, 0.21, 0.25, m_yel))
    objs.append(arm_beam("BoomUpper", p_boom_knee, p_boom_tip, 0.18, 0.21, m_yel))
    objs.append(box("BoomKneeGusset", (0.34, 0.23, 0.30), p_boom_knee - Vector((0.02, 0.0, 0.03)), m_yel, 0.025))
    objs.append(arm_beam("DipperStick", p_boom_tip, p_stick_tip, 0.15, 0.17, m_yel))

    # Side pivot ears & pins
    for nm, pt, w in [("Pin0", p_boom_base, 0.29), ("Pin1", p_boom_tip, 0.25), ("Pin2", p_stick_tip, 0.23)]:
        objs.append(cyl(nm, 0.052, w, pt, (math.radians(90), 0, 0), m_dk, 18))

    # Welded clevis mounting lugs (strictly OUTSIDE the yellow boom/stick beams!)
    # Boom cylinder: underneath lower boom!
    b_p0 = Vector((0.80, 0.0, 0.62))
    b_p1 = Vector((1.58, 0.0, 1.82))
    objs.append(box("BoomLug1", (0.14, 0.16, 0.18), (1.50, 0.0, 1.94), m_yel, 0.01))
    objs.extend(piston("BoomCyl", b_p0, b_p1, 0.058, 0.034, m_dk, m_chr, m_dk))

    # Stick cylinder: raised cleanly ABOVE the upper boom!
    s_p0 = Vector((1.66, 0.0, 2.66))
    s_p1 = Vector((2.58, 0.0, 2.48))
    objs.append(box("StickLug0", (0.14, 0.15, 0.20), (1.66, 0.0, 2.52), m_yel, 0.01))
    objs.append(box("StickLug1", (0.12, 0.14, 0.26), (2.58, 0.0, 2.34), m_yel, 0.01))
    objs.extend(piston("StickCyl", s_p0, s_p1, 0.052, 0.030, m_dk, m_chr, m_dk))

    # Bucket cylinder: cleanly on the FRONT/OUTER face of the dipper stick (+X side)
    k_p0 = Vector((2.82, 0.0, 2.18))
    k_p1 = Vector((3.14, 0.0, 1.12))
    objs.append(box("BucketLug0", (0.18, 0.13, 0.12), (2.70, 0.0, 2.16), m_yel, 0.01))
    objs.extend(piston("BucketCyl", k_p0, k_p1, 0.046, 0.026, m_dk, m_chr, m_dk))
    # Dog-bone linkage from cylinder rod end to bucket ear
    objs.extend(tube_between("LinkA", k_p1, Vector((2.98, 0.0, 1.08)), 0.022, m_dk, 10))
    objs.extend(tube_between("LinkB", k_p1, Vector((3.10, 0.0, 0.90)), 0.024, m_dk, 10))

    # Twin black rubber hydraulic hoses routed neatly over boom elbow
    for hy in (-0.115, 0.115):
        hose_pts = [
            Vector((0.86, hy, 0.98)),
            Vector((1.38, hy, 1.98)),
            Vector((1.62, hy, 2.50)),
            Vector((2.18, hy, 2.40)),
            Vector((2.58, hy, 2.26)),
        ]
        objs.extend(tube_path(f"Hose_{hy}", hose_pts, 0.015, m_rub, 10))

    # 5. Authentic J-curved steel backhoe bucket (0.50 m wide) w/ cheek plates & 4 forged teeth
    # Curve opens toward the machine (-X) so the teeth point cleanly left/forward at rest curl!
    j_curve = [
        (2.86, 0.88),
        (3.04, 0.90),
        (3.22, 0.84),
        (3.30, 0.68),
        (3.22, 0.50),
        (3.04, 0.42),
        (2.84, 0.43),
    ]
    objs.append(loft_extruded_profile("BucketShell", j_curve, 0.25, 0.032, m_dk, smooth=True))
    # Side cheek plates closing the bucket cleanly
    for sy in (-0.238, 0.238):
        bm = bmesh.new()
        cheek_pts = [Vector((x, sy, z)) for x, z in j_curve]
        vs = [bm.verts.new(p) for p in cheek_pts]
        bm.faces.new(vs)
        bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.026)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new(f"Cheek_{sy}")
        bm.to_mesh(me)
        bm.free()
        ck = bpy.data.objects.new(f"Cheek_{sy}", me)
        bpy.context.scene.collection.objects.link(ck)
        apply_box_uv(ck, 1.4)
        ck.data.materials.append(m_dk)
        objs.append(ck)
    # 4 tapered forged digging teeth protruding from cutting edge (2.84, 0.43)
    for ty in (-0.18, -0.06, 0.06, 0.18):
        objs.append(box(f"Tooth_{ty}", (0.14, 0.042, 0.028), (2.77, ty, 0.435), m_chr, 0.004, rot=(0, math.radians(-4), 0)))
    # Top bucket mounting ears meeting Pin2 (2.96, 0.92) cleanly
    for ey in (-0.10, 0.10):
        objs.append(box(f"BucketEar_{ey}", (0.24, 0.026, 0.12), (2.99, ey, 0.92), m_dk, 0.006))

    return export_glb("mini_excavator_3500kg", objs)


def build_molen_cor() -> Path:
    """Molen Cor 350 L Concrete Mixer (~1.85 x 0.95 x 1.38 m)."""
    reset_scene()
    m_org = make_pbr_mat("MolenOrange", "paint_molen_orange", 0.0, 0.55, 1.0, coat=0.35)
    m_dk = make_pbr_mat("MolenSteel", "steel_dark_chassis", 1.0, 0.65, 1.0)
    m_rub = make_pbr_mat("MolenTire", "rubber_heavy_track", 0.0, 1.0, 1.5)
    objs = []

    # Tubular steel chassis frame & front support stand
    objs.append(box("ChassisMainL", (1.35, 0.09, 0.085), (0.0, -0.34, 0.25), m_dk, 0.008))
    objs.append(box("ChassisMainR", (1.35, 0.09, 0.085), (0.0, 0.34, 0.25), m_dk, 0.008))
    objs.append(box("ChassisCrossF", (0.09, 0.77, 0.085), (0.60, 0.0, 0.25), m_dk, 0.008))
    objs.append(box("ChassisCrossR", (0.09, 0.77, 0.085), (-0.58, 0.0, 0.25), m_dk, 0.008))
    for sy in (-0.28, 0.28):
        objs.append(box(f"StandLeg_{sy}", (0.07, 0.07, 0.25), (0.58, sy, 0.125), m_dk, 0.006))
        objs.append(box(f"FootPad_{sy}", (0.11, 0.11, 0.02), (0.58, sy, 0.01), m_dk, 0.004))
    objs.append(cyl("Axle", 0.032, 1.00, (-0.28, 0.0, 0.24), (math.radians(90), 0, 0), m_dk, 18))
    for sy in (-0.46, 0.46):
        objs.append(cyl(f"Tire_{sy}", 0.24, 0.11, (-0.28, sy, 0.24), (math.radians(90), 0, 0), m_rub, 28))
        objs.append(cyl(f"Rim_{sy}", 0.125, 0.12, (-0.28, sy, 0.24), (math.radians(90), 0, 0), m_org, 22))
        objs.append(cyl(f"Hub_{sy}", 0.045, 0.135, (-0.28, sy, 0.24), (math.radians(90), 0, 0), m_dk, 14))

    # Side diesel engine enclosure + louver vent + exhaust + flywheel
    objs.append(box("EngineBox", (0.56, 0.44, 0.56), (-0.36, 0.0, 0.58), m_org, 0.035))
    objs.append(box("EngineVent", (0.28, 0.02, 0.28), (-0.36, -0.225, 0.60), m_dk, 0.005))
    objs.append(cyl("Flywheel", 0.16, 0.055, (-0.65, 0.0, 0.56), (0, math.radians(90), 0), m_dk, 22))
    objs.append(cyl("EngineExhaust", 0.026, 0.26, (-0.54, -0.14, 0.94), (0, math.radians(-14), 0), m_dk, 12))

    # Yoke cradle pillars & spoked hand-tilt wheel
    for sy in (-0.36, 0.36):
        objs.append(box(f"YokePost_{sy}", (0.09, 0.075, 0.68), (0.14, sy, 0.61), m_dk, 0.008))
    bpy.ops.mesh.primitive_torus_add(major_segments=32, minor_segments=12, major_radius=0.22, minor_radius=0.017, location=(0.14, 0.48, 0.94), rotation=(math.radians(90), 0, 0))
    wheel = bpy.context.active_object
    smooth_all(wheel, True)
    wheel.data.materials.append(m_dk)
    objs.append(wheel)
    for ang in (0, 60, 120):
        objs.append(cyl(f"Spoke_{ang}", 0.012, 0.43, (0.14, 0.48, 0.94), (0, math.radians(ang), 0), m_dk, 10))
    objs.append(cyl("WheelHub", 0.048, 0.16, (0.14, 0.42, 0.94), (math.radians(90), 0, 0), m_dk, 16))

    # Smooth 44-segment pear-shaped 350 L mixing drum w/ open mouth & 3 internal paddles
    bm = bmesh.new()
    rings_spec = [(0.0, 0.25), (0.08, 0.32), (0.20, 0.385), (0.36, 0.405), (0.50, 0.38), (0.64, 0.325), (0.78, 0.245), (0.85, 0.225), (0.89, 0.242)]
    segs = 44
    rings = []
    for x, r in rings_spec:
        rv = []
        for s in range(segs):
            a = (s / segs) * math.tau
            rv.append(bm.verts.new(Vector((x - 0.32, math.cos(a) * r, math.sin(a) * r))))
        rings.append(rv)
    for i in range(len(rings) - 1):
        for s in range(segs):
            sn = (s + 1) % segs
            bm.faces.new((rings[i][s], rings[i][sn], rings[i + 1][sn], rings[i + 1][s]))
    bm.faces.new(rings[0][::-1])
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.018)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("MolenDrum")
    bm.to_mesh(me)
    bm.free()
    drum = bpy.data.objects.new("MolenDrum", me)
    bpy.context.scene.collection.objects.link(drum)
    smooth_all(drum, True)
    drum.location = (0.18, 0.0, 0.92)
    drum.rotation_euler = (0.0, math.radians(-32.0), 0.0)
    apply_box_uv(drum, 0.9)
    drum.data.materials.append(m_org)
    objs.append(drum)

    # Ring gear flange around drum belly w/ gear teeth
    bpy.ops.mesh.primitive_torus_add(major_segments=44, minor_segments=12, major_radius=0.412, minor_radius=0.022, location=(0.24, 0.0, 0.96), rotation=(0, math.radians(58.0), 0))
    gear = bpy.context.active_object
    smooth_all(gear, True)
    gear.data.materials.append(m_dk)
    objs.append(gear)

    # 3 internal steel mixing paddles (parented to drum orientation)
    for i in range(3):
        a = i * math.tau / 3.0
        p = box(f"Paddle_{i}", (0.48, 0.022, 0.11), (0.0, 0.0, 0.0), m_dk, 0.004)
        p.parent = drum
        p.location = Vector((0.06, math.cos(a) * 0.28, math.sin(a) * 0.28))
        p.rotation_euler = (a, 0.0, 0.18)
        objs.append(p)
    bpy.context.view_layer.update()
    for p in objs[-3:]:
        mw = p.matrix_world.copy()
        p.parent = None
        p.matrix_world = mw

    return export_glb("molen_cor_350l", objs)


def build_gerobak_arco() -> Path:
    """Gerobak Sorong Arco 90 L Wheelbarrow — exact connected tubular chassis (~1.42 x 0.62 x 0.65 m)."""
    reset_scene()
    m_red = make_pbr_mat("ArcoRed", "paint_arco_red", 0.0, 0.45, 1.0, coat=0.35)
    m_dk = make_pbr_mat("ArcoSteel", "steel_dark_chassis", 1.0, 0.60, 1.0)
    m_rub = make_pbr_mat("ArcoTire", "rubber_heavy_track", 0.0, 0.95, 1.6)
    objs = []

    # Trapezoidal 90 L red steel pan (hollowed via solidify) + rolled rim bead
    bm = bmesh.new()
    v_bot = [bm.verts.new(p) for p in [(-0.22, -0.19, 0.30), (0.34, -0.17, 0.30), (0.34, 0.17, 0.30), (-0.22, 0.19, 0.30)]]
    v_top = [bm.verts.new(p) for p in [(-0.36, -0.29, 0.60), (0.50, -0.27, 0.64), (0.50, 0.27, 0.64), (-0.36, 0.29, 0.60)]]
    bm.faces.new(v_bot[::-1])
    for i in range(4):
        ni = (i + 1) % 4
        bm.faces.new((v_bot[i], v_bot[ni], v_top[ni], v_top[i]))
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.012)
    bmesh.ops.bevel(bm, geom=bm.edges[:], offset=0.005, segments=2, affect="EDGES", clamp_overlap=True)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("ArcoTray")
    bm.to_mesh(me)
    bm.free()
    tray = bpy.data.objects.new("ArcoTray", me)
    bpy.context.scene.collection.objects.link(tray)
    apply_box_uv(tray, 1.2)
    tray.data.materials.append(m_red)
    objs.append(tray)

    # Twin continuous tubular steel handles from front axle straight through to coaxial rubber grips!
    for sgn in (-1.0, 1.0):
        p_axle = Vector((0.56, sgn * 0.085, 0.18))
        p_under = Vector((0.30, sgn * 0.19, 0.28))
        p_rear = Vector((-0.24, sgn * 0.23, 0.36))
        p_grip0 = Vector((-0.56, sgn * 0.27, 0.44))
        p_grip1 = Vector((-0.73, sgn * 0.29, 0.48))
        objs.extend(tube_path(f"Handle_{sgn}", [p_axle, p_under, p_rear, p_grip0, p_grip1], 0.017, m_dk, 14))
        # Coaxial rubber grip strictly around [p_grip0 -> p_grip1] — ZERO floating!
        objs.extend(tube_between(f"Grip_{sgn}", p_grip0, p_grip1, 0.024, m_rub, 14, cap_spheres=True))
        # Grounded braced rear A-frame steel legs meeting handle tube EXACTLY!
        p_foot = Vector((-0.24, sgn * 0.24, 0.012))
        objs.extend(tube_between(f"LegRear_{sgn}", p_rear, p_foot, 0.015, m_dk, 12))
        objs.extend(tube_between(f"LegBrace_{sgn}", Vector((0.02, sgn * 0.21, 0.32)), p_foot, 0.013, m_dk, 10))
        objs.append(box(f"FootSkid_{sgn}", (0.08, 0.036, 0.020), (-0.24, sgn * 0.24, 0.010), m_dk, 0.004))

    # Crossbar linking both rear legs
    objs.extend(tube_between("LegCross", Vector((-0.24, -0.24, 0.08)), Vector((-0.24, 0.24, 0.08)), 0.013, m_dk, 10))
    # Front protective steel wheel bumper hoop
    bumper_pts = [
        Vector((0.56, -0.085, 0.18)),
        Vector((0.76, -0.14, 0.32)),
        Vector((0.76, 0.14, 0.32)),
        Vector((0.56, 0.085, 0.18)),
    ]
    objs.extend(tube_path("BumperHoop", bumper_pts, 0.014, m_dk, 12))

    # Front pneumatic tire (diameter 0.36 m, resting on Z = 0!) + hub axle
    objs.append(cyl("FrontTire", 0.18, 0.095, (0.56, 0.0, 0.18), (math.radians(90), 0, 0), m_rub, 32))
    objs.append(cyl("FrontRim", 0.095, 0.105, (0.56, 0.0, 0.18), (math.radians(90), 0, 0), m_red, 22))
    objs.append(cyl("FrontAxle", 0.016, 0.20, (0.56, 0.0, 0.18), (math.radians(90), 0, 0), m_dk, 12))
    return export_glb("gerobak_arco_90l", objs)


def build_stamper_kodok() -> Path:
    """Stamper Kodok / Plate Compactor 90 kg (~0.96 x 0.46 x 0.92 m)."""
    reset_scene()
    m_yel = make_pbr_mat("StamperYel", "paint_excavator_yellow", 0.0, 0.45, 1.0, coat=0.35)
    m_bar = make_pbr_mat("StamperPlate", "steel_guide_bar", 1.0, 0.45, 1.2)
    m_dk = make_pbr_mat("StamperSteel", "steel_dark_chassis", 1.0, 0.60, 1.2)
    m_rub = make_pbr_mat("StamperGrip", "rubber_heavy_track", 0.0, 0.85, 1.5)
    objs = []

    # Curved steel base plate w/ upturned front ski (smooth profile)
    ski_pts = [(-0.26, 0.014), (0.20, 0.014), (0.28, 0.028), (0.35, 0.088)]
    objs.append(loft_extruded_profile("BasePlate", ski_pts, 0.21, 0.028, m_bar, smooth=True))

    # 4 cylindrical rubber anti-vibration isolators connecting plate to engine deck
    for ix in (-0.17, 0.04):
        for iy in (-0.14, 0.14):
            objs.append(cyl(f"Isolator_{ix}_{iy}", 0.030, 0.075, (ix, iy, 0.068), (0, 0, 0), m_rub, 16))

    # Cylindrical eccentric vibrator exciter drum mounted at front of plate
    objs.append(cyl("VibratorDrum", 0.072, 0.28, (0.14, 0.0, 0.105), (math.radians(90), 0, 0), m_dk, 24))
    objs.append(box("VibratorMount", (0.14, 0.24, 0.09), (0.14, 0.0, 0.065), m_dk, 0.008))

    # Upper yellow engine deck & protective steel roll bar
    objs.append(box("Deck", (0.44, 0.36, 0.042), (-0.06, 0.0, 0.125), m_yel, 0.010))
    roll_pts = [Vector((-0.24, -0.17, 0.14)), Vector((-0.22, -0.17, 0.56)), Vector((-0.14, -0.17, 0.62)),
                Vector((-0.14, 0.17, 0.62)), Vector((-0.22, 0.17, 0.56)), Vector((-0.24, 0.17, 0.14))]
    objs.extend(tube_path("RollFrame", roll_pts, 0.015, m_dk, 12))

    # Honda-GX-style 4-stroke engine: rounded crankcase, blower shroud, recoil starter disc, fuel tank & muffler
    objs.append(cyl("Crankcase", 0.11, 0.22, (-0.05, 0.0, 0.25), (math.radians(90), 0, 0), m_bar, 20))
    objs.append(box("CylBlock", (0.16, 0.14, 0.16), (-0.02, 0.0, 0.33), m_bar, 0.018, rot=(0, math.radians(-22), 0)))
    objs.append(cyl("RecoilShroud", 0.115, 0.065, (-0.05, -0.125, 0.26), (math.radians(90), 0, 0), m_yel, 24))
    objs.append(cyl("RecoilDisc", 0.072, 0.028, (-0.05, -0.16, 0.26), (math.radians(90), 0, 0), m_dk, 20))
    objs.append(box("FuelTank", (0.23, 0.19, 0.105), (-0.06, 0.0, 0.45), m_yel, 0.032))
    objs.append(cyl("FuelCap", 0.028, 0.024, (-0.02, 0.0, 0.51), (0, 0, 0), m_dk, 16))
    objs.append(cyl("Muffler", 0.052, 0.15, (-0.16, 0.08, 0.36), (math.radians(90), 0, 0), m_dk, 16))
    objs.append(box("AirCleaner", (0.12, 0.11, 0.10), (-0.18, -0.06, 0.36), m_rub, 0.018))

    # Rounded stadium-shaped yellow V-belt guard linking engine & vibrator pulleys
    objs.append(box("BeltGuardBody", (0.24, 0.072, 0.14), (0.04, 0.185, 0.18), m_yel, 0.025, rot=(0, math.radians(24), 0)))
    objs.append(cyl("BeltPulleyTop", 0.072, 0.075, (-0.05, 0.185, 0.23), (math.radians(90), 0, 0), m_yel, 22))
    objs.append(cyl("BeltPulleyBot", 0.068, 0.075, (0.14, 0.185, 0.12), (math.radians(90), 0, 0), m_yel, 22))

    # Continuous U-shaped tubular push handle w/ rubber foam grip & throttle lever
    h_pts_l = [Vector((-0.26, -0.17, 0.14)), Vector((-0.66, -0.18, 0.86)), Vector((-0.66, 0.18, 0.86)), Vector((-0.26, 0.17, 0.14))]
    objs.extend(tube_path("PushHandle", h_pts_l, 0.016, m_dk, 12))
    objs.extend(tube_between("FoamGrip", Vector((-0.66, -0.15, 0.86)), Vector((-0.66, 0.15, 0.86)), 0.024, m_rub, 14, cap_spheres=True))
    return export_glb("stamper_kodok_90kg", objs)


def build_chainsaw() -> Path:
    """Chainsaw Profesional 62 cc (~0.90 x 0.24 x 0.27 m)."""
    reset_scene()
    m_org = make_pbr_mat("SawOrg", "paint_chainsaw_orange", 0.0, 0.35, 1.4, coat=0.25)
    m_bar = make_pbr_mat("SawBar", "steel_guide_bar", 1.0, 0.45, 1.4)
    m_dk = make_pbr_mat("SawDark", "steel_dark_chassis", 1.0, 0.65, 1.5)
    m_rub = make_pbr_mat("SawGrip", "rubber_heavy_track", 0.0, 0.8, 1.5)
    objs = []

    # Contoured powerhead housing + angled black top shroud + recoil starter disc
    objs.append(box("PowerHead", (0.29, 0.18, 0.185), (0.0, 0.0, 0.105), m_org, 0.038))
    objs.append(box("TopShroud", (0.23, 0.145, 0.072), (-0.015, 0.0, 0.205), m_org, 0.030))
    objs.append(box("FilterCover", (0.14, 0.135, 0.048), (-0.09, 0.0, 0.218), m_dk, 0.018))
    objs.append(cyl("RecoilPlate", 0.076, 0.025, (-0.01, 0.096, 0.105), (math.radians(90), 0, 0), m_dk, 22))
    objs.append(box("ClutchCover", (0.15, 0.042, 0.12), (0.05, -0.092, 0.10), m_org, 0.018))
    objs.append(cyl("FuelCap", 0.020, 0.022, (-0.09, 0.095, 0.075), (math.radians(90), 0, 0), m_dk, 14))
    objs.append(box("Muffler", (0.07, 0.11, 0.09), (0.15, 0.01, 0.11), m_dk, 0.014))

    # Ergonomic rear loop handle + throttle trigger
    rear_pts = [Vector((-0.12, 0.0, 0.16)), Vector((-0.30, 0.0, 0.15)), Vector((-0.32, 0.0, 0.05)), Vector((-0.12, 0.0, 0.04))]
    objs.extend(tube_path("RearHandle", rear_pts, 0.022, m_rub, 12))
    objs.append(box("ThrottleTrigger", (0.05, 0.018, 0.024), (-0.23, 0.0, 0.118), m_org, 0.004))

    # Inertia chain brake guard flag
    objs.append(box("BrakeGuard", (0.022, 0.175, 0.165), (0.115, 0.0, 0.205), m_dk, 0.008, rot=(0, math.radians(-20), 0)))

    # Continuous curved wrap-around front aluminum handle
    wrap_pts = [
        Vector((0.02, -0.10, 0.05)),
        Vector((0.02, -0.125, 0.22)),
        Vector((0.02, -0.06, 0.265)),
        Vector((0.02, 0.08, 0.265)),
        Vector((0.02, 0.135, 0.20)),
        Vector((0.02, 0.115, 0.06)),
    ]
    objs.extend(tube_path("WrapHandle", wrap_pts, 0.013, m_dk, 12))

    # 0.50 m laminated brushed steel guide bar + nose sprocket rivets + recessed saw chain teeth
    objs.append(box("GuideBar", (0.54, 0.009, 0.072), (0.39, -0.078, 0.095), m_bar, 0.003))
    objs.append(cyl("BarTip", 0.036, 0.009, (0.66, -0.078, 0.095), (math.radians(90), 0, 0), m_bar, 22))
    objs.append(cyl("SprocketRivet", 0.010, 0.014, (0.66, -0.078, 0.095), (math.radians(90), 0, 0), m_dk, 12))
    objs.append(box("ChainTop", (0.54, 0.013, 0.009), (0.39, -0.078, 0.134), m_dk, 0.001))
    objs.append(box("ChainBot", (0.54, 0.013, 0.009), (0.39, -0.078, 0.056), m_dk, 0.001))
    for i in range(14):
        tx = 0.14 + i * 0.038
        objs.append(box(f"CtT_{i}", (0.014, 0.014, 0.010), (tx, -0.078, 0.142), m_bar, 0.001))
        objs.append(box(f"CtB_{i}", (0.014, 0.014, 0.010), (tx, -0.078, 0.048), m_bar, 0.001))
    return export_glb("chainsaw_pro_62cc", objs)


def configure_oidn(scene: bpy.types.Scene, res_x: int, res_y: int, samples: int, out_path: Path, cam_loc, target, lens_mm: float = 38.0):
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


def add_studio_lights(scene: bpy.types.Scene, target: Vector, key_loc=(4.5, -4.5, 4.2), key_energy=540.0):
    w = bpy.data.worlds.new("W")
    scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = (0.16, 0.17, 0.19, 1.0)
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

    area("Key", key_loc, key_energy, 3.4, (1.0, 0.97, 0.92))
    area("Fill", (-key_loc[0] * 1.15, key_loc[1] * 0.85, key_loc[2] * 0.65), key_energy * 0.48, 3.8, (0.84, 0.91, 1.0))
    area("Rim", (-1.5, 4.5, 3.6), key_energy * 0.82, 2.8, (0.98, 0.99, 1.0))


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


def render_excavator_qa(exc_glb: Path) -> None:
    reset_scene()
    scene = bpy.context.scene
    bpy.ops.mesh.primitive_plane_add(size=24.0, location=(0, 0, 0))
    bpy.context.active_object.data.materials.append(make_solid_mat("Floor", (0.20, 0.21, 0.22), 0.82))
    place_glb(scene, exc_glb, (-0.35, 0.0, 0.0), (0, 0, -28))
    # Unobstructed calibrated 2.00 m pole on the left foreground (1.00 m yellow, 1.75 m cyan eye ref, 2.00 m red)
    cyl("Pole", 0.02, 2.0, (-2.25, -0.55, 1.0), (0, 0, 0), make_solid_mat("P", (0.78, 0.78, 0.80), 0.42), 14)
    for z, col in [(1.0, (0.94, 0.78, 0.16)), (1.75, (0.16, 0.86, 0.94)), (2.0, (0.94, 0.22, 0.18))]:
        box(f"M_{z}", (0.26, 0.032, 0.032), (-2.25, -0.55, z), make_solid_mat(f"MC_{z}", col, 0.4), 0.0)
    target = Vector((0.35, -0.05, 1.08))
    add_studio_lights(scene, target, (4.8, -5.2, 4.4), 680.0)
    configure_oidn(scene, 1600, 900, 64, QA_DIR / "phase5b_mini_excavator_qa.png", (3.8, -5.9, 2.50), target, 36.0)
    bpy.ops.render.render(write_still=True)
    print("[QA] Rendered phase5b_mini_excavator_qa.png")


def render_lineup_qa(glbs: dict[str, Path]) -> None:
    reset_scene()
    scene = bpy.context.scene
    bpy.ops.mesh.primitive_plane_add(size=20.0, location=(0, 0, 0))
    bpy.context.active_object.data.materials.append(make_solid_mat("Floor", (0.20, 0.21, 0.22), 0.82))
    place_glb(scene, glbs["molen_cor_350l"], (-1.28, 0.35, 0.0), (0, 0, -28))
    place_glb(scene, glbs["gerobak_arco_90l"], (0.38, -0.02, 0.0), (0, 0, -142))
    place_glb(scene, glbs["stamper_kodok_90kg"], (1.58, 0.16, 0.0), (0, 0, -125))
    # Display chainsaw cleanly on a small Meranti timber block in foreground
    box("StandBlock", (0.86, 0.34, 0.22), (0.35, -0.84, 0.11), make_solid_mat("Blk", (0.42, 0.28, 0.16), 0.82), 0.01)
    place_glb(scene, glbs["chainsaw_pro_62cc"], (0.20, -0.84, 0.22), (0, 0, -10))
    # Calibrated 1.00 m reference pole
    cyl("Pole", 0.015, 1.0, (-2.30, 0.0, 0.5), (0, 0, 0), make_solid_mat("P", (0.78, 0.78, 0.80), 0.42), 12)
    box("TopMk", (0.18, 0.025, 0.025), (-2.30, 0.0, 1.0), make_solid_mat("R", (0.94, 0.22, 0.18), 0.4), 0.0)
    target = Vector((0.02, -0.06, 0.52))
    add_studio_lights(scene, target, (3.6, -4.0, 3.6), 460.0)
    configure_oidn(scene, 1600, 900, 64, QA_DIR / "phase5b_site_machinery_lineup_qa.png", (0.22, -4.75, 2.02), target, 36.0)
    bpy.ops.render.render(write_still=True)
    print("[QA] Rendered phase5b_site_machinery_lineup_qa.png")


def main() -> None:
    QA_DIR.mkdir(parents=True, exist_ok=True)
    glbs = {
        "mini_excavator_3500kg": build_mini_excavator(),
        "molen_cor_350l": build_molen_cor(),
        "gerobak_arco_90l": build_gerobak_arco(),
        "stamper_kodok_90kg": build_stamper_kodok(),
        "chainsaw_pro_62cc": build_chainsaw(),
    }
    render_excavator_qa(glbs["mini_excavator_3500kg"])
    render_lineup_qa(glbs)
    print("PHASE5B_MACHINERY_AND_QA_OK")


if __name__ == "__main__":
    main()
