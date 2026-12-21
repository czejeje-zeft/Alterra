"""Headless Blender 4 Studio QA & Cycles CPU Turntable Renderer.

Usage:
  blender --background --python studio_qa.py -- \
    --input path/to/asset.glb \
    --output path/to/qa_render.png \
    --samples 32 --res 640x480
"""

import argparse
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    parser = argparse.ArgumentParser(description="Blender 4 headless asset QA renderer")
    parser.add_argument("--input", required=True, help="Input .glb/.gltf/.fbx/.obj/.blend path")
    parser.add_argument("--output", required=True, help="Output PNG render path")
    parser.add_argument("--samples", type=int, default=32, help="Cycles CPU sample count")
    parser.add_argument("--res", default="640x480", help="Resolution WxH")
    parser.add_argument("--json-out", default=None, help="Optional JSON metrics report path")
    return parser.parse_args(argv)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def import_asset(filepath: Path):
    ext = filepath.suffix.lower()
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=str(filepath))
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(filepath))
    elif ext == ".obj":
        if hasattr(bpy.ops.wm, "obj_import"):
            bpy.ops.wm.obj_import(filepath=str(filepath))
        else:
            bpy.ops.import_scene.obj(filepath=str(filepath))
    elif ext == ".blend":
        bpy.ops.wm.open_mainfile(filepath=str(filepath))
    else:
        raise ValueError(f"Unsupported input format: {ext}")


def compute_bounds_and_metrics():
    mesh_objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not mesh_objs:
        raise RuntimeError("No mesh objects found in imported asset.")

    min_v = Vector((float("inf"), float("inf"), float("inf")))
    max_v = Vector((float("-inf"), float("-inf"), float("-inf")))
    total_verts = 0
    total_tris = 0
    meshes_report = []

    depsgraph = bpy.context.evaluated_depsgraph_get()
    for obj in mesh_objs:
        for corner in obj.bound_box:
            wc = obj.matrix_world @ Vector(corner)
            min_v.x = min(min_v.x, wc.x)
            min_v.y = min(min_v.y, wc.y)
            min_v.z = min(min_v.z, wc.z)
            max_v.x = max(max_v.x, wc.x)
            max_v.y = max(max_v.y, wc.y)
            max_v.z = max(max_v.z, wc.z)

        eval_obj = obj.evaluated_get(depsgraph)
        me = eval_obj.to_mesh()
        me.calc_loop_triangles()
        n_verts = len(me.vertices)
        n_tris = len(me.loop_triangles)
        has_uv = len(me.uv_layers) > 0
        eval_obj.to_mesh_clear()

        total_verts += n_verts
        total_tris += n_tris
        meshes_report.append(
            {
                "name": obj.name,
                "vertices": n_verts,
                "triangles": n_tris,
                "has_uv": has_uv,
                "scale": [round(s, 5) for s in obj.scale],
                "materials": [m.name for m in obj.data.materials if m],
            }
        )

    size = max_v - min_v
    center = (min_v + max_v) * 0.5
    return {
        "mesh_count": len(mesh_objs),
        "total_vertices": total_verts,
        "total_triangles": total_tris,
        "bounds_min_m": [round(min_v.x, 5), round(min_v.y, 5), round(min_v.z, 5)],
        "bounds_max_m": [round(max_v.x, 5), round(max_v.y, 5), round(max_v.z, 5)],
        "dimensions_m": [round(size.x, 5), round(size.y, 5), round(size.z, 5)],
        "center_m": [round(center.x, 5), round(center.y, 5), round(center.z, 5)],
        "meshes": meshes_report,
    }, center, size


def add_area_light(name, location, target, energy, size, color=(1.0, 1.0, 1.0)):
    light_data = bpy.data.lights.new(name=name, type="AREA")
    light_data.energy = energy
    light_data.size = size
    light_data.color = color
    light_obj = bpy.data.objects.new(name=name, object_data=light_data)
    bpy.context.scene.collection.objects.link(light_obj)
    light_obj.location = location
    direction = target - light_obj.location
    light_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return light_obj


def setup_studio(center: Vector, size: Vector):
    radius = max(size.x, size.y, size.z, 0.25)
    dist = radius * 3.0

    # Neutral world background
    world = bpy.data.worlds.new("QA_World")
    bpy.context.scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.14, 0.15, 0.17, 1.0)
        bg.inputs[1].default_value = 0.8

    # Ground plane sitting just below bounding box bottom
    floor_z = center.z - size.z * 0.5
    bpy.ops.mesh.primitive_plane_add(size=radius * 20.0, location=(center.x, center.y, floor_z))
    floor = bpy.context.active_object
    floor.name = "QA_StudioFloor"
    floor_mat = bpy.data.materials.new("QA_FloorMat")
    floor_mat.use_nodes = True
    bsdf = floor_mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.18, 0.18, 0.19, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.85
    floor.data.materials.append(floor_mat)

    # Calibrated 3-point studio lighting scaled by inverse-square law
    power_scale = max(1.0, (dist / 3.0) ** 2)
    add_area_light(
        "KeyLight",
        center + Vector((dist * 0.9, -dist * 0.9, dist * 0.9)),
        center,
        energy=180.0 * power_scale,
        size=radius * 1.4,
        color=(1.0, 0.96, 0.90),
    )
    add_area_light(
        "FillLight",
        center + Vector((-dist * 1.1, -dist * 0.6, dist * 0.5)),
        center,
        energy=65.0 * power_scale,
        size=radius * 2.0,
        color=(0.82, 0.90, 1.0),
    )
    add_area_light(
        "RimLight",
        center + Vector((-dist * 0.2, dist * 1.2, dist * 0.8)),
        center,
        energy=140.0 * power_scale,
        size=radius * 1.1,
        color=(1.0, 1.0, 1.0),
    )

    # Camera framed at 3/4 hero angle
    cam_data = bpy.data.cameras.new("QA_Camera")
    cam_data.lens = 50.0  # Standard human/studio focal length (no wide distortion)
    cam_data.clip_start = max(0.01, radius * 0.01)
    cam_data.clip_end = max(500.0, radius * 100.0)
    cam_obj = bpy.data.objects.new("QA_Camera", cam_data)
    bpy.context.scene.collection.objects.link(cam_obj)
    cam_obj.location = center + Vector((dist * 0.85, -dist * 1.05, dist * 0.55))
    cam_obj.rotation_euler = (center - cam_obj.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = cam_obj


def configure_cycles(output_path: Path, samples: int, width: int, height: int):
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.use_denoising = False
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(output_path)

    try:
        scene.view_settings.view_transform = "AgX"
    except Exception:
        scene.view_settings.view_transform = "Filmic"
    scene.view_settings.exposure = 0.0


def main():
    args = parse_args()
    input_path = Path(args.input).resolve()
    output_path = Path(args.output).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    width, height = [int(x) for x in args.res.lower().split("x")]

    clear_scene()
    import_asset(input_path)
    metrics, center, size = compute_bounds_and_metrics()
    setup_studio(center, size)
    configure_cycles(output_path, args.samples, width, height)

    bpy.ops.render.render(write_still=True)

    print("STUDIO_QA_METRICS=" + json.dumps(metrics, indent=2))
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
