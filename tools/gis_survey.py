#!/usr/bin/env python3
"""Alterra Phase 1 — Real-World Geographic Survey Pipeline.

Ingests:
  1. Exact KML parcel boundary (`world/source/plot_land_first.kml`)
  2. Copernicus GLO-30 30m DEM (COG via rasterio /vsicurl/)
  3. Esri World Imagery satellite orthophotos (z/y/x, reprojected to UTM 49S)
  4. OpenStreetMap 10 km macro vectors (waterways, roads, places, landuse)
  5. Equatorial solar ephemeris (astral + pysolar)

Produces:
  - world/gis/parcel_plot_land_first.geojson
  - world/gis/macro_10km_{waterways,roads,places,landuse}.geojson
  - world/gis/survey_summary.json
  - world/terrain/macro_20km_{heightmap_16bit.png,heightmap.raw,metadata.json,satellite.png}
  - world/terrain/parcel_1km_{heightmap_16bit.png,heightmap.raw,metadata.json,satellite.png}
  - world/terrain/parcel_close_z18_satellite.png
  - world/maps/{parcel_satellite_contour,macro_10km_geography,dem_elevation_analysis}.png
"""

from __future__ import annotations

import datetime
import io
import json
import math
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patheffects as pe
from matplotlib.colors import LightSource
import mercantile
import numpy as np
import pyproj
import rasterio
from rasterio.transform import from_bounds
from rasterio.warp import Resampling, reproject
import requests
from PIL import Image
from pysolar.solar import get_altitude, get_azimuth
from astral import LocationInfo
from astral.sun import sun
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, mapping
from shapely.ops import transform as shp_transform

REPO_ROOT = Path(__file__).resolve().parent.parent
WORLD_DIR = REPO_ROOT / "world"
SOURCE_KML = WORLD_DIR / "source" / "plot_land_first.kml"
GEO_ANCHOR_PATH = WORLD_DIR / "geo_anchor.json"
CACHE_DIR = WORLD_DIR / "cache"
GIS_DIR = WORLD_DIR / "gis"
TERRAIN_DIR = WORLD_DIR / "terrain"
MAPS_DIR = WORLD_DIR / "maps"

COPERNICUS_COG = (
    "/vsicurl/https://copernicus-dem-30m.s3.amazonaws.com/"
    "Copernicus_DSM_COG_10_S01_00_E109_00_DEM/"
    "Copernicus_DSM_COG_10_S01_00_E109_00_DEM.tif"
)
ESRI_TILE_URL = (
    "https://server.arcgisonline.com/ArcGIS/rest/services/"
    "World_Imagery/MapServer/tile/{z}/{y}/{x}"
)
OVERPASS_URL = "https://overpass.openstreetmap.fr/api/interpreter"
USER_AGENT = "AlterraGIS/1.0 (https://github.com/czejeje-zeft/Alterra)"

UTM_EPSG = 32749  # WGS84 / UTM Zone 49S
MACRO_SIZE_M = 20000.0  # 10 km radius -> 20 km x 20 km square
MACRO_RES = 1025
PARCEL_BUF_SIZE_M = 1024.0  # 1,024 m x 1,024 m local starter region (1.0 m/px)
PARCEL_BUF_RES = 1025
CHUNK_SIZE_M = 128.0


def compass_bearing(dx: float, dy: float) -> str:
    """Compass bearing from UTM delta (dx=East, dy=North)."""
    deg = (math.degrees(math.atan2(dx, dy)) + 360.0) % 360.0
    dirs = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
    idx = int((deg + 22.5) // 45.0) % 8
    return f"{dirs[idx]} ({deg:.0f}°)"


def parse_kml_polygon(kml_path: Path) -> tuple[str, list[tuple[float, float]]]:
    tree = ET.parse(kml_path)
    root = tree.getroot()
    ns = {"kml": "http://www.opengis.net/kml/2.2"}
    pm = root.find(".//kml:Placemark", ns)
    name = pm.findtext("kml:name", default="parcel", namespaces=ns).strip()
    coords_text = pm.findtext(".//kml:Polygon/kml:outerBoundaryIs/kml:LinearRing/kml:coordinates", namespaces=ns)
    if not coords_text:
        raise ValueError(f"No Polygon coordinates found in {kml_path}")
    coords: list[tuple[float, float]] = []
    for tok in coords_text.strip().split():
        parts = tok.split(",")
        coords.append((float(parts[0]), float(parts[1])))
    return name, coords


def save_heightmap_outputs(
    arr: np.ndarray,
    prefix: Path,
    size_m: float,
    epsg: int,
    cx: float,
    cy: float,
    source_name: str,
) -> dict[str, Any]:
    clean = np.nan_to_num(arr, nan=0.0).astype(np.float32)
    hmin = float(clean.min())
    hmax = float(clean.max())
    hmean = float(clean.mean())
    span = max(hmax - hmin, 1e-6)
    norm_u16 = np.clip(np.round((clean - hmin) / span * 65535.0), 0, 65535).astype(np.uint16)

    Image.fromarray(norm_u16).save(f"{prefix}_heightmap_16bit.png")
    clean.tofile(f"{prefix}_heightmap.raw")

    res = clean.shape[0]
    meta = {
        "source": source_name,
        "crs": f"EPSG:{epsg}",
        "center_utm_m": [round(cx, 3), round(cy, 3)],
        "size_m": size_m,
        "resolution": [res, res],
        "pixel_spacing_m": round(size_m / (res - 1), 4),
        "elevation_min_m": round(hmin, 3),
        "elevation_max_m": round(hmax, 3),
        "elevation_mean_m": round(hmean, 3),
        "vertical_scale_m": round(hmax - hmin, 3),
        "raw_dtype": "float32",
        "png_dtype": "uint16",
    }
    Path(f"{prefix}_metadata.json").write_text(json.dumps(meta, indent=2))
    return meta


def fetch_copernicus_dem(cx: float, cy: float) -> tuple[np.ndarray, np.ndarray, dict[str, Any], dict[str, Any], float]:
    print("[DEM] Opening Copernicus GLO-30 COG via /vsicurl/ ...")
    dst_crs = f"EPSG:{UTM_EPSG}"
    with rasterio.open(COPERNICUS_COG) as src:
        # 1. Macro 20 km x 20 km
        m_half = MACRO_SIZE_M / 2.0
        m_transform = from_bounds(cx - m_half, cy - m_half, cx + m_half, cy + m_half, MACRO_RES, MACRO_RES)
        macro_arr = np.zeros((MACRO_RES, MACRO_RES), dtype=np.float32)
        reproject(
            source=rasterio.band(src, 1),
            destination=macro_arr,
            src_transform=src.transform,
            src_crs=src.crs,
            dst_transform=m_transform,
            dst_crs=dst_crs,
            resampling=Resampling.bilinear,
        )

        # 2. Local 1,024 m x 1,024 m (cubic smoothed from 30m grid)
        p_half = PARCEL_BUF_SIZE_M / 2.0
        p_transform = from_bounds(cx - p_half, cy - p_half, cx + p_half, cy + p_half, PARCEL_BUF_RES, PARCEL_BUF_RES)
        parcel_arr = np.zeros((PARCEL_BUF_RES, PARCEL_BUF_RES), dtype=np.float32)
        reproject(
            source=rasterio.band(src, 1),
            destination=parcel_arr,
            src_transform=src.transform,
            src_crs=src.crs,
            dst_transform=p_transform,
            dst_crs=dst_crs,
            resampling=Resampling.cubic,
        )

    center_idx = PARCEL_BUF_RES // 2
    centroid_elev = float(parcel_arr[center_idx, center_idx])

    macro_meta = save_heightmap_outputs(
        macro_arr, TERRAIN_DIR / "macro_20km", MACRO_SIZE_M, UTM_EPSG, cx, cy, "Copernicus GLO-30 COG"
    )
    parcel_meta = save_heightmap_outputs(
        parcel_arr, TERRAIN_DIR / "parcel_1km", PARCEL_BUF_SIZE_M, UTM_EPSG, cx, cy, "Copernicus GLO-30 COG (cubic 1 m/px)"
    )
    print(f"[DEM] Centroid elev={centroid_elev:.2f} m | Macro [{macro_meta['elevation_min_m']:.2f}, {macro_meta['elevation_max_m']:.2f}] m | Local 1km [{parcel_meta['elevation_min_m']:.2f}, {parcel_meta['elevation_max_m']:.2f}] m")
    return macro_arr, parcel_arr, macro_meta, parcel_meta, centroid_elev


def download_esri_tile(z: int, x: int, y: int, session: requests.Session) -> Image.Image:
    tile_path = CACHE_DIR / "esri" / str(z) / str(y) / f"{x}.jpg"
    if tile_path.exists() and tile_path.stat().st_size > 100:
        return Image.open(tile_path).convert("RGB")
    tile_path.parent.mkdir(parents=True, exist_ok=True)
    url = ESRI_TILE_URL.format(z=z, y=y, x=x)
    resp = session.get(url, timeout=20)
    resp.raise_for_status()
    tile_path.write_bytes(resp.content)
    return Image.open(io.BytesIO(resp.content)).convert("RGB")


def stitch_and_reproject_esri(
    bounds_utm: tuple[float, float, float, float],
    zoom: int,
    out_w: int,
    out_h: int,
    out_path: Path,
    session: requests.Session,
) -> dict[str, Any]:
    minx, miny, maxx, maxy = bounds_utm
    utm_to_wgs = pyproj.Transformer.from_crs(f"EPSG:{UTM_EPSG}", "EPSG:4326", always_xy=True)
    corners_wgs = [
        utm_to_wgs.transform(minx, miny),
        utm_to_wgs.transform(minx, maxy),
        utm_to_wgs.transform(maxx, miny),
        utm_to_wgs.transform(maxx, maxy),
    ]
    west = min(c[0] for c in corners_wgs)
    east = max(c[0] for c in corners_wgs)
    south = min(c[1] for c in corners_wgs)
    north = max(c[1] for c in corners_wgs)

    tiles = list(mercantile.tiles(west, south, east, north, zooms=zoom))
    xs = sorted(set(t.x for t in tiles))
    ys = sorted(set(t.y for t in tiles))
    print(f"[IMG] Fetching Esri z{zoom}: {len(xs)}x{len(ys)} = {len(tiles)} tiles -> {out_path.name}")

    mosaic = np.zeros((len(ys) * 256, len(xs) * 256, 3), dtype=np.uint8)
    x_idx = {x: i for i, x in enumerate(xs)}
    y_idx = {y: i for i, y in enumerate(ys)}
    for t in tiles:
        im = np.asarray(download_esri_tile(t.z, t.x, t.y, session), dtype=np.uint8)
        r = y_idx[t.y] * 256
        c = x_idx[t.x] * 256
        mosaic[r : r + 256, c : c + 256, :] = im

    # Compute exact Web Mercator EPSG:3857 bounds of the stitched tile mosaic
    b_tl = mercantile.xy_bounds(xs[0], ys[0], zoom)
    b_br = mercantile.xy_bounds(xs[-1], ys[-1], zoom)
    src_transform = from_bounds(b_tl.left, b_br.bottom, b_br.right, b_tl.top, mosaic.shape[1], mosaic.shape[0])
    dst_transform = from_bounds(minx, miny, maxx, maxy, out_w, out_h)

    dst_arr = np.zeros((3, out_h, out_h if out_w == out_h else out_w), dtype=np.uint8)
    dst_arr = np.zeros((3, out_h, out_w), dtype=np.uint8)
    for ch in range(3):
        reproject(
            source=mosaic[:, :, ch],
            destination=dst_arr[ch],
            src_transform=src_transform,
            src_crs="EPSG:3857",
            dst_transform=dst_transform,
            dst_crs=f"EPSG:{UTM_EPSG}",
            resampling=Resampling.bilinear,
        )

    rgb = np.transpose(dst_arr, (1, 2, 0))
    Image.fromarray(rgb, mode="RGB").save(out_path)
    meta = {
        "bounds_utm_m": [round(minx, 3), round(miny, 3), round(maxx, 3), round(maxy, 3)],
        "width_px": out_w,
        "height_px": out_h,
        "zoom": zoom,
        "crs": f"EPSG:{UTM_EPSG}",
        "tile_count": len(tiles),
    }
    return meta


def overpass_query(name: str, query: str, cache_name: str, session: requests.Session) -> dict[str, Any]:
    cache_file = CACHE_DIR / "osm" / f"{cache_name}.json"
    if cache_file.exists() and cache_file.stat().st_size > 20:
        print(f"[OSM] Using cached {name} ({cache_file.name})")
        return json.loads(cache_file.read_text())
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    print(f"[OSM] Querying Overpass for {name} ...")
    last_err = None
    for attempt in range(3):
        try:
            resp = session.post(OVERPASS_URL, data={"data": query}, timeout=90)
            resp.raise_for_status()
            data = resp.json()
            cache_file.write_text(json.dumps(data))
            print(f"[OSM]   -> {len(data.get('elements', []))} elements received.")
            return data
        except Exception as exc:
            last_err = exc
            print(f"[OSM]   attempt {attempt + 1} failed: {exc}")
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"Overpass query '{name}' failed: {last_err}")


def elements_to_geojson(
    data: dict[str, Any],
    tf_to_utm: pyproj.Transformer,
    cx: float,
    cy: float,
    polygon_tags: set[str],
) -> dict[str, Any]:
    features: list[dict[str, Any]] = []
    for el in data.get("elements", []):
        etype = el.get("type")
        tags = el.get("tags", {})
        if not tags:
            continue
        geom_wgs = None
        if etype == "node" and "lat" in el and "lon" in el:
            geom_wgs = Point(el["lon"], el["lat"])
        elif etype == "way" and "geometry" in el:
            pts = [(p["lon"], p["lat"]) for p in el["geometry"]]
            if len(pts) < 2:
                continue
            is_closed = pts[0] == pts[-1] and len(pts) >= 4
            is_poly = is_closed and any(k in polygon_tags for k in tags.keys())
            if is_poly:
                geom_wgs = Polygon(pts)
            else:
                geom_wgs = LineString(pts)
        elif etype == "relation" and "members" in el:
            rings = []
            for m in el["members"]:
                if m.get("type") == "way" and m.get("role") == "outer" and "geometry" in m:
                    pts = [(p["lon"], p["lat"]) for p in m["geometry"]]
                    if len(pts) >= 4 and pts[0] == pts[-1]:
                        rings.append(Polygon(pts))
            if rings:
                geom_wgs = MultiPolygon(rings) if len(rings) > 1 else rings[0]
        if geom_wgs is None or geom_wgs.is_empty:
            continue

        geom_utm = shp_transform(tf_to_utm.transform, geom_wgs)
        center_pt = Point(cx, cy)
        dist_m = float(geom_utm.distance(center_pt))
        rep_pt = geom_utm.centroid if not geom_utm.is_empty else center_pt
        dx, dy = rep_pt.x - cx, rep_pt.y - cy
        props: dict[str, Any] = {
            "osm_id": f"{etype}/{el['id']}",
            "distance_m": round(dist_m, 1),
            "bearing": compass_bearing(dx, dy),
        }
        if geom_utm.geom_type in ("Polygon", "MultiPolygon"):
            props["area_m2"] = round(float(geom_utm.area), 1)
        elif geom_utm.geom_type == "LineString":
            props["length_m"] = round(float(geom_utm.length), 1)
        for k in ("name", "waterway", "natural", "highway", "landuse", "place", "surface", "width", "bridge"):
            if k in tags:
                props[k] = tags[k]
        features.append({"type": "Feature", "geometry": mapping(geom_wgs), "properties": props})
    return {"type": "FeatureCollection", "features": features}


def compute_solar_summary(lat: float, lon: float) -> dict[str, Any]:
    loc = LocationInfo("Bintang Mas", "Indonesia", "Asia/Pontianak", lat, lon)
    dates = {
        "march_equinox": datetime.date(2026, 3, 20),
        "june_solstice": datetime.date(2026, 6, 21),
        "september_equinox": datetime.date(2026, 9, 22),
        "december_solstice": datetime.date(2026, 12, 21),
    }
    wib = datetime.timezone(datetime.timedelta(hours=7))
    out: dict[str, Any] = {}
    for label, d in dates.items():
        s = sun(loc.observer, date=d, tzinfo=wib)
        noon_utc = s["noon"].astimezone(datetime.timezone.utc)
        out[label] = {
            "date": d.isoformat(),
            "sunrise_wib": s["sunrise"].strftime("%H:%M:%S"),
            "solar_noon_wib": s["noon"].strftime("%H:%M:%S"),
            "sunset_wib": s["sunset"].strftime("%H:%M:%S"),
            "day_length_hours": round((s["sunset"] - s["sunrise"]).total_seconds() / 3600.0, 2),
            "noon_altitude_deg": round(float(get_altitude(lat, lon, noon_utc)), 2),
            "noon_azimuth_deg": round(float(get_azimuth(lat, lon, noon_utc)), 2),
        }
    return out


def plot_geojson_utm(ax: plt.Axes, fc: dict[str, Any], tf_to_utm: pyproj.Transformer, cx: float, cy: float, **kwargs):
    filter_fn = kwargs.pop("filter_fn", None)
    for feat in fc["features"]:
        props = feat["properties"]
        if filter_fn and not filter_fn(props):
            continue
        geom = feat["geometry"]
        gtype = geom["type"]
        if gtype == "LineString":
            xs, ys = zip(*[tf_to_utm.transform(lon, lat) for lon, lat in geom["coordinates"]])
            ax.plot(np.array(xs) - cx, np.array(ys) - cy, **kwargs)
        elif gtype == "Polygon":
            ring = geom["coordinates"][0]
            xs, ys = zip(*[tf_to_utm.transform(lon, lat) for lon, lat in ring])
            ax.fill(np.array(xs) - cx, np.array(ys) - cy, **kwargs)
        elif gtype == "MultiPolygon":
            for poly in geom["coordinates"]:
                ring = poly[0]
                xs, ys = zip(*[tf_to_utm.transform(lon, lat) for lon, lat in ring])
                ax.fill(np.array(xs) - cx, np.array(ys) - cy, **kwargs)


def generate_maps(
    parcel_local: list[tuple[float, float]],
    edge_lengths: list[float],
    parcel_area_m2: float,
    macro_dem: np.ndarray,
    parcel_dem: np.ndarray,
    close_sat_path: Path,
    close_meta: dict[str, Any],
    macro_sat_path: Path,
    water_fc: dict[str, Any],
    roads_fc: dict[str, Any],
    places_fc: dict[str, Any],
    tf_to_utm: pyproj.Transformer,
    cx: float,
    cy: float,
) -> None:
    MAPS_DIR.mkdir(parents=True, exist_ok=True)
    px = np.array([p[0] for p in parcel_local])
    py = np.array([p[1] for p in parcel_local])
    stroke = [pe.withStroke(linewidth=2.5, foreground="black")]

    # --- Map 1: High-res Parcel Satellite + DEM Contours + Chunk Grid ---
    fig, ax = plt.subplots(figsize=(10, 10), dpi=160)
    close_img = np.asarray(Image.open(close_sat_path))
    b = close_meta["bounds_utm_m"]
    ext_close = [b[0] - cx, b[2] - cx, b[1] - cy, b[3] - cy]
    ax.imshow(close_img, extent=ext_close, origin="upper")

    # 128 m streaming chunk grid
    for g in np.arange(-512, 513, CHUNK_SIZE_M):
        ax.axvline(g, color="white", alpha=0.22, linestyle="--", linewidth=0.8)
        ax.axhline(g, color="white", alpha=0.22, linestyle="--", linewidth=0.8)

    # 0.5 m DEM contours from 1km local raster
    ph = PARCEL_BUF_SIZE_M / 2.0
    xs_dem = np.linspace(-ph, ph, PARCEL_BUF_RES)
    ys_dem = np.linspace(ph, -ph, PARCEL_BUF_RES)
    lvl_min = math.floor(float(parcel_dem.min()) * 2) / 2
    lvl_max = math.ceil(float(parcel_dem.max()) * 2) / 2
    if lvl_max - lvl_min < 0.5:
        lvl_max = lvl_min + 0.5
    levels = np.arange(lvl_min, lvl_max + 0.5, 0.5)
    cs = ax.contour(xs_dem, ys_dem, parcel_dem, levels=levels, colors="#FFE082", linewidths=0.75, alpha=0.65)
    ax.clabel(cs, inline=True, fontsize=6.5, fmt="%.1fm")

    # Local OSM waterways & roads
    plot_geojson_utm(ax, water_fc, tf_to_utm, cx, cy, color="#00E5FF", linewidth=1.8, alpha=0.85,
                     filter_fn=lambda p: p["distance_m"] < 600 and "waterway" in p)
    plot_geojson_utm(ax, roads_fc, tf_to_utm, cx, cy, color="#FFB74D", linewidth=1.6, alpha=0.9,
                     filter_fn=lambda p: p["distance_m"] < 600)

    # Exact KML parcel boundary
    ax.plot(px, py, color="#00FFFF", linewidth=2.8, label="plot land first (KML)")
    ax.fill(px, py, color="#00FFFF", alpha=0.07)
    ax.scatter([0], [0], color="#FF5252", s=45, zorder=10, edgecolor="white", linewidth=1.0)
    ax.text(6, 6, "Origin (0,0)", color="white", fontsize=8, path_effects=stroke)

    # Edge length annotations
    for i in range(4):
        mx = 0.5 * (px[i] + px[i + 1])
        my = 0.5 * (py[i] + py[i + 1])
        ax.text(mx, my, f"{edge_lengths[i]:.1f} m", color="#FFF59D", fontsize=8.5,
                fontweight="bold", ha="center", va="center", path_effects=stroke)
        ax.scatter([px[i]], [py[i]], color="#00FFFF", s=28, zorder=10, edgecolor="black")
        ax.text(px[i] + 5, py[i] - 5, f"P{i+1}", color="#80DEEA", fontsize=7.5, path_effects=stroke)

    # Scale bar (100 m)
    sb_x0, sb_y0 = ext_close[0] + 22, ext_close[2] + 24
    ax.plot([sb_x0, sb_x0 + 100], [sb_y0, sb_y0], color="white", linewidth=4)
    ax.plot([sb_x0, sb_x0 + 100], [sb_y0, sb_y0], color="black", linewidth=1.5)
    ax.text(sb_x0 + 50, sb_y0 + 10, "100 m", color="white", fontsize=8.5, ha="center", path_effects=stroke)
    # North arrow
    ax.annotate("N", xy=(ext_close[1] - 28, ext_close[3] - 18), xytext=(ext_close[1] - 28, ext_close[3] - 60),
                arrowprops=dict(arrowstyle="-|>", color="white", lw=2.2), color="white",
                fontsize=12, fontweight="bold", ha="center", path_effects=stroke)

    ax.set_xlim(ext_close[0], ext_close[1])
    ax.set_ylim(ext_close[2], ext_close[3])
    ax.set_xlabel("Local East (m) — UTM 49S")
    ax.set_ylabel("Local North (m) — UTM 49S")
    ax.set_title(
        f"Alterra Parcel Survey — 'plot land first' (Esri z18 + Copernicus DEM 0.5m Contours + 128m Grid)\n"
        f"Area: {parcel_area_m2:,.1f} m² ({parcel_area_m2/10000:.3f} ha) | Perimeter: {sum(edge_lengths):,.1f} m | Bintang Mas, Rasau Jaya",
        fontsize=10.5, fontweight="bold",
    )
    ax.legend(loc="lower right", fontsize=8.5, facecolor="#111111", labelcolor="white", framealpha=0.75)
    fig.tight_layout()
    fig.savefig(MAPS_DIR / "parcel_satellite_contour.png", dpi=160)
    plt.close(fig)

    # --- Map 2: 10 km Radius Macro Geography Map ---
    fig, ax = plt.subplots(figsize=(11, 11), dpi=160)
    macro_img = np.asarray(Image.open(macro_sat_path))
    mh = MACRO_SIZE_M / 2.0
    ax.imshow(macro_img, extent=[-mh, mh, -mh, mh], origin="upper")

    # OSM waterways & waterbodies
    plot_geojson_utm(ax, water_fc, tf_to_utm, cx, cy, color="#18FFFF", alpha=0.55,
                     filter_fn=lambda p: p["distance_m"] < 15000 and p.get("natural") == "water")
    plot_geojson_utm(ax, water_fc, tf_to_utm, cx, cy, color="#00B0FF", linewidth=1.8, alpha=0.9,
                     filter_fn=lambda p: p.get("waterway") == "river")
    plot_geojson_utm(ax, water_fc, tf_to_utm, cx, cy, color="#40C4FF", linewidth=0.9, alpha=0.75,
                     filter_fn=lambda p: p.get("waterway") in ("canal", "stream", "drain", "ditch"))

    # OSM roads
    plot_geojson_utm(ax, roads_fc, tf_to_utm, cx, cy, color="#FFD54F", linewidth=1.5, alpha=0.9,
                     filter_fn=lambda p: p.get("highway") in ("trunk", "primary", "secondary", "tertiary"))
    plot_geojson_utm(ax, roads_fc, tf_to_utm, cx, cy, color="#FFFFFF", linewidth=0.55, alpha=0.45,
                     filter_fn=lambda p: p.get("highway") not in ("trunk", "primary", "secondary", "tertiary"))

    # Range rings (1 km, 5 km, 10 km)
    theta = np.linspace(0, 2 * math.pi, 360)
    for r_m, lbl, col in [(1000, "1 km", "#00E676"), (5000, "5 km", "#FFEB3B"), (10000, "10 km", "#FF5252")]:
        ax.plot(r_m * np.cos(theta), r_m * np.sin(theta), color=col, linestyle="--", linewidth=1.3, alpha=0.9)
        ang = math.radians(52) if r_m == 10000 else math.radians(90)
        lx = r_m * math.cos(ang)
        ly = r_m * math.sin(ang) + (260 if r_m != 10000 else -380)
        ax.text(lx, ly, lbl, color=col, fontsize=8.5, fontweight="bold", ha="center", path_effects=stroke)

    # Label major rivers (deduped by nearest occurrence)
    seen_rivers = set()
    for feat in sorted(water_fc["features"], key=lambda f: f["properties"]["distance_m"]):
        props = feat["properties"]
        nm = props.get("name")
        if not nm or nm in seen_rivers or props.get("waterway") not in ("river", "canal"):
            continue
        geom = feat["geometry"]
        if geom["type"] != "LineString" or props["distance_m"] > 10500:
            continue
        mid = geom["coordinates"][len(geom["coordinates"]) // 2]
        rx, ry = tf_to_utm.transform(mid[0], mid[1])
        rx, ry = rx - cx, ry - cy
        if abs(rx) < 9200 and abs(ry) < 9200:
            ax.text(rx, ry, nm, color="#80D8FF", fontsize=7.5, fontweight="bold", ha="center", path_effects=stroke)
            seen_rivers.add(nm)
        if len(seen_rivers) >= 8:
            break

    # Label nearest settlements
    seen_places = set()
    for feat in sorted(places_fc["features"], key=lambda f: f["properties"]["distance_m"]):
        props = feat["properties"]
        nm = props.get("name")
        if not nm or nm in seen_places or props["distance_m"] > 10000:
            continue
        if props.get("place") not in ("city", "town", "village", "suburb", "hamlet"):
            continue
        lon, lat = feat["geometry"]["coordinates"]
        ux, uy = tf_to_utm.transform(lon, lat)
        ux, uy = ux - cx, uy - cy
        ax.scatter([ux], [uy], color="#FFAB91", s=22, zorder=8, edgecolor="black", linewidth=0.6)
        ax.text(ux, uy + 240, nm, color="#FFE0B2", fontsize=7.0, ha="center", path_effects=stroke)
        seen_places.add(nm)
        if len(seen_places) >= 14:
            break

    # Parcel marker
    ax.plot(px, py, color="#FF1744", linewidth=2.5, zorder=12)
    ax.scatter([0], [0], color="#FF1744", s=60, marker="*", zorder=13, edgecolor="white", linewidth=0.8)

    # Scale bar (2 km)
    ax.plot([-9200, -7200], [-9200, -9200], color="white", linewidth=4.5)
    ax.plot([-9200, -7200], [-9200, -9200], color="black", linewidth=1.6)
    ax.text(-8200, -8850, "2 km", color="white", fontsize=9, fontweight="bold", ha="center", path_effects=stroke)
    ax.annotate("N", xy=(9100, 9400), xytext=(9100, 7700),
                arrowprops=dict(arrowstyle="-|>", color="white", lw=2.5), color="white",
                fontsize=13, fontweight="bold", ha="center", path_effects=stroke)

    ax.set_xlim(-mh, mh)
    ax.set_ylim(-mh, mh)
    ax.set_xlabel("East from Parcel Origin (m)")
    ax.set_ylabel("North from Parcel Origin (m)")
    ax.set_title(
        "Alterra 10 km Macro Geographic Survey — Kubu Raya / Rasau Jaya, Kalimantan Barat\n"
        "Esri World Imagery + OpenStreetMap Rivers/Canals (blue), Major Roads (gold), Settlements & Range Rings",
        fontsize=10.5, fontweight="bold",
    )
    fig.tight_layout()
    fig.savefig(MAPS_DIR / "macro_10km_geography.png", dpi=160)
    plt.close(fig)

    # --- Map 3: DEM Elevation & Slope Analysis ---
    fig, axes = plt.subplots(1, 2, figsize=(14, 6.2), dpi=150)
    ls = LightSource(azdeg=315, altdeg=45)

    ax0 = axes[0]
    vmin0, vmax0 = float(np.percentile(macro_dem, 2)), float(np.percentile(macro_dem, 98))
    rgb_macro = ls.shade(macro_dem, cmap=plt.cm.terrain, vert_exag=8.0, blend_mode="overlay",
                         vmin=vmin0, vmax=max(vmax0, vmin0 + 1.0))
    ax0.imshow(rgb_macro, extent=[-mh, mh, -mh, mh], origin="upper")
    plot_geojson_utm(ax0, water_fc, tf_to_utm, cx, cy, color="#0044CC", linewidth=1.3, alpha=0.8,
                     filter_fn=lambda p: p.get("waterway") == "river")
    ax0.plot(10000 * np.cos(theta), 10000 * np.sin(theta), color="#FF1744", linestyle="--", linewidth=1.2)
    ax0.scatter([0], [0], color="#FF1744", s=40, marker="*", zorder=10)
    sm0 = plt.cm.ScalarMappable(cmap=plt.cm.terrain, norm=plt.Normalize(vmin=vmin0, vmax=max(vmax0, vmin0 + 1.0)))
    cb0 = fig.colorbar(sm0, ax=ax0, fraction=0.046, pad=0.04)
    cb0.set_label("DSM Elevation (m MSL)")
    ax0.set_xlim(-mh, mh)
    ax0.set_ylim(-mh, mh)
    ax0.set_title(f"20 km Macro Copernicus GLO-30 DSM\nMin {macro_dem.min():.1f}m | Mean {macro_dem.mean():.1f}m | Max {macro_dem.max():.1f}m", fontsize=10)
    ax0.set_xlabel("East (m)")
    ax0.set_ylabel("North (m)")

    ax1 = axes[1]
    dy_m, dx_m = np.gradient(parcel_dem, PARCEL_BUF_SIZE_M / (PARCEL_BUF_RES - 1))
    slope_deg = np.degrees(np.arctan(np.hypot(dx_m, dy_m)))
    vmin1, vmax1 = float(parcel_dem.min()), float(parcel_dem.max())
    im1 = ax1.imshow(parcel_dem, extent=[-ph, ph, -ph, ph], origin="upper", cmap="viridis", vmin=vmin1, vmax=max(vmax1, vmin1 + 0.5))
    ax1.contour(xs_dem, ys_dem, parcel_dem, levels=levels, colors="white", linewidths=0.45, alpha=0.55)
    ax1.plot(px, py, color="#00FFFF", linewidth=2.2, label="plot land first")
    cb1 = fig.colorbar(im1, ax=ax1, fraction=0.046, pad=0.04)
    cb1.set_label("Local DSM Height (m)")
    ax1.set_title(
        f"1 km Local Parcel Elevation (1 m/px)\n"
        f"Min {parcel_dem.min():.2f}m | Max {parcel_dem.max():.2f}m | Median slope {np.median(slope_deg):.2f}° (P95 {np.percentile(slope_deg, 95):.2f}°)",
        fontsize=10,
    )
    ax1.set_xlabel("East (m)")
    ax1.set_ylabel("North (m)")
    ax1.legend(loc="lower right", fontsize=8)

    fig.suptitle("Alterra Real-World Elevation & Terrain Profile (Note: DSM includes tree canopy height on flat peat/delta land)", fontsize=11, fontweight="bold")
    fig.tight_layout()
    fig.savefig(MAPS_DIR / "dem_elevation_analysis.png", dpi=150)
    plt.close(fig)


def main() -> None:
    GIS_DIR.mkdir(parents=True, exist_ok=True)
    TERRAIN_DIR.mkdir(parents=True, exist_ok=True)
    MAPS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Parse KML & compute exact UTM 49S metrics
    name, wgs_coords = parse_kml_polygon(SOURCE_KML)
    tf_to_utm = pyproj.Transformer.from_crs("EPSG:4326", f"EPSG:{UTM_EPSG}", always_xy=True)
    tf_to_wgs = pyproj.Transformer.from_crs(f"EPSG:{UTM_EPSG}", "EPSG:4326", always_xy=True)
    utm_pts = [tf_to_utm.transform(lon, lat) for lon, lat in wgs_coords]
    poly_utm = Polygon(utm_pts)
    cx, cy = float(poly_utm.centroid.x), float(poly_utm.centroid.y)
    clon, clat = tf_to_wgs.transform(cx, cy)
    edge_lengths = [math.hypot(utm_pts[i + 1][0] - utm_pts[i][0], utm_pts[i + 1][1] - utm_pts[i][1]) for i in range(4)]
    parcel_local = [(round(x - cx, 3), round(y - cy, 3)) for x, y in utm_pts]

    parcel_gj = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": mapping(Polygon(wgs_coords)),
                "properties": {
                    "name": name,
                    "utm_epsg": UTM_EPSG,
                    "centroid_lat": round(clat, 7),
                    "centroid_lon": round(clon, 7),
                    "centroid_utm_e": round(cx, 3),
                    "centroid_utm_n": round(cy, 3),
                    "area_m2": round(float(poly_utm.area), 2),
                    "area_ha": round(float(poly_utm.area) / 10000.0, 4),
                    "perimeter_m": round(float(poly_utm.length), 2),
                    "edge_lengths_m": [round(e, 2) for e in edge_lengths],
                    "local_vertices_m": parcel_local,
                },
            }
        ],
    }
    (GIS_DIR / "parcel_plot_land_first.geojson").write_text(json.dumps(parcel_gj, indent=2))
    print(f"[KML] '{name}' area={poly_utm.area:,.2f} m² ({poly_utm.area/10000:.4f} ha) centroid=({clat:.7f}, {clon:.7f})")

    # 2. Copernicus DEM extraction
    macro_dem, parcel_dem, macro_meta, parcel_meta, centroid_elev = fetch_copernicus_dem(cx, cy)

    # Update world/geo_anchor.json with measured DEM elevation
    anchor = json.loads(GEO_ANCHOR_PATH.read_text())
    anchor["origin"]["elevation_m"] = round(centroid_elev, 2)
    GEO_ANCHOR_PATH.write_text(json.dumps(anchor, indent=2) + "\n")

    # 3. Esri World Imagery satellite orthophotos (UTM 49S reprojected)
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    p_half = PARCEL_BUF_SIZE_M / 2.0
    m_half = MACRO_SIZE_M / 2.0
    xs_l = [p[0] for p in utm_pts]
    ys_l = [p[1] for p in utm_pts]
    close_bounds = (min(xs_l) - 80.0, min(ys_l) - 80.0, max(xs_l) + 80.0, max(ys_l) + 80.0)
    cw_m = close_bounds[2] - close_bounds[0]
    ch_m = close_bounds[3] - close_bounds[1]
    close_w = 1024
    close_h = int(round(1024 * (ch_m / cw_m)))

    parcel_sat_meta = stitch_and_reproject_esri(
        (cx - p_half, cy - p_half, cx + p_half, cy + p_half),
        zoom=17, out_w=1024, out_h=1024,
        out_path=TERRAIN_DIR / "parcel_1km_satellite.png", session=session,
    )
    close_sat_meta = stitch_and_reproject_esri(
        close_bounds,
        zoom=18, out_w=close_w, out_h=close_h,
        out_path=TERRAIN_DIR / "parcel_close_z18_satellite.png", session=session,
    )
    macro_sat_meta = stitch_and_reproject_esri(
        (cx - m_half, cy - m_half, cx + m_half, cy + m_half),
        zoom=12, out_w=1024, out_h=1024,
        out_path=TERRAIN_DIR / "macro_20km_satellite.png", session=session,
    )

    # 4. OpenStreetMap 10 km macro vectors
    q_water = f"""
    [out:json][timeout:60];
    (
      way["waterway"](around:10000,{clat},{clon});
      way["natural"="water"](around:10000,{clat},{clon});
      relation["natural"="water"](around:10000,{clat},{clon});
      relation["waterway"](around:10000,{clat},{clon});
    );
    out geom;
    """
    q_roads = f"""
    [out:json][timeout:60];
    (
      way["highway"](around:10000,{clat},{clon});
    );
    out geom;
    """
    q_places_landuse = f"""
    [out:json][timeout:60];
    (
      node["place"](around:10000,{clat},{clon});
      way["landuse"](around:10000,{clat},{clon});
      way["natural"~"wood|forest|wetland|scrub|grassland|coastline"](around:10000,{clat},{clon});
    );
    out geom;
    """

    raw_water = overpass_query("waterways & water", q_water, "water_10km", session)
    time.sleep(2.0)
    raw_roads = overpass_query("roads & paths", q_roads, "roads_10km", session)
    time.sleep(2.0)
    raw_places = overpass_query("places & landuse", q_places_landuse, "places_landuse_10km", session)

    water_fc = elements_to_geojson(raw_water, tf_to_utm, cx, cy, {"natural", "landuse"})
    roads_fc = elements_to_geojson(raw_roads, tf_to_utm, cx, cy, set())
    places_landuse_fc = elements_to_geojson(raw_places, tf_to_utm, cx, cy, {"landuse", "natural"})

    places_fc = {
        "type": "FeatureCollection",
        "features": [f for f in places_landuse_fc["features"] if "place" in f["properties"]],
    }
    landuse_fc = {
        "type": "FeatureCollection",
        "features": [f for f in places_landuse_fc["features"] if "place" not in f["properties"]],
    }

    (GIS_DIR / "macro_10km_waterways.geojson").write_text(json.dumps(water_fc))
    (GIS_DIR / "macro_10km_roads.geojson").write_text(json.dumps(roads_fc))
    (GIS_DIR / "macro_10km_places.geojson").write_text(json.dumps(places_fc))
    (GIS_DIR / "macro_10km_landuse.geojson").write_text(json.dumps(landuse_fc))

    # Summarize named features
    named_water: dict[str, dict[str, Any]] = {}
    water_types: dict[str, int] = {}
    for f in water_fc["features"]:
        p = f["properties"]
        wt = p.get("waterway") or p.get("natural") or "other"
        water_types[wt] = water_types.get(wt, 0) + 1
        nm = p.get("name")
        if nm and (nm not in named_water or p["distance_m"] < named_water[nm]["distance_m"]):
            named_water[nm] = {"name": nm, "type": wt, "distance_m": p["distance_m"], "bearing": p["bearing"]}

    named_roads: dict[str, dict[str, Any]] = {}
    road_types: dict[str, int] = {}
    for f in roads_fc["features"]:
        p = f["properties"]
        rt = p.get("highway", "other")
        road_types[rt] = road_types.get(rt, 0) + 1
        nm = p.get("name")
        if nm and (nm not in named_roads or p["distance_m"] < named_roads[nm]["distance_m"]):
            named_roads[nm] = {"name": nm, "type": rt, "distance_m": p["distance_m"], "bearing": p["bearing"]}

    nearest_places = sorted(
        [
            {
                "name": f["properties"].get("name", "unnamed"),
                "place": f["properties"].get("place"),
                "distance_km": round(f["properties"]["distance_m"] / 1000.0, 2),
                "bearing": f["properties"]["bearing"],
            }
            for f in places_fc["features"]
        ],
        key=lambda x: x["distance_km"],
    )[:20]

    landuse_counts: dict[str, int] = {}
    for f in landuse_fc["features"]:
        p = f["properties"]
        lt = p.get("landuse") or p.get("natural") or "other"
        landuse_counts[lt] = landuse_counts.get(lt, 0) + 1

    solar_summary = compute_solar_summary(clat, clon)

    summary = {
        "location_name": anchor["origin"]["name"],
        "parcel": {
            "kml_name": name,
            "centroid_wgs84": {"lat": round(clat, 7), "lon": round(clon, 7), "dsm_elevation_m": round(centroid_elev, 2)},
            "utm_epsg": UTM_EPSG,
            "centroid_utm_m": [round(cx, 2), round(cy, 2)],
            "area_m2": round(float(poly_utm.area), 2),
            "area_ha": round(float(poly_utm.area) / 10000.0, 4),
            "perimeter_m": round(float(poly_utm.length), 2),
            "edge_lengths_m": [round(e, 2) for e in edge_lengths],
        },
        "dem": {"macro_20km": macro_meta, "parcel_1km": parcel_meta},
        "imagery": {"parcel_1km": parcel_sat_meta, "parcel_close_z18": close_sat_meta, "macro_20km": macro_sat_meta},
        "osm_10km": {
            "waterways_count": len(water_fc["features"]),
            "waterway_types": dict(sorted(water_types.items(), key=lambda kv: -kv[1])),
            "nearest_named_waterways": sorted(named_water.values(), key=lambda x: x["distance_m"])[:15],
            "roads_count": len(roads_fc["features"]),
            "road_types": dict(sorted(road_types.items(), key=lambda kv: -kv[1])),
            "nearest_named_roads": sorted(named_roads.values(), key=lambda x: x["distance_m"])[:15],
            "places_count": len(places_fc["features"]),
            "nearest_places": nearest_places,
            "landuse_natural_count": len(landuse_fc["features"]),
            "landuse_types": dict(sorted(landuse_counts.items(), key=lambda kv: -kv[1])),
        },
        "solar_ephemeris_2026": solar_summary,
    }
    (GIS_DIR / "survey_summary.json").write_text(json.dumps(summary, indent=2))

    # 5. Cartographic inspection maps
    print("[MAP] Rendering inspection maps ...")
    generate_maps(
        parcel_local=parcel_local,
        edge_lengths=edge_lengths,
        parcel_area_m2=float(poly_utm.area),
        macro_dem=macro_dem,
        parcel_dem=parcel_dem,
        close_sat_path=TERRAIN_DIR / "parcel_close_z18_satellite.png",
        close_meta=close_sat_meta,
        macro_sat_path=TERRAIN_DIR / "macro_20km_satellite.png",
        water_fc=water_fc,
        roads_fc=roads_fc,
        places_fc=places_fc,
        tf_to_utm=tf_to_utm,
        cx=cx,
        cy=cy,
    )
    print("GIS_SURVEY_COMPLETE")


if __name__ == "__main__":
    main()
