"""Build 1:1 metric 3D base terrain mesh (.glb) and oblique Cycles CPU aerial preview.

Usage:
  blender --background --python tools/build_parcel_terrain_glb.py
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

REPO_ROOT = Path(__file__).resolve().parent.parent
TERRAIN_DIR = REPO_ROOT / "world" / "terrain"
MAPS_DIR = REPO_ROOT / "world" / "maps"
GEO_ANCHOR_PATH = REPO_ROOT / "world" / "geo_anchor.json"


def main() -> None:
    meta = json.loads((TERRAIN_DIR / "parcel_1km_metadata.json").read_text())
    anchor = json.loads(GEO_ANCHOR_PATH.read_text())
    size_m = float(meta["size_m"])
    res_src = int(meta["resolution"][0])
    dem = np.fromfile(TERRAIN_DIR / "parcel_1km_heightmap.raw", dtype=np.float32).reshape((res_src, res_src))
    origin_elev = float(anchor["origin"]["elevation_m"])
    parcel_local = anchor["initial_parcel"]["parcel_polygon_local_m"]

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0

    # Build 129 x 129 subdivided terrain mesh (1,024 m x 1,024 m, 8 m quad spacing)
    grid_n = 129
    half = size_m * 0.5
    step_idx = (res_src - 1) // (grid_n - 1)
    dem_sub = dem[::step_idx, ::step_idx]  # row 0 = North (+Y in Blender), col 0 = West (-X in Blender)

    verts = []
    uvs = []
    faces = []
    for r in range(grid_n):
        y = half - (r / (grid_n - 1)) * size_m
        v_coord = 1.0 - (r / (grid_n - 1))
        for c in range(grid_n):
            x = -half + (c / (grid_n - 1)) * size_m
            u_coord = c / (grid_n - 1)
            z = float(dem_sub[r, c] - origin_elev)
            verts.append((x, y, z))
            uvs.append((u_coord, v_coord))

    for r in range(grid_n - 1):
        for c in range(grid_n - 1):
            i0 = r * grid_n + c
            i1 = i0 + 1
            i2 = i0 + grid_n + 1
            i3 = i0 + grid_n
            # CCW winding looking down +Z -> normal points +Z
            faces.append((i0, i3, i2, i1))

    mesh = bpy.data.meshes.new("Parcel1kmTerrainMesh")
    mesh.from_pydata(verts, [], faces)
    mesh.update()

    uv_layer = mesh.uv_layers.new(name="UVMap")
    for poly in mesh.polygons:
        for loop_idx in poly.loop_indices:
            v_idx = mesh.loops[loop_idx].vertex_index
            uv_layer.data[loop_idx].uv = uvs[v_idx]

    obj = bpy.data.objects.new("Parcel1kmTerrain", mesh)
    scene.collection.objects.link(obj)
    for p in mesh.polygons:
        p.use_smooth = True

    # Satellite orthophoto PBR material (matte vegetation/soil roughness ~0.88)
    sat_path = TERRAIN_DIR / "parcel_1km_satellite.png"
    mat = bpy.data.materials.new("ParcelSatelliteMat")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex_node = nt.nodes.new("ShaderNodeTexImage")
    tex_img = bpy.data.images.load(str(sat_path))
    tex_img.colorspace_settings.name = "sRGB"
    tex_node.image = tex_img
    nt.links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.88
    obj.data.materials.append(mat)

    # Export clean 1:1 terrain mesh (.glb) without floating annotation ribbon
    out_glb = TERRAIN_DIR / "parcel_1km_base.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(out_glb),
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_normals=True,
        export_tangents=True,
        export_texcoords=True,
        export_materials="EXPORT",
    )

    # Add luminous parcel boundary ribbon strictly for aerial visual preview
    curve_data = bpy.data.curves.new("ParcelBorderCurve", type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.bevel_depth = 1.6
    curve_data.bevel_resolution = 2
    spline = curve_data.splines.new("POLY")
    spline.points.add(len(parcel_local) - 1)
    for i, (lx, ly) in enumerate(parcel_local):
        # Sample terrain height at boundary vertex
        c_idx = int(np.clip(round((lx + half) / size_m * (res_src - 1)), 0, res_src - 1))
        r_idx = int(np.clip(round((half - ly) / size_m * (res_src - 1)), 0, res_src - 1))
        lz = float(dem[r_idx, c_idx] - origin_elev) + 2.5
        spline.points[i].co = (lx, ly, lz, 1.0)
    border_obj = bpy.data.objects.new("ParcelBorder", curve_data)
    bmat = bpy.data.materials.new("BorderEmissive")
    bmat.use_nodes = True
    bbsdf = bmat.node_tree.nodes.get("Principled BSDF")
    bbsdf.inputs["Base Color"].default_value = (0.0, 0.95, 1.0, 1.0)
    bbsdf.inputs["Emission Color"].default_value = (0.0, 0.95, 1.0, 1.0)
    bbsdf.inputs["Emission Strength"].default_value = 3.5
    border_obj.data.materials.append(bmat)
    scene.collection.objects.link(border_obj)

    # Physical Nishita sky tuned to tropical equatorial morning sunlight
    world = bpy.data.worlds.new("EquatorialSky")
    scene.world = world
    world.use_nodes = True
    wnt = world.node_tree
    wnt.nodes.clear()
    bg = wnt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.25
    sky = wnt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "NISHITA"
    sky.sun_disc = True
    sky.sun_elevation = math.radians(32.0)
    sky.sun_rotation = math.radians(105.0)
    sky.altitude = origin_elev
    sky.air_density = 1.2
    sky.dust_density = 1.4
    out_w = wnt.nodes.new("ShaderNodeOutputWorld")
    wnt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    wnt.links.new(bg.outputs["Background"], out_w.inputs["Surface"])

    # Oblique hero aerial camera (looking NW across the 380m x 170m parcel)
    cam_data = bpy.data.cameras.new("AerialCam")
    cam_data.lens = 35.0
    cam_data.clip_start = 0.5
    cam_data.clip_end = 5000.0
    cam_obj = bpy.data.objects.new("AerialCam", cam_data)
    scene.collection.objects.link(cam_obj)
    cam_obj.location = (360.0, -490.0, 290.0)
    target = Vector((0.0, 0.0, 2.0))
    cam_obj.rotation_euler = (target - cam_obj.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam_obj

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 24
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.use_denoising = False
    scene.render.resolution_x = 800
    scene.render.resolution_y = 500
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(MAPS_DIR / "parcel_3d_preview.png")
    try:
        scene.view_settings.view_transform = "AgX"
    except Exception:
        scene.view_settings.view_transform = "Filmic"
    scene.view_settings.exposure = 0.0

    bpy.ops.render.render(write_still=True)
    print(f"PARCEL_3D_BUILD_OK glb={out_glb}")


if __name__ == "__main__":
    main()
