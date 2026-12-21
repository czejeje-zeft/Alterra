"""Alterra Phase 2 — Render Eye-Level & Aerial Cycles CPU Previews of Untouched `plot land first`.

Places all 4,018 instanced Kalbar flora entities from `world/biome/kalbar_parcel_flora.json`
onto the bare-earth diggable DTM (`1,024 x 1,024 m`) shaded with calibrated peat/moss PBR textures,
plus water plane at real groundwater table (`1.10 m` MSL) visible in bordering canals outside the plot.
ZERO human-built structures inside `plot land first`!

Usage:
  blender --background --python tools/render_kalbar_parcel_scene.py
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler, Vector

REPO_ROOT = Path(__file__).resolve().parent.parent
TERRAIN_DIR = REPO_ROOT / "world" / "terrain"
BIOME_DIR = REPO_ROOT / "world" / "biome"
TEX_DIR = REPO_ROOT / "assets" / "textures" / "kalbar"
FLORA_DIR = REPO_ROOT / "assets" / "exports" / "glb" / "flora"
MAPS_DIR = REPO_ROOT / "world" / "maps"


def build_dtm_terrain(scene: bpy.types.Scene, dtm: np.ndarray, size_m: float, water_table_m: float) -> None:
    res_src = dtm.shape[0]
    grid_n = 257
    half = size_m * 0.5
    step_idx = (res_src - 1) // (grid_n - 1)
    dtm_sub = dtm[::step_idx, ::step_idx]

    verts, uvs, faces = [], [], []
    for r in range(grid_n):
        y = half - (r / (grid_n - 1)) * size_m
        v = 1.0 - (r / (grid_n - 1))
        for c in range(grid_n):
            x = -half + (c / (grid_n - 1)) * size_m
            u = c / (grid_n - 1)
            verts.append((x, y, float(dtm_sub[r, c])))
            uvs.append((u, v))
    for r in range(grid_n - 1):
        for c in range(grid_n - 1):
            i0 = r * grid_n + c
            faces.append((i0, i0 + grid_n, i0 + grid_n + 1, i0 + 1))

    mesh = bpy.data.meshes.new("BareEarthDTM")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    uv_layer = mesh.uv_layers.new(name="UVMap")
    for poly in mesh.polygons:
        poly.use_smooth = True
        for li in poly.loop_indices:
            uv_layer.data[li].uv = uvs[mesh.loops[li].vertex_index]

    obj = bpy.data.objects.new("BareEarthDTM", mesh)
    scene.collection.objects.link(obj)

    # Splat-blended tropical peat litter + moss loam PBR shader
    mat = bpy.data.materials.new("KalbarGroundMat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.88
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (512.0, 512.0, 1.0)
    nt.links.new(tex_coord.outputs["UV"], mapping.inputs["Vector"])

    splat = nt.nodes.new("ShaderNodeTexImage")
    splat.image = bpy.data.images.load(str(TERRAIN_DIR / "parcel_1km_splatmap_rgba.png"))
    splat.image.colorspace_settings.name = "Non-Color"
    nt.links.new(tex_coord.outputs["UV"], splat.inputs["Vector"])

    peat = nt.nodes.new("ShaderNodeTexImage")
    peat.image = bpy.data.images.load(str(TEX_DIR / "ground_peat_litter_albedo.png"))
    peat.image.colorspace_settings.name = "sRGB"
    nt.links.new(mapping.outputs["Vector"], peat.inputs["Vector"])

    moss = nt.nodes.new("ShaderNodeTexImage")
    moss.image = bpy.data.images.load(str(TEX_DIR / "ground_moss_loam_albedo.png"))
    moss.image.colorspace_settings.name = "sRGB"
    nt.links.new(mapping.outputs["Vector"], moss.inputs["Vector"])

    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(splat.outputs["Color"], sep.inputs["Color"])

    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = "RGBA"
    nt.links.new(sep.outputs["Green"], mix_col.inputs["Factor"])
    nt.links.new(peat.outputs["Color"], mix_col.inputs["A"])
    nt.links.new(moss.outputs["Color"], mix_col.inputs["B"])
    nt.links.new(mix_col.outputs["Result"], bsdf.inputs["Base Color"])

    n_peat = nt.nodes.new("ShaderNodeTexImage")
    n_peat.image = bpy.data.images.load(str(TEX_DIR / "ground_peat_litter_normal.png"))
    n_peat.image.colorspace_settings.name = "Non-Color"
    nt.links.new(mapping.outputs["Vector"], n_peat.inputs["Vector"])
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = 0.50
    nt.links.new(n_peat.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    obj.data.materials.append(mat)

    # Groundwater / surrounding canal water plane at real water table (1.10 m MSL)
    bpy.ops.mesh.primitive_plane_add(size=size_m * 1.6, location=(0.0, 0.0, water_table_m))
    water = bpy.context.active_object
    water.name = "GroundwaterPlane"
    wmat = bpy.data.materials.new("PeatWaterMat")
    wmat.use_nodes = True
    wbsdf = wmat.node_tree.nodes.get("Principled BSDF")
    wbsdf.inputs["Base Color"].default_value = (0.09, 0.14, 0.09, 1.0)  # Tannin-rich Borneo peat water
    wbsdf.inputs["Roughness"].default_value = 0.06
    wbsdf.inputs["IOR"].default_value = 1.333
    water.data.materials.append(wmat)


def load_species_prototype(species: str) -> list[tuple[bpy.types.Mesh, Vector]]:
    glb = FLORA_DIR / f"{species}.glb"
    before = set(bpy.context.scene.objects)
    bpy.ops.import_scene.gltf(filepath=str(glb))
    imported = [o for o in bpy.context.scene.objects if o not in before]
    meshes = []
    for o in imported:
        if o.type == "MESH":
            # Ensure foliage alpha cutout shadow clip works cleanly in Cycles
            for m in o.data.materials:
                if m:
                    m.use_backface_culling = False
            meshes.append((o.data, o.location.copy()))
        bpy.data.objects.remove(o, do_unlink=True)
    return meshes


def sample_dtm(dtm: np.ndarray, size_m: float, x: float, y: float) -> float:
    res = dtm.shape[0]
    half = size_m * 0.5
    c = int(np.clip(round((x + half) / size_m * (res - 1)), 0, res - 1))
    r = int(np.clip(round((half - y) / size_m * (res - 1)), 0, res - 1))
    return float(dtm[r, c])


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0

    dtm_meta = json.loads((TERRAIN_DIR / "parcel_1km_dtm_metadata.json").read_text())
    manifest = json.loads((BIOME_DIR / "kalbar_parcel_flora.json").read_text())
    size_m = float(dtm_meta["size_m"])
    res = int(dtm_meta["resolution"][0])
    water_table_m = float(dtm_meta["water_table_m"])
    dtm = np.fromfile(TERRAIN_DIR / "parcel_1km_dtm_heightmap.raw", dtype=np.float32).reshape((res, res))

    build_dtm_terrain(scene, dtm, size_m, water_table_m)

    # Import all 8 species once and instance across entire 64,630 m² parcel
    prototypes = {}
    for sp in manifest["species_catalog"].keys():
        prototypes[sp] = load_species_prototype(sp)

    flora_col = bpy.data.collections.new("KalbarWildFlora")
    scene.collection.children.link(flora_col)

    for ent in manifest["entities"]:
        sp = ent["species"]
        x, y, z = ent["pos_blender_m"]
        yaw = ent["yaw_rad"]
        tilt = ent["tilt_rad"]
        sc = ent["scale"]
        for m_data, _ in prototypes[sp]:
            inst = bpy.data.objects.new(ent["id"], m_data)
            inst.location = (x, y, z)
            inst.rotation_euler = Euler((tilt, 0.0, yaw), "XYZ")
            inst.scale = (sc, sc, sc)
            flora_col.objects.link(inst)

    # Real Bintang Mas equatorial golden-morning sky
    world = bpy.data.worlds.new("BintangMasSky")
    scene.world = world
    world.use_nodes = True
    wnt = world.node_tree
    wnt.nodes.clear()
    bg = wnt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.28
    sky = wnt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "NISHITA"
    sky.sun_disc = True
    sky.sun_elevation = math.radians(24.0)
    sky.sun_rotation = math.radians(95.0)
    sky.altitude = 3.0
    sky.air_density = 1.25
    sky.dust_density = 1.45
    out_w = wnt.nodes.new("ShaderNodeOutputWorld")
    wnt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    wnt.links.new(bg.outputs["Background"], out_w.inputs["Surface"])

    # Cycles CPU settings (Ubuntu 4.0.2 built without OpenImageDenoiser)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.use_denoising = False
    scene.cycles.transparent_max_bounces = 12
    scene.render.image_settings.file_format = "PNG"
    try:
        scene.view_settings.view_transform = "AgX"
    except Exception:
        scene.view_settings.view_transform = "Filmic"
    scene.view_settings.exposure = 0.35

    cam_data = bpy.data.cameras.new("PreviewCam")
    cam_data.clip_start = 0.2
    cam_data.clip_end = 4000.0
    cam_obj = bpy.data.objects.new("PreviewCam", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    # --- Shot 1: Human Eye-Level (1.62 m) from clearest open bush spot inside plot ---
    trunks = [
        (e["pos_blender_m"][0], e["pos_blender_m"][1])
        for e in manifest["entities"]
        if e["layer"] in ("canopy_tree", "subcanopy", "palm")
    ]
    best_pt, best_clear = (-48.0, -52.0), -1.0
    for gx in range(-90, 20, 6):
        for gy in range(-105, -10, 6):
            d_min = min(math.hypot(gx - tx, gy - ty) for tx, ty in trunks)
            if d_min > best_clear:
                best_clear = d_min
                best_pt = (float(gx), float(gy))
    cam_data.lens = 28.0
    eye_x, eye_y = best_pt
    eye_z = sample_dtm(dtm, size_m, eye_x, eye_y) + 1.62
    cam_obj.location = (eye_x, eye_y, eye_z)
    target1 = Vector((eye_x + 25.0, eye_y + 85.0, sample_dtm(dtm, size_m, eye_x + 25.0, eye_y + 85.0) + 5.5))
    cam_obj.rotation_euler = (target1 - cam_obj.location).to_track_quat("-Z", "Y").to_euler()
    scene.cycles.samples = 36
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 576
    scene.render.filepath = str(MAPS_DIR / "kalbar_parcel_eyelevel_preview.png")
    bpy.ops.render.render(write_still=True)

    # --- Shot 2: Oblique Aerial Forest Overview (full 6.46 ha wild parcel) ---
    scene.view_settings.exposure = 0.0
    cam_data.lens = 35.0
    cam_obj.location = (270.0, -340.0, 175.0)
    target2 = Vector((0.0, 10.0, 4.0))
    cam_obj.rotation_euler = (target2 - cam_obj.location).to_track_quat("-Z", "Y").to_euler()
    scene.cycles.samples = 28
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 576
    scene.render.filepath = str(MAPS_DIR / "kalbar_parcel_aerial_forest.png")
    bpy.ops.render.render(write_still=True)

    print(f"KALBAR_PARCEL_RENDERS_OK entities={len(manifest['entities'])}")


if __name__ == "__main__":
    main()
