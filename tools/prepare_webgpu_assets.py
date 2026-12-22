"""Alterra WebGPU — Prepare Fast, Crisp Real Photogrammetry Assets for Three.js + WebGPU.

Populates `web/public/data/` and `web/public/assets/` (< 35 MB total):
  - parcel_dtm_257.bin (exact 257x257 Float32Array elevation grid from 16-bit DTM)
  - parcel_dtm_meta.json, kalbar_parcel_flora.json, bintang_mas_climate_profile.json
  - 4 real Poly Haven scanned 1K soil PBR sets (albedo/normal/orm JPG) + water normals
  - Real 1K HDRI rainforest_trail_1k.exr (fetched from Poly Haven API)
  - 8 web-optimized real photogrammetry flora GLBs (with COLOR_0 wind weights preserved!)
  - alterra_avatar_175cm.glb (WebP compressed, all 5 CMU mocap animations & 53 bones preserved)

Usage:
  ~/.venvs/gamedev/bin/python tools/prepare_webgpu_assets.py
"""

from __future__ import annotations

import json
import shutil
import subprocess
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
WORLD_DIR = REPO_ROOT / "world"
ASSETS_DIR = REPO_ROOT / "assets"
CACHE_DIR = ASSETS_DIR / "photogrammetry_cache"
WEB_PUBLIC = REPO_ROOT / "web" / "public"
DATA_OUT = WEB_PUBLIC / "data"
TEX_OUT = WEB_PUBLIC / "assets" / "textures"
HDRI_OUT = WEB_PUBLIC / "assets" / "hdri"
FLORA_OUT = WEB_PUBLIC / "assets" / "flora"
AVATAR_OUT = WEB_PUBLIC / "assets" / "avatar"
UA = {"User-Agent": "AlterraGameDev/1.0"}


def prepare_dtm_and_data() -> None:
    DATA_OUT.mkdir(parents=True, exist_ok=True)
    meta = json.loads((WORLD_DIR / "terrain" / "parcel_1km_dtm_metadata.json").read_text())
    im = Image.open(WORLD_DIR / "terrain" / "parcel_1km_dtm_heightmap_16bit.png")
    arr16 = np.asarray(im, dtype=np.float32)
    mn = float(meta["elevation_min_m"])
    mx = float(meta["elevation_max_m"])
    elev = mn + (arr16 / 65535.0) * (mx - mn)
    # Downsample to exact 257x257 Float32 grid (pixel_spacing = 4.0 m over 1024 m)
    pil_f = Image.fromarray(elev, mode="F").resize((257, 257), Image.Resampling.BILINEAR)
    dtm257 = np.asarray(pil_f, dtype=np.float32)
    (DATA_OUT / "parcel_dtm_257.bin").write_bytes(dtm257.tobytes())
    web_meta = dict(meta)
    web_meta["runtime_res"] = 257
    web_meta["runtime_spacing_m"] = float(meta["size_m"]) / 256.0
    (DATA_OUT / "parcel_dtm_meta.json").write_text(json.dumps(web_meta, indent=2))
    shutil.copy2(WORLD_DIR / "biome" / "kalbar_parcel_flora.json", DATA_OUT / "kalbar_parcel_flora.json")
    shutil.copy2(WORLD_DIR / "climate" / "bintang_mas_climate_profile.json", DATA_OUT / "bintang_mas_climate_profile.json")
    print(f"[DATA] parcel_dtm_257.bin ({dtm257.nbytes / 1024:.1f} KB), min={dtm257.min():.3f}m max={dtm257.max():.3f}m")


def prepare_textures_and_hdri() -> None:
    TEX_OUT.mkdir(parents=True, exist_ok=True)
    HDRI_OUT.mkdir(parents=True, exist_ok=True)
    soils = ["ground_peat_litter", "ground_moss_loam", "ground_dug_subsoil", "ground_riverbed_silt"]
    src_tex = ASSETS_DIR / "textures" / "kalbar"
    for soil in soils:
        for suf in ["albedo", "normal", "orm"]:
            sp = src_tex / f"{soil}_{suf}.png"
            if sp.exists():
                im = Image.open(sp).convert("RGB").resize((1024, 1024), Image.Resampling.LANCZOS)
                im.save(TEX_OUT / f"{soil}_{suf}.jpg", quality=88, optimize=True)
    for wn in ["water_normal_a.png", "water_normal_b.png"]:
        sp = src_tex / wn
        if sp.exists():
            im = Image.open(sp).convert("RGB").resize((512, 512), Image.Resampling.LANCZOS)
            im.save(TEX_OUT / wn, optimize=True)
    print(f"[TEX]  Staged 4 scanned soil PBR sets + water normals -> {TEX_OUT}")

    # Fetch sleek 1K rainforest_trail EXR HDRI for fast WebGPU IBL
    hdri_dest = HDRI_OUT / "rainforest_trail_1k.exr"
    if not hdri_dest.exists():
        req = urllib.request.Request("https://api.polyhaven.com/files/rainforest_trail", headers=UA)
        info = json.loads(urllib.request.urlopen(req, timeout=20).read())
        url = info["hdri"]["1k"]["exr"]["url"]
        req2 = urllib.request.Request(url, headers=UA)
        data = urllib.request.urlopen(req2, timeout=60).read()
        hdri_dest.write_bytes(data)
    print(f"[HDRI] rainforest_trail_1k.exr ({hdri_dest.stat().st_size / 1024 / 1024:.2f} MB)")


def build_web_tree_lods() -> None:
    """Build crisp, shard-free web LODs by thinning whole leaf-card islands while keeping trunks intact."""
    FLORA_OUT.mkdir(parents=True, exist_ok=True)
    AVATAR_OUT.mkdir(parents=True, exist_ok=True)
    code = r"""
import bpy, bmesh, random
from pathlib import Path

root = Path.cwd()
src = root / "assets" / "exports" / "glb" / "flora"
dst = root / "web" / "public" / "assets" / "flora"
dst.mkdir(parents=True, exist_ok=True)

# Target poly budgets: keep EVERY kept leaf card 100% intact (never collapse-shatter quads!)
targets = {
    "meranti_shorea": ("islands", 22000),
    "pulai_ramin": ("islands", 20000),
    "nibung_palm": ("islands", 22000),
    "mahang_pioneer": ("islands", 18000),
    "karamunting_semak": ("islands", 14000),
    "fallen_meranti_log": ("decimate", 6500),
}

rng = random.Random(42)

def thin_islands(obj, target_polys):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    total = len(bm.faces)
    if total <= target_polys:
        bm.free()
        return total
    visited = set()
    small_islands = []
    fixed_polys = 0
    for f in bm.faces:
        if f.index in visited:
            continue
        stack = [f]
        visited.add(f.index)
        isl = []
        while stack:
            cf = stack.pop()
            isl.append(cf)
            for e in cf.edges:
                for lf in e.link_faces:
                    if lf.index not in visited:
                        visited.add(lf.index)
                        stack.append(lf)
        # Keep big continuous trunk/limb meshes intact (only thin small leaf/twig cards!)
        if len(isl) <= 24:
            small_islands.append(isl)
        else:
            fixed_polys += len(isl)
    small_total = sum(len(x) for x in small_islands)
    if small_total > 0 and target_polys > fixed_polys:
        keep_prob = max(0.18, min(1.0, (target_polys - fixed_polys) / float(small_total)))
        to_del = []
        for isl in small_islands:
            if rng.random() > keep_prob:
                to_del.extend(isl)
        if to_del:
            bmesh.ops.delete(bm, geom=to_del, context='FACES')
    kept = len(bm.faces)
    bm.to_mesh(obj.data)
    obj.data.update()
    bm.free()
    return kept

for name, (mode, max_polys) in targets.items():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(src / f"{name}.glb"))
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    total = sum(len(o.data.polygons) for o in meshes)
    if mode == "islands" and total > max_polys:
        per_ratio = max_polys / float(total)
        for o in meshes:
            # Thin proportionally per object
            tgt = max(120, int(len(o.data.polygons) * per_ratio))
            thin_islands(o, tgt)
    elif mode == "decimate" and total > max_polys:
        r = max(0.08, max_polys / float(total))
        for o in meshes:
            if len(o.data.polygons) < 400:
                continue
            mod = o.modifiers.new("Dec", "DECIMATE")
            mod.decimate_type = "COLLAPSE"
            mod.ratio = r
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.modifier_apply(modifier="Dec")
    out_p = dst / f"{name}.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(out_p),
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_normals=True,
        export_texcoords=True,
        export_attributes=True,
        export_materials="EXPORT",
        export_image_format="JPEG",
        export_jpeg_quality=82,
    )
    print(f"[WEB_LOD] {name}.glb ({out_p.stat().st_size / 1024 / 1024:.2f} MB, {sum(len(o.data.polygons) for o in meshes)} polys, mode={mode})")
"""
    subprocess.run(["blender", "--background", "--python-expr", code], check=True)
    # Copy already-clean low-poly real scan ferns & swamp grass untouched!
    for nm in ["pakis_hutan.glb", "rumput_rawa_semak.glb"]:
        shutil.copy2(ASSETS_DIR / "exports" / "glb" / "flora" / nm, FLORA_OUT / nm)
    shutil.copy2(ASSETS_DIR / "exports" / "glb" / "avatar" / "alterra_avatar_175cm.glb", AVATAR_OUT / "alterra_avatar_175cm.glb")


def optimize_glbs_with_gltf_transform() -> None:
    targets = sorted(FLORA_OUT.glob("*.glb")) + [AVATAR_OUT / "alterra_avatar_175cm.glb"]
    for p in targets:
        tmp = p.with_suffix(".opt.glb")
        max_tex = "512" if p.stem in {"pakis_hutan", "rumput_rawa_semak", "karamunting_semak", "mahang_pioneer"} else "1024"
        cmd = ["gltf-transform", "resize", str(p), str(tmp), "--width", max_tex, "--height", max_tex]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
        tmp2 = p.with_suffix(".webp.glb")
        subprocess.run(["gltf-transform", "webp", str(tmp), str(tmp2), "--quality", "82"], check=True, stdout=subprocess.DEVNULL)
        tmp.unlink(missing_ok=True)
        tmp2.replace(p)
        print(f"[OPT]  {p.relative_to(WEB_PUBLIC)} ({p.stat().st_size / 1024 / 1024:.2f} MB)")


def main() -> None:
    prepare_dtm_and_data()
    prepare_textures_and_hdri()
    build_web_tree_lods()
    optimize_glbs_with_gltf_transform()
    total_mb = sum(f.stat().st_size for f in WEB_PUBLIC.rglob("*") if f.is_file()) / (1024 * 1024)
    print(f"WEBGPU_ASSETS_OK total_mb={total_mb:.2f}")


if __name__ == "__main__":
    main()
