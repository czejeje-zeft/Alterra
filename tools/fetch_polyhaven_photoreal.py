"""Alterra Graphics Overhaul — Wave 1: Fetch Real CC0 Poly Haven Photogrammetry Assets.

Downloads 33 verified CC0 assets from Poly Haven (zero API key required):
  - 3 real 2K EXR HDRIs (rainforest_trail, farmland_overcast, brown_photostudio_02)
  - 8 real 2K scanned PBR texture sets (Diffuse, nor_gl, arm, Displacement)
    * Installs 4 ground soils directly as 2K PNGs into assets/textures/kalbar/
  - 22 real 2K CC0 photogrammetry 3D models (13 flora/forest floor + 9 tools/nursery)

Raw cache lives in `assets/photogrammetry_cache/` (gitignored; reproducible).
Usage:
  ~/.venvs/gamedev/bin/python tools/fetch_polyhaven_photoreal.py
"""

from __future__ import annotations

import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = REPO_ROOT / "assets" / "photogrammetry_cache"
KALBAR_TEX_DIR = REPO_ROOT / "assets" / "textures" / "kalbar"
UA = {"User-Agent": "AlterraGameDev/1.0"}

HDRIS = ["rainforest_trail", "farmland_overcast", "brown_photostudio_02"]

TEXTURES = [
    "brown_mud_leaves_01",
    "forest_ground_05",
    "excavated_soil_wall",
    "brown_mud_03",
    "cotton_jersey",
    "denim_fabric_03",
    "fabric_leather_01",
    "wood_planks_dirt",
]

KALBAR_GROUND_INSTALL = {
    "brown_mud_leaves_01": "ground_peat_litter",
    "forest_ground_05": "ground_moss_loam",
    "excavated_soil_wall": "ground_dug_subsoil",
    "brown_mud_03": "ground_riverbed_silt",
}

MODELS = [
    # Flora & forest floor (13)
    "island_tree_01",
    "island_tree_02",
    "tree_small_02",
    "jacaranda_tree",
    "dead_tree_trunk_02",
    "fern_02",
    "shrub_01",
    "anthurium_botany_01",
    "calathea_orbifolia_01",
    "grass_medium_02",
    "bark_debris_01",
    "root_cluster_01",
    "rock_moss_set_01",
    # Tools & nursery (9)
    "wooden_axe_03",
    "handsaw_wood",
    "cross_pein_hammer",
    "trowel_01",
    "rusted_spade_01",
    "watering_can_metal_01",
    "seeding_tray_01",
    "compost_bag_02",
    "wooden_crate_01",
]


def fetch_json(url: str) -> dict:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read())


def download_file(url: str, dest: Path) -> int:
    if dest.exists() and dest.stat().st_size > 100:
        return dest.stat().st_size
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=90) as r:
        data = r.read()
    tmp.write_bytes(data)
    tmp.replace(dest)
    return len(data)


def fetch_hdri(aid: str) -> str:
    info = fetch_json(f"https://api.polyhaven.com/files/{aid}")
    url = info["hdri"]["2k"]["exr"]["url"]
    dest = CACHE_DIR / "hdri" / f"{aid}_2k.exr"
    sz = download_file(url, dest)
    return f"[HDRI] {aid} ({sz / 1024 / 1024:.1f} MB)"


def fetch_texture(aid: str) -> str:
    info = fetch_json(f"https://api.polyhaven.com/files/{aid}")
    out = CACHE_DIR / "textures" / aid
    out.mkdir(parents=True, exist_ok=True)
    total = 0
    mapping = [
        ("Diffuse", "diffuse"),
        ("nor_gl", "normal"),
        ("arm", "arm"),
        ("Displacement", "displacement"),
        ("Rough", "rough"),
    ]
    saved: dict[str, Path] = {}
    for ph_key, local_key in mapping:
        if ph_key not in info:
            continue
        res_block = info[ph_key].get("2k") or info[ph_key].get("1k")
        if not res_block:
            continue
        # Prefer jpg for speed/size, png for displacement fallback
        ext = "jpg" if "jpg" in res_block else ("png" if "png" in res_block else None)
        if not ext:
            continue
        dest = out / f"{local_key}.{ext}"
        total += download_file(res_block[ext]["url"], dest)
        saved[local_key] = dest

    # Install Kalbar ground soils directly into assets/textures/kalbar/ as 2K PNGs
    if aid in KALBAR_GROUND_INSTALL:
        KALBAR_TEX_DIR.mkdir(parents=True, exist_ok=True)
        prefix = KALBAR_GROUND_INSTALL[aid]
        for lk, suffix in [("diffuse", "albedo"), ("normal", "normal"), ("arm", "orm"), ("displacement", "height")]:
            if lk not in saved:
                continue
            im = Image.open(saved[lk])
            if lk == "displacement":
                im = im.convert("L")
            else:
                im = im.convert("RGB")
            im.save(KALBAR_TEX_DIR / f"{prefix}_{suffix}.png", optimize=False)

    return f"[TEX]  {aid} ({total / 1024 / 1024:.1f} MB)"


def fetch_model(aid: str) -> str:
    info = fetch_json(f"https://api.polyhaven.com/files/{aid}")
    gltf_res = info["gltf"].get("2k") or info["gltf"].get("1k")
    entry = gltf_res["gltf"]
    out = CACHE_DIR / "models" / aid
    out.mkdir(parents=True, exist_ok=True)
    main_dest = out / Path(entry["url"]).name
    total = download_file(entry["url"], main_dest)
    for rel_path, inc in entry.get("include", {}).items():
        inc_dest = out / rel_path
        total += download_file(inc["url"], inc_dest)
    return f"[MOD]  {aid} ({total / 1024 / 1024:.1f} MB, {1 + len(entry.get('include', {}))} files)"


def write_attribution() -> None:
    KALBAR_TEX_DIR.mkdir(parents=True, exist_ok=True)
    lines = [
        "Alterra — Poly Haven CC0 Photogrammetry Assets Attribution",
        "=========================================================",
        "License: CC0 1.0 Universal (Public Domain) — https://polyhaven.com/license",
        "",
        "HDRIs (2K EXR):",
        *[f"  - {h} (https://polyhaven.com/a/{h})" for h in HDRIS],
        "",
        "Scanned PBR Textures (2K):",
        *[f"  - {t} (https://polyhaven.com/a/{t})" for t in TEXTURES],
        "",
        "Photogrammetry 3D Models (2K glTF):",
        *[f"  - {m} (https://polyhaven.com/a/{m})" for m in MODELS],
        "",
    ]
    (KALBAR_TEX_DIR / "POLYHAVEN_CC0_ATTRIBUTION.txt").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    jobs = []
    with ThreadPoolExecutor(max_workers=6) as ex:
        for h in HDRIS:
            jobs.append(ex.submit(fetch_hdri, h))
        for t in TEXTURES:
            jobs.append(ex.submit(fetch_texture, t))
        for m in MODELS:
            jobs.append(ex.submit(fetch_model, m))
        failed = []
        for fut in as_completed(jobs):
            try:
                print(fut.result(), flush=True)
            except Exception as exc:
                failed.append(str(exc))
                print(f"[ERR]  {exc}", flush=True)
    write_attribution()
    if failed:
        raise RuntimeError(f"{len(failed)} assets failed: {failed}")
    print(f"POLYHAVEN_FETCH_OK total={len(HDRIS) + len(TEXTURES) + len(MODELS)}")


if __name__ == "__main__":
    main()
