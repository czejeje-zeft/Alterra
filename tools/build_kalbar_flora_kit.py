"""Alterra Phase 2 — Build 8 Botanically Authentic West Kalimantan Flora GLBs + QA Lineup.

Outputs under `assets/exports/glb/flora/`:
  1. meranti_shorea.glb     (~20 m tall, fluted buttress roots, wide branching crown)
  2. pulai_ramin.glb        (~15 m tall, whorled pagoda branch tiers)
  3. nibung_palm.glb        (~9.0 m tall, ringed curved trunk, arching pinnate crown + dry skirt)
  4. mahang_pioneer.glb     (~7.5 m tall, forked pioneer stems, broad tropical canopy)
  5. karamunting_semak.glb  (~1.6 m tall, multi-stem wild bush w/ tiny violet flowers)
  6. pakis_hutan.glb        (~0.85 m tall, arched rainforest fern rosette)
  7. rumput_rawa_semak.glb  (~0.65 m tall, wild swamp grass / alang-alang clump)
  8. fallen_meranti_log.glb (~4.5 m long x 0.48 m dia, mossy decaying rainforest log)

Usage:
  blender --background --python tools/build_kalbar_flora_kit.py
"""

from __future__ import annotations

import math
import random
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

REPO_ROOT = Path(__file__).resolve().parent.parent
TEX_DIR = REPO_ROOT / "assets" / "textures" / "kalbar"
OUT_DIR = REPO_ROOT / "assets" / "exports" / "glb" / "flora"
QA_DIR = REPO_ROOT / "assets" / "qa"


def load_image_cached(filename: str, colorspace: str) -> bpy.types.Image:
    path = str((TEX_DIR / filename).resolve())
    for img in bpy.data.images:
        if img.filepath == path:
            return img
    img = bpy.data.images.load(path)
    img.colorspace_settings.name = colorspace
    return img


def make_pbr_bark_mat(name: str, tex_prefix: str, roughness_mul: float = 1.0) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 0.0
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    alb = nt.nodes.new("ShaderNodeTexImage")
    alb.image = load_image_cached(f"{tex_prefix}_albedo.png", "sRGB")
    nt.links.new(alb.outputs["Color"], bsdf.inputs["Base Color"])

    orm = nt.nodes.new("ShaderNodeTexImage")
    orm.image = load_image_cached(f"{tex_prefix}_orm.png", "Non-Color")
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(orm.outputs["Color"], sep.inputs["Color"])
    if abs(roughness_mul - 1.0) > 1e-3:
        mnode = nt.nodes.new("ShaderNodeMath")
        mnode.operation = "MULTIPLY"
        mnode.inputs[1].default_value = roughness_mul
        nt.links.new(sep.outputs["Green"], mnode.inputs[0])
        nt.links.new(mnode.outputs["Value"], bsdf.inputs["Roughness"])
    else:
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])

    nimg = nt.nodes.new("ShaderNodeTexImage")
    nimg.image = load_image_cached(f"{tex_prefix}_normal.png", "Non-Color")
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = 1.0
    nt.links.new(nimg.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def make_foliage_cutout_mat(name: str, tex_prefix: str, tint: tuple[float, float, float] | None = None) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = False
    if hasattr(mat, "blend_method"):
        mat.blend_method = "CLIP"
    if hasattr(mat, "alpha_threshold"):
        mat.alpha_threshold = 0.42
    if hasattr(mat, "shadow_method"):
        mat.shadow_method = "CLIP"

    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Specular IOR Level"].default_value = 0.35
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    alb = nt.nodes.new("ShaderNodeTexImage")
    alb.image = load_image_cached(f"{tex_prefix}_albedo.png", "sRGB")
    alb.extension = "CLIP"
    if tint is not None:
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        mix.inputs["B"].default_value = (tint[0], tint[1], tint[2], 1.0)
        nt.links.new(alb.outputs["Color"], mix.inputs["A"])
        nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    else:
        nt.links.new(alb.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(alb.outputs["Alpha"], bsdf.inputs["Alpha"])

    orm = nt.nodes.new("ShaderNodeTexImage")
    orm.image = load_image_cached(f"{tex_prefix}_orm.png", "Non-Color")
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])

    nimg = nt.nodes.new("ShaderNodeTexImage")
    nimg.image = load_image_cached(f"{tex_prefix}_normal.png", "Non-Color")
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = 0.75
    nt.links.new(nimg.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def add_tube(
    bm: bmesh.types.BMesh,
    uv_layer,
    points: list[Vector],
    radii: list[float],
    sides: int = 8,
    mat_index: int = 0,
    uv_v_scale: float = 0.5,
    flute_amp: float = 0.0,
    flute_count: int = 5,
    cap_end: bool = True,
) -> None:
    rings = []
    acc_len = 0.0
    for i, (pt, rad) in enumerate(zip(points, radii)):
        if i > 0:
            acc_len += (pt - points[i - 1]).length
        if i == 0:
            tangent = (points[1] - points[0]).normalized()
        elif i == len(points) - 1:
            tangent = (points[-1] - points[-2]).normalized()
        else:
            tangent = (points[i + 1] - points[i - 1]).normalized()
        up = Vector((0, 0, 1)) if abs(tangent.z) < 0.92 else Vector((1, 0, 0))
        side_x = tangent.cross(up).normalized()
        side_y = tangent.cross(side_x).normalized()

        # Fluted buttress roots near base
        flute_w = flute_amp * max(0.0, 1.0 - i / max(len(points) * 0.35, 1.0))
        ring_verts = []
        for s in range(sides):
            ang = (s / sides) * 2.0 * math.pi
            r_mod = rad * (1.0 + flute_w * math.pow(max(0.0, math.cos(ang * flute_count)), 2.0))
            pos = pt + (side_x * math.cos(ang) + side_y * math.sin(ang)) * r_mod
            ring_verts.append((bm.verts.new(pos), s / sides, acc_len * uv_v_scale))
        rings.append(ring_verts)

    for i in range(len(rings) - 1):
        r0 = rings[i]
        r1 = rings[i + 1]
        for s in range(sides):
            sn = (s + 1) % sides
            v00, u00, v0 = r0[s]
            v01, u01, _ = r0[sn]
            v11, u11, v1 = r1[sn]
            v10, u10, _ = r1[s]
            try:
                f = bm.faces.new((v00, v01, v11, v10))
                f.material_index = mat_index
                f.smooth = True
                f.loops[0][uv_layer].uv = (u00, v0)
                f.loops[1][uv_layer].uv = (1.0 if sn == 0 else u01, v0)
                f.loops[2][uv_layer].uv = (1.0 if sn == 0 else u11, v1)
                f.loops[3][uv_layer].uv = (u10, v1)
            except ValueError:
                pass

    if cap_end and len(rings[-1]) >= 3:
        top_verts = [rv[0] for rv in rings[-1]]
        try:
            f = bm.faces.new(top_verts)
            f.material_index = mat_index
            f.smooth = True
        except ValueError:
            pass


def add_curved_card(
    bm: bmesh.types.BMesh,
    uv_layer,
    origin: Vector,
    rot_euler: Euler,
    width: float,
    length: float,
    arch_drop: float = 0.22,
    v_fold: float = 0.10,
    segs: int = 4,
    mat_index: int = 1,
) -> None:
    """Curved V-folded foliage card originating at local (0,0,0) and growing along +Y."""
    rot_m = rot_euler.to_matrix().to_4x4()
    grid = []
    for s in range(segs + 1):
        t = s / segs
        y = t * length
        z_arch = math.sin(t * math.pi * 0.78) * (length * 0.18) - (t ** 2.1) * arch_drop * length
        row = []
        for u_idx, x_frac in enumerate((-0.5, 0.0, 0.5)):
            x = x_frac * width
            z = z_arch - abs(x_frac) * width * v_fold
            p_world = origin + (rot_m @ Vector((x, y, z)))
            row.append((bm.verts.new(p_world), u_idx * 0.5, t))
        grid.append(row)

    for s in range(segs):
        for c in range(2):
            v00, u00, tv0 = grid[s][c]
            v01, u01, _ = grid[s][c + 1]
            v11, u11, tv1 = grid[s + 1][c + 1]
            v10, u10, _ = grid[s + 1][c]
            try:
                f = bm.faces.new((v00, v01, v11, v10))
                f.material_index = mat_index
                f.smooth = True
                f.loops[0][uv_layer].uv = (u00, tv0)
                f.loops[1][uv_layer].uv = (u01, tv0)
                f.loops[2][uv_layer].uv = (u11, tv1)
                f.loops[3][uv_layer].uv = (u10, tv1)
            except ValueError:
                pass


def add_leaf_cluster(
    bm: bmesh.types.BMesh,
    uv_layer,
    center: Vector,
    rng: random.Random,
    cards: int,
    card_w: float,
    card_l: float,
    spread: float = 0.65,
    mat_index: int = 1,
) -> None:
    for _ in range(cards):
        yaw = rng.uniform(0.0, math.tau)
        pitch = rng.uniform(-0.38, 0.62)
        roll = rng.uniform(-0.55, 0.55)
        offset = Vector((
            rng.uniform(-spread, spread),
            rng.uniform(-spread, spread),
            rng.uniform(-spread * 0.4, spread * 0.55),
        ))
        w = card_w * rng.uniform(0.82, 1.22)
        l = card_l * rng.uniform(0.82, 1.20)
        add_curved_card(
            bm, uv_layer, center + offset,
            Euler((pitch, roll, yaw), "XYZ"),
            width=w, length=l, arch_drop=rng.uniform(0.18, 0.36), v_fold=0.14, segs=3, mat_index=mat_index,
        )


def finalize_and_export(name: str, bm: bmesh.types.BMesh, mats: list[bpy.types.Material]) -> Path:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    # Bake wind physics vertex weights: R=trunk/stem bend (0 at roots), G=leaf flutter, B=AO, A=1
    color_layer = bm.loops.layers.color.get("Color") or bm.loops.layers.color.new("Color")
    zs = [v.co.z for v in bm.verts]
    z_max = max(max(zs), 0.5) if zs else 1.0
    is_log = name == "fallen_meranti_log"
    is_herb = name in ("pakis_hutan", "rumput_rawa_semak")
    for f in bm.faces:
        mat_name = mats[f.material_index].name if f.material_index < len(mats) else ""
        is_leaf = any(k in mat_name for k in ("Leaf", "Frond", "Fern", "LogFern"))
        for loop in f.loops:
            z = max(0.0, loop.vert.co.z)
            h_norm = min(1.0, z / z_max)
            bend = 0.0 if is_log else math.pow(h_norm, 1.55)
            if is_log and is_leaf:
                flutter = 0.65
                bend = 0.35
            elif is_leaf:
                uv_t = 0.5
                if bm.loops.layers.uv:
                    uv_layer = bm.loops.layers.uv.active
                    if uv_layer:
                        uv_t = max(0.0, min(1.0, loop[uv_layer].uv.y))
                flutter = (0.30 + 0.70 * uv_t) if is_herb else (0.40 + 0.60 * uv_t)
            else:
                flutter = 0.0
            ao = 0.42 + 0.58 * h_norm
            loop[color_layer] = (bend, flutter, ao, 1.0)

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    # Explicitly promote baked wind vertex color attribute so glTF 2.0 emits COLOR_0
    if len(mesh.color_attributes) > 0:
        mesh.color_attributes.active_color_index = 0
        mesh.color_attributes.render_color_index = 0
        mesh.color_attributes.active_index = 0

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    for m in mats:
        obj.data.materials.append(m)

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_glb = OUT_DIR / f"{name}.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(out_glb),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_normals=True,
        export_tangents=True,
        export_texcoords=True,
        export_colors=True,
        export_materials="EXPORT",
    )
    return out_glb


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0


def build_meranti_shorea() -> Path:
    reset_scene()
    rng = random.Random(1001)
    bark = make_pbr_bark_mat("BarkMeranti", "bark_meranti")
    leaf = make_foliage_cutout_mat("LeafMeranti", "foliage_canopy", tint=(0.88, 0.96, 0.84))
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # Tall emergent Shorea trunk (~19.5 m) with fluted buttress roots
    pts = []
    rads = []
    segs = 11
    for i in range(segs + 1):
        t = i / segs
        z = -0.15 + t * 14.8
        sx = math.sin(t * 2.4) * 0.28
        sy = math.cos(t * 1.9) * 0.22 - 0.22
        pts.append(Vector((sx, sy, z)))
        base_flare = 0.26 * math.pow(max(0.0, 1.0 - t * 3.8), 2.0)
        rads.append(0.35 * (1.0 - 0.56 * t) + base_flare)
    add_tube(bm, uv, pts, rads, sides=10, mat_index=0, uv_v_scale=0.35, flute_amp=0.68, flute_count=5)

    # 7 primary radiating limbs + secondary twigs + dense rainforest canopy clusters
    for b_idx in range(7):
        t_start = 0.60 + (b_idx / 7.0) * 0.36
        idx = min(len(pts) - 2, int(t_start * (len(pts) - 1)))
        base_p = pts[idx]
        yaw = b_idx * 2.399 + rng.uniform(-0.22, 0.22)  # golden angle phyllotaxis
        elev = rng.uniform(0.38, 0.72) if b_idx < 5 else rng.uniform(0.85, 1.15)
        length = rng.uniform(4.2, 6.2) if b_idx < 5 else rng.uniform(3.2, 4.4)
        b_dir = Vector((math.cos(yaw) * math.cos(elev), math.sin(yaw) * math.cos(elev), math.sin(elev)))
        b_pts = [
            base_p,
            base_p + b_dir * (length * 0.48) + Vector((0, 0, 0.45)),
            base_p + b_dir * length + Vector((0, 0, rng.uniform(-0.15, 0.55))),
        ]
        b_rads = [rads[idx] * 0.62, rads[idx] * 0.36, 0.07]
        add_tube(bm, uv, b_pts, b_rads, sides=6, mat_index=0, uv_v_scale=0.5)
        add_leaf_cluster(bm, uv, b_pts[-1], rng, cards=28, card_w=2.45, card_l=2.95, spread=1.85, mat_index=1)
        # Mid-branch sub-twig
        sub_yaw = yaw + rng.choice([-0.65, 0.65])
        sub_p = b_pts[1] + Vector((math.cos(sub_yaw) * 2.5, math.sin(sub_yaw) * 2.5, rng.uniform(0.6, 1.4)))
        add_tube(bm, uv, [b_pts[1], sub_p], [0.10, 0.04], sides=5, mat_index=0)
        add_leaf_cluster(bm, uv, sub_p, rng, cards=24, card_w=2.15, card_l=2.60, spread=1.55, mat_index=1)

    # Dense crown apex dome covering trunk top cleanly
    add_leaf_cluster(bm, uv, pts[-1] + Vector((0, 0, 1.2)), rng, cards=32, card_w=2.4, card_l=2.8, spread=2.1, mat_index=1)
    add_leaf_cluster(bm, uv, pts[-1] + Vector((0, 0, 3.2)), rng, cards=38, card_w=2.6, card_l=3.0, spread=2.6, mat_index=1)
    return finalize_and_export("meranti_shorea", bm, [bark, leaf])


def build_pulai_ramin() -> Path:
    reset_scene()
    rng = random.Random(1002)
    bark = make_pbr_bark_mat("BarkPulai", "bark_pulai")
    leaf = make_foliage_cutout_mat("LeafPulai", "foliage_canopy", tint=(1.02, 1.08, 0.88))
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # Straight Pulai trunk (~14.5 m) with classic tiered pagoda whorls
    pts = [Vector((math.sin(i * 0.4) * 0.08, math.cos(i * 0.35) * 0.08, -0.15 + i * 1.48)) for i in range(10)]
    rads = [0.30 * (1.0 - 0.58 * (i / 9.0)) + (0.09 if i == 0 else 0.0) for i in range(10)]
    add_tube(bm, uv, pts, rads, sides=9, mat_index=0, uv_v_scale=0.45, flute_amp=0.28, flute_count=4)

    tiers = [(0.54, 5, 4.6, 0.14), (0.74, 5, 3.8, 0.24), (0.91, 4, 2.6, 0.38)]
    for t_h, count, reach, slope in tiers:
        idx = int(t_h * (len(pts) - 1))
        base = pts[idx]
        for k in range(count):
            yaw = (k / count) * math.tau + t_h * 4.2 + rng.uniform(-0.18, 0.18)
            r = reach * rng.uniform(0.85, 1.15)
            p1 = base + Vector((math.cos(yaw) * r * 0.55, math.sin(yaw) * r * 0.55, r * slope * 0.4))
            p2 = base + Vector((math.cos(yaw) * r, math.sin(yaw) * r, r * slope + rng.uniform(0.1, 0.45)))
            add_tube(bm, uv, [base, p1, p2], [0.13, 0.08, 0.04], sides=5, mat_index=0)
            add_leaf_cluster(bm, uv, p2, rng, cards=24, card_w=1.95, card_l=2.40, spread=1.45, mat_index=1)
            add_leaf_cluster(bm, uv, p1, rng, cards=12, card_w=1.65, card_l=1.95, spread=1.0, mat_index=1)
    add_leaf_cluster(bm, uv, pts[-1] + Vector((0, 0, 1.3)), rng, cards=28, card_w=2.0, card_l=2.4, spread=1.7, mat_index=1)
    return finalize_and_export("pulai_ramin", bm, [bark, leaf])


def build_nibung_palm() -> Path:
    reset_scene()
    rng = random.Random(1003)
    bark = make_pbr_bark_mat("BarkPalm", "bark_palm")
    frond = make_foliage_cutout_mat("FrondNibung", "foliage_palm_frond")
    dry_frond = make_foliage_cutout_mat("FrondNibungDry", "foliage_palm_frond", tint=(0.76, 0.62, 0.36))
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # Graceful curved palm stem (~8.2 m)
    lean = 0.85
    pts = []
    rads = []
    for i in range(12):
        t = i / 11.0
        pts.append(Vector((math.pow(t, 1.6) * lean, math.sin(t * math.pi) * 0.16, -0.15 + t * 8.15)))
        rads.append(0.15 * (1.0 - 0.34 * t))
    add_tube(bm, uv, pts, rads, sides=8, mat_index=0, uv_v_scale=0.65)
    crown = pts[-1]

    # Living crown of 14 arching pinnate fronds in 2 tiers
    for i in range(14):
        yaw = (i / 14.0) * math.tau + rng.uniform(-0.14, 0.14)
        tier = i % 2
        pitch = rng.uniform(0.32, 0.62) if tier == 0 else rng.uniform(-0.18, 0.16)
        roll = rng.uniform(-0.18, 0.18)
        f_len = rng.uniform(2.55, 3.25)
        add_curved_card(
            bm, uv, crown + Vector((0, 0, 0.12 if tier == 0 else -0.04)),
            Euler((pitch, roll, yaw), "XYZ"),
            width=1.08, length=f_len, arch_drop=0.46 if tier == 0 else 0.58, v_fold=0.18, segs=6, mat_index=1,
        )
    # 5 drooping dry fronds skirt under crown
    for i in range(5):
        yaw = (i / 5.0) * math.tau + 0.3
        add_curved_card(
            bm, uv, crown + Vector((0, 0, -0.22)),
            Euler((-0.78, 0.0, yaw), "XYZ"),
            width=0.92, length=2.15, arch_drop=0.52, v_fold=0.2, segs=5, mat_index=2,
        )
    return finalize_and_export("nibung_palm", bm, [bark, frond, dry_frond])


def build_mahang_pioneer() -> Path:
    reset_scene()
    rng = random.Random(1004)
    bark = make_pbr_bark_mat("BarkMahang", "bark_pulai", roughness_mul=1.05)
    leaf = make_foliage_cutout_mat("LeafMahang", "foliage_mahang")
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # Slender forked secondary forest pioneer (~7.2 m)
    pts = [Vector((0.0, 0.0, -0.10)), Vector((0.08, 0.04, 1.8)), Vector((-0.06, 0.12, 3.6))]
    rads = [0.16, 0.13, 0.10]
    add_tube(bm, uv, pts, rads, sides=7, mat_index=0)
    fork = pts[-1]
    for i in range(5):
        yaw = (i / 5.0) * math.tau + rng.uniform(-0.25, 0.25)
        reach = rng.uniform(1.8, 2.7)
        dz = rng.uniform(2.1, 3.2)
        mid = fork + Vector((math.cos(yaw) * reach * 0.55, math.sin(yaw) * reach * 0.55, dz * 0.55))
        tip = fork + Vector((math.cos(yaw) * reach, math.sin(yaw) * reach, dz))
        add_tube(bm, uv, [fork, mid, tip], [0.085, 0.055, 0.03], sides=5, mat_index=0)
        add_leaf_cluster(bm, uv, tip, rng, cards=22, card_w=1.65, card_l=1.95, spread=1.15, mat_index=1)
        add_leaf_cluster(bm, uv, mid, rng, cards=11, card_w=1.35, card_l=1.55, spread=0.80, mat_index=1)
    return finalize_and_export("mahang_pioneer", bm, [bark, leaf])


def build_karamunting_semak() -> Path:
    reset_scene()
    rng = random.Random(1005)
    bark = make_pbr_bark_mat("BarkSemak", "bark_meranti")
    leaf = make_foliage_cutout_mat("LeafKaramunting", "foliage_karamunting")
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # Multi-stem woody tropical shrub (~1.6 m tall, ~2.3 m wide) with Melastoma blossoms
    for s in range(9):
        yaw = (s / 9.0) * math.tau + rng.uniform(-0.25, 0.25)
        r_out = rng.uniform(0.35, 0.80)
        h = rng.uniform(0.95, 1.55)
        p0 = Vector((math.cos(yaw) * 0.05, math.sin(yaw) * 0.05, -0.05))
        p1 = Vector((math.cos(yaw) * r_out * 0.55, math.sin(yaw) * r_out * 0.55, h * 0.52))
        p2 = Vector((math.cos(yaw) * r_out, math.sin(yaw) * r_out, h))
        add_tube(bm, uv, [p0, p1, p2], [0.032, 0.020, 0.012], sides=5, mat_index=0)
        add_leaf_cluster(bm, uv, p2, rng, cards=13, card_w=0.82, card_l=0.95, spread=0.45, mat_index=1)
        add_leaf_cluster(bm, uv, p1, rng, cards=9, card_w=0.72, card_l=0.84, spread=0.36, mat_index=1)
    add_leaf_cluster(bm, uv, Vector((0, 0, 1.15)), rng, cards=14, card_w=0.86, card_l=1.0, spread=0.52, mat_index=1)
    return finalize_and_export("karamunting_semak", bm, [bark, leaf])


def build_pakis_hutan() -> Path:
    reset_scene()
    rng = random.Random(1006)
    fern = make_foliage_cutout_mat("LeafPakis", "foliage_fern")
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # Radiating arched rainforest fern rosette (~0.85 m tall, ~1.5 m wide)
    for i in range(13):
        yaw = (i / 13.0) * math.tau + rng.uniform(-0.18, 0.18)
        inner = i % 3 == 0
        pitch = rng.uniform(0.72, 1.02) if inner else rng.uniform(0.28, 0.58)
        add_curved_card(
            bm, uv, Vector((rng.uniform(-0.04, 0.04), rng.uniform(-0.04, 0.04), 0.02)),
            Euler((pitch, rng.uniform(-0.15, 0.15), yaw), "XYZ"),
            width=0.44 if inner else 0.52,
            length=rng.uniform(0.78, 1.12),
            arch_drop=0.48 if inner else 0.62, v_fold=0.14, segs=5, mat_index=0,
        )
    return finalize_and_export("pakis_hutan", bm, [fern])


def build_rumput_rawa_semak() -> Path:
    reset_scene()
    rng = random.Random(1007)
    grass = make_foliage_cutout_mat("LeafRumput", "foliage_swamp_grass")
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # Crossed + radial wild swamp sedge / alang-alang clump (~0.68 m tall)
    for i in range(7):
        yaw = (i / 7.0) * math.pi + rng.uniform(-0.18, 0.18)
        off = Vector((rng.uniform(-0.18, 0.18), rng.uniform(-0.18, 0.18), -0.02))
        add_curved_card(
            bm, uv, off,
            Euler((rng.uniform(1.18, 1.48), rng.uniform(-0.16, 0.16), yaw), "XYZ"),
            width=rng.uniform(0.68, 0.96),
            length=rng.uniform(0.55, 0.85),
            arch_drop=0.22, v_fold=0.08, segs=3, mat_index=0,
        )
    return finalize_and_export("rumput_rawa_semak", bm, [grass])


def build_fallen_meranti_log() -> Path:
    reset_scene()
    rng = random.Random(1008)
    bark = make_pbr_bark_mat("BarkMossyLog", "bark_mossy_log")
    fern = make_foliage_cutout_mat("LogFern", "foliage_fern")
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # Horizontal decaying log (4.5 m long, ~0.48 m dia) resting cleanly on Z = 0
    pts = []
    rads = []
    for i in range(10):
        t = i / 9.0
        x = -2.25 + t * 4.5
        y = math.sin(t * 2.2) * 0.12
        r = 0.24 * (1.0 - 0.18 * t) + rng.uniform(-0.015, 0.015)
        pts.append(Vector((x, y, r * 0.86)))
        rads.append(r)
    add_tube(bm, uv, pts, rads, sides=12, mat_index=0, uv_v_scale=0.55, flute_amp=0.14, flute_count=4)
    # Two small mossy branch stubs
    add_tube(bm, uv, [pts[3], pts[3] + Vector((0.35, 0.28, 0.42))], [0.09, 0.05], sides=6, mat_index=0)
    add_tube(bm, uv, [pts[6], pts[6] + Vector((-0.25, -0.32, 0.34))], [0.08, 0.04], sides=6, mat_index=0)
    # Small epiphytic fern fronds sprouting from damp mossy log
    for p_stub in (pts[2], pts[5], pts[7]):
        for k in range(3):
            add_curved_card(
                bm, uv, p_stub + Vector((0, 0, 0.19)),
                Euler((rng.uniform(0.55, 0.95), 0.0, rng.uniform(0, math.tau)), "XYZ"),
                width=0.22, length=rng.uniform(0.38, 0.56), arch_drop=0.45, segs=4, mat_index=1,
            )
    return finalize_and_export("fallen_meranti_log", bm, [bark, fern])


def render_flora_showcase(glb_paths: list[Path]) -> None:
    reset_scene()
    scene = bpy.context.scene
    QA_DIR.mkdir(parents=True, exist_ok=True)

    # Neutral slightly damp soil display strip
    bpy.ops.mesh.primitive_plane_add(size=120.0, location=(0.0, 0.0, 0.0))
    floor = bpy.context.active_object
    fmat = bpy.data.materials.new("ShowcaseSoil")
    fmat.use_nodes = True
    fbsdf = fmat.node_tree.nodes.get("Principled BSDF")
    fbsdf.inputs["Base Color"].default_value = (0.20, 0.17, 0.13, 1.0)
    fbsdf.inputs["Roughness"].default_value = 0.88
    floor.data.materials.append(fmat)

    # Place all 8 species in a clean spaced lineup (left tall -> right small)
    x_positions = [-21.0, -10.5, -2.5, 4.2, 9.2, 12.2, 14.8, 19.5]
    for glb, x_pos in zip(glb_paths, x_positions):
        before = set(scene.objects)
        bpy.ops.import_scene.gltf(filepath=str(glb))
        imported = [o for o in scene.objects if o not in before]
        for o in imported:
            if o.parent is None:
                o.location.x += x_pos

    # 1.75 m human scale reference silhouette (eye height 1.62 m)
    bpy.ops.mesh.primitive_cylinder_add(radius=0.22, depth=1.75, location=(7.0, 0.0, 0.875))
    human = bpy.context.active_object
    human.name = "HumanScale_1_75m"
    hmat = bpy.data.materials.new("ScaleRefMat")
    hmat.use_nodes = True
    hbsdf = hmat.node_tree.nodes.get("Principled BSDF")
    hbsdf.inputs["Base Color"].default_value = (0.85, 0.25, 0.15, 1.0)
    hbsdf.inputs["Roughness"].default_value = 0.55
    human.data.materials.append(hmat)

    # Physical Nishita equatorial daylight
    world = bpy.data.worlds.new("ShowcaseSky")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.28
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "NISHITA"
    sky.sun_disc = True
    sky.sun_elevation = math.radians(28.0)
    sky.sun_rotation = math.radians(130.0)
    sky.air_density = 1.2
    sky.dust_density = 1.2
    out_w = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out_w.inputs["Surface"])

    cam_data = bpy.data.cameras.new("ShowcaseCam")
    cam_data.lens = 35.0
    cam_obj = bpy.data.objects.new("ShowcaseCam", cam_data)
    scene.collection.objects.link(cam_obj)
    cam_obj.location = (0.0, -56.0, 10.5)
    cam_obj.rotation_euler = (Vector((0.0, 0.0, 8.0)) - cam_obj.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam_obj

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 28
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.use_denoising = False
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 640
    scene.render.filepath = str(QA_DIR / "kalbar_flora_showcase.png")
    try:
        scene.view_settings.view_transform = "AgX"
    except Exception:
        scene.view_settings.view_transform = "Filmic"
    bpy.ops.render.render(write_still=True)


def main() -> None:
    builders = [
        build_meranti_shorea,
        build_pulai_ramin,
        build_nibung_palm,
        build_mahang_pioneer,
        build_karamunting_semak,
        build_pakis_hutan,
        build_rumput_rawa_semak,
        build_fallen_meranti_log,
    ]
    glbs = []
    for fn in builders:
        path = fn()
        glbs.append(path)
        print(f"[EXPORT] {path.name} ({path.stat().st_size / 1024:.1f} KB)")
    render_flora_showcase(glbs)
    print("KALBAR_FLORA_KIT_OK")


if __name__ == "__main__":
    main()
