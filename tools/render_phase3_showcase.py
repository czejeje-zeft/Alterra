"""Alterra Phase 3 — High-Resolution (1600x900) Cycles CPU Visual QA Showcases.

Renders 3 showcase images strictly for QA inspection under `assets/qa/` (keeping the
playable `plot land first` parcel 100% untouched wild forest & bush):
  1. phase3_dug_parit_water_qa.png   — Freshly dug 3m wide x 1.5m deep parit cutting
                                       through 2K peat litter into stratified wet peat-clay
                                       subsoil & Borneo tannin peat water (IOR 1.333) with
                                       crisp Fresnel sky & rainforest reflections.
  2. phase3_eyelevel_2k_wilderness.png — Untouched Kalbar wild forest & semak at 1.62m eye
                                         height w/ 2K soil, 1K flora, golden morning sun.
  3. phase3_storm_rain_atmosphere.png  — Heavy equatorial rainstorm atmosphere (overcast
                                         sky, wet darkened glossy soil & foliage, mist).

Usage:
  blender --background --python tools/render_phase3_showcase.py
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler, Vector

REPO_ROOT = Path(__file__).resolve().parent.parent
TEX_DIR = REPO_ROOT / "assets" / "textures" / "kalbar"
FLORA_DIR = REPO_ROOT / "assets" / "exports" / "glb" / "flora"
BIOME_DIR = REPO_ROOT / "world" / "biome"
TERRAIN_DIR = REPO_ROOT / "world" / "terrain"
QA_DIR = REPO_ROOT / "assets" / "qa"


def load_tex(filename: str, colorspace: str) -> bpy.types.Image:
    p = str((TEX_DIR / filename).resolve())
    for im in bpy.data.images:
        if im.filepath == p:
            return im
    im = bpy.data.images.load(p)
    im.colorspace_settings.name = colorspace
    return im


def load_species_proto(species: str) -> list[bpy.types.Mesh]:
    glb = FLORA_DIR / f"{species}.glb"
    before = set(bpy.context.scene.objects)
    bpy.ops.import_scene.gltf(filepath=str(glb))
    imported = [o for o in bpy.context.scene.objects if o not in before]
    meshes = []
    for o in imported:
        if o.type == "MESH":
            for m in o.data.materials:
                if m:
                    m.use_backface_culling = False
            meshes.append(o.data)
        bpy.data.objects.remove(o, do_unlink=True)
    return meshes


def configure_cycles(scene: bpy.types.Scene, samples: int, res_x: int = 1600, res_y: int = 900) -> None:
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.03
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 3
    scene.cycles.transparent_max_bounces = 6
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    try:
        scene.view_settings.view_transform = "AgX"
    except Exception:
        scene.view_settings.view_transform = "Filmic"


def make_sky(scene: bpy.types.Scene, elev_deg: float, rot_deg: float, strength: float, dust: float, ozone: float = 1.0) -> None:
    world = bpy.data.worlds.new("Sky")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = strength
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "NISHITA"
    sky.sun_disc = True
    sky.sun_elevation = math.radians(elev_deg)
    sky.sun_rotation = math.radians(rot_deg)
    sky.altitude = 3.0
    sky.air_density = 1.25
    sky.dust_density = dust
    sky.ozone_density = ozone
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def make_soil_mat(name: str, wet_override: float = 0.0) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 0.0
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "SoilMix"
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(attr.outputs["Color"], sep.inputs["Color"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (12.0, 12.0, 12.0)
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])

    # Dry peat litter
    peat = nt.nodes.new("ShaderNodeTexImage")
    peat.image = load_tex("ground_peat_litter_albedo.png", "sRGB")
    nt.links.new(mp.outputs["Vector"], peat.inputs["Vector"])
    # Freshly dug stratified subsoil
    sub = nt.nodes.new("ShaderNodeTexImage")
    sub.image = load_tex("ground_dug_subsoil_albedo.png", "sRGB")
    nt.links.new(mp.outputs["Vector"], sub.inputs["Vector"])
    # Mossy wild bush loam
    moss = nt.nodes.new("ShaderNodeTexImage")
    moss.image = load_tex("ground_moss_loam_albedo.png", "sRGB")
    nt.links.new(mp.outputs["Vector"], moss.inputs["Vector"])

    m1 = nt.nodes.new("ShaderNodeMix")
    m1.data_type = "RGBA"
    nt.links.new(sep.outputs["Green"], m1.inputs["Factor"])
    nt.links.new(peat.outputs["Color"], m1.inputs["A"])
    nt.links.new(moss.outputs["Color"], m1.inputs["B"])

    m2 = nt.nodes.new("ShaderNodeMix")
    m2.data_type = "RGBA"
    nt.links.new(sep.outputs["Red"], m2.inputs["Factor"])
    nt.links.new(m1.outputs["Result"], m2.inputs["A"])
    nt.links.new(sub.outputs["Color"], m2.inputs["B"])

    # Darken wet bank & rain-soaked soil
    wet_val = nt.nodes.new("ShaderNodeMath")
    wet_val.operation = "MAXIMUM"
    wet_val.inputs[1].default_value = wet_override
    nt.links.new(sep.outputs["Blue"], wet_val.inputs[0])

    dark_col = nt.nodes.new("ShaderNodeMix")
    dark_col.data_type = "RGBA"
    dark_col.blend_type = "MULTIPLY"
    dark_col.inputs["B"].default_value = (0.44, 0.42, 0.40, 1.0)
    nt.links.new(wet_val.outputs["Value"], dark_col.inputs["Factor"])
    nt.links.new(m2.outputs["Result"], dark_col.inputs["A"])
    nt.links.new(dark_col.outputs["Result"], bsdf.inputs["Base Color"])

    rough_mix = nt.nodes.new("ShaderNodeMapRange")
    rough_mix.inputs["From Min"].default_value = 0.0
    rough_mix.inputs["From Max"].default_value = 1.0
    rough_mix.inputs["To Min"].default_value = 0.84
    rough_mix.inputs["To Max"].default_value = 0.16
    nt.links.new(wet_val.outputs["Value"], rough_mix.inputs["Value"])
    nt.links.new(rough_mix.outputs["Result"], bsdf.inputs["Roughness"])

    n_peat = nt.nodes.new("ShaderNodeTexImage")
    n_peat.image = load_tex("ground_peat_litter_normal.png", "Non-Color")
    nt.links.new(mp.outputs["Vector"], n_peat.inputs["Vector"])
    n_sub = nt.nodes.new("ShaderNodeTexImage")
    n_sub.image = load_tex("ground_dug_subsoil_normal.png", "Non-Color")
    nt.links.new(mp.outputs["Vector"], n_sub.inputs["Vector"])
    mn = nt.nodes.new("ShaderNodeMix")
    mn.data_type = "RGBA"
    nt.links.new(sep.outputs["Red"], mn.inputs["Factor"])
    nt.links.new(n_peat.outputs["Color"], mn.inputs["A"])
    nt.links.new(n_sub.outputs["Color"], mn.inputs["B"])
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = 0.85
    nt.links.new(mn.outputs["Result"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def make_peat_water_mat() -> bpy.types.Material:
    mat = bpy.data.materials.new("BorneoPeatWater")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.14, 0.12, 0.06, 1.0)  # Rich amber-olive Borneo peat water
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.035
    bsdf.inputs["IOR"].default_value = 1.333
    bsdf.inputs["Transmission Weight"].default_value = 0.72
    bsdf.inputs["Coat Weight"].default_value = 0.35
    bsdf.inputs["Coat Roughness"].default_value = 0.02

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (14.0, 14.0, 14.0)
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])
    n_a = nt.nodes.new("ShaderNodeTexImage")
    n_a.image = load_tex("water_normal_a.png", "Non-Color")
    nt.links.new(mp.outputs["Vector"], n_a.inputs["Vector"])
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = 0.16
    nt.links.new(n_a.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def build_parit_qa_scene(out_path: Path) -> None:
    """Showcase 1: Freshly dug 3.4m-wide x 1.45m-deep parit cutting into groundwater."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0

    nx, ny = 96, 128
    half_x, half_y = 18.0, 32.0
    water_z = 1.10
    verts, uvs, faces, v_cols = [], [], [], []
    for r in range(ny):
        y = -half_y + (r / (ny - 1)) * (2.0 * half_y)
        for c in range(nx):
            x = -half_x + (c / (nx - 1)) * (2.0 * half_x)
            # Gentle meandering freshly dug parit running along Y
            center_x = math.sin(y * 0.085) * 1.15
            dx = abs(x - center_x)
            bank_h = 2.02 + 0.07 * math.sin(x * 0.45 + y * 0.35)
            # Parit cross-section: 3.4 m top width, sloped earthen walls, bed at 0.52 m MSL
            if dx < 1.15:
                t = 1.0
            elif dx < 2.75:
                t = 1.0 - (dx - 1.15) / 1.60
                t = t * t * (3.0 - 2.0 * t)
            else:
                t = 0.0
            # Small freshly dug soil berm piled along edges
            berm = 0.24 * math.exp(-((dx - 3.35) / 0.85) ** 2)
            z = bank_h + berm - 1.50 * t
            verts.append((x, y, z))
            uvs.append(((x + half_x) / (2.0 * half_x), (y + half_y) / (2.0 * half_y)))
            subsoil_r = min(1.0, max(0.0, t * 1.2 + berm * 2.8))
            moss_g = 0.65 if dx > 4.2 else 0.15
            wet_b = min(1.0, max(0.0, (water_z + 0.38 - z) / 0.42))
            v_cols.append((subsoil_r, moss_g, wet_b, 1.0))

    for r in range(ny - 1):
        for c in range(nx - 1):
            i0 = r * nx + c
            faces.append((i0, i0 + 1, i0 + nx + 1, i0 + nx))

    mesh = bpy.data.meshes.new("DugParitTerrain")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    uv_l = mesh.uv_layers.new(name="UVMap")
    col_l = mesh.color_attributes.new(name="SoilMix", type="FLOAT_COLOR", domain="POINT")
    for vi, vc in enumerate(v_cols):
        col_l.data[vi].color = vc
    for p in mesh.polygons:
        p.use_smooth = True
        for li in p.loop_indices:
            uv_l.data[li].uv = uvs[mesh.loops[li].vertex_index]

    obj = bpy.data.objects.new("DugParitTerrain", mesh)
    obj.data.materials.append(make_soil_mat("ParitSoilMat", wet_override=0.18))
    scene.collection.objects.link(obj)

    # Water plane at exact 1.10 m MSL
    bpy.ops.mesh.primitive_plane_add(size=80.0, location=(0.0, 0.0, water_z))
    water = bpy.context.active_object
    water.name = "ParitPeatWater"
    water.data.materials.append(make_peat_water_mat())

    # Surround banks with authentic Kalbar flora for rich Fresnel reflections!
    protos = {sp: load_species_proto(sp) for sp in ("meranti_shorea", "pulai_ramin", "nibung_palm", "mahang_pioneer", "karamunting_semak", "pakis_hutan", "rumput_rawa_semak")}
    rng = np.random.default_rng(707)

    def place(sp: str, px: float, py: float, sc: float):
        cx = math.sin(py * 0.085) * 1.15
        dx = abs(px - cx)
        z = 2.02 + 0.07 * math.sin(px * 0.45 + py * 0.35) + 0.24 * math.exp(-((dx - 3.35) / 0.85) ** 2)
        yaw = float(rng.uniform(0, math.tau))
        for m in protos[sp]:
            o = bpy.data.objects.new(f"p_{sp}", m)
            o.location = (px, py, z - 0.05)
            o.rotation_euler = Euler((0.0, 0.0, yaw), "XYZ")
            o.scale = (sc, sc, sc)
            scene.collection.objects.link(o)

    for _ in range(18):
        side = -1 if rng.random() < 0.5 else 1
        place(rng.choice(["meranti_shorea", "pulai_ramin"]), side * float(rng.uniform(5.8, 15.0)), float(rng.uniform(-6.0, 28.0)), float(rng.uniform(0.85, 1.18)))
    for _ in range(14):
        side = -1 if rng.random() < 0.5 else 1
        place(rng.choice(["nibung_palm", "mahang_pioneer"]), side * float(rng.uniform(4.2, 12.0)), float(rng.uniform(-4.0, 27.0)), float(rng.uniform(0.82, 1.2)))
    for _ in range(42):
        side = -1 if rng.random() < 0.5 else 1
        place("karamunting_semak", side * float(rng.uniform(3.4, 9.5)), float(rng.uniform(-8.0, 24.0)), float(rng.uniform(0.8, 1.25)))
    for _ in range(70):
        side = -1 if rng.random() < 0.5 else 1
        place(rng.choice(["pakis_hutan", "rumput_rawa_semak"]), side * float(rng.uniform(2.65, 7.2)), float(rng.uniform(-10.0, 22.0)), float(rng.uniform(0.8, 1.35)))

    make_sky(scene, elev_deg=26.0, rot_deg=118.0, strength=0.30, dust=1.35)
    cam_data = bpy.data.cameras.new("ParitCam")
    cam_data.lens = 26.0
    cam_obj = bpy.data.objects.new("ParitCam", cam_data)
    scene.collection.objects.link(cam_obj)
    cam_obj.location = (0.35, -10.5, 2.55)
    cam_obj.rotation_euler = (Vector((0.3, 14.0, 1.15)) - cam_obj.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam_obj

    configure_cycles(scene, samples=44)
    scene.view_settings.exposure = 0.25
    scene.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)


def build_wilderness_shot(out_path: Path, storm: bool = False) -> None:
    """Showcases 2 & 3: Untouched 2K Kalbar wilderness (morning sun OR heavy rainstorm)."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0

    # Local high-detail ground patch (160 m x 160 m) shaded with 2K peat/moss PBR
    nx, ny = 64, 64
    half = 80.0
    verts, uvs, faces, v_cols = [], [], [], []
    for r in range(ny):
        y = -half + (r / (ny - 1)) * 2.0 * half
        for c in range(nx):
            x = -half + (c / (nx - 1)) * 2.0 * half
            z = 2.0 + 0.18 * math.sin(x * 0.08) * math.cos(y * 0.07) + 0.06 * math.sin(x * 0.25 + y * 0.22)
            verts.append((x, y, z))
            uvs.append(((x + half) / (2.0 * half) * 3.0, (y + half) / (2.0 * half) * 3.0))
            moss_g = 0.5 + 0.4 * math.sin(x * 0.11 - y * 0.09)
            v_cols.append((0.0, moss_g, 0.90 if storm else 0.15, 1.0))
    for r in range(ny - 1):
        for c in range(nx - 1):
            i0 = r * nx + c
            faces.append((i0, i0 + 1, i0 + nx + 1, i0 + nx))

    mesh = bpy.data.meshes.new("WildGround2K")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    uv_l = mesh.uv_layers.new(name="UVMap")
    col_l = mesh.color_attributes.new(name="SoilMix", type="FLOAT_COLOR", domain="POINT")
    for vi, vc in enumerate(v_cols):
        col_l.data[vi].color = vc
    for p in mesh.polygons:
        p.use_smooth = True
        for li in p.loop_indices:
            uv_l.data[li].uv = uvs[mesh.loops[li].vertex_index]

    g_obj = bpy.data.objects.new("WildGround2K", mesh)
    g_obj.data.materials.append(make_soil_mat("WildSoilMat", wet_override=0.88 if storm else 0.10))
    scene.collection.objects.link(g_obj)

    protos = {sp: load_species_proto(sp) for sp in ("meranti_shorea", "pulai_ramin", "nibung_palm", "mahang_pioneer", "karamunting_semak", "pakis_hutan", "rumput_rawa_semak", "fallen_meranti_log")}
    # Wet rainstorm sheen on foliage
    if storm:
        for ms in protos.values():
            for m in ms:
                for mat in m.materials:
                    if mat and mat.use_nodes:
                        bsdf = mat.node_tree.nodes.get("Principled BSDF")
                        if bsdf:
                            bsdf.inputs["Coat Weight"].default_value = 0.65
                            bsdf.inputs["Coat Roughness"].default_value = 0.12

    rng = np.random.default_rng(4910)
    def g_z(px: float, py: float) -> float:
        return 2.0 + 0.18 * math.sin(px * 0.08) * math.cos(py * 0.07) + 0.06 * math.sin(px * 0.25 + py * 0.22)

    def place(sp: str, px: float, py: float, sc: float, yaw: float | None = None):
        if yaw is None:
            yaw = float(rng.uniform(0, math.tau))
        for m in protos[sp]:
            o = bpy.data.objects.new(f"w_{sp}", m)
            o.location = (px, py, g_z(px, py) - 0.03)
            # Subtle tropical wind lean during storm!
            lean = 0.065 if (storm and sp != "fallen_meranti_log") else 0.0
            o.rotation_euler = Euler((lean, 0.0, yaw), "XYZ")
            o.scale = (sc, sc, sc)
            scene.collection.objects.link(o)

    # Clear foreground frame corridor near (0, -28) looking North (+Y)
    place("fallen_meranti_log", -2.8, -19.5, 1.0, yaw=0.45)
    for _ in range(38):
        px, py = float(rng.uniform(-42, 42)), float(rng.uniform(-14, 58))
        if abs(px) < 4.5 and py < -4: continue
        place(rng.choice(["meranti_shorea", "pulai_ramin"]), px, py, float(rng.uniform(0.82, 1.22)))
    for _ in range(24):
        px, py = float(rng.uniform(-34, 34)), float(rng.uniform(-15, 52))
        if abs(px) < 4.2 and py < -6: continue
        place(rng.choice(["nibung_palm", "mahang_pioneer"]), px, py, float(rng.uniform(0.80, 1.24)))
    for _ in range(110):
        px, py = float(rng.uniform(-24, 24)), float(rng.uniform(-23, 38))
        if abs(px) < 2.8 and py < -16: continue
        place("karamunting_semak", px, py, float(rng.uniform(0.75, 1.30)))
    for _ in range(160):
        px, py = float(rng.uniform(-20, 20)), float(rng.uniform(-26, 26))
        if abs(px) < 2.0 and py < -23: continue
        place(rng.choice(["pakis_hutan", "rumput_rawa_semak"]), px, py, float(rng.uniform(0.78, 1.35)))

    if storm:
        # Cool overcast equatorial storm light (fast CPU Cycles without slow homogeneous volume)
        world = bpy.data.worlds.new("StormWorld")
        scene.world = world
        world.use_nodes = True
        nt = world.node_tree
        nt.nodes.clear()
        bg = nt.nodes.new("ShaderNodeBackground")
        bg.inputs["Color"].default_value = (0.36, 0.43, 0.48, 1.0)
        bg.inputs["Strength"].default_value = 1.25
        out = nt.nodes.new("ShaderNodeOutputWorld")
        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
        # Add subtle cool directional storm rim
        sun_d = bpy.data.lights.new("StormSun", type="SUN")
        sun_d.energy = 0.75
        sun_d.color = (0.76, 0.84, 0.94)
        sun_d.angle = math.radians(18.0)
        sun_o = bpy.data.objects.new("StormSun", sun_d)
        sun_o.rotation_euler = Euler((math.radians(52.0), 0.0, math.radians(38.0)), "XYZ")
        scene.collection.objects.link(sun_o)
        configure_cycles(scene, samples=28, res_x=1280, res_y=720)
        scene.view_settings.exposure = 0.55
    else:
        make_sky(scene, elev_deg=24.0, rot_deg=102.0, strength=0.32, dust=1.4)
        configure_cycles(scene, samples=32, res_x=1280, res_y=720)
        scene.view_settings.exposure = 0.35

    cam_data = bpy.data.cameras.new("WildCam")
    cam_data.lens = 28.0
    cam_obj = bpy.data.objects.new("WildCam", cam_data)
    scene.collection.objects.link(cam_obj)
    cam_obj.location = (0.0, -28.0, g_z(0.0, -28.0) + 1.62)
    cam_obj.rotation_euler = (Vector((0.8, 14.0, g_z(0.8, 14.0) + 4.8)) - cam_obj.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam_obj

    scene.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)


def main() -> None:
    QA_DIR.mkdir(parents=True, exist_ok=True)
    parit_out = QA_DIR / "phase3_dug_parit_water_qa.png"
    if not parit_out.exists():
        build_parit_qa_scene(parit_out)
        print("[QA] Rendered phase3_dug_parit_water_qa.png")
    else:
        print("[QA] Keeping existing 1600x900 phase3_dug_parit_water_qa.png")
    build_wilderness_shot(QA_DIR / "phase3_eyelevel_2k_wilderness.png", storm=False)
    print("[QA] Rendered phase3_eyelevel_2k_wilderness.png")
    build_wilderness_shot(QA_DIR / "phase3_storm_rain_atmosphere.png", storm=True)
    print("[QA] Rendered phase3_storm_rain_atmosphere.png")
    print("PHASE3_SHOWCASE_OK")


if __name__ == "__main__":
    main()
