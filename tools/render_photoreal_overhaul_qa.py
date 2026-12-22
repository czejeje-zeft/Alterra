"""Alterra Graphics Overhaul — Wave 1: Render 4 Cinema-Grade Photogrammetry Proof Stills.

Uses 100% REAL CC0 Poly Haven photogrammetry models, 2K scanned PBR textures with
physical Cycles displacement, real 2K EXR HDRIs, bounded volumetric humid forest mist,
and physical foliage translucency (Principled + Translucent BSDF mixed BEFORE Transparent!).

Outputs 1920x1080 96-spp OpenImageDenoiser + AgX stills into `assets/qa/`:
  1. overhaul_w1_kalbar_rainforest_eyelevel.png
  2. overhaul_w1_dug_parit_hydrology.png
  3. overhaul_w1_avatar_rainforest_hero.png
  4. overhaul_w1_photogrammetry_tools_nursery.png

Usage:
  blender --background --python tools/render_photoreal_overhaul_qa.py
  (or pass scene name(s) after `--`: e.g. `-- rainforest parit`)
"""

from __future__ import annotations

import math
import random
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

REPO_ROOT = Path(__file__).resolve().parent.parent
CACHE = REPO_ROOT / "assets" / "photogrammetry_cache"
HDRI_DIR = CACHE / "hdri"
TEX_DIR = CACHE / "textures"
MOD_DIR = CACHE / "models"
AVATAR_GLB = REPO_ROOT / "assets" / "exports" / "glb" / "avatar" / "alterra_avatar_175cm.glb"
QA_DIR = REPO_ROOT / "assets" / "qa"


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.unit_settings.system = "METRIC"
    s.unit_settings.scale_length = 1.0


def configure_cycles(scene: bpy.types.Scene, out_path: Path, samples: int = 80, res_x: int = 1920, res_y: int = 1080, exposure: float = 0.0) -> None:
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.018
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 8
    scene.cycles.transparent_max_bounces = 16
    scene.cycles.volume_bounces = 1
    scene.cycles.caustics_reflective = False
    scene.cycles.caustics_refractive = False
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.filepath = str(out_path)
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = exposure
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass


def setup_hdri_world(scene: bpy.types.Scene, hdri_name: str, strength: float = 1.25, rot_z_deg: float = 0.0) -> None:
    w = bpy.data.worlds.new(f"World_{hdri_name}")
    scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = strength
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(str((HDRI_DIR / f"{hdri_name}_2k.exr").resolve()))
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(rot_z_deg))
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], env.inputs["Vector"])
    nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def add_sun_key(scene: bpy.types.Scene, rot_deg: tuple[float, float, float], energy: float = 4.2, color=(1.0, 0.94, 0.84), angle_deg: float = 1.8) -> None:
    ld = bpy.data.lights.new("EquatorialSun", type="SUN")
    ld.energy = energy
    ld.color = color
    ld.angle = math.radians(angle_deg)
    lo = bpy.data.objects.new("EquatorialSun", ld)
    scene.collection.objects.link(lo)
    lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)


def add_bounded_mist(scene: bpy.types.Scene, size_xyz=(95.0, 95.0, 26.0), center=(0.0, 28.0, 10.0), density: float = 0.010, anisotropy: float = 0.62, tint=(0.82, 0.90, 0.86)) -> None:
    """Bounded Principled Volume box so infinite EXR HDRI light enters cleanly!"""
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=center)
    v = bpy.context.active_object
    v.name = "ForestMistVolume"
    v.scale = size_xyz
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    mat = bpy.data.materials.new("HumidMist")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    pv = nt.nodes.new("ShaderNodeVolumePrincipled")
    pv.inputs["Color"].default_value = (*tint, 1.0)
    pv.inputs["Density"].default_value = density
    pv.inputs["Anisotropy"].default_value = anisotropy
    nt.links.new(pv.outputs["Volume"], out.inputs["Volume"])
    v.data.materials.append(mat)
    v.visible_shadow = False


def make_camera(scene: bpy.types.Scene, loc, target, lens_mm: float = 35.0, fstop: float = 4.0) -> bpy.types.Object:
    cd = bpy.data.cameras.new("Cam")
    cd.lens = lens_mm
    cd.dof.use_dof = True
    cd.dof.focus_distance = (Vector(target) - Vector(loc)).length
    cd.dof.aperture_fstop = fstop
    co = bpy.data.objects.new("Cam", cd)
    scene.collection.objects.link(co)
    co.location = Vector(loc)
    co.rotation_euler = (Vector(target) - co.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = co
    return co


def load_tex_mat(name: str, tex_id: str, uv_scale: float = 1.0, wet_tint: float = 1.0, rough_scale: float = 1.0, normal_strength: float = 1.25) -> bpy.types.Material:
    d = TEX_DIR / tex_id
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (uv_scale, uv_scale, 1.0)
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])

    def img(fn: str, cs: str):
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(str((d / fn).resolve()))
        n.image.colorspace_settings.name = cs
        nt.links.new(mp.outputs["Vector"], n.inputs["Vector"])
        return n

    diff = img("diffuse.jpg", "sRGB")
    if abs(wet_tint - 1.0) > 0.01:
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.inputs["Value"].default_value = wet_tint
        nt.links.new(diff.outputs["Color"], hsv.inputs["Color"])
        nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        nt.links.new(diff.outputs["Color"], bsdf.inputs["Base Color"])

    if (d / "arm.jpg").exists():
        arm = img("arm.jpg", "Non-Color")
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(arm.outputs["Color"], sep.inputs["Color"])
        if abs(rough_scale - 1.0) > 0.01:
            mul = nt.nodes.new("ShaderNodeMath")
            mul.operation = "MULTIPLY"
            mul.use_clamp = True
            mul.inputs[1].default_value = rough_scale
            nt.links.new(sep.outputs["Green"], mul.inputs[0])
            nt.links.new(mul.outputs["Value"], bsdf.inputs["Roughness"])
        else:
            nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    if (d / "normal.jpg").exists():
        nrm = img("normal.jpg", "Non-Color")
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = normal_strength
        nt.links.new(nrm.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def upgrade_foliage_translucency(materials: set[bpy.types.Material], weight: float = 0.30) -> None:
    """Mix Principled + Translucent BSDF on botanical leaf materials (strictly preserving Alpha!)."""
    leaf_kws = ("leaf", "leaves", "fern", "foliage", "grass", "plant", "anthurium", "calathea", "shrub", "twig", "petal", "needle")
    for mat in materials:
        if not mat.use_nodes:
            continue
        lname = mat.name.lower()
        nt = mat.node_tree
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
        if not bsdf or not out:
            continue
        if not any(k in lname for k in leaf_kws) and not bsdf.inputs["Alpha"].is_linked:
            continue
        if not bsdf.inputs["Base Color"].is_linked:
            continue
        if any(n.type == "BSDF_TRANSLUCENT" for n in nt.nodes):
            continue
        color_sock = bsdf.inputs["Base Color"].links[0].from_socket
        alpha_sock = bsdf.inputs["Alpha"].links[0].from_socket if bsdf.inputs["Alpha"].is_linked else None

        trans = nt.nodes.new("ShaderNodeBsdfTranslucent")
        nt.links.new(color_sock, trans.inputs["Color"])

        mix_lit = nt.nodes.new("ShaderNodeMixShader")
        mix_lit.inputs["Fac"].default_value = weight
        nt.links.new(bsdf.outputs["BSDF"], mix_lit.inputs[1])
        nt.links.new(trans.outputs["BSDF"], mix_lit.inputs[2])

        if alpha_sock is not None:
            bsdf.inputs["Alpha"].default_value = 1.0
            for lk in list(bsdf.inputs["Alpha"].links):
                nt.links.remove(lk)
            trp = nt.nodes.new("ShaderNodeBsdfTransparent")
            mix_alpha = nt.nodes.new("ShaderNodeMixShader")
            nt.links.new(alpha_sock, mix_alpha.inputs["Fac"])
            nt.links.new(trp.outputs["BSDF"], mix_alpha.inputs[1])
            nt.links.new(mix_lit.outputs["Shader"], mix_alpha.inputs[2])
            nt.links.new(mix_alpha.outputs["Shader"], out.inputs["Surface"])
        else:
            nt.links.new(mix_lit.outputs["Shader"], out.inputs["Surface"])


_PROTOTYPES: dict[str, list[bpy.types.Object]] = {}


def load_prototype(scene: bpy.types.Scene, model_id: str, target_dim: float, dim_mode: str = "height") -> list[bpy.types.Object]:
    """Load real Poly Haven model once, normalize scale/grounding to origin, hide template."""
    d = MOD_DIR / model_id
    gp = sorted(d.glob("*.gltf"))[0]
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(gp))
    new_objs = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in new_objs if o.type == "MESH"]

    root = bpy.data.objects.new(f"PROTO_{model_id}", None)
    scene.collection.objects.link(root)
    for o in new_objs:
        if o.parent is None:
            o.parent = root
    bpy.context.view_layer.update()

    mn = Vector((1e9, 1e9, 1e9))
    mx = Vector((-1e9, -1e9, -1e9))
    for o in meshes:
        mw = o.matrix_world
        for c in o.bound_box:
            wc = mw @ Vector(c)
            mn.x = min(mn.x, wc.x); mn.y = min(mn.y, wc.y); mn.z = min(mn.z, wc.z)
            mx.x = max(mx.x, wc.x); mx.y = max(mx.y, wc.y); mx.z = max(mx.z, wc.z)
    ext = mx - mn
    cur = max(ext.z if dim_mode == "height" else max(ext.x, ext.y, ext.z), 1e-4)
    sc = target_dim / cur
    root.scale = (sc, sc, sc)
    bpy.context.view_layer.update()

    mn = Vector((1e9, 1e9, 1e9))
    mx = Vector((-1e9, -1e9, -1e9))
    for o in meshes:
        mw = o.matrix_world
        for c in o.bound_box:
            wc = mw @ Vector(c)
            mn.x = min(mn.x, wc.x); mn.y = min(mn.y, wc.y); mn.z = min(mn.z, wc.z)
            mx.x = max(mx.x, wc.x); mx.y = max(mx.y, wc.y); mx.z = max(mx.z, wc.z)
    root.location = Vector((-(mn.x + mx.x) * 0.5, -(mn.y + mx.y) * 0.5, -mn.z))
    bpy.context.view_layer.update()

    # Upgrade leaf materials to translucent tropical foliage
    mats = {ms.material for o in meshes for ms in o.material_slots if ms.material}
    upgrade_foliage_translucency(mats, 0.30)

    # Bake local offsets relative to origin into child copy list
    baked_data = []
    for o in meshes:
        mw = o.matrix_world.copy()
        baked_data.append((o.data, mw))
    for o in new_objs:
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.objects.remove(root, do_unlink=True)
    return baked_data


def spawn_instance(scene: bpy.types.Scene, proto, loc, yaw_deg: float = 0.0, scale: float = 1.0, tilt_deg: tuple[float, float] = (0.0, 0.0)) -> bpy.types.Object:
    holder = bpy.data.objects.new("Inst", None)
    scene.collection.objects.link(holder)
    holder.location = Vector(loc)
    holder.rotation_euler = (math.radians(tilt_deg[0]), math.radians(tilt_deg[1]), math.radians(yaw_deg))
    holder.scale = (scale, scale, scale)
    for mesh_data, rel_mw in proto:
        o = bpy.data.objects.new("M", mesh_data)
        scene.collection.objects.link(o)
        o.parent = holder
        o.matrix_parent_inverse.identity()
        o.matrix_local = rel_mw
    return holder


def make_displaced_ground(scene: bpy.types.Scene, size_xy=(70.0, 70.0), center=(0.0, 22.0, 0.0), segs: int = 160, tex_id: str = "brown_mud_leaves_01", uv_scale: float = 16.0, disp_strength: float = 0.085) -> bpy.types.Object:
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=segs, y_segments=segs, size=0.5)
    uv = bm.loops.layers.uv.new("UVMap")
    for v in bm.verts:
        wx = v.co.x * size_xy[0] + center[0]
        wy = v.co.y * size_xy[1] + center[1]
        # Subtle organic Kalbar peat mound undulations
        wz = center[2] + 0.14 * math.sin(wx * 0.18) * math.cos(wy * 0.15) + 0.07 * math.sin(wx * 0.42 + wy * 0.35)
        v.co = Vector((wx, wy, wz))
    for f in bm.faces:
        f.smooth = True
        for lp in f.loops:
            lp[uv].uv = ((lp.vert.co.x - center[0]) / size_xy[0] * uv_scale, (lp.vert.co.y - center[1]) / size_xy[1] * uv_scale)
    me = bpy.data.meshes.new("ForestGround")
    bm.to_mesh(me)
    bm.free()
    g = bpy.data.objects.new("ForestGround", me)
    scene.collection.objects.link(g)
    g.data.materials.append(load_tex_mat("GroundPeatMat", tex_id, uv_scale=1.0, wet_tint=0.86, rough_scale=0.92, normal_strength=1.45))

    disp_path = TEX_DIR / tex_id / "displacement.jpg"
    if disp_path.exists():
        tex = bpy.data.textures.new("GroundDisp", type="IMAGE")
        tex.image = bpy.data.images.load(str(disp_path.resolve()))
        tex.image.colorspace_settings.name = "Non-Color"
        mod = g.modifiers.new("Displace", "DISPLACE")
        mod.texture = tex
        mod.texture_coords = "UV"
        mod.uv_layer = "UVMap"
        mod.strength = disp_strength
        mod.mid_level = 0.5
    return g


def ground_z(x: float, y: float) -> float:
    return 0.14 * math.sin(x * 0.18) * math.cos(y * 0.15) + 0.07 * math.sin(x * 0.42 + y * 0.35)


def render_rainforest() -> None:
    reset_scene()
    scene = bpy.context.scene
    rng = random.Random(491)
    setup_hdri_world(scene, "rainforest_trail", strength=1.55, rot_z_deg=35.0)
    add_sun_key(scene, (56.0, 12.0, -34.0), energy=4.8, color=(1.0, 0.92, 0.78), angle_deg=2.2)
    make_displaced_ground(scene, (76.0, 76.0), (0.0, 26.0, 0.0), 170, "brown_mud_leaves_01", 20.0, 0.09)
    add_bounded_mist(scene, (92.0, 92.0, 26.0), (0.0, 28.0, 11.0), density=0.0095, anisotropy=0.68)

    p_tree1 = load_prototype(scene, "island_tree_01", 17.5, "height")
    p_tree2 = load_prototype(scene, "island_tree_02", 14.5, "height")
    p_small = load_prototype(scene, "tree_small_02", 7.8, "height")
    p_fern = load_prototype(scene, "fern_02", 1.25, "max")
    p_anth = load_prototype(scene, "anthurium_botany_01", 1.05, "max")
    p_cal = load_prototype(scene, "calathea_orbifolia_01", 0.85, "max")
    p_shrub = load_prototype(scene, "shrub_01", 2.8, "max")
    p_grass = load_prototype(scene, "grass_medium_02", 0.68, "max")
    p_log = load_prototype(scene, "dead_tree_trunk_02", 4.6, "max")
    p_bark = load_prototype(scene, "bark_debris_01", 0.65, "max")
    p_rock = load_prototype(scene, "rock_moss_set_01", 0.95, "max")

    # Hero framing trees creating deep sunlit corridor
    hero_trees = [
        (p_tree1, -4.8, 10.5, 1.05), (p_tree2, 5.2, 11.2, 0.98),
        (p_tree2, -9.5, 16.5, 1.10), (p_tree1, 8.8, 17.5, 1.02),
        (p_tree1, -3.5, 22.0, 0.95), (p_tree2, 4.4, 24.5, 1.08),
        (p_small, -2.6, 8.2, 0.92), (p_small, 3.2, 7.6, 0.85),
    ]
    for proto, tx, ty, sc in hero_trees:
        spawn_instance(scene, proto, (tx, ty, ground_z(tx, ty) - 0.08), rng.uniform(0, 360), sc)
    # Dense background rainforest ring (zero empty sky horizon!)
    for _ in range(38):
        tx = rng.uniform(-24.0, 24.0)
        ty = rng.uniform(12.0, 44.0)
        if abs(tx) < 2.2 and ty < 18.0:
            continue
        proto = rng.choice([p_tree1, p_tree2, p_small, p_small])
        spawn_instance(scene, proto, (tx, ty, ground_z(tx, ty) - 0.1), rng.uniform(0, 360), rng.uniform(0.75, 1.25))

    # Fallen mossy log & roots in left-center foreground
    spawn_instance(scene, p_log, (-1.85, 6.4, ground_z(-1.85, 6.4) - 0.06), 24.0, 1.0)
    spawn_instance(scene, p_rock, (2.35, 5.6, ground_z(2.35, 5.6) - 0.05), 110.0, 0.92)
    for _ in range(28):
        bx = rng.uniform(-7.0, 7.0); by = rng.uniform(2.2, 16.0)
        spawn_instance(scene, p_bark, (bx, by, ground_z(bx, by) - 0.02), rng.uniform(0, 360), rng.uniform(0.65, 1.35))

    # Rich layered tropical understory (ferns, anthurium, calathea, shrubs, grasses)
    for _ in range(70):
        ux = rng.uniform(-11.0, 11.0); uy = rng.uniform(2.5, 22.0)
        if abs(ux) < 1.35 and uy < 6.5:
            continue
        pr = rng.choices([p_fern, p_grass, p_anth, p_cal, p_shrub], weights=[28, 28, 18, 18, 8])[0]
        spawn_instance(scene, pr, (ux, uy, ground_z(ux, uy) - 0.03), rng.uniform(0, 360), rng.uniform(0.78, 1.35))

    make_camera(scene, (0.25, -0.4, 1.62), (-0.15, 13.5, 1.95), lens_mm=32.0, fstop=4.5)
    configure_cycles(scene, QA_DIR / "overhaul_w1_kalbar_rainforest_eyelevel.png", samples=64, res_x=1920, res_y=1080, exposure=0.25)
    bpy.ops.render.render(write_still=True)
    print("[QA] Rendered overhaul_w1_kalbar_rainforest_eyelevel.png")


def render_parit() -> None:
    reset_scene()
    scene = bpy.context.scene
    rng = random.Random(492)
    setup_hdri_world(scene, "rainforest_trail", strength=1.50, rot_z_deg=65.0)
    add_sun_key(scene, (52.0, -10.0, -40.0), energy=4.6, color=(1.0, 0.93, 0.80), angle_deg=2.0)
    add_bounded_mist(scene, (86.0, 86.0, 24.0), (0.0, 24.0, 9.0), density=0.011, anisotropy=0.65)

    # Curving irregular player-dug Kalbar parit channel!
    bm = bmesh.new()
    segs_x, segs_y = 140, 170
    bmesh.ops.create_grid(bm, x_segments=segs_x, y_segments=segs_y, size=0.5)
    uv = bm.loops.layers.uv.new("UVMap")
    water_z = 0.0

    def parit_height(x: float, y: float) -> float:
        # Gentle S-curve bending into rainforest trees (no blank grey horizon!)
        center_x = 1.65 * math.sin(y * 0.085) + 0.35 * math.sin(y * 0.24)
        half_w = 2.15 + 0.28 * math.sin(y * 0.31)
        d = abs(x - center_x)
        t = max(0.0, min(1.0, (d - half_w * 0.42) / (half_w * 0.85)))
        bank = t * t * (3.0 - 2.0 * t)
        rough = 0.09 * math.sin(x * 1.1 + y * 0.7) + 0.045 * math.cos(x * 2.5 - y * 1.8)
        return -0.92 + bank * 1.88 + rough

    for v in bm.verts:
        wx = v.co.x * 46.0
        wy = v.co.y * 54.0 + 22.0
        v.co = Vector((wx, wy, parit_height(wx, wy)))
    for f in bm.faces:
        f.smooth = True
        for lp in f.loops:
            lp[uv].uv = (lp.vert.co.x * 0.36, lp.vert.co.y * 0.36)
    me = bpy.data.meshes.new("ParitBanks")
    bm.to_mesh(me)
    bm.free()
    banks = bpy.data.objects.new("ParitBanks", me)
    scene.collection.objects.link(banks)
    # Use real excavated_soil_wall texture blended with glossy wet capillary band near water_z
    mat_bank = load_tex_mat("ExcavatedPeatBank", "excavated_soil_wall", uv_scale=1.0, wet_tint=0.80, rough_scale=0.88, normal_strength=1.65)
    banks.data.materials.append(mat_bank)
    disp_path = TEX_DIR / "excavated_soil_wall" / "displacement.jpg"
    if disp_path.exists():
        tex = bpy.data.textures.new("BankDisp", type="IMAGE")
        tex.image = bpy.data.images.load(str(disp_path.resolve()))
        tex.image.colorspace_settings.name = "Non-Color"
        mod = banks.modifiers.new("Displace", "DISPLACE")
        mod.texture = tex
        mod.texture_coords = "UV"
        mod.uv_layer = "UVMap"
        mod.strength = 0.075
        mod.mid_level = 0.5

    # Physically-based Borneo tannin amber water reflecting real rainforest canopy
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=90, y_subdivisions=120, size=1.0, location=(0.0, 22.0, water_z))
    water = bpy.context.active_object
    water.scale = (14.0, 56.0, 1.0)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    for p in water.data.polygons:
        p.use_smooth = True
    mw = bpy.data.materials.new("BorneoTanninWater")
    mw.use_nodes = True
    nt = mw.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.72, 0.56, 0.34, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.025
    bsdf.inputs["IOR"].default_value = 1.333
    bsdf.inputs["Transmission Weight"].default_value = 1.0
    tc = nt.nodes.new("ShaderNodeTexCoord")
    noise1 = nt.nodes.new("ShaderNodeTexNoise")
    noise1.inputs["Scale"].default_value = 18.0
    noise1.inputs["Detail"].default_value = 6.0
    noise1.inputs["Roughness"].default_value = 0.45
    nt.links.new(tc.outputs["Object"], noise1.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.08
    bump.inputs["Distance"].default_value = 0.02
    nt.links.new(noise1.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    va = nt.nodes.new("ShaderNodeVolumeAbsorption")
    va.inputs["Color"].default_value = (0.48, 0.28, 0.09, 1.0)
    va.inputs["Density"].default_value = 2.6
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    nt.links.new(va.outputs["Volume"], out.inputs["Volume"])
    water.data.materials.append(mw)

    p_tree1 = load_prototype(scene, "island_tree_01", 17.5, "height")
    p_tree2 = load_prototype(scene, "island_tree_02", 14.5, "height")
    p_fern = load_prototype(scene, "fern_02", 1.25, "max")
    p_grass = load_prototype(scene, "grass_medium_02", 0.72, "max")
    p_anth = load_prototype(scene, "anthurium_botany_01", 1.05, "max")
    p_roots = load_prototype(scene, "root_cluster_01", 1.85, "max")
    p_rock = load_prototype(scene, "rock_moss_set_01", 0.95, "max")
    p_cal = load_prototype(scene, "calathea_orbifolia_01", 0.85, "max")

    # Line both banks + block far horizon bend completely with dense rainforest trees!
    for y in range(6, 44, 4):
        cx = 1.65 * math.sin(y * 0.085)
        for sgn in (-1, 1):
            tx = cx + sgn * rng.uniform(3.6, 8.8)
            spawn_instance(scene, rng.choice([p_tree1, p_tree2]), (tx, y + rng.uniform(-1, 1), parit_height(tx, y) - 0.12), rng.uniform(0, 360), rng.uniform(0.85, 1.18))
    for bx in (-4.0, -1.0, 2.0, 5.0, 8.0):
        spawn_instance(scene, rng.choice([p_tree1, p_tree2, p_anth]), (bx, 42.0 + rng.uniform(-2, 4), parit_height(bx, 42.0) - 0.1), rng.uniform(0, 360), rng.uniform(0.9, 1.25))

    # Exposed roots, mossy rocks & overhanging ferns right along the cut bank lips
    spawn_instance(scene, p_roots, (-2.15, 7.2, parit_height(-2.15, 7.2) - 0.18), -32.0, 1.0)
    spawn_instance(scene, p_rock, (2.35, 8.8, parit_height(2.35, 8.8) - 0.12), 45.0, 0.95)
    for _ in range(72):
        wy = rng.uniform(2.5, 28.0)
        cx = 1.65 * math.sin(wy * 0.085)
        sgn = rng.choice([-1, 1])
        wx = cx + sgn * rng.uniform(2.15, 5.2)
        pr = rng.choices([p_fern, p_grass, p_anth, p_cal], weights=[34, 34, 16, 16])[0]
        spawn_instance(scene, pr, (wx, wy, parit_height(wx, wy) - 0.04), rng.uniform(0, 360), rng.uniform(0.75, 1.35))

    make_camera(scene, (0.35, 1.4, 1.18), (0.65, 14.5, 0.25), lens_mm=30.0, fstop=5.0)
    configure_cycles(scene, QA_DIR / "overhaul_w1_dug_parit_hydrology.png", samples=64, res_x=1920, res_y=1080, exposure=0.20)
    bpy.ops.render.render(write_still=True)
    print("[QA] Rendered overhaul_w1_dug_parit_hydrology.png")


def upgrade_avatar_cloth_materials(objs: list[bpy.types.Object]) -> None:
    """Replace flat solid avatar cloth shaders with real Poly Haven scanned cotton/denim/leather PBR."""
    for o in objs:
        if o.type != "MESH":
            continue
        for slot in o.material_slots:
            m = slot.material
            if not m or not m.use_nodes:
                continue
            nl = m.name.lower()
            bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if not bsdf:
                continue
            if "polo" in nl or "shirt" in nl:
                nm = load_tex_mat(f"{m.name}_Cotton", "cotton_jersey", uv_scale=14.0, wet_tint=0.72, rough_scale=1.0, normal_strength=0.65)
                # Tint cotton to authentic olive explorer polo
                b2 = next(n for n in nm.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
                src = b2.inputs["Base Color"].links[0].from_socket
                mix = nm.node_tree.nodes.new("ShaderNodeMix")
                mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"; mix.inputs["Factor"].default_value = 0.85
                mix.inputs["B"].default_value = (0.32, 0.40, 0.24, 1.0)
                nm.node_tree.links.new(src, mix.inputs["A"])
                nm.node_tree.links.new(mix.outputs["Result"], b2.inputs["Base Color"])
                slot.material = nm
            elif "trouser" in nl or "pant" in nl or "jean" in nl:
                nm = load_tex_mat(f"{m.name}_Denim", "denim_fabric_03", uv_scale=10.0, wet_tint=0.58, rough_scale=1.0, normal_strength=0.70)
                b2 = next(n for n in nm.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
                src = b2.inputs["Base Color"].links[0].from_socket
                mix = nm.node_tree.nodes.new("ShaderNodeMix")
                mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"; mix.inputs["Factor"].default_value = 0.80
                mix.inputs["B"].default_value = (0.44, 0.36, 0.26, 1.0)
                nm.node_tree.links.new(src, mix.inputs["A"])
                nm.node_tree.links.new(mix.outputs["Result"], b2.inputs["Base Color"])
                slot.material = nm
            elif "boot" in nl or "shoe" in nl:
                slot.material = load_tex_mat(f"{m.name}_Leather", "fabric_leather_01", uv_scale=8.0, wet_tint=0.50, rough_scale=0.82, normal_strength=0.85)
            elif "skin" in nl and "Subsurface Weight" in bsdf.inputs:
                bsdf.inputs["Subsurface Weight"].default_value = 0.16


def render_avatar_hero() -> None:
    reset_scene()
    scene = bpy.context.scene
    rng = random.Random(493)
    setup_hdri_world(scene, "rainforest_trail", strength=1.70, rot_z_deg=25.0)
    add_sun_key(scene, (50.0, 14.0, -38.0), energy=4.2, color=(1.0, 0.94, 0.84), angle_deg=3.0)
    make_displaced_ground(scene, (64.0, 64.0), (0.0, 22.0, 0.0), 140, "brown_mud_leaves_01", 18.0, 0.075)
    add_bounded_mist(scene, (76.0, 76.0, 22.0), (0.0, 22.0, 9.0), density=0.0085, anisotropy=0.65)

    p_tree1 = load_prototype(scene, "island_tree_01", 17.0, "height")
    p_tree2 = load_prototype(scene, "island_tree_02", 14.5, "height")
    p_fern = load_prototype(scene, "fern_02", 1.25, "max")
    p_anth = load_prototype(scene, "anthurium_botany_01", 1.05, "max")
    p_grass = load_prototype(scene, "grass_medium_02", 0.68, "max")
    p_cal = load_prototype(scene, "calathea_orbifolia_01", 0.85, "max")
    p_axe = load_prototype(scene, "wooden_axe_03", 0.82, "max")

    for tx, ty, sc in [(-4.2, 8.5, 1.0), (4.6, 9.2, 0.95), (-7.8, 15.0, 1.1), (7.5, 16.5, 1.05), (0.5, 22.0, 1.12), (-3.8, 20.0, 1.0), (4.2, 23.5, 1.08)]:
        spawn_instance(scene, rng.choice([p_tree1, p_tree2]), (tx, ty, ground_z(tx, ty) - 0.1), rng.uniform(0, 360), sc)
    for _ in range(52):
        ux = rng.uniform(-9.0, 9.0); uy = rng.uniform(3.2, 18.0)
        if abs(ux) < 1.3 and uy < 6.0:
            continue
        spawn_instance(scene, rng.choices([p_fern, p_grass, p_anth, p_cal], weights=[32, 30, 18, 20])[0], (ux, uy, ground_z(ux, uy) - 0.03), rng.uniform(0, 360), rng.uniform(0.75, 1.25))

    # Import MPFB2 avatar & play natural mocap Idle pose (frame 32)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(AVATAR_GLB))
    av_objs = [o for o in bpy.data.objects if o not in before]
    av_root = bpy.data.objects.new("AvatarRoot", None)
    scene.collection.objects.link(av_root)
    for o in av_objs:
        if o.parent is None:
            o.parent = av_root
    upgrade_avatar_cloth_materials(av_objs)

    for act in bpy.data.actions:
        if "Idle" in act.name:
            for o in av_objs:
                if o.type == "ARMATURE":
                    if not o.animation_data:
                        o.animation_data_create()
                    o.animation_data.action = act
                    break
            break
    scene.frame_set(32)
    av_root.location = Vector((0.0, 3.6, ground_z(0.0, 3.6) - 0.02))
    av_root.rotation_euler = (0.0, 0.0, math.radians(162.0))
    bpy.context.view_layer.update()
    gz = ground_z(0.0, 3.6) + 0.015
    mn_z = min(min((o.matrix_world @ v.co).z for v in o.data.vertices) for o in av_objs if o.type == "MESH")
    av_root.location.z += gz - mn_z

    # Rest the real photogrammetry wooden axe cleanly beside his boot on the forest litter
    spawn_instance(scene, p_axe, (0.68, 3.25, ground_z(0.68, 3.25) + 0.02), 38.0, 1.0, tilt_deg=(78.0, 0.0))

    ld = bpy.data.lights.new("BounceFill", type="AREA")
    ld.energy = 32.0; ld.size = 2.2; ld.color = (0.94, 0.96, 0.88)
    lo = bpy.data.objects.new("BounceFill", ld); scene.collection.objects.link(lo)
    lo.location = Vector((-1.6, 1.2, 1.8))
    lo.rotation_euler = (Vector((0.0, 3.6, 1.35)) - lo.location).to_track_quat("-Z", "Y").to_euler()

    make_camera(scene, (0.48, 0.35, 1.38), (0.0, 3.6, 1.15), lens_mm=50.0, fstop=3.2)
    configure_cycles(scene, QA_DIR / "overhaul_w1_avatar_rainforest_hero.png", samples=64, res_x=1920, res_y=1080, exposure=0.22)
    bpy.ops.render.render(write_still=True)
    print("[QA] Rendered overhaul_w1_avatar_rainforest_hero.png")


def render_tools_nursery() -> None:
    reset_scene()
    scene = bpy.context.scene
    rng = random.Random(494)
    setup_hdri_world(scene, "farmland_overcast", strength=1.25, rot_z_deg=20.0)
    make_displaced_ground(scene, (36.0, 36.0), (0.0, 8.0, 0.0), 120, "brown_mud_leaves_01", 12.0, 0.05)

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.4, 0.04))
    deck = bpy.context.active_object
    deck.scale = (2.8, 1.65, 0.08)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bm = bmesh.new(); bm.from_mesh(deck.data)
    uv = bm.loops.layers.uv.verify()
    for f in bm.faces:
        for lp in f.loops:
            lp[uv].uv = (lp.vert.co.x * 0.65, lp.vert.co.y * 0.65)
    bm.to_mesh(deck.data); bm.free()
    deck.data.materials.append(load_tex_mat("DeckPlanks", "wood_planks_dirt", uv_scale=1.0, wet_tint=0.92, rough_scale=0.95, normal_strength=1.55))
    top_z = 0.08

    p_tree1 = load_prototype(scene, "island_tree_01", 16.0, "height")
    p_fern = load_prototype(scene, "fern_02", 1.25, "max")
    p_anth = load_prototype(scene, "anthurium_botany_01", 1.05, "max")
    p_cal = load_prototype(scene, "calathea_orbifolia_01", 0.85, "max")
    for tx, ty in [(-5.0, 10.5), (0.0, 13.5), (5.5, 11.0), (-8.5, 14.0), (8.0, 14.5)]:
        spawn_instance(scene, p_tree1, (tx, ty, ground_z(tx, ty) - 0.1), rng.uniform(0, 360), rng.uniform(0.85, 1.15))
    for _ in range(28):
        fx = rng.uniform(-5.5, 5.5); fy = rng.uniform(1.6, 8.5)
        if abs(fx) < 1.8 and fy < 1.8:
            continue
        spawn_instance(scene, rng.choice([p_fern, p_anth, p_cal]), (fx, fy, ground_z(fx, fy) - 0.03), rng.uniform(0, 360), rng.uniform(0.8, 1.2))

    items = [
        ("wooden_axe_03", 0.82, "max", (-0.98, 0.22, top_z + 0.03), 18.0, (82.0, 0.0)),
        ("handsaw_wood", 0.56, "max", (-0.52, -0.05, top_z), -22.0, (0.0, 0.0)),
        ("cross_pein_hammer", 0.34, "max", (-0.18, -0.18, top_z + 0.02), 38.0, (90.0, 0.0)),
        ("trowel_01", 0.29, "max", (0.14, -0.18, top_z), -18.0, (0.0, 0.0)),
        ("rusted_spade_01", 1.08, "max", (0.98, 0.65, top_z + 0.05), -42.0, (85.0, 0.0)),
        ("watering_can_metal_01", 0.48, "max", (-0.72, 0.72, top_z), -28.0, (0.0, 0.0)),
        ("seeding_tray_01", 0.56, "max", (0.04, 0.42, top_z), 8.0, (0.0, 0.0)),
        ("compost_bag_02", 0.68, "max", (0.68, 0.08, top_z), -16.0, (0.0, 0.0)),
        ("wooden_crate_01", 0.60, "max", (-0.08, 0.92, top_z), 12.0, (0.0, 0.0)),
    ]
    for mid, dim, mode, loc, yaw, tilt in items:
        pr = load_prototype(scene, mid, dim, mode)
        spawn_instance(scene, pr, loc, yaw, 1.0, tilt_deg=tilt)

    make_camera(scene, (0.05, -2.05, 1.28), (0.02, 0.48, 0.26), lens_mm=36.0, fstop=4.5)
    configure_cycles(scene, QA_DIR / "overhaul_w1_photogrammetry_tools_nursery.png", samples=64, res_x=1920, res_y=1080, exposure=0.10)
    bpy.ops.render.render(write_still=True)
    print("[QA] Rendered overhaul_w1_photogrammetry_tools_nursery.png")


def main() -> None:
    QA_DIR.mkdir(parents=True, exist_ok=True)
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    wanted = set(args) if args else {"rainforest", "parit", "avatar", "tools"}
    if "rainforest" in wanted:
        render_rainforest()
    if "parit" in wanted:
        render_parit()
    if "avatar" in wanted:
        render_avatar_hero()
    if "tools" in wanted:
        render_tools_nursery()
    print("OVERHAUL_W1_RENDERS_OK")


if __name__ == "__main__":
    main()
