"""Alterra Graphics Overhaul — Wave 2: Convert CC0 Poly Haven Models, Re-Skin Master GLBs & Stage WebGPU Assets.

1. Converts 9 direct CC0 Poly Haven 3D models into grounded 1:1 SI GLBs in `assets/exports/glb/`.
2. Re-skins existing heavy machinery, masonry, lumber, formwork, rebar & livestock master GLBs using
   pre-tinted real 2K scanned Poly Haven PBR textures (no Blender ShaderNodeMix — 100% glTF 2.0 native!).
3. Optimizes & stages all Wave 2 GLBs + all 5 SI JSON catalogs into `web/public/` (< 58 MB total).

Usage:
  ~/.venvs/gamedev/bin/python tools/rebuild_wave2_photoreal.py
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
CACHE_MODELS = REPO_ROOT / "assets" / "photogrammetry_cache" / "models"
CACHE_TEX = REPO_ROOT / "assets" / "photogrammetry_cache" / "textures"
TINT_CACHE = REPO_ROOT / "assets" / "photogrammetry_cache" / "tinted_wave2"
EXPORTS = REPO_ROOT / "assets" / "exports" / "glb"
WEB_PUBLIC = REPO_ROOT / "web" / "public"
WEB_ASSETS = WEB_PUBLIC / "assets"
WEB_DATA = WEB_PUBLIC / "data"


def find_tex_map(tex_id: str, kind: str) -> Path | None:
    d = CACHE_TEX / tex_id
    if not d.exists():
        return None
    cands = sorted(d.glob(f"*_{kind.lower()}_*"))
    return cands[0] if cands else None


def make_tinted_albedo(tex_id: str, out_name: str, rgb_mul: tuple[float, float, float], bias: float = 0.0, desat: float = 0.65) -> Path:
    """Pre-tint scanned Poly Haven diffuse map in PIL so glTF 2.0 keeps real wear/rust/grain without Mix nodes."""
    TINT_CACHE.mkdir(parents=True, exist_ok=True)
    out = TINT_CACHE / f"{out_name}.jpg"
    src = find_tex_map(tex_id, "diffuse")
    if src is None:
        raise FileNotFoundError(f"Missing diffuse map for {tex_id}")
    im = Image.open(src).convert("RGB").resize((1024, 1024), Image.Resampling.LANCZOS)
    arr = np.asarray(im, dtype=np.float32) / 255.0
    lum = (0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2])[..., None]
    base = arr * (1.0 - desat) + lum * desat
    # Boost surface micro-contrast around median so paint wear reads crisply under AgX
    base = np.clip((base - 0.5) * 1.18 + 0.62, 0.15, 1.0)
    tinted = np.clip(base * np.array(rgb_mul, dtype=np.float32)[None, None, :] + bias, 0.03, 0.94)
    Image.fromarray((tinted * 255.0).astype(np.uint8), mode="RGB").save(out, quality=90)
    return out


def make_normal_rough_copy(tex_id: str) -> tuple[Path | None, Path | None]:
    """Return 1024px JPEG normal & roughness paths (extracts roughness G from ARM if needed)."""
    TINT_CACHE.mkdir(parents=True, exist_ok=True)
    nrm_src = find_tex_map(tex_id, "nor_gl")
    nrm_out = None
    if nrm_src:
        nrm_out = TINT_CACHE / f"{tex_id}_nor.jpg"
        if not nrm_out.exists():
            Image.open(nrm_src).convert("RGB").resize((1024, 1024), Image.Resampling.LANCZOS).save(nrm_out, quality=90)
    rgh_out = TINT_CACHE / f"{tex_id}_rough.jpg"
    if not rgh_out.exists():
        arm_src = find_tex_map(tex_id, "arm")
        rgh_src = find_tex_map(tex_id, "rough")
        if arm_src:
            arm = Image.open(arm_src).convert("RGB").resize((1024, 1024), Image.Resampling.LANCZOS)
            g = arm.split()[1]
            g.save(rgh_out, quality=88)
        elif rgh_src:
            Image.open(rgh_src).convert("L").resize((1024, 1024), Image.Resampling.LANCZOS).save(rgh_out, quality=88)
        else:
            rgh_out = None
    return nrm_out, (rgh_out if rgh_out and rgh_out.exists() else None)


def prepare_all_tinted_maps() -> dict[str, dict]:
    """Build all glTF-native scanned PBR map bundles."""
    specs = {
        "exc_yellow": ("rusty_painted_metal", (0.93, 0.72, 0.14), 0.0, 0.85, 0.25),
        "molen_orange": ("rusty_painted_metal", (0.92, 0.40, 0.10), 0.0, 0.85, 0.22),
        "arco_teal": ("rusty_painted_metal", (0.14, 0.48, 0.44), 0.0, 0.80, 0.25),
        "stamper_yellow": ("rusty_painted_metal", (0.88, 0.68, 0.12), 0.0, 0.82, 0.28),
        "saw_orange": ("rusty_painted_metal", (0.92, 0.31, 0.08), 0.0, 0.85, 0.15),
        "dark_steel": ("metal_plate_02", (0.28, 0.30, 0.32), 0.0, 0.75, 0.85),
        "brushed_steel": ("metal_plate_02", (0.64, 0.66, 0.68), 0.0, 0.85, 0.90),
        "rubber_track": ("rubberized_track", (0.16, 0.16, 0.17), 0.0, 0.85, 0.0),
        "rebar_rust": ("rust_coarse_01", (0.58, 0.34, 0.24), 0.0, 0.20, 0.72),
        "red_brick": ("red_bricks_04", (0.95, 0.86, 0.82), 0.0, 0.0, 0.0),
        "batako_conc": ("concrete_block_wall_02", (0.92, 0.92, 0.90), 0.0, 0.10, 0.0),
        "meranti_wood": ("brown_planks_07", (0.86, 0.62, 0.42), 0.0, 0.18, 0.0),
        "pallet_wood": ("brown_planks_07", (0.78, 0.64, 0.48), 0.0, 0.12, 0.0),
        "plywood_raw": ("plywood", (0.92, 0.84, 0.70), 0.0, 0.0, 0.0),
        "leather_micro": ("brown_leather", (1.0, 1.0, 1.0), 0.0, 0.0, 0.0),
    }
    out = {}
    for k, (tex_id, mul, bias, desat, metal) in specs.items():
        alb = make_tinted_albedo(tex_id, k, mul, bias, desat) if k != "leather_micro" else None
        nrm, rgh = make_normal_rough_copy(tex_id)
        out[k] = {
            "albedo": str(alb) if alb else None,
            "normal": str(nrm) if nrm else None,
            "rough": str(rgh) if rgh else None,
            "metallic": metal,
        }
    return out


def run_blender_wave2(tex_bundles: dict[str, dict]) -> None:
    import json

    cfg_path = TINT_CACHE / "wave2_cfg.json"
    cfg_path.write_text(json.dumps(tex_bundles, indent=2), encoding="utf-8")

    blender_code = r"""
import json, bpy
from pathlib import Path
from mathutils import Vector

root = Path.cwd()
cache_models = root / "assets" / "photogrammetry_cache" / "models"
exports = root / "assets" / "exports" / "glb"
bundles = json.loads((root / "assets" / "photogrammetry_cache" / "tinted_wave2" / "wave2_cfg.json").read_text())

def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.unit_settings.system = "METRIC"
    s.unit_settings.scale_length = 1.0

def world_bounds(meshes):
    bpy.context.view_layer.update()
    mn = Vector((1e18, 1e18, 1e18))
    mx = Vector((-1e18, -1e18, -1e18))
    for o in meshes:
        mw = o.matrix_world
        for c in o.bound_box:
            wc = mw @ Vector(c)
            mn.x = min(mn.x, wc.x); mn.y = min(mn.y, wc.y); mn.z = min(mn.z, wc.z)
            mx.x = max(mx.x, wc.x); mx.y = max(mx.y, wc.y); mx.z = max(mx.z, wc.z)
    return mn, mx

def ground_and_scale(meshes, target_dim, mode="max"):
    bpy.ops.object.select_all(action='DESELECT')
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    mn, mx = world_bounds(meshes)
    ext = mx - mn
    cur = ext.z if mode == "height" else max(ext.x, ext.y, ext.z)
    sc = target_dim / max(cur, 1e-4)
    for o in meshes:
        o.scale = o.scale * sc
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    mn, mx = world_bounds(meshes)
    cx = (mn.x + mx.x) * 0.5
    cy = (mn.y + mx.y) * 0.5
    for o in meshes:
        o.location.x -= cx
        o.location.y -= cy
        o.location.z -= mn.z
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
    mn2, mx2 = world_bounds(meshes)
    return mn2, mx2

def export_glb(out_path):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(out_path),
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_normals=True,
        export_texcoords=True,
        export_attributes=True,
        export_materials="EXPORT",
        export_image_format="JPEG",
        export_jpeg_quality=88,
    )
    print(f"[GLB] {out_path.relative_to(root)} ({out_path.stat().st_size / 1024 / 1024:.2f} MB)")

# 1. Direct CC0 Poly Haven 3D Model Replacements & Additions
direct = [
    ("cement_bag", exports / "construction" / "cement_sack_50kg.glb", 0.72, "max"),
    ("compost_bags", exports / "agronomy" / "dolomite_sack_50kg.glb", 0.75, "max"),
    ("rusted_spade_01", exports / "tools" / "cangkul_kalbar.glb", 1.12, "max"),
    ("Barrel_02", exports / "construction" / "water_drum_200l.glb", 0.90, "height"),
    ("metal_jerrycan_green", exports / "construction" / "diesel_jerrycan_20l.glb", 0.47, "height"),
    ("portable_generator", exports / "construction" / "portable_generator_5kw.glb", 0.78, "max"),
    ("planter_box_03", exports / "agronomy" / "nursery_planter_bed.glb", 1.20, "max"),
    ("wooden_bucket_01", exports / "agronomy" / "wooden_feed_bucket.glb", 0.34, "height"),
    ("tree_stump_01", exports / "flora" / "felled_tree_stump.glb", 0.78, "max"),
]

for mid, out_p, dim, mode in direct:
    reset_scene()
    gltfs = sorted((cache_models / mid).glob("*.gltf"))
    if not gltfs:
        raise FileNotFoundError(f"Missing gltf for {mid}")
    bpy.ops.import_scene.gltf(filepath=str(gltfs[0]))
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    mn, mx = ground_and_scale(meshes, dim, mode)
    print(f"  [DIRECT] {mid} -> {out_p.name} min_z={mn.z:.4f} max={tuple(round(x, 3) for x in mx)}")
    export_glb(out_p)

# 2. Re-skin existing machinery, masonry, lumber, formwork, rebar & livestock master GLBs
def ensure_uv(meshes):
    for o in meshes:
        if not o.data.uv_layers:
            bpy.ops.object.select_all(action='DESELECT')
            o.select_set(True)
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='SELECT')
            bpy.ops.uv.cube_project(cube_size=1.2)
            bpy.ops.object.mode_set(mode='OBJECT')

def apply_bundle(mat, bkey, normal_strength=0.85, keep_existing_albedo=False, uv_scale=1.0):
    if not mat or not mat.use_nodes:
        return
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if not bsdf:
        return
    b = bundles[bkey]
    uv_node = nt.nodes.new('ShaderNodeTexCoord')
    mapping = nt.nodes.new('ShaderNodeMapping')
    mapping.inputs['Scale'].default_value = (uv_scale, uv_scale, uv_scale)
    nt.links.new(uv_node.outputs['UV'], mapping.inputs['Vector'])

    if b["albedo"] and not keep_existing_albedo:
        img = bpy.data.images.load(b["albedo"], check_existing=True)
        img.colorspace_settings.name = 'sRGB'
        tex = nt.nodes.new('ShaderNodeTexImage')
        tex.image = img
        nt.links.new(mapping.outputs['Vector'], tex.inputs['Vector'])
        nt.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
        bsdf.inputs['Metallic'].default_value = float(b["metallic"])

    if b["rough"]:
        r_img = bpy.data.images.load(b["rough"], check_existing=True)
        r_img.colorspace_settings.name = 'Non-Color'
        r_tex = nt.nodes.new('ShaderNodeTexImage')
        r_tex.image = r_img
        nt.links.new(mapping.outputs['Vector'], r_tex.inputs['Vector'])
        nt.links.new(r_tex.outputs['Color'], bsdf.inputs['Roughness'])

    if b["normal"]:
        n_img = bpy.data.images.load(b["normal"], check_existing=True)
        n_img.colorspace_settings.name = 'Non-Color'
        n_tex = nt.nodes.new('ShaderNodeTexImage')
        n_tex.image = n_img
        n_map = nt.nodes.new('ShaderNodeNormalMap')
        n_map.inputs['Strength'].default_value = normal_strength
        nt.links.new(mapping.outputs['Vector'], n_tex.inputs['Vector'])
        nt.links.new(n_tex.outputs['Color'], n_map.inputs['Color'])
        nt.links.new(n_map.outputs['Normal'], bsdf.inputs['Normal'])

reskins = [
    (exports / "machinery" / "mini_excavator_3500kg.glb", {
        "ExcYellow": ("exc_yellow", 0.9, False, 1.4),
        "ExcDarkSteel": ("dark_steel", 0.75, False, 1.8),
        "ExcRubber": ("rubber_track", 1.0, False, 3.2),
    }),
    (exports / "machinery" / "molen_cor_350l.glb", {
        "MolenOrange": ("molen_orange", 0.9, False, 1.8),
        "MolenSteel": ("brushed_steel", 0.7, False, 2.0),
        "MolenTire": ("rubber_track", 0.9, False, 3.0),
    }),
    (exports / "machinery" / "gerobak_arco_90l.glb", {
        "ArcoRed": ("arco_teal", 0.85, False, 1.8),
        "ArcoSteel": ("brushed_steel", 0.7, False, 2.2),
        "ArcoTire": ("rubber_track", 0.9, False, 3.0),
    }),
    (exports / "machinery" / "stamper_kodok_90kg.glb", {
        "StamperYel": ("stamper_yellow", 0.85, False, 1.8),
        "StamperPlate": ("dark_steel", 0.8, False, 2.2),
        "StamperSteel": ("brushed_steel", 0.65, False, 2.0),
        "StamperGrip": ("rubber_track", 0.85, False, 2.5),
    }),
    (exports / "machinery" / "chainsaw_pro_62cc.glb", {
        "SawOrg": ("saw_orange", 0.75, False, 2.0),
        "SawDark": ("rubber_track", 0.75, False, 2.5),
        "SawBar": ("brushed_steel", 0.6, False, 2.5),
    }),
    (exports / "construction" / "brick_pallet_bata.glb", {
        "BataMerah": ("red_brick", 0.95, False, 1.8),
        "PalletWood": ("pallet_wood", 0.9, False, 1.5),
    }),
    (exports / "construction" / "batako_stack.glb", {
        "BatakoConcrete": ("batako_conc", 0.95, False, 1.6),
    }),
    (exports / "construction" / "lumber_stack_meranti.glb", {
        "MerantiSawn": ("meranti_wood", 0.85, False, 1.4),
        "Sticker": ("plywood_raw", 0.75, False, 1.4),
    }),
    (exports / "construction" / "formwork_sloof_module.glb", {
        "BekistingPly": ("plywood_raw", 0.85, False, 1.4),
        "KasoWood": ("meranti_wood", 0.85, False, 1.5),
        "CageRebar": ("rebar_rust", 0.95, False, 2.6),
    }),
    (exports / "construction" / "rebar_bundle_d10.glb", {
        "RebarSteel": ("rebar_rust", 0.95, False, 3.0),
        "BendratWire": ("brushed_steel", 0.7, False, 2.5),
    }),
    # Livestock: keep original anatomical coat colors, inject real scanned leather/hide micro-normal & roughness!
    (exports / "livestock" / "sapi_bali.glb", {
        "BaliHide": ("leather_micro", 0.52, True, 3.5),
        "BaliDark": ("leather_micro", 0.48, True, 3.5),
    }),
    (exports / "livestock" / "kambing_kacang.glb", {
        "GoatCoat": ("leather_micro", 0.55, True, 4.0),
    }),
    (exports / "livestock" / "ayam_kampung.glb", {
        "AyamPlumage": ("leather_micro", 0.40, True, 5.0),
    }),
    (exports / "livestock" / "itik_alabio.glb", {
        "ItikPlumage": ("leather_micro", 0.40, True, 5.0),
    }),
]

for glb_path, mat_map in reskins:
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=str(glb_path))
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    ensure_uv(meshes)
    applied = 0
    for mat in bpy.data.materials:
        for key, (bkey, ns, keep_alb, uvs) in mat_map.items():
            if mat.name == key or mat.name.startswith(key + "."):
                apply_bundle(mat, bkey, ns, keep_alb, uvs)
                applied += 1
    # Re-ground strictly at min_z = 0.0
    mn, mx = world_bounds(meshes)
    for o in meshes:
        o.location.z -= mn.z
    bpy.ops.object.select_all(action='DESELECT')
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
    print(f"  [RESKIN] {glb_path.name} mats_upgraded={applied}")
    export_glb(glb_path)
"""
    subprocess.run(["blender", "--background", "--python-expr", blender_code], check=True)


def stage_web_assets() -> None:
    """Optimize & stage all Wave 2 GLBs + 5 SI JSON catalogs into web/public/."""
    stage_map = {
        "machinery": (1024, [
            "mini_excavator_3500kg.glb",
            "molen_cor_350l.glb",
            "gerobak_arco_90l.glb",
            "stamper_kodok_90kg.glb",
            "chainsaw_pro_62cc.glb",
        ]),
        "construction": (512, [
            "cement_sack_50kg.glb",
            "brick_pallet_bata.glb",
            "batako_stack.glb",
            "lumber_stack_meranti.glb",
            "rebar_bundle_d10.glb",
            "portable_generator_5kw.glb",
            "water_drum_200l.glb",
            "diesel_jerrycan_20l.glb",
            "hand_saw_kalbar.glb",
            "claw_hammer_kalbar.glb",
        ]),
        "agronomy": (512, [
            "nursery_planter_bed.glb",
            "nursery_polybag_tray.glb",
            "compost_sack_25kg.glb",
            "dolomite_sack_50kg.glb",
            "watering_can_gembor_10l.glb",
            "seed_bank_crate_32.glb",
            "wooden_feed_bucket.glb",
        ]),
        "livestock": (512, [
            "sapi_bali.glb",
            "kambing_kacang.glb",
            "ayam_kampung.glb",
            "itik_alabio.glb",
            "fish_trio_kalbar.glb",
            "fishing_rod_joran_240cm.glb",
            "feed_trough_and_sack.glb",
        ]),
        "flora": (512, [
            "felled_tree_stump.glb",
        ]),
    }

    count = 0
    for cat, (max_tex, files) in stage_map.items():
        dst_dir = WEB_ASSETS / cat
        dst_dir.mkdir(parents=True, exist_ok=True)
        for fname in files:
            src_p = EXPORTS / cat / fname
            if not src_p.exists():
                raise FileNotFoundError(f"Missing export GLB: {src_p}")
            dst_p = dst_dir / fname
            tmp1 = dst_p.with_suffix(".res.glb")
            subprocess.run(
                ["gltf-transform", "resize", str(src_p), str(tmp1), "--width", str(max_tex), "--height", str(max_tex)],
                check=True,
                stdout=subprocess.DEVNULL,
            )
            subprocess.run(
                ["gltf-transform", "webp", str(tmp1), str(dst_p), "--quality", "80"],
                check=True,
                stdout=subprocess.DEVNULL,
            )
            tmp1.unlink(missing_ok=True)
            print(f"[STAGE] {cat}/{fname} ({dst_p.stat().st_size / 1024:.0f} KB)")
            count += 1

    # Stage all 5 SI catalogs into web/public/data/
    WEB_DATA.mkdir(parents=True, exist_ok=True)
    for jp in sorted((REPO_ROOT / "world" / "data").glob("*.json")):
        shutil.copy2(jp, WEB_DATA / jp.name)
        print(f"[DATA]  {jp.name}")

    total_mb = sum(f.stat().st_size for f in WEB_PUBLIC.rglob("*") if f.is_file()) / (1024 * 1024)
    print(f"WAVE2_STAGE_OK glbs={count} total_web_public_mb={total_mb:.2f}")


def main() -> None:
    tex_bundles = prepare_all_tinted_maps()
    run_blender_wave2(tex_bundles)
    stage_web_assets()


if __name__ == "__main__":
    main()
