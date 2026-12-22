"""Alterra Phase 5D — Build 7 Hyperrealistic 1:1 SI Livestock, Fish & Fishing `.glb` Assets.

Pass-2 QA upgrade:
  - Normalizes all UV layer names to 'UVMap' before join() so printed stencils stay 100% crisp
  - Organic sculpted Sapi Bali & Kambing Kacang (blended muscular haunches, articulated knees/hocks, curved dewlap, Subsurf)
  - 3 distinct glTF-native fish scale skins (Lele dark olive, Patin blue-silver, Nila red-orange) + sculpted fan/forked fins
  - Generous spacing between Itik bill & Ayam tail, and between feed trough & readable 25 kg pellet sack

Usage:
  blender --background --python tools/build_phase5d_livestock_fishing.py
"""

from __future__ import annotations

import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

REPO_ROOT = Path(__file__).resolve().parent.parent
TEX_DIR = REPO_ROOT / "assets" / "textures" / "livestock"
OUT_DIR = REPO_ROOT / "assets" / "exports" / "glb" / "livestock"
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
        bsdf.inputs["Coat Roughness"].default_value = 0.14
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


def make_solid_mat(name: str, rgb: tuple[float, float, float], rough: float = 0.5, metal: float = 0.0, coat: float = 0.0) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    b = mat.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*rgb, 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = 1.0 if metal >= 0.5 else 0.0
    if coat > 0.0 and "Coat Weight" in b.inputs:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.12
    return mat


def ensure_uvmap_name(obj: bpy.types.Object) -> None:
    if obj.type == "MESH" and obj.data.uv_layers:
        obj.data.uv_layers[0].name = "UVMap"
        obj.data.uv_layers.active = obj.data.uv_layers[0]


def apply_box_uv(obj: bpy.types.Object, scale: float = 2.0) -> None:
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
    ensure_uvmap_name(obj)


def smooth_all(obj: bpy.types.Object) -> None:
    for p in obj.data.polygons:
        p.use_smooth = True


def add_subsurf(obj: bpy.types.Object, levels: int = 1) -> None:
    mod = obj.modifiers.new("Sub", "SUBSURF")
    mod.levels = levels
    mod.render_levels = levels
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier="Sub")
    smooth_all(obj)
    ensure_uvmap_name(obj)


def loft_tube(name: str, stations: list[tuple[Vector, float, float]], segs: int = 20, mat: bpy.types.Material = None, cap_ends: bool = True, uv_scale: float = 2.2, subsurf: int = 0) -> bpy.types.Object:
    bm = bmesh.new()
    rings = []
    n = len(stations)
    for i, (pos, ry, rz) in enumerate(stations):
        if i == 0:
            tang = (stations[1][0] - pos).normalized()
        elif i == n - 1:
            tang = (pos - stations[i - 1][0]).normalized()
        else:
            tang = (stations[i + 1][0] - stations[i - 1][0]).normalized()
        if tang.length < 1e-6:
            tang = Vector((1, 0, 0))
        ref = Vector((0, 0, 1)) if abs(tang.z) < 0.92 else Vector((0, 1, 0))
        side = tang.cross(ref).normalized()
        up = side.cross(tang).normalized()
        rv = []
        for s in range(segs):
            a = (s / segs) * math.tau
            p = pos + side * (math.cos(a) * ry) + up * (math.sin(a) * rz)
            rv.append(bm.verts.new(p))
        rings.append(rv)
    for i in range(n - 1):
        for s in range(segs):
            sn = (s + 1) % segs
            f = bm.faces.new((rings[i][s], rings[i][sn], rings[i + 1][sn], rings[i + 1][s]))
            f.smooth = True
    if cap_ends:
        bm.faces.new(rings[0][::-1]).smooth = True
        bm.faces.new(rings[-1]).smooth = True
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    smooth_all(o)
    apply_box_uv(o, uv_scale)
    if subsurf > 0:
        add_subsurf(o, subsurf)
    if mat:
        o.data.materials.append(mat)
    return o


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


def cyl(name: str, radius: float, depth: float, loc, rot=(0.0, 0.0, 0.0), mat: bpy.types.Material = None, verts: int = 20) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=depth, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    smooth_all(o)
    apply_box_uv(o, 2.0)
    if mat:
        o.data.materials.append(mat)
    return o


def sphere(name: str, r: float, loc, mat: bpy.types.Material, scale=(1.0, 1.0, 1.0)) -> bpy.types.Object:
    bpy.ops.mesh.primitive_uv_sphere_add(segments=18, ring_count=12, radius=r, location=loc)
    o = bpy.context.active_object
    o.name = name
    o.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    smooth_all(o)
    apply_box_uv(o, 2.5)
    o.data.materials.append(mat)
    return o


def tube_between(name: str, p0: Vector, p1: Vector, r: float, mat: bpy.types.Material, verts: int = 12) -> bpy.types.Object:
    dv = p1 - p0
    rot = Vector((0.0, 0.0, 1.0)).rotation_difference(dv.normalized()).to_euler()
    return cyl(name, r, dv.length, (p0 + p1) * 0.5, rot, mat, verts)


def make_fin_sheet(name: str, pts_xy: list[tuple[float, float]], z_base: float, thickness: float, mat: bpy.types.Material) -> bpy.types.Object:
    bm = bmesh.new()
    vs = [bm.verts.new(Vector((x, y, z_base))) for x, y in pts_xy]
    bm.faces.new(vs).smooth = True
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=thickness)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    smooth_all(o)
    apply_box_uv(o, 3.0)
    o.data.materials.append(mat)
    return o


def export_glb(name: str, objs: list[bpy.types.Object]) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    bpy.context.view_layer.update()
    mn_z = min(min((o.matrix_world @ v.co).z for v in o.data.vertices) for o in objs if o.type == "MESH")
    for o in objs:
        o.location.z -= mn_z
        ensure_uvmap_name(o)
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


def build_ayam_kampung() -> Path:
    """Ayam Kampung (~0.44 x 0.19 x 0.42 m, facing +X)."""
    reset_scene()
    m_f = make_pbr_mat("AyamPlumage", "feather_ayam_kampung", 0.0, 0.90, 2.2)
    m_tail = make_solid_mat("AyamTail", (0.09, 0.14, 0.11), rough=0.34, coat=0.40)
    m_comb = make_solid_mat("AyamComb", (0.70, 0.09, 0.09), rough=0.42)
    m_beak = make_solid_mat("AyamBeak", (0.78, 0.58, 0.16), rough=0.40)
    m_eye = make_solid_mat("AyamEye", (0.05, 0.04, 0.04), rough=0.05, coat=0.6)
    objs = []

    body_pts = [
        (Vector((-0.14, 0, 0.24)), 0.032, 0.038),
        (Vector((-0.07, 0, 0.22)), 0.072, 0.078),
        (Vector((0.02, 0, 0.21)), 0.086, 0.084),
        (Vector((0.09, 0, 0.24)), 0.074, 0.076),
        (Vector((0.125, 0, 0.30)), 0.040, 0.042),
        (Vector((0.140, 0, 0.36)), 0.030, 0.030),
        (Vector((0.158, 0, 0.39)), 0.028, 0.026),
        (Vector((0.176, 0, 0.39)), 0.018, 0.018),
    ]
    objs.append(loft_tube("BodyNeckHead", body_pts, 18, m_f, subsurf=1))
    for sy in (-1, 1):
        w_pts = [
            (Vector((-0.08, sy * 0.072, 0.23)), 0.018, 0.046),
            (Vector((0.01, sy * 0.084, 0.225)), 0.024, 0.058),
            (Vector((0.08, sy * 0.068, 0.235)), 0.016, 0.038),
        ]
        objs.append(loft_tube(f"Wing_{sy}", w_pts, 14, m_f, subsurf=1))
    for ti, ang in enumerate((-0.34, -0.17, 0.0, 0.17, 0.34)):
        t_pts = [
            (Vector((-0.12, ang * 0.05, 0.245)), 0.012, 0.018),
            (Vector((-0.19, ang * 0.09, 0.335)), 0.010, 0.028),
            (Vector((-0.24, ang * 0.13, 0.365 - abs(ang) * 0.08)), 0.005, 0.018),
            (Vector((-0.26, ang * 0.14, 0.305 - abs(ang) * 0.08)), 0.002, 0.008),
        ]
        objs.append(loft_tube(f"Tail_{ti}", t_pts, 10, m_tail))
    for ci, (cx, cz, cr) in enumerate([(0.140, 0.418, 0.016), (0.156, 0.424, 0.019), (0.172, 0.418, 0.015)]):
        objs.append(sphere(f"Comb_{ci}", cr, (cx, 0.0, cz), m_comb, (0.95, 0.36, 1.3)))
    for sy in (-0.010, 0.010):
        objs.append(sphere(f"Wattle_{sy}", 0.011, (0.178, sy, 0.364), m_comb, (0.85, 0.45, 1.35)))
        objs.append(sphere(f"Eye_{sy}", 0.0055, (0.168, sy * 2.1, 0.394), m_eye))
    objs.append(loft_tube("Beak", [(Vector((0.180, 0, 0.388)), 0.011, 0.010), (Vector((0.214, 0, 0.380)), 0.002, 0.002)], 10, m_beak))
    for sy in (-0.044, 0.044):
        objs.append(loft_tube(f"Thigh_{sy}", [(Vector((0.0, sy, 0.18)), 0.030, 0.032), (Vector((0.01, sy, 0.11)), 0.012, 0.012)], 12, m_f))
        objs.append(tube_between(f"Shank_{sy}", Vector((0.01, sy, 0.11)), Vector((0.005, sy, 0.008)), 0.007, m_beak, 10))
        for ta in (-0.42, 0.0, 0.42):
            objs.append(tube_between(f"Toe_{sy}_{ta}", Vector((0.005, sy, 0.007)), Vector((0.056 * math.cos(ta), sy + 0.048 * math.sin(ta), 0.005)), 0.0045, m_beak, 8))
        objs.append(tube_between(f"Spur_{sy}", Vector((0.005, sy, 0.007)), Vector((-0.032, sy, 0.005)), 0.004, m_beak, 8))
    return export_glb("ayam_kampung", objs)


def build_itik_alabio() -> Path:
    """Itik Alabio Borneo Duck (~0.52 x 0.21 x 0.45 m, facing +X)."""
    reset_scene()
    m_f = make_pbr_mat("ItikPlumage", "feather_itik_alabio", 0.0, 0.85, 2.0)
    m_spec = make_solid_mat("ItikSpeculum", (0.12, 0.44, 0.46), rough=0.28, coat=0.5)
    m_bill = make_solid_mat("ItikBill", (0.78, 0.56, 0.14), rough=0.38)
    m_foot = make_solid_mat("ItikFoot", (0.76, 0.36, 0.10), rough=0.52)
    m_eye = make_solid_mat("ItikEye", (0.04, 0.04, 0.04), rough=0.05, coat=0.6)
    objs = []

    body_pts = [
        (Vector((-0.20, 0, 0.25)), 0.022, 0.020),
        (Vector((-0.14, 0, 0.20)), 0.070, 0.066),
        (Vector((-0.02, 0, 0.175)), 0.095, 0.082),
        (Vector((0.09, 0, 0.20)), 0.082, 0.074),
        (Vector((0.14, 0, 0.27)), 0.042, 0.042),
        (Vector((0.155, 0, 0.35)), 0.028, 0.028),
        (Vector((0.175, 0, 0.41)), 0.032, 0.028),
        (Vector((0.205, 0, 0.41)), 0.022, 0.020),
    ]
    objs.append(loft_tube("DuckBody", body_pts, 18, m_f, subsurf=1))
    for sy in (-1, 1):
        objs.append(loft_tube(f"DuckWing_{sy}", [
            (Vector((-0.13, sy * 0.068, 0.22)), 0.018, 0.042),
            (Vector((-0.01, sy * 0.092, 0.205)), 0.024, 0.056),
            (Vector((0.09, sy * 0.072, 0.215)), 0.016, 0.036),
        ], 14, m_f, subsurf=1))
        objs.append(box(f"Speculum_{sy}", (0.095, 0.012, 0.026), (-0.04, sy * 0.098, 0.205), m_spec, 0.004))
        objs.append(sphere(f"DuckEye_{sy}", 0.0055, (0.190, sy * 0.024, 0.416), m_eye))
    objs.append(loft_tube("DuckBill", [
        (Vector((0.205, 0, 0.402)), 0.020, 0.010),
        (Vector((0.268, 0, 0.394)), 0.022, 0.007),
    ], 14, m_bill, subsurf=1))
    for sy in (-0.050, 0.050):
        objs.append(tube_between(f"DuckLeg_{sy}", Vector((-0.01, sy, 0.12)), Vector((-0.005, sy, 0.008)), 0.009, m_foot, 10))
        objs.append(box(f"WebFoot_{sy}", (0.072, 0.056, 0.009), (0.022, sy, 0.005), m_foot, 0.003))
    return export_glb("itik_alabio", objs)


def build_kambing_kacang() -> Path:
    """Organic sculpted Kambing Kacang (~1.00 x 0.34 x 0.80 m, shoulder 0.65 m, facing +X)."""
    reset_scene()
    m_coat = make_pbr_mat("GoatCoat", "coat_kambing_kacang", 0.0, 0.85, 2.2)
    m_horn = make_solid_mat("GoatHorn", (0.14, 0.12, 0.10), rough=0.44)
    m_hoof = make_solid_mat("GoatHoof", (0.09, 0.08, 0.08), rough=0.52)
    m_eye = make_solid_mat("GoatEye", (0.05, 0.04, 0.03), rough=0.06, coat=0.6)
    objs = []

    # Sculpted barrel chest, tucked flank, raised withers, slender neck & angular goat head
    torso = [
        (Vector((-0.36, 0, 0.56)), 0.062, 0.072),
        (Vector((-0.26, 0, 0.57)), 0.118, 0.132),
        (Vector((-0.10, 0, 0.555)), 0.116, 0.136),
        (Vector((0.06, 0, 0.555)), 0.126, 0.152),
        (Vector((0.20, 0, 0.585)), 0.112, 0.146),
        (Vector((0.28, 0, 0.655)), 0.072, 0.092),
        (Vector((0.36, 0, 0.745)), 0.054, 0.064),
        (Vector((0.43, 0, 0.765)), 0.058, 0.066),
        (Vector((0.50, 0, 0.725)), 0.042, 0.044),
        (Vector((0.57, 0, 0.69)), 0.026, 0.028),
    ]
    objs.append(loft_tube("GoatBody", torso, 18, m_coat, subsurf=1))
    objs.append(loft_tube("GoatTail", [(Vector((-0.35, 0, 0.60)), 0.026, 0.022), (Vector((-0.44, 0, 0.68)), 0.011, 0.009)], 10, m_coat))
    objs.append(loft_tube("Beard", [(Vector((0.51, 0, 0.665)), 0.015, 0.016), (Vector((0.52, 0, 0.585)), 0.005, 0.006)], 10, m_coat))
    for sy in (-1, 1):
        objs.append(loft_tube(f"Horn_{sy}", [
            (Vector((0.43, sy * 0.032, 0.805)), 0.015, 0.016),
            (Vector((0.36, sy * 0.056, 0.865)), 0.012, 0.013),
            (Vector((0.26, sy * 0.072, 0.875)), 0.006, 0.007),
        ], 12, m_horn, subsurf=1))
        objs.append(loft_tube(f"Ear_{sy}", [(Vector((0.42, sy * 0.058, 0.77)), 0.010, 0.022), (Vector((0.44, sy * 0.125, 0.70)), 0.007, 0.016)], 10, m_coat))
        objs.append(sphere(f"GoatEye_{sy}", 0.009, (0.47, sy * 0.052, 0.752), m_eye))
    # Blended muscular haunches + articulated bent knee/hock legs!
    leg_defs = [
        # Rear legs (hock kicks slightly back)
        ("RL", -0.25, -0.088, True), ("RR", -0.25, 0.088, True),
        # Front legs (knee slightly forward)
        ("FL", 0.19, -0.088, False), ("FR", 0.19, 0.088, False),
    ]
    for tag, lx, ly, is_rear in leg_defs:
        objs.append(sphere(f"Haunch_{tag}", 0.078 if is_rear else 0.068, (lx, ly * 0.88, 0.50), m_coat, (1.15, 0.72, 1.38)))
        kx = lx - 0.048 if is_rear else lx + 0.020
        l_pts = [
            (Vector((lx, ly * 0.92, 0.54)), 0.056, 0.062),
            (Vector((kx, ly, 0.28)), 0.028, 0.031),
            (Vector((lx + 0.008, ly, 0.09)), 0.020, 0.021),
            (Vector((lx + 0.012, ly, 0.036)), 0.023, 0.024),
        ]
        objs.append(loft_tube(f"Leg_{tag}", l_pts, 20, m_coat, subsurf=0))
        objs.append(cyl(f"Hoof_{tag}", 0.025, 0.046, (lx + 0.012, ly, 0.023), (0, 0, 0), m_hoof, 18))
    return export_glb("kambing_kacang", objs)


def build_sapi_bali() -> Path:
    """Organic sculpted Sapi Bali (~2.08 x 0.68 x 1.38 m, shoulder 1.22 m, facing +X) w/ white rump & stockings."""
    reset_scene()
    m_hide = make_pbr_mat("BaliHide", "hide_sapi_bali", 0.0, 0.65, 1.5, coat=0.14)
    m_white = make_solid_mat("BaliWhite", (0.86, 0.84, 0.80), rough=0.68)
    m_dark = make_solid_mat("BaliDark", (0.12, 0.10, 0.09), rough=0.42)
    m_eye = make_solid_mat("BaliEye", (0.04, 0.04, 0.04), rough=0.05, coat=0.7)
    objs = []

    # Real bovine silhouette: rounded rump, tucked flank, deep barrel ribs, shoulder hump (withers),
    # curved neck, sculpted head w/ cheek/brow & tapered muzzle!
    body = [
        (Vector((-0.78, 0, 1.00)), 0.14, 0.16),
        (Vector((-0.62, 0, 1.03)), 0.25, 0.26),
        (Vector((-0.40, 0, 1.04)), 0.28, 0.28),
        (Vector((-0.14, 0, 0.99)), 0.29, 0.30),
        (Vector((0.18, 0, 0.99)), 0.31, 0.34),
        (Vector((0.44, 0, 1.07)), 0.27, 0.36),  # High Bali cattle withers/shoulder hump
        (Vector((0.64, 0, 1.12)), 0.19, 0.28),
        (Vector((0.80, 0, 1.15)), 0.14, 0.19),
        (Vector((0.94, 0, 1.18)), 0.135, 0.155), # Broad brow/skull
        (Vector((1.06, 0, 1.10)), 0.102, 0.108),
        (Vector((1.18, 0, 1.01)), 0.082, 0.078), # Tapered muzzle
    ]
    objs.append(loft_tube("BaliTorso", body, 20, m_hide, subsurf=1))
    # Organic curved dewlap lofted seamlessly along throat & brisket (NOT a floating box!)
    dew_pts = [
        (Vector((0.26, 0, 0.72)), 0.06, 0.05),
        (Vector((0.48, 0, 0.76)), 0.048, 0.095),
        (Vector((0.68, 0, 0.87)), 0.036, 0.090),
        (Vector((0.84, 0, 1.00)), 0.028, 0.052),
    ]
    objs.append(loft_tube("Dewlap", dew_pts, 12, m_hide, subsurf=1))
    # Conforming authentic Sapi Bali white rump mirror patch (pantat putih)
    objs.append(sphere("WhiteRump", 0.24, (-0.70, 0.0, 1.00), m_white, (0.58, 0.95, 0.96)))
    objs.append(sphere("Muzzle", 0.084, (1.19, 0.0, 1.005), m_dark, (0.68, 1.02, 0.82)))
    for sy in (-1, 1):
        objs.append(loft_tube(f"Horn_{sy}", [
            (Vector((0.92, sy * 0.095, 1.27)), 0.032, 0.032),
            (Vector((0.88, sy * 0.23, 1.35)), 0.022, 0.022),
            (Vector((0.92, sy * 0.27, 1.48)), 0.011, 0.011),
        ], 14, m_dark, subsurf=1))
        objs.append(loft_tube(f"Ear_{sy}", [(Vector((0.88, sy * 0.13, 1.19)), 0.020, 0.042), (Vector((0.84, sy * 0.26, 1.15)), 0.012, 0.030)], 12, m_hide))
        objs.append(sphere(f"CowEye_{sy}", 0.017, (0.98, sy * 0.115, 1.185), m_eye))
    t_pts = [Vector((-0.78, 0, 1.03)), Vector((-0.86, 0, 0.80)), Vector((-0.88, 0, 0.42))]
    objs.append(loft_tube("Tail", [(p, 0.022 - i * 0.005, 0.022 - i * 0.005) for i, p in enumerate(t_pts)], 10, m_hide))
    objs.append(sphere("TailTuft", 0.040, (-0.88, 0, 0.34), m_dark, (0.70, 0.70, 1.9)))

    # Blended muscular haunches + articulated bent knees/hocks + authentic white stockings!
    leg_defs = [
        ("RL", -0.54, -0.175, True), ("RR", -0.54, 0.175, True),
        ("FL", 0.42, -0.175, False), ("FR", 0.42, 0.175, False),
    ]
    for tag, lx, ly, is_rear in leg_defs:
        objs.append(sphere(f"Muscle_{tag}", 0.175 if is_rear else 0.155, (lx, ly * 0.84, 0.90), m_hide, (1.18, 0.72, 1.32)))
        kx = lx - 0.065 if is_rear else lx + 0.022
        objs.append(loft_tube(f"UpperLeg_{tag}", [
            (Vector((lx, ly * 0.90, 0.94)), 0.110, 0.118),
            (Vector((lx - (0.025 if is_rear else 0.0), ly * 0.95, 0.68)), 0.074, 0.080),
            (Vector((kx, ly, 0.44)), 0.056, 0.060),
        ], 22, m_hide, subsurf=0))
        objs.append(sphere(f"Knee_{tag}", 0.056, (kx, ly, 0.46), m_white, (1.0, 1.0, 1.08)))
        objs.append(loft_tube(f"Stocking_{tag}", [
            (Vector((kx, ly, 0.48)), 0.055, 0.058),
            (Vector((lx + 0.008, ly, 0.22)), 0.042, 0.044),
            (Vector((lx + 0.018, ly, 0.055)), 0.048, 0.050),
        ], 22, m_white, subsurf=0))
        objs.append(cyl(f"Hoof_{tag}", 0.052, 0.076, (lx + 0.020, ly, 0.038), (0, 0, 0), m_dark, 20))
    return export_glb("sapi_bali", objs)


def build_fish_trio() -> Path:
    """3 anatomically distinct Kalbar fish w/ glTF-native wet scale skins & sculpted fins."""
    reset_scene()
    m_wood = make_pbr_mat("BoardWood", "trough_wood_meranti", 0.0, 0.70, 1.8)
    m_lele = make_pbr_mat("LeleSkin", "scales_lele_dark", 0.0, 0.30, 2.5, coat=0.60)
    m_patin = make_pbr_mat("PatinSkin", "scales_patin_silver", 0.0, 0.35, 2.2, coat=0.70)
    m_nila = make_pbr_mat("NilaSkin", "scales_nila_red", 0.0, 0.95, 2.8, coat=0.55)
    m_eye = make_solid_mat("FishEye", (0.04, 0.04, 0.04), rough=0.04, coat=0.8)
    objs = []

    objs.append(box("DisplayBoard", (0.60, 0.44, 0.026), (0.0, 0.0, 0.013), m_wood, 0.004))

    def make_fish(tag: str, y_off: float, length: float, ry: float, rz: float, mat: bpy.types.Material, barbels: bool = False, deep: bool = False, forked: bool = False):
        hl = length * 0.5
        pts = [
            (Vector((-hl, y_off, 0.026 + rz * 0.85)), 0.005, 0.005),
            (Vector((-hl * 0.65, y_off, 0.026 + rz * 0.90)), ry * 0.50, rz * 0.42),
            (Vector((-hl * 0.12, y_off, 0.026 + rz * 0.96)), ry * (1.22 if deep else 0.96), rz * 0.88),
            (Vector((hl * 0.42, y_off, 0.026 + rz * 0.94)), ry * (1.12 if deep else 0.94), rz * 0.94),
            (Vector((hl * 0.86, y_off, 0.026 + rz * 0.82)), ry * 0.54, rz * 0.60),
            (Vector((hl, y_off, 0.026 + rz * 0.78)), ry * 0.22, rz * 0.26),
        ]
        objs.append(loft_tube(f"{tag}_Body", pts, 18, mat, subsurf=1))
        tz = 0.026 + rz * 0.80
        if forked:
            tail_pts = [
                (-hl + 0.01, y_off), (-hl - 0.075, y_off + 0.056), (-hl - 0.032, y_off), (-hl - 0.075, y_off - 0.056)
            ]
        else:
            tail_pts = [
                (-hl + 0.01, y_off + 0.008), (-hl - 0.058, y_off + ry * 0.88), (-hl - 0.068, y_off), (-hl - 0.058, y_off - ry * 0.88), (-hl + 0.01, y_off - 0.008)
            ]
        objs.append(make_fin_sheet(f"{tag}_Tail", tail_pts, tz, 0.004, mat))
        d_pts = [
            (hl * 0.30, y_off + ry * 0.85), (hl * 0.15, y_off + ry * (1.58 if deep else 1.38)),
            (-hl * 0.38, y_off + ry * (1.35 if deep else 1.16)), (-hl * 0.45, y_off + ry * 0.65),
        ]
        objs.append(make_fin_sheet(f"{tag}_Dorsal", d_pts, tz + 0.004, 0.004, mat))
        objs.append(sphere(f"{tag}_Eye", 0.007, (hl * 0.76, y_off + ry * 0.28, tz + rz * 0.76), m_eye))
        if barbels:
            for sgn in (-1, 1):
                objs.append(loft_tube(f"{tag}_BarbA_{sgn}", [
                    (Vector((hl * 0.96, y_off + sgn * 0.016, tz)), 0.0026, 0.0026),
                    (Vector((hl * 1.24, y_off + sgn * 0.058, tz - 0.006)), 0.0010, 0.0010),
                ], 8, mat))
                objs.append(loft_tube(f"{tag}_BarbB_{sgn}", [
                    (Vector((hl * 0.92, y_off + sgn * 0.024, tz)), 0.0022, 0.0022),
                    (Vector((hl * 1.16, y_off + sgn * 0.072, tz - 0.008)), 0.0009, 0.0009),
                ], 8, mat))

    make_fish("Lele", -0.14, 0.34, 0.032, 0.028, m_lele, barbels=True, deep=False, forked=False)
    make_fish("Patin", 0.01, 0.44, 0.044, 0.034, m_patin, barbels=False, deep=False, forked=True)
    make_fish("Nila", 0.15, 0.28, 0.046, 0.024, m_nila, barbels=False, deep=True, forked=False)
    return export_glb("fish_trio_kalbar", objs)


def build_fishing_rod() -> Path:
    """2.40 m Carbon-Bamboo Joran Pancing w/ cork grip, spinning reel, 6 guides, line, bobber & hook."""
    reset_scene()
    m_rod = make_pbr_mat("RodBlank", "bamboo_rod_carbon", 0.0, 0.45, 2.5, coat=0.45)
    m_cork = make_solid_mat("CorkGrip", (0.64, 0.46, 0.28), rough=0.88)
    m_metal = make_solid_mat("ReelMetal", (0.66, 0.68, 0.72), rough=0.22, metal=1.0)
    m_dark = make_solid_mat("ReelDark", (0.12, 0.13, 0.14), rough=0.40)
    m_red = make_solid_mat("BobberRed", (0.82, 0.14, 0.12), rough=0.22, coat=0.5)
    m_wht = make_solid_mat("BobberWhite", (0.88, 0.88, 0.86), rough=0.22, coat=0.5)
    m_wood = make_pbr_mat("CradleWood", "trough_wood_meranti", 0.0, 0.65, 2.0)
    objs = []

    for cx in (-0.82, 0.42):
        objs.append(box(f"CrBase_{cx}", (0.06, 0.16, 0.022), (cx, 0.0, 0.011), m_wood, 0.003))
        objs.append(box(f"CrPost_{cx}", (0.036, 0.044, 0.22), (cx, 0.0, 0.12), m_wood, 0.003))
    r_pts = [
        (Vector((-1.20, 0, 0.24)), 0.013, 0.013),
        (Vector((-0.40, 0, 0.24)), 0.010, 0.010),
        (Vector((0.40, 0, 0.24)), 0.0068, 0.0068),
        (Vector((1.00, 0, 0.232)), 0.0036, 0.0036),
        (Vector((1.20, 0, 0.215)), 0.0022, 0.0022),
    ]
    objs.append(loft_tube("RodBlank", r_pts, 14, m_rod))
    objs.append(cyl("CorkHandle", 0.017, 0.44, (-0.98, 0.0, 0.24), (0, math.radians(90), 0), m_cork, 18))
    objs.append(cyl("ReelSeat", 0.018, 0.09, (-0.70, 0.0, 0.24), (0, math.radians(90), 0), m_metal, 18))
    objs.append(box("ReelStem", (0.018, 0.016, 0.075), (-0.70, 0.0, 0.195), m_dark, 0.003))
    objs.append(box("ReelBody", (0.082, 0.056, 0.056), (-0.68, 0.0, 0.145), m_dark, 0.008))
    objs.append(cyl("ReelSpool", 0.032, 0.048, (-0.62, 0.0, 0.145), (0, math.radians(90), 0), m_metal, 22))
    objs.append(tube_between("CrankArm", Vector((-0.68, -0.028, 0.145)), Vector((-0.68, -0.078, 0.175)), 0.005, m_metal, 8))
    objs.append(cyl("CrankKnob", 0.009, 0.028, (-0.68, -0.092, 0.175), (math.radians(90), 0, 0), m_dark, 10))
    for gx, gr, gz in [(-0.25, 0.018, 0.214), (0.08, 0.014, 0.218), (0.38, 0.011, 0.222), (0.66, 0.009, 0.222), (0.92, 0.007, 0.218), (1.18, 0.006, 0.205)]:
        bpy.ops.mesh.primitive_torus_add(major_segments=16, minor_segments=6, major_radius=gr, minor_radius=0.0018, location=(gx, 0.0, gz), rotation=(0, math.radians(90), 0))
        rg = bpy.context.active_object
        smooth_all(rg)
        apply_box_uv(rg, 2.0)
        rg.data.materials.append(m_metal)
        objs.append(rg)
    objs.append(tube_between("FishingLine", Vector((1.20, 0.0, 0.212)), Vector((1.20, 0.0, 0.068)), 0.0012, m_wht, 6))
    objs.append(sphere("BobberTop", 0.018, (1.20, 0.0, 0.118), m_red, (1.0, 1.0, 1.25)))
    objs.append(sphere("BobberBot", 0.016, (1.20, 0.0, 0.096), m_wht, (1.0, 1.0, 1.15)))
    objs.append(sphere("Sinker", 0.007, (1.20, 0.0, 0.056), m_metal))
    bpy.ops.mesh.primitive_torus_add(major_segments=14, minor_segments=6, major_radius=0.010, minor_radius=0.0018, location=(1.20, 0.0, 0.025))
    hk = bpy.context.active_object
    smooth_all(hk)
    apply_box_uv(hk, 2.0)
    hk.data.materials.append(m_metal)
    objs.append(hk)
    return export_glb("fishing_rod_joran_240cm", objs)


def build_feed_trough_and_sack() -> Path:
    """Meranti V-trough feeder filled w/ pellets + spaced readable 25 kg pellet sack (UVMap preserved!)."""
    reset_scene()
    m_wood = make_pbr_mat("TroughWood", "trough_wood_meranti", 0.0, 0.72, 1.5)
    m_pellet = make_solid_mat("Pellets", (0.36, 0.25, 0.14), rough=0.88)
    m_sack = make_pbr_mat("FeedSack", "sack_pakan_ternak_25kg", 0.0, 0.75, 1.0)
    m_seam = make_solid_mat("Seam", (0.78, 0.72, 0.56), rough=0.88)
    objs = []

    tx = -0.44
    for sx in (-0.42, 0.42):
        objs.append(box(f"EndA_{sx}", (0.036, 0.34, 0.28), (tx + sx, 0.0, 0.14), m_wood, 0.004))
    objs.append(box("SideL", (0.86, 0.028, 0.22), (tx, -0.10, 0.18), m_wood, 0.004, rot=(math.radians(-30), 0, 0)))
    objs.append(box("SideR", (0.86, 0.028, 0.22), (tx, 0.10, 0.18), m_wood, 0.004, rot=(math.radians(30), 0, 0)))
    objs.append(box("PelletBed", (0.80, 0.17, 0.075), (tx, 0.0, 0.185), m_pellet, 0.018))

    # Pillow-sculpted 25 kg pellet sack cleanly spaced at X = +0.52 (0.21 m gap!)
    sx_c = 0.52
    L, W, H = 0.62, 0.42, 0.17
    bm = bmesh.new()
    nx, ny = 22, 16
    top_g, bot_g = [], []
    for ix in range(nx + 1):
        u = ix / nx
        x = (u - 0.5) * L
        fx = math.sin(u * math.pi) ** 0.52
        tr, br = [], []
        for iy in range(ny + 1):
            v = iy / ny
            y = (v - 0.5) * W
            fy = math.sin(v * math.pi) ** 0.42
            bulge = fx * fy * H * 0.5
            zm = H * 0.5
            tr.append(bm.verts.new(Vector((x + sx_c, y, zm + bulge))))
            br.append(bm.verts.new(Vector((x + sx_c, y, max(0.0, zm - bulge)))))
        top_g.append(tr)
        bot_g.append(br)
    uv = bm.loops.layers.uv.new("UVMap")

    def set_uv(face, flip=False):
        for lp in face.loops:
            co = lp.vert.co
            u = (co.x - sx_c) / L + 0.5
            v = co.y / W + 0.5
            lp[uv].uv = (u, v if not flip else 1.0 - v)

    for ix in range(nx):
        for iy in range(ny):
            f_t = bm.faces.new((top_g[ix][iy], top_g[ix + 1][iy], top_g[ix + 1][iy + 1], top_g[ix][iy + 1]))
            f_t.smooth = True
            set_uv(f_t, False)
            f_b = bm.faces.new((bot_g[ix][iy], bot_g[ix][iy + 1], bot_g[ix + 1][iy + 1], bot_g[ix + 1][iy]))
            f_b.smooth = True
            set_uv(f_b, True)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.002)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("FeedSack")
    bm.to_mesh(me)
    bm.free()
    sk = bpy.data.objects.new("FeedSack", me)
    bpy.context.scene.collection.objects.link(sk)
    smooth_all(sk)
    ensure_uvmap_name(sk)
    sk.data.materials.append(m_sack)
    objs.append(sk)
    objs.append(box("SeamL", (0.022, W * 0.94, 0.016), (sx_c - L * 0.505, 0.0, H * 0.5), m_seam, 0.003))
    objs.append(box("SeamR", (0.022, W * 0.94, 0.016), (sx_c + L * 0.505, 0.0, H * 0.5), m_seam, 0.003))
    return export_glb("feed_trough_and_sack", objs)


def configure_oidn(scene: bpy.types.Scene, res_x: int, res_y: int, samples: int, out_path: Path, cam_loc, target, lens_mm: float = 36.0):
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


def add_studio_lights(scene: bpy.types.Scene, target: Vector, key_loc=(3.2, -3.6, 3.2), key_energy=360.0):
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

    area("Key", key_loc, key_energy, 2.8, (1.0, 0.97, 0.92))
    area("Fill", (-key_loc[0] * 1.1, key_loc[1] * 0.85, key_loc[2] * 0.7), key_energy * 0.50, 3.2, (0.86, 0.92, 1.0))
    area("Rim", (-1.0, 3.4, 2.8), key_energy * 0.78, 2.4, (0.98, 0.99, 1.0))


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


def render_livestock_qa(glbs: dict[str, Path]) -> None:
    reset_scene()
    scene = bpy.context.scene
    bpy.ops.mesh.primitive_plane_add(size=18.0, location=(0, 0, 0))
    bpy.context.active_object.data.materials.append(make_solid_mat("Floor", (0.21, 0.22, 0.23), 0.84))
    place_glb(scene, glbs["sapi_bali"], (-0.86, 0.15, 0.0), (0, 0, -24))
    place_glb(scene, glbs["kambing_kacang"], (0.58, -0.05, 0.0), (0, 0, -34))
    place_glb(scene, glbs["itik_alabio"], (1.22, -0.34, 0.0), (0, 0, -20))
    place_glb(scene, glbs["ayam_kampung"], (1.92, -0.44, 0.0), (0, 0, -38))
    cyl("Pole", 0.015, 1.50, (-1.98, 0.05, 0.75), (0, 0, 0), make_solid_mat("P", (0.78, 0.78, 0.80), 0.42), 12)
    for z, col in [(0.50, (0.94, 0.78, 0.16)), (1.00, (0.16, 0.86, 0.94)), (1.50, (0.94, 0.22, 0.18))]:
        box(f"M_{z}", (0.18, 0.025, 0.025), (-1.98, 0.05, z), make_solid_mat(f"MC_{z}", col, 0.4), 0.0)
    target = Vector((0.20, -0.10, 0.65))
    add_studio_lights(scene, target, (3.4, -4.0, 3.2), 440.0)
    configure_oidn(scene, 1600, 900, 64, QA_DIR / "phase5d_kalbar_livestock_qa.png", (0.35, -5.05, 1.55), target, 36.0)
    bpy.ops.render.render(write_still=True)
    print("[QA] Rendered phase5d_kalbar_livestock_qa.png")


def render_aquaculture_fishing_qa(glbs: dict[str, Path]) -> None:
    reset_scene()
    scene = bpy.context.scene
    bpy.ops.mesh.primitive_plane_add(size=16.0, location=(0, 0, 0))
    bpy.context.active_object.data.materials.append(make_solid_mat("Floor", (0.21, 0.22, 0.23), 0.84))
    place_glb(scene, glbs["fishing_rod_joran_240cm"], (0.0, 0.48, 0.0), (0, 0, 0))
    place_glb(scene, glbs["fish_trio_kalbar"], (-0.72, -0.26, 0.0), (0, 0, 10))
    place_glb(scene, glbs["feed_trough_and_sack"], (0.58, -0.28, 0.0), (0, 0, -8))
    cyl("Pole", 0.012, 1.00, (-1.42, 0.20, 0.50), (0, 0, 0), make_solid_mat("P", (0.78, 0.78, 0.80), 0.42), 12)
    for z, col in [(0.50, (0.94, 0.78, 0.16)), (1.00, (0.94, 0.22, 0.18))]:
        box(f"M_{z}", (0.14, 0.020, 0.020), (-1.42, 0.20, z), make_solid_mat(f"MC_{z}", col, 0.4), 0.0)
    target = Vector((0.04, -0.02, 0.22))
    add_studio_lights(scene, target, (2.4, -2.8, 3.2), 270.0)
    configure_oidn(scene, 1600, 900, 64, QA_DIR / "phase5d_aquaculture_fishing_qa.png", (0.08, -2.85, 2.05), target, 34.0)
    bpy.ops.render.render(write_still=True)
    print("[QA] Rendered phase5d_aquaculture_fishing_qa.png")


def main() -> None:
    QA_DIR.mkdir(parents=True, exist_ok=True)
    glbs = {
        "ayam_kampung": build_ayam_kampung(),
        "itik_alabio": build_itik_alabio(),
        "kambing_kacang": build_kambing_kacang(),
        "sapi_bali": build_sapi_bali(),
        "fish_trio_kalbar": build_fish_trio(),
        "fishing_rod_joran_240cm": build_fishing_rod(),
        "feed_trough_and_sack": build_feed_trough_and_sack(),
    }
    render_livestock_qa(glbs)
    render_aquaculture_fishing_qa(glbs)
    print("PHASE5D_LIVESTOCK_FISHING_OK")


if __name__ == "__main__":
    main()
