"""Alterra Graphics Overhaul — Wave 2: Fetch CC0 Poly Haven Photogrammetry Models & PBR Textures.

Downloads into gitignored `assets/photogrammetry_cache/`:
  - 10 real scanned CC0 3D models (`2k`/`1k` gltf) for construction, farm, nursery & timber props
  - 9 real 2K scanned CC0 PBR texture sets (`diff`, `nor_gl`, `arm`/`rough`) for machinery, masonry, wood & leather

Usage:
  ~/.venvs/gamedev/bin/python tools/fetch_polyhaven_wave2.py
"""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = REPO_ROOT / "assets" / "photogrammetry_cache"
MODELS_DIR = CACHE_DIR / "models"
TEX_DIR = CACHE_DIR / "textures"
ATTRIB_FILE = REPO_ROOT / "assets" / "textures" / "kalbar" / "POLYHAVEN_CC0_ATTRIBUTION.txt"

UA = {"User-Agent": "AlterraGameDev/1.0"}

MODELS = [
    "cement_bag",
    "compost_bags",
    "Barrel_02",
    "metal_jerrycan_green",
    "portable_generator",
    "planter_box_03",
    "wooden_bucket_01",
    "sledgehammer_01",
    "tree_stump_01",
    "wooden_ladder",
]

TEXTURES = [
    "rusty_painted_metal",
    "metal_plate_02",
    "rubberized_track",
    "rust_coarse_01",
    "red_bricks_04",
    "concrete_block_wall_02",
    "brown_planks_07",
    "plywood",
    "brown_leather",
]


def fetch_json(url: str) -> dict:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def download_file(url: str, dest: Path) -> None:
    if dest.exists() and dest.stat().st_size > 128:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=90) as resp:
        dest.write_bytes(resp.read())


def fetch_model(asset_id: str) -> None:
    out_dir = MODELS_DIR / asset_id
    if out_dir.exists() and list(out_dir.glob("*.gltf")):
        print(f"[CACHE] model {asset_id}")
        return
    info = fetch_json(f"https://api.polyhaven.com/files/{asset_id}")
    gltf_block = info.get("gltf") or {}
    res = "2k" if "2k" in gltf_block else ("1k" if "1k" in gltf_block else next(iter(gltf_block.keys())))
    entry = gltf_block[res]["gltf"]
    gltf_name = Path(entry["url"]).name
    download_file(entry["url"], out_dir / gltf_name)
    for rel_path, meta in (entry.get("include") or {}).items():
        download_file(meta["url"], out_dir / rel_path)
    print(f"[FETCH] model {asset_id} ({res}, {1 + len(entry.get('include') or {})} files)")


def fetch_texture(asset_id: str) -> None:
    out_dir = TEX_DIR / asset_id
    info = fetch_json(f"https://api.polyhaven.com/files/{asset_id}")
    want_maps = ["Diffuse", "nor_gl", "ARM", "Rough", "AO", "Displacement"]
    fetched = 0
    for key in want_maps:
        block = info.get(key)
        if not block:
            continue
        res = "2k" if "2k" in block else ("1k" if "1k" in block else None)
        if not res:
            continue
        fmt = "png" if "png" in block[res] else ("jpg" if "jpg" in block[res] else None)
        if not fmt:
            continue
        entry = block[res][fmt]
        fname = f"{asset_id}_{key.lower()}_{res}.{fmt}"
        download_file(entry["url"], out_dir / fname)
        fetched += 1
    if fetched == 0:
        raise RuntimeError(f"No usable PBR maps found for texture {asset_id}")
    print(f"[FETCH] texture {asset_id} ({fetched} maps)")


def append_attribution() -> None:
    ATTRIB_FILE.parent.mkdir(parents=True, exist_ok=True)
    existing = ATTRIB_FILE.read_text(encoding="utf-8") if ATTRIB_FILE.exists() else ""
    marker = "# Wave 2 CC0 Poly Haven Assets"
    if marker in existing:
        return
    lines = [
        "",
        marker,
        "# Models (https://polyhaven.com/models, CC0 1.0):",
        *[f"  - {m}" for m in MODELS],
        "# PBR Texture Sets (https://polyhaven.com/textures, CC0 1.0):",
        *[f"  - {t}" for t in TEXTURES],
        "",
    ]
    with ATTRIB_FILE.open("a", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    print(f"[ATTR] updated {ATTRIB_FILE.relative_to(REPO_ROOT)}")


def main() -> None:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    TEX_DIR.mkdir(parents=True, exist_ok=True)
    for m in MODELS:
        fetch_model(m)
    for t in TEXTURES:
        fetch_texture(t)
    append_attribution()
    print(f"POLYHAVEN_WAVE2_FETCH_OK total={len(MODELS) + len(TEXTURES)}")


if __name__ == "__main__":
    main()
