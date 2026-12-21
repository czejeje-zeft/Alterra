#!/usr/bin/env python3
"""Alterra Phase 2 — Bare-Earth Diggable DTM, Groundwater Table & Kalbar Biome Scatter.

Transforms Phase 1's Copernicus GLO-30 DSM (which includes tree canopy heights)
into:
  1. Bare-earth DTM (`parcel_1km_dtm_heightmap_16bit.png`, `.raw`, `_metadata.json`)
     leaving `plot land first` 100% natural, untouched peat/alluvial ground above
     a real groundwater table (`1.10 m` MSL) so digging a parit fills with water.
  2. Canopy Height Model (CHM) & PBR splatmap (`parcel_1km_splatmap_rgba.png`).
  3. Seeded Poisson-disk botanical scatter strictly inside `plot land first`
     (`world/biome/kalbar_parcel_flora.json`) — ZERO human structures!
  4. Inspection map (`world/maps/kalbar_biome_distribution.png`).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patheffects as pe
import numpy as np
import opensimplex
import pyproj
from PIL import Image
from scipy.ndimage import distance_transform_edt, gaussian_filter, percentile_filter
from shapely.geometry import LineString, Point, Polygon, shape
from shapely.ops import transform as shp_transform

REPO_ROOT = Path(__file__).resolve().parent.parent
WORLD_DIR = REPO_ROOT / "world"
TERRAIN_DIR = WORLD_DIR / "terrain"
GIS_DIR = WORLD_DIR / "gis"
BIOME_DIR = WORLD_DIR / "biome"
MAPS_DIR = WORLD_DIR / "maps"

WATER_TABLE_M = 1.10
SOIL_DENSITY_KG_M3 = 1600.0  # Damp tropical peat-loam/alluvial soil (SI)
UTM_EPSG = 32749

# Botanically grounded West Kalimantan (Kubu Raya / Rasau Jaya) species library
SPECIES_SPECS: dict[str, dict[str, Any]] = {
    "meranti_shorea": {
        "local_name": "Meranti (Shorea spp.)",
        "layer": "canopy_tree",
        "glb": "assets/exports/glb/flora/meranti_shorea.glb",
        "base_height_m": 20.0,
        "base_trunk_radius_m": 0.35,
        "scale_range": [0.78, 1.24],
        "wood_density_kg_m3": 680.0,
        "min_dist_m": 10.5,
        "harvest_type": "hardwood_timber",
        "clearable": True,
        "color": "#1B5E20",
    },
    "pulai_ramin": {
        "local_name": "Pulai / Ramin (Alstonia / Gonystylus)",
        "layer": "canopy_tree",
        "glb": "assets/exports/glb/flora/pulai_ramin.glb",
        "base_height_m": 15.0,
        "base_trunk_radius_m": 0.28,
        "scale_range": [0.76, 1.20],
        "wood_density_kg_m3": 520.0,
        "min_dist_m": 8.0,
        "harvest_type": "peat_timber",
        "clearable": True,
        "color": "#2E7D32",
    },
    "nibung_palm": {
        "local_name": "Palem Nibung (Oncosperma tigillarium)",
        "layer": "palm",
        "glb": "assets/exports/glb/flora/nibung_palm.glb",
        "base_height_m": 9.0,
        "base_trunk_radius_m": 0.12,
        "scale_range": [0.74, 1.26],
        "wood_density_kg_m3": 620.0,
        "min_dist_m": 5.5,
        "harvest_type": "palm_timber",
        "clearable": True,
        "color": "#00897B",
    },
    "mahang_pioneer": {
        "local_name": "Mahang (Macaranga spp.)",
        "layer": "subcanopy",
        "glb": "assets/exports/glb/flora/mahang_pioneer.glb",
        "base_height_m": 7.5,
        "base_trunk_radius_m": 0.14,
        "scale_range": [0.70, 1.28],
        "wood_density_kg_m3": 430.0,
        "min_dist_m": 5.2,
        "harvest_type": "light_wood",
        "clearable": True,
        "color": "#689F38",
    },
    "karamunting_semak": {
        "local_name": "Semak Karamunting (Melastoma malabathricum)",
        "layer": "shrub",
        "glb": "assets/exports/glb/flora/karamunting_semak.glb",
        "base_height_m": 1.6,
        "base_trunk_radius_m": 0.04,
        "scale_range": [0.68, 1.38],
        "wood_density_kg_m3": 540.0,
        "min_dist_m": 3.0,
        "harvest_type": "brush_wood",
        "clearable": True,
        "color": "#C2185B",
    },
    "pakis_hutan": {
        "local_name": "Pakis Hutan (Nephrolepis / Stenochlaena)",
        "layer": "understory",
        "glb": "assets/exports/glb/flora/pakis_hutan.glb",
        "base_height_m": 0.85,
        "base_trunk_radius_m": 0.02,
        "scale_range": [0.70, 1.40],
        "wood_density_kg_m3": 380.0,
        "min_dist_m": 2.4,
        "harvest_type": "fern_biomass",
        "clearable": True,
        "color": "#8BC34A",
    },
    "rumput_rawa_semak": {
        "local_name": "Rumput Rawa / Alang-alang (Imperata / Sedge)",
        "layer": "groundcover",
        "glb": "assets/exports/glb/flora/rumput_rawa_semak.glb",
        "base_height_m": 0.65,
        "base_trunk_radius_m": 0.015,
        "scale_range": [0.72, 1.45],
        "wood_density_kg_m3": 320.0,
        "min_dist_m": 1.8,
        "harvest_type": "thatch_fiber",
        "clearable": True,
        "color": "#D4E157",
    },
    "fallen_meranti_log": {
        "local_name": "Kayu Meranti Tumbang Berlumut",
        "layer": "debris",
        "glb": "assets/exports/glb/flora/fallen_meranti_log.glb",
        "base_height_m": 4.5,  # length along horizontal axis
        "base_trunk_radius_m": 0.24,
        "scale_range": [0.72, 1.28],
        "wood_density_kg_m3": 680.0,
        "min_dist_m": 14.0,
        "harvest_type": "deadwood_timber",
        "clearable": True,
        "color": "#795548",
    },
}


def compute_bare_earth_dtm(
    dsm: np.ndarray,
    parcel_mask: np.ndarray,
    outside_water_mask: np.ndarray,
    size_m: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Strip canopy height from Copernicus DSM to produce natural bare-earth DTM + CHM."""
    res = dsm.shape[0]
    # 1. Estimate bare ground via wide lower-percentile filter (removes 20-50 m tree crowns)
    low_ground = percentile_filter(dsm, percentile=12, size=65, mode="nearest")
    smooth_ground = gaussian_filter(low_ground, sigma=28.0)

    # Clamp lowland Rasau Jaya alluvial plain to realistic range (1.65 - 2.65 m MSL inland)
    base_dtm = np.clip(smooth_ground, 1.70, 2.75)

    # 2. Add subtle organic tropical peat hummock/hollow micro-relief (deterministic OpenSimplex)
    opensimplex.seed(490272)
    # Compute smooth micro-noise on a 129x129 grid and upscale for speed
    small_n = 129
    idx_small = np.linspace(-size_m * 0.5, size_m * 0.5, small_n)
    noise_low = np.zeros((small_n, small_n), dtype=np.float32)
    for r in range(small_n):
        ym = idx_small[r]
        for c in range(small_n):
            xm = idx_small[c]
            n1 = opensimplex.noise2(xm / 68.0, ym / 68.0)
            n2 = opensimplex.noise2(xm / 24.0 + 31.7, ym / 24.0 - 17.3)
            noise_low[r, c] = 0.22 * n1 + 0.08 * n2
    micro = np.asarray(
        Image.fromarray(noise_low, mode="F").resize((res, res), resample=Image.Resampling.BICUBIC),
        dtype=np.float32,
    )
    dtm = base_dtm + micro

    # 3. Respect existing natural river/canal channels STRICTLY OUTSIDE plot land first
    carve_mask = outside_water_mask & (~parcel_mask)
    if np.any(carve_mask):
        dist_from_water = distance_transform_edt(~carve_mask)
        # Smooth bank transition over 14 m outside the parcel boundary
        bank_blend = np.clip(1.0 - dist_from_water / 14.0, 0.0, 1.0)
        bank_blend = bank_blend * bank_blend * (3.0 - 2.0 * bank_blend)
        # Never modify inside plot land first
        bank_blend[parcel_mask] = 0.0
        target_bed = 0.45
        dtm = dtm * (1.0 - bank_blend) + target_bed * bank_blend

    # Ensure parcel interior stays naturally above groundwater table (digging parit fills w/ water)
    dtm[parcel_mask] = np.clip(dtm[parcel_mask], WATER_TABLE_M + 0.65, 3.20)
    chm = np.clip(dsm - base_dtm, 0.0, 26.0).astype(np.float32)
    return dtm.astype(np.float32), chm


def rasterize_polygon_mask(poly_local: Polygon, size_m: float, res: int) -> np.ndarray:
    """Create boolean mask (row 0 = North/+Y, col 0 = West/-X) for a local meter Polygon."""
    from PIL import ImageDraw

    half = size_m * 0.5
    pts_px = [
        ((x + half) / size_m * (res - 1), (half - y) / size_m * (res - 1))
        for x, y in poly_local.exterior.coords
    ]
    img = Image.new("L", (res, res), 0)
    draw = ImageDraw.Draw(img)
    draw.polygon(pts_px, fill=255)
    return np.asarray(img) > 127


def rasterize_outside_waterways(
    water_fc: dict[str, Any],
    tf_to_utm: pyproj.Transformer,
    cx: float,
    cy: float,
    size_m: float,
    res: int,
) -> np.ndarray:
    from PIL import ImageDraw

    half = size_m * 0.5
    img = Image.new("L", (res, res), 0)
    draw = ImageDraw.Draw(img)
    for feat in water_fc["features"]:
        props = feat["properties"]
        if props.get("distance_m", 99999) > 900:
            continue
        geom = feat["geometry"]
        if geom["type"] == "LineString":
            wt = props.get("waterway", "ditch")
            width_px = 5 if wt == "canal" else (18 if wt == "river" else 3)
            pts = []
            for lon, lat in geom["coordinates"]:
                ux, uy = tf_to_utm.transform(lon, lat)
                lx, ly = ux - cx, uy - cy
                pts.append(((lx + half) / size_m * (res - 1), (half - ly) / size_m * (res - 1)))
            if len(pts) >= 2:
                draw.line(pts, fill=255, width=width_px)
    return np.asarray(img) > 127


def sample_grid(arr: np.ndarray, lx: float, ly: float, size_m: float) -> float:
    res = arr.shape[0]
    half = size_m * 0.5
    c = int(np.clip(round((lx + half) / size_m * (res - 1)), 0, res - 1))
    r = int(np.clip(round((half - ly) / size_m * (res - 1)), 0, res - 1))
    return float(arr[r, c])


def scatter_layer(
    rng: np.random.Generator,
    poly_local: Polygon,
    prob_fn,
    species: str,
    target_count: int,
    existing_xy: list[tuple[float, float, float]],
    dtm: np.ndarray,
    size_m: float,
    id_counter: list[int],
    entities: list[dict[str, Any]],
    enforce_spacing_against_all: bool = False,
) -> int:
    spec = SPECIES_SPECS[species]
    min_d = spec["min_dist_m"]
    minx, miny, maxx, maxy = poly_local.bounds
    placed = 0
    max_attempts = target_count * 45

    # Spatial hash grid for fast Poisson distance checks
    cell_size = max(min_d, 2.0)
    grid: dict[tuple[int, int], list[tuple[float, float, float]]] = {}

    def insert(x: float, y: float, r: float) -> None:
        key = (int(math.floor(x / cell_size)), int(math.floor(y / cell_size)))
        grid.setdefault(key, []).append((x, y, r))

    if enforce_spacing_against_all:
        for ex, ey, er in existing_xy:
            insert(ex, ey, er)

    for _ in range(max_attempts):
        if placed >= target_count:
            break
        x = float(rng.uniform(minx, maxx))
        y = float(rng.uniform(miny, maxy))
        if not poly_local.contains(Point(x, y)):
            continue
        p = float(prob_fn(x, y))
        if rng.random() > p:
            continue

        gx, gy = int(math.floor(x / cell_size)), int(math.floor(y / cell_size))
        too_close = False
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for ox, oy, o_r in grid.get((gx + dx, gy + dy), ()):
                    req = min_d if not enforce_spacing_against_all else max(min_d * 0.55, o_r)
                    if (x - ox) * (x - ox) + (y - oy) * (y - oy) < req * req:
                        too_close = True
                        break
                if too_close:
                    break
            if too_close:
                break
        if too_close:
            continue

        scale = float(rng.uniform(spec["scale_range"][0], spec["scale_range"][1]))
        h_m = spec["base_height_m"] * scale
        r_m = spec["base_trunk_radius_m"] * scale
        # Realistic solid-volume wood/biomass mass (tapered cylinder factor ~0.58 for trees, 0.85 for log)
        form_factor = 0.85 if species == "fallen_meranti_log" else (0.58 if spec["layer"] in ("canopy_tree", "subcanopy", "palm") else 0.35)
        vol_m3 = math.pi * r_m * r_m * h_m * form_factor
        # For dense multi-stem shrubs/ferns/grass add realistic foliage/stem biomass floor
        if spec["layer"] == "shrub":
            vol_m3 = max(vol_m3, 0.025 * (scale ** 3))
        elif spec["layer"] == "understory":
            vol_m3 = max(vol_m3, 0.004 * (scale ** 3))
        elif spec["layer"] == "groundcover":
            vol_m3 = max(vol_m3, 0.002 * (scale ** 3))
        mass_kg = vol_m3 * spec["wood_density_kg_m3"]

        elev = sample_grid(dtm, x, y, size_m)
        yaw = float(rng.uniform(0.0, 2.0 * math.pi))
        tilt = float(rng.normal(0.0, 0.035 if spec["layer"] in ("canopy_tree", "palm") else 0.055))
        if species == "fallen_meranti_log":
            tilt = 0.0

        id_counter[0] += 1
        entities.append(
            {
                "id": f"{species}_{id_counter[0]:04d}",
                "species": species,
                "layer": spec["layer"],
                "pos_godot_m": [round(x, 3), round(elev, 3), round(-y, 3)],
                "pos_blender_m": [round(x, 3), round(y, 3), round(elev, 3)],
                "yaw_rad": round(yaw, 4),
                "tilt_rad": round(tilt, 4),
                "scale": round(scale, 3),
                "height_m": round(h_m, 2),
                "trunk_radius_m": round(r_m, 3),
                "wood_density_kg_m3": spec["wood_density_kg_m3"],
                "estimated_mass_kg": round(mass_kg, 2),
                "harvest_type": spec["harvest_type"],
                "clearable": True,
            }
        )
        insert(x, y, min_d * 0.65)
        existing_xy.append((x, y, min_d * 0.45))
        placed += 1
    return placed


def main() -> None:
    BIOME_DIR.mkdir(parents=True, exist_ok=True)
    MAPS_DIR.mkdir(parents=True, exist_ok=True)

    anchor = json.loads((WORLD_DIR / "geo_anchor.json").read_text())
    dem_meta = json.loads((TERRAIN_DIR / "parcel_1km_metadata.json").read_text())
    size_m = float(dem_meta["size_m"])
    res = int(dem_meta["resolution"][0])
    cx, cy = float(dem_meta["center_utm_m"][0]), float(dem_meta["center_utm_m"][1])

    dsm = np.fromfile(TERRAIN_DIR / "parcel_1km_heightmap.raw", dtype=np.float32).reshape((res, res))
    sat = np.asarray(Image.open(TERRAIN_DIR / "parcel_1km_satellite.png").convert("RGB"), dtype=np.float32) / 255.0
    # Resize sat to match 1025x1025
    sat_r = np.asarray(
        Image.open(TERRAIN_DIR / "parcel_1km_satellite.png").convert("RGB").resize((res, res), Image.Resampling.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    exg = 2.0 * sat_r[:, :, 1] - sat_r[:, :, 0] - sat_r[:, :, 2]

    parcel_local = anchor["initial_parcel"]["parcel_polygon_local_m"]
    poly_local = Polygon(parcel_local)
    parcel_mask = rasterize_polygon_mask(poly_local, size_m, res)

    water_fc = json.loads((GIS_DIR / "macro_10km_waterways.geojson").read_text())
    tf_to_utm = pyproj.Transformer.from_crs("EPSG:4326", f"EPSG:{UTM_EPSG}", always_xy=True)
    outside_water_mask = rasterize_outside_waterways(water_fc, tf_to_utm, cx, cy, size_m, res)

    # 1. Bare-earth DTM & CHM
    dtm, chm = compute_bare_earth_dtm(dsm, parcel_mask, outside_water_mask, size_m)
    hmin, hmax, hmean = float(dtm.min()), float(dtm.max()), float(dtm.mean())
    span = max(hmax - hmin, 1e-6)
    norm_u16 = np.clip(np.round((dtm - hmin) / span * 65535.0), 0, 65535).astype(np.uint16)
    Image.fromarray(norm_u16).save(TERRAIN_DIR / "parcel_1km_dtm_heightmap_16bit.png")
    dtm.tofile(TERRAIN_DIR / "parcel_1km_dtm_heightmap.raw")

    dtm_meta = {
        "source": "Bare-earth DTM derived from Copernicus GLO-30 DSM (canopy stripped + peat micro-relief)",
        "crs": f"EPSG:{UTM_EPSG}",
        "center_utm_m": [round(cx, 3), round(cy, 3)],
        "size_m": size_m,
        "resolution": [res, res],
        "pixel_spacing_m": round(size_m / (res - 1), 4),
        "elevation_min_m": round(hmin, 3),
        "elevation_max_m": round(hmax, 3),
        "elevation_mean_m": round(hmean, 3),
        "vertical_scale_m": round(hmax - hmin, 3),
        "parcel_elevation_min_m": round(float(dtm[parcel_mask].min()), 3),
        "parcel_elevation_max_m": round(float(dtm[parcel_mask].max()), 3),
        "water_table_m": WATER_TABLE_M,
        "soil_density_kg_m3": SOIL_DENSITY_KG_M3,
        "untouched_wilderness": True,
        "pre_built_structures_in_parcel": 0,
    }
    (TERRAIN_DIR / "parcel_1km_dtm_metadata.json").write_text(json.dumps(dtm_meta, indent=2) + "\n")
    print(f"[DTM] Saved bare-earth DTM: global [{hmin:.2f}, {hmax:.2f}] m | parcel [{dtm_meta['parcel_elevation_min_m']:.2f}, {dtm_meta['parcel_elevation_max_m']:.2f}] m | water_table={WATER_TABLE_M:.2f} m")

    # 2. PBR terrain splatmap (R: dark forest peat/litter, G: bush loam, B: damp mud/water bank, A: moss)
    forest_w = np.clip((chm - 2.0) / 6.0, 0.0, 1.0)
    damp_w = np.clip((WATER_TABLE_M + 0.35 - dtm) / 0.55, 0.0, 1.0)
    bush_w = np.clip(1.0 - forest_w - damp_w, 0.0, 1.0)
    moss_w = np.clip(0.35 + 0.65 * np.clip(exg * 2.5, 0.0, 1.0) * (0.4 + 0.6 * forest_w), 0.0, 1.0)
    total_rgb = np.maximum(forest_w + bush_w + damp_w, 1e-6)
    splat = np.stack(
        [
            np.clip(forest_w / total_rgb * 255.0, 0, 255),
            np.clip(bush_w / total_rgb * 255.0, 0, 255),
            np.clip(damp_w / total_rgb * 255.0, 0, 255),
            np.clip(moss_w * 255.0, 0, 255),
        ],
        axis=-1,
    ).astype(np.uint8)
    Image.fromarray(splat).save(TERRAIN_DIR / "parcel_1km_splatmap_rgba.png")

    # 3. CHM-driven Poisson-disk scatter strictly inside `plot land first`
    rng = np.random.default_rng(492026)
    entities: list[dict[str, Any]] = []
    existing_xy: list[tuple[float, float, float]] = []
    id_counter = [0]

    def chm_at(x: float, y: float) -> float:
        return sample_grid(chm, x, y, size_m)

    def exg_at(x: float, y: float) -> float:
        return sample_grid(exg, x, y, size_m)

    # Tall canopy trees concentrated where real satellite/DSM shows dense tree canopy
    n_meranti = scatter_layer(
        rng, poly_local,
        lambda x, y: np.clip(0.28 + 0.72 * (chm_at(x, y) - 2.0) / 5.5, 0.22, 1.0),
        "meranti_shorea", target_count=155, existing_xy=existing_xy, dtm=dtm, size_m=size_m,
        id_counter=id_counter, entities=entities,
    )
    n_pulai = scatter_layer(
        rng, poly_local,
        lambda x, y: np.clip(0.32 + 0.65 * (chm_at(x, y) - 1.2) / 5.0, 0.26, 0.96),
        "pulai_ramin", target_count=165, existing_xy=existing_xy, dtm=dtm, size_m=size_m,
        id_counter=id_counter, entities=entities, enforce_spacing_against_all=True,
    )
    n_palm = scatter_layer(
        rng, poly_local,
        lambda x, y: np.clip(0.35 + 0.55 * (chm_at(x, y) / 6.0), 0.30, 0.92),
        "nibung_palm", target_count=110, existing_xy=existing_xy, dtm=dtm, size_m=size_m,
        id_counter=id_counter, entities=entities,
    )
    n_mahang = scatter_layer(
        rng, poly_local,
        lambda x, y: np.clip(0.42 + 0.45 * (1.0 - abs(chm_at(x, y) - 3.5) / 5.0), 0.30, 0.95),
        "mahang_pioneer", target_count=190, existing_xy=existing_xy, dtm=dtm, size_m=size_m,
        id_counter=id_counter, entities=entities,
    )
    # Dense semak belukar (karamunting shrubs) filling open clearings & forest edges
    n_semak = scatter_layer(
        rng, poly_local,
        lambda x, y: np.clip(0.55 + 0.40 * (1.0 - chm_at(x, y) / 10.0) + 0.15 * exg_at(x, y), 0.35, 1.0),
        "karamunting_semak", target_count=850, existing_xy=existing_xy, dtm=dtm, size_m=size_m,
        id_counter=id_counter, entities=entities,
    )
    # Wild rainforest ferns (pakis hutan) thriving under canopy and moist hollows
    n_pakis = scatter_layer(
        rng, poly_local,
        lambda x, y: np.clip(0.48 + 0.42 * (chm_at(x, y) / 8.0), 0.40, 0.98),
        "pakis_hutan", target_count=1050, existing_xy=existing_xy, dtm=dtm, size_m=size_m,
        id_counter=id_counter, entities=entities,
    )
    # Dense swamp grass / alang-alang clumps (semak² bawah) across open ground
    n_grass = scatter_layer(
        rng, poly_local,
        lambda x, y: np.clip(0.50 + 0.48 * (1.0 - chm_at(x, y) / 9.0), 0.35, 1.0),
        "rumput_rawa_semak", target_count=1450, existing_xy=existing_xy, dtm=dtm, size_m=size_m,
        id_counter=id_counter, entities=entities,
    )
    # Fallen mossy rainforest logs for natural deadwood & foraging/building materials
    n_logs = scatter_layer(
        rng, poly_local,
        lambda x, y: np.clip(0.30 + 0.70 * (chm_at(x, y) / 8.0), 0.20, 0.95),
        "fallen_meranti_log", target_count=48, existing_xy=existing_xy, dtm=dtm, size_m=size_m,
        id_counter=id_counter, entities=entities,
    )

    counts = {
        "meranti_shorea": n_meranti,
        "pulai_ramin": n_pulai,
        "nibung_palm": n_palm,
        "mahang_pioneer": n_mahang,
        "karamunting_semak": n_semak,
        "pakis_hutan": n_pakis,
        "rumput_rawa_semak": n_grass,
        "fallen_meranti_log": n_logs,
    }
    total_mass_tonnes = sum(e["estimated_mass_kg"] for e in entities) / 1000.0

    manifest = {
        "schema_version": 1,
        "parcel_name": "plot land first",
        "location": anchor["origin"]["name"],
        "utm_epsg": UTM_EPSG,
        "area_m2": float(poly_local.area),
        "pre_built_structures": 0,
        "water_table_m": WATER_TABLE_M,
        "soil_density_kg_m3": SOIL_DENSITY_KG_M3,
        "total_entities": len(entities),
        "total_estimated_biomass_tonnes": round(total_mass_tonnes, 2),
        "species_counts": counts,
        "species_catalog": SPECIES_SPECS,
        "entities": entities,
    }
    out_json = BIOME_DIR / "kalbar_parcel_flora.json"
    out_json.write_text(json.dumps(manifest))
    print(f"[BIOME] Scattered {len(entities)} Kalbar flora entities ({total_mass_tonnes:.1f} t biomass) inside plot land first: {counts}")

    # 4. Two-panel biome distribution map
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 6.2), dpi=150)
    px = [p[0] for p in parcel_local]
    py = [p[1] for p in parcel_local]
    stroke = [pe.withStroke(linewidth=2.0, foreground="black")]

    ax0 = axes[0]
    im0 = ax0.imshow(dtm, extent=[-512, 512, -512, 512], origin="upper", cmap="terrain", vmin=0.3, vmax=3.3)
    ax0.contour(np.linspace(-512, 512, res), np.linspace(512, -512, res), dtm, levels=[WATER_TABLE_M], colors="#00E5FF", linewidths=1.2)
    ax0.plot(px, py, color="#FFEA00", linewidth=2.4, label="plot land first (untouched)")
    cb0 = fig.colorbar(im0, ax=ax0, fraction=0.046, pad=0.04)
    cb0.set_label("Bare-Earth DTM (m MSL)")
    ax0.set_title(
        f"Bare-Earth Diggable DTM (Canopy Stripped)\n"
        f"Parcel: {dtm_meta['parcel_elevation_min_m']:.2f}–{dtm_meta['parcel_elevation_max_m']:.2f} m | Water Table: {WATER_TABLE_M:.2f} m",
        fontsize=9.8, fontweight="bold",
    )
    ax0.set_xlabel("Local East (m)")
    ax0.set_ylabel("Local North (m)")
    ax0.legend(loc="lower right", fontsize=8)

    ax1 = axes[1]
    im1 = ax1.imshow(chm, extent=[-240, 240, -250, 250], origin="upper", cmap="YlGn", vmin=0, vmax=14)
    # Crop exact CHM display to [-240, 240, -250, 250]
    r0 = int((512 - 250) / 1024 * (res - 1))
    r1 = int((512 + 250) / 1024 * (res - 1))
    c0 = int((512 - 240) / 1024 * (res - 1))
    c1 = int((512 + 240) / 1024 * (res - 1))
    im1.set_data(chm[r0:r1, c0:c1])

    for sp_key in ("rumput_rawa_semak", "pakis_hutan", "karamunting_semak", "mahang_pioneer", "nibung_palm", "pulai_ramin", "meranti_shorea", "fallen_meranti_log"):
        pts = [e["pos_blender_m"] for e in entities if e["species"] == sp_key]
        if not pts:
            continue
        arr_p = np.array(pts)
        sz = {"rumput_rawa_semak": 2.5, "pakis_hutan": 3.5, "karamunting_semak": 5.5, "mahang_pioneer": 12.0, "nibung_palm": 14.0, "pulai_ramin": 18.0, "meranti_shorea": 24.0, "fallen_meranti_log": 20.0}[sp_key]
        ax1.scatter(arr_p[:, 0], arr_p[:, 1], s=sz, color=SPECIES_SPECS[sp_key]["color"], alpha=0.82, edgecolors="none", label=f"{sp_key} ({len(pts)})")

    ax1.plot(px, py, color="#00FFFF", linewidth=2.2)
    ax1.set_xlim(-220, 220)
    ax1.set_ylim(-245, 245)
    ax1.set_xlabel("Local East (m)")
    ax1.set_ylabel("Local North (m)")
    ax1.set_title(
        f"Kalbar Wild Flora Scatter ({len(entities):,} entities, 0 structures)\n"
        f"Est. Harvestable Biomass: {total_mass_tonnes:.0f} tonnes (ρ·V)",
        fontsize=9.8, fontweight="bold",
    )
    ax1.legend(loc="lower right", fontsize=6.6, markerscale=1.1, framealpha=0.86)
    ax1.text(0, 228, "100% Wild — Player Clears & Builds In-Game", color="white", fontsize=8, ha="center", path_effects=stroke)

    fig.suptitle("Alterra Phase 2 — Bintang Mas Bare-Earth DTM & Untouched Kalbar Rainforest/Bush Distribution", fontsize=11, fontweight="bold")
    fig.tight_layout()
    fig.savefig(MAPS_DIR / "kalbar_biome_distribution.png", dpi=150)
    plt.close(fig)
    print("BIOME_GENERATION_COMPLETE")


if __name__ == "__main__":
    main()
