"""Alterra Graphics Overhaul — Wave 1: Convert Real CC0 Poly Haven Photogrammetry into Active SI GLBs.

Replaces procedural flora, hand tools, and nursery props at their exact existing repo paths:
  - 8 active flora GLBs in `assets/exports/glb/flora/` (with COLOR_0 vertex wind weights!)
  - 8 active hand tool & nursery GLBs in `assets/exports/glb/{tools,construction,agronomy}/`

Uses JPEG quality=90 inside exported GLBs to preserve crisp 2K photogrammetry detail while keeping repo sleek.
Usage:
  blender --background --python tools/rebuild_photoreal_glbs.py
"""

from __future__ import annotations

import math
from pathlib import Path

import bpy
from mathutils import Vector

REPO_ROOT = Path(__file__).resolve().parent.parent
CACHE_MODELS = REPO_ROOT / "assets" / "photogrammetry_cache" / "models"
OUT_FLORA = REPO_ROOT / "assets" / "exports" / "glb" / "flora"
OUT_TOOLS = REPO_ROOT / "assets" / "exports" / "glb" / "tools"
OUT_CONST = REPO_ROOT / "assets" / "exports" / "glb" / "construction"
OUT_AGRO = REPO_ROOT / "assets" / "exports" / "glb" / "agronomy"

# (src_ids, dest_path, target_dim, dim_mode ('height'|'max'), bake_wind, is_low_brush, max_tris)
TARGETS = [
    # --- 8 Active Wilderness Flora GLBs (COLOR_0 wind weights required by kalbar_foliage_wind.gdshader) ---
    (["island_tree_01"], OUT_FLORA / "meranti_shorea.glb", 17.5, "height", True, False, 110000),
    (["island_tree_02"], OUT_FLORA / "pulai_ramin.glb", 14.5, "height", True, False, 100000),
    (["jacaranda_tree"], OUT_FLORA / "nibung_palm.glb", 13.0, "height", True, False, 115000),
    (["tree_small_02"], OUT_FLORA / "mahang_pioneer.glb", 7.8, "height", True, False, 90000),
    (["dead_tree_trunk_02"], OUT_FLORA / "fallen_meranti_log.glb", 4.2, "max", True, False, 60000),
    (["fern_02"], OUT_FLORA / "pakis_hutan.glb", 1.25, "max", True, True, 0),
    (["anthurium_botany_01", "calathea_orbifolia_01"], OUT_FLORA / "karamunting_semak.glb", 1.35, "max", True, True, 60000),
    (["grass_medium_02"], OUT_FLORA / "rumput_rawa_semak.glb", 0.68, "max", True, True, 0),
    # --- 8 Active Hand Tools & Nursery GLBs (exact 1:1 SI max dimension!) ---
    (["wooden_axe_03"], OUT_TOOLS / "kapak_tebang.glb", 0.82, "max", False, False, 0),
    (["handsaw_wood"], OUT_CONST / "hand_saw_kalbar.glb", 0.56, "max", False, False, 0),
    (["cross_pein_hammer"], OUT_CONST / "claw_hammer_kalbar.glb", 0.34, "max", False, False, 0),
    (["trowel_01"], OUT_CONST / "mason_trowel_cetok.glb", 0.29, "max", False, False, 0),
    (["watering_can_metal_01"], OUT_AGRO / "watering_can_gembor_10l.glb", 0.48, "max", False, False, 0),
    (["seeding_tray_01"], OUT_AGRO / "nursery_polybag_tray.glb", 0.58, "max", False, False, 0),
    (["compost_bag_02"], OUT_AGRO / "compost_sack_25kg.glb", 0.66, "max", False, False, 0),
    (["wooden_crate_01"], OUT_AGRO / "seed_bank_crate_32.glb", 0.58, "max", False, False, 0),
]


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.unit_settings.system = "METRIC"
    s.unit_settings.scale_length = 1.0


def find_gltf(model_id: str) -> Path:
    d = CACHE_MODELS / model_id
    cands = sorted(d.glob("*.gltf"))
    if not cands:
        raise FileNotFoundError(f"Missing .gltf for {model_id} in {d}")
    return cands[0]


def world_bounds(meshes: list[bpy.types.Object]) -> tuple[Vector, Vector]:
    bpy.context.view_layer.update()
    mn = Vector((1e18, 1e18, 1e18))
    mx = Vector((-1e18, -1e18, -1e18))
    for o in meshes:
        mw = o.matrix_world
        for corner in o.bound_box:
            wc = mw @ Vector(corner)
            mn.x = min(mn.x, wc.x); mn.y = min(mn.y, wc.y); mn.z = min(mn.z, wc.z)
            mx.x = max(mx.x, wc.x); mx.y = max(mx.y, wc.y); mx.z = max(mx.z, wc.z)
    return mn, mx


def bake_wind_vertex_colors(meshes: list[bpy.types.Object], z_min: float, z_max: float, is_low_brush: bool) -> None:
    """Bake COLOR_0 attribute: R=height bend, G=outer canopy/leaf flutter, B=1.0, A=1.0."""
    span_z = max(z_max - z_min, 0.05)
    # Find max horizontal radius from center for flutter weight
    cx = 0.0
    cy = 0.0
    max_r = 0.1
    for o in meshes:
        mw = o.matrix_world
        for v in o.data.vertices:
            wc = mw @ v.co
            r = math.hypot(wc.x - cx, wc.y - cy)
            if r > max_r:
                max_r = r

    for o in meshes:
        me = o.data
        mw = o.matrix_world
        if "COLOR_0" in me.color_attributes:
            me.color_attributes.remove(me.color_attributes["COLOR_0"])
        ca = me.color_attributes.new(name="COLOR_0", type="BYTE_COLOR", domain="CORNER")
        verts = me.vertices
        for loop in me.loops:
            wc = mw @ verts[loop.vertex_index].co
            h_norm = max(0.0, min(1.0, (wc.z - z_min) / span_z))
            r_norm = max(0.0, min(1.0, math.hypot(wc.x - cx, wc.y - cy) / max_r))
            bend = h_norm ** 1.35 if is_low_brush else h_norm ** 1.85
            flutter = min(1.0, 0.25 * h_norm + 0.75 * r_norm) * (1.0 if h_norm > 0.12 else 0.0)
            ca.data[loop.index].color = (bend, flutter, 1.0, 1.0)
        me.color_attributes.active_color = ca
        me.color_attributes.render_color_index = list(me.color_attributes).index(ca)


def normalize_alpha_clip() -> None:
    """Ensure foliage materials with alpha textures export cleanly in glTF (MASK cutoff)."""
    for mat in bpy.data.materials:
        if not mat.use_nodes:
            continue
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf and bsdf.inputs["Alpha"].is_linked:
            mat.surface_render_method = "DITHERED" if hasattr(mat, "surface_render_method") else "DITHERED"
            # Also hint glTF exporter via alpha threshold if supported
            if hasattr(mat, "blend_method"):
                mat.blend_method = "CLIP"
                mat.alpha_threshold = 0.42


def export_entry(src_ids: list[str], dest: Path, target_dim: float, dim_mode: str, bake_wind: bool, is_low_brush: bool, max_tris: int) -> None:
    reset_scene()
    all_meshes: list[bpy.types.Object] = []
    for idx, sid in enumerate(src_ids):
        gp = find_gltf(sid)
        before = set(bpy.context.scene.objects)
        bpy.ops.import_scene.gltf(filepath=str(gp))
        imported = [o for o in bpy.context.scene.objects if o not in before]
        if idx > 0:
            for o in imported:
                if o.parent is None:
                    o.location.x += 0.34
                    o.location.y += 0.18
                    o.rotation_euler.z += 0.85
        all_meshes.extend([o for o in imported if o.type == "MESH"])

    # Game-ready decimation for ultra-dense multi-million-tri scanned trees (keeps repo under GitHub 100MB limit!)
    if max_tris > 0:
        total_polys = sum(len(o.data.polygons) for o in all_meshes)
        if total_polys > max_tris:
            ratio = max(0.025, max_tris / float(total_polys))
            for o in all_meshes:
                if len(o.data.polygons) < 800:
                    continue
                mod = o.modifiers.new("Dec", "DECIMATE")
                mod.decimate_type = "COLLAPSE"
                mod.ratio = ratio
                mod.use_collapse_triangulate = False
                bpy.context.view_layer.objects.active = o
                bpy.ops.object.modifier_apply(modifier="Dec")

    root = bpy.data.objects.new("Root", None)
    bpy.context.scene.collection.objects.link(root)
    for o in bpy.context.scene.objects:
        if o != root and o.parent is None:
            o.parent = root
    bpy.context.view_layer.update()

    mn, mx = world_bounds(all_meshes)
    ext = mx - mn
    cur = max(ext.z, 1e-4) if dim_mode == "height" else max(ext.x, ext.y, ext.z, 1e-4)
    sc = target_dim / cur
    root.scale = (sc, sc, sc)
    bpy.context.view_layer.update()

    mn, mx = world_bounds(all_meshes)
    root.location.x -= (mn.x + mx.x) * 0.5
    root.location.y -= (mn.y + mx.y) * 0.5
    root.location.z -= mn.z
    bpy.context.view_layer.update()

    mn, mx = world_bounds(all_meshes)
    if bake_wind:
        bake_wind_vertex_colors(all_meshes, mn.z, mx.z, is_low_brush)
    normalize_alpha_clip()

    dest.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for o in all_meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = all_meshes[0]
    bpy.ops.export_scene.gltf(
        filepath=str(dest),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_normals=True,
        export_texcoords=True,
        export_attributes=True,
        export_materials="EXPORT",
        export_image_format="JPEG",
        export_jpeg_quality=88,
    )
    tris_out = sum(len(o.data.polygons) for o in all_meshes)
    print(f"[GLB] {dest.relative_to(REPO_ROOT)} ({dest.stat().st_size / 1024 / 1024:.2f} MB, {tris_out} polys) ext={(mx - mn).x:.2f}x{(mx - mn).y:.2f}x{(mx - mn).z:.2f}m min_z={mn.z:.4f}")


def main() -> None:
    for entry in TARGETS:
        export_entry(*entry)
    print(f"REBUILD_PHOTOREAL_GLBS_OK count={len(TARGETS)}")


if __name__ == "__main__":
    main()
