#!/usr/bin/env python3
"""Alterra Phase 3 — High-Resolution Calibrated PBR Texture Generator (2K Ground / 1K Flora & Water).

Generates seamless PBR texture sets under `assets/textures/kalbar/`:
  - 2048x2048 Ground Soil Sets (albedo sRGB, OpenGL +Y normal, ORM R=AO G=Rough B=Metal):
      * ground_peat_litter     (dark tropical peat + veined fallen leaves + twigs)
      * ground_moss_loam       (mossy wild-bush loam + organic crumbs)
      * ground_dug_subsoil     (freshly excavated stratified wet peat-clay subsoil)
      * ground_riverbed_silt   (dark saturated riverbed silt + alluvial ripples)
  - 1024x1024 Seamless Water Wave Normals:
      * water_normal_a.png, water_normal_b.png
  - 1024x1024 Bark Sets:
      * bark_meranti, bark_pulai, bark_palm, bark_mossy_log
  - 1024x1024 Color-Bled RGBA Botanical Cutout Sets:
      * foliage_canopy, foliage_palm_frond, foliage_mahang,
        foliage_karamunting, foliage_fern, foliage_swamp_grass
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy.ndimage import distance_transform_edt, sobel

REPO_ROOT = Path(__file__).resolve().parent.parent
TEX_DIR = REPO_ROOT / "assets" / "textures" / "kalbar"
GROUND_RES = 2048
DETAIL_RES = 1024


def tileable_fbm(res: int, seed: int, octaves: list[tuple[int, float]]) -> np.ndarray:
    rng = np.random.default_rng(seed)
    acc = np.zeros((res, res), dtype=np.float32)
    total_w = 0.0
    for freq, weight in octaves:
        grid = rng.random((freq, freq), dtype=np.float32)
        pad = 2
        tiled = np.pad(grid, pad, mode="wrap")
        up_sz = int(res * (freq + 2 * pad) / freq)
        up = np.asarray(
            Image.fromarray(tiled, mode="F").resize((up_sz, up_sz), resample=Image.Resampling.BICUBIC),
            dtype=np.float32,
        )
        margin = int(round(res * pad / freq))
        crop = up[margin : margin + res, margin : margin + res]
        if crop.shape != (res, res):
            crop = np.asarray(Image.fromarray(crop, mode="F").resize((res, res), Image.Resampling.BILINEAR))
        acc += crop * weight
        total_w += weight
    acc /= max(total_w, 1e-6)
    return (acc - acc.min()) / max(acc.max() - acc.min(), 1e-6)


def height_to_normal_gl(height: np.ndarray, strength: float = 4.0) -> np.ndarray:
    dx = sobel(height.astype(np.float32), axis=1, mode="wrap") * strength
    dy = sobel(height.astype(np.float32), axis=0, mode="wrap") * strength
    nx = -dx
    ny = dy  # OpenGL +Y up
    nz = np.ones_like(height, dtype=np.float32)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    rgb = np.stack([(nx * inv_len * 0.5 + 0.5), (ny * inv_len * 0.5 + 0.5), (nz * inv_len * 0.5 + 0.5)], axis=-1)
    return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)


def bleed_rgb_into_alpha(rgb_f: np.ndarray, alpha_f: np.ndarray) -> np.ndarray:
    """Nearest-neighbor color dilation into transparent texels to eliminate dark mipmap halos."""
    mask = alpha_f > 0.1
    if not np.any(mask):
        return rgb_f
    _, indices = distance_transform_edt(~mask, return_indices=True)
    out = rgb_f.copy()
    out[~mask] = rgb_f[indices[0][~mask], indices[1][~mask]]
    return out


def save_pbr_set(name: str, albedo: np.ndarray, height: np.ndarray, roughness: np.ndarray, ao: np.ndarray, normal_strength: float = 4.0) -> None:
    TEX_DIR.mkdir(parents=True, exist_ok=True)
    if albedo.shape[2] == 3:
        alb_u8 = np.clip(albedo * 255.0, 20, 232).astype(np.uint8)
        Image.fromarray(alb_u8).save(TEX_DIR / f"{name}_albedo.png", optimize=True)
    else:
        bled = bleed_rgb_into_alpha(albedo[:, :, :3], albedo[:, :, 3])
        alb_rgb = np.clip(bled * 255.0, 20, 232).astype(np.uint8)
        alpha = np.clip(albedo[:, :, 3] * 255.0, 0, 255).astype(np.uint8)
        Image.fromarray(np.dstack([alb_rgb, alpha])).save(TEX_DIR / f"{name}_albedo.png", optimize=True)

    Image.fromarray(height_to_normal_gl(height, strength=normal_strength)).save(TEX_DIR / f"{name}_normal.png", optimize=True)
    orm = np.stack([
        np.clip(ao * 255.0, 40, 255),
        np.clip(roughness * 255.0, 32, 250),
        np.zeros_like(ao),
    ], axis=-1).astype(np.uint8)
    Image.fromarray(orm).save(TEX_DIR / f"{name}_orm.png", optimize=True)


def make_water_normals() -> None:
    print("[TEX] Generating 1K seamless water wave normal maps ...")
    y, x = np.mgrid[0:DETAIL_RES, 0:DETAIL_RES].astype(np.float32) / DETAIL_RES
    # Layer A: primary wind waves + medium capillary ripples
    n_a1 = tileable_fbm(DETAIL_RES, 801, [(6, 0.45), (14, 0.30), (32, 0.15), (64, 0.10)])
    swell_a = 0.5 + 0.5 * np.sin((x * 5.0 + y * 2.0 + n_a1 * 0.9) * math.tau)
    h_a = 0.55 * n_a1 + 0.45 * swell_a
    Image.fromarray(height_to_normal_gl(h_a, strength=2.6)).save(TEX_DIR / "water_normal_a.png", optimize=True)

    # Layer B: cross-ripples & fine capillary shimmer
    n_b1 = tileable_fbm(DETAIL_RES, 802, [(8, 0.35), (20, 0.35), (48, 0.20), (96, 0.10)])
    swell_b = 0.5 + 0.5 * np.sin((-x * 3.0 + y * 6.0 + n_b1 * 1.1) * math.tau)
    h_b = 0.62 * n_b1 + 0.38 * swell_b
    Image.fromarray(height_to_normal_gl(h_b, strength=2.2)).save(TEX_DIR / "water_normal_b.png", optimize=True)


def make_grounds_2k() -> None:
    print("[TEX] Generating 2K (2048x2048) ground soil PBR sets ...")
    rng = np.random.default_rng(2201)
    y, x = np.mgrid[0:GROUND_RES, 0:GROUND_RES].astype(np.float32) / GROUND_RES

    # 1. Tropical peat litter (2K crisp fallen leaves + twigs + rich humus)
    n_soil = tileable_fbm(GROUND_RES, 201, [(8, 0.35), (20, 0.30), (48, 0.20), (112, 0.15)])
    n_grit = tileable_fbm(GROUND_RES, 202, [(64, 0.55), (160, 0.45)])
    base = np.array([0.19, 0.135, 0.09]) * (0.65 + 0.55 * n_soil[:, :, None] + 0.18 * n_grit[:, :, None])
    img = Image.fromarray(np.clip(base * 255, 20, 220).astype(np.uint8))
    h_img = Image.fromarray(np.clip((0.65 * n_soil + 0.35 * n_grit) * 165, 0, 255).astype(np.uint8))
    dr, dh = ImageDraw.Draw(img), ImageDraw.Draw(h_img)

    # Fine twigs
    for _ in range(280):
        tx, ty = float(rng.uniform(0, GROUND_RES)), float(rng.uniform(0, GROUND_RES))
        ang = float(rng.uniform(0, math.tau))
        ln = float(rng.uniform(36, 125))
        wd = int(rng.integers(3, 8))
        x2, y2 = tx + math.cos(ang) * ln, ty + math.sin(ang) * ln
        col = (int(rng.integers(58, 96)), int(rng.integers(42, 68)), int(rng.integers(26, 44)))
        for ox in (-GROUND_RES, 0, GROUND_RES):
            for oy in (-GROUND_RES, 0, GROUND_RES):
                if -140 < tx + ox < GROUND_RES + 140 and -140 < ty + oy < GROUND_RES + 140:
                    dr.line([(tx + ox, ty + oy), (x2 + ox, y2 + oy)], fill=col, width=wd)
                    dh.line([(tx + ox, ty + oy), (x2 + ox, y2 + oy)], fill=int(rng.integers(180, 235)), width=wd)

    # Fallen dipterocarp leaves with midrib
    for _ in range(1600):
        cx, cy = float(rng.uniform(0, GROUND_RES)), float(rng.uniform(0, GROUND_RES))
        ang = float(rng.uniform(0, math.tau))
        ln = float(rng.uniform(28, 72))
        wd = float(rng.uniform(11, 28))
        pts = []
        for k in range(10):
            t = k / 10.0 * math.tau
            lx = math.cos(t) * ln * 0.5
            ly = math.sin(t) * wd * 0.5 * (1.0 - 0.3 * max(0.0, math.cos(t)))
            pts.append((cx + lx * math.cos(ang) - ly * math.sin(ang), cy + lx * math.sin(ang) + ly * math.cos(ang)))
        dry = float(rng.uniform(0.0, 1.0))
        col = (
            int(58 + 72 * dry + rng.integers(-8, 8)),
            int(44 + 46 * dry + rng.integers(-6, 8)),
            int(20 + 24 * dry + rng.integers(-4, 6)),
        )
        hv = int(rng.integers(150, 245))
        for ox in (-GROUND_RES, 0, GROUND_RES):
            for oy in (-GROUND_RES, 0, GROUND_RES):
                if -90 < cx + ox < GROUND_RES + 90 and -90 < cy + oy < GROUND_RES + 90:
                    spts = [(p[0] + ox, p[1] + oy) for p in pts]
                    dr.polygon(spts, fill=col)
                    dh.polygon(spts, fill=hv)

    alb1 = np.asarray(img, dtype=np.float32) / 255.0
    h1 = np.asarray(h_img.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    save_pbr_set("ground_peat_litter", alb1, h1, 0.78 + 0.16 * (1.0 - h1), 0.48 + 0.52 * h1, normal_strength=4.2)

    # 2. Wild bush moss & organic loam (2K)
    n_g = tileable_fbm(GROUND_RES, 203, [(8, 0.35), (24, 0.30), (64, 0.20), (144, 0.15)])
    n_m = tileable_fbm(GROUND_RES, 204, [(6, 0.45), (18, 0.35), (48, 0.20)])
    soil_c = np.array([0.22, 0.165, 0.105])
    moss_c = np.array([0.19, 0.31, 0.115])
    mix = np.clip((n_m - 0.25) * 1.85, 0.0, 1.0)
    alb2 = (soil_c * (1.0 - mix[:, :, None]) + moss_c * mix[:, :, None]) * (0.72 + 0.52 * n_g[:, :, None])
    save_pbr_set("ground_moss_loam", alb2, 0.55 * n_g + 0.45 * mix, 0.80 + 0.14 * (1.0 - n_g), 0.54 + 0.46 * n_g, normal_strength=3.6)

    # 3. Freshly excavated stratified peat-clay subsoil (2K — revealed when digging parit!)
    n_sub = tileable_fbm(GROUND_RES, 205, [(6, 0.35), (16, 0.30), (48, 0.20), (128, 0.15)])
    strata = 0.5 + 0.5 * np.sin((y * 14.0 + n_sub * 1.8) * math.tau)
    clay_c = np.array([0.29, 0.20, 0.12])  # Warm wet Bornean peat-clay
    peat_band = np.array([0.14, 0.095, 0.065])  # Dark decomposed organic peat seam
    alb3 = peat_band * (1.0 - strata[:, :, None]) + clay_c * strata[:, :, None]
    alb3 *= (0.76 + 0.46 * n_sub[:, :, None])
    h3 = np.clip(0.58 * n_sub + 0.42 * strata, 0.0, 1.0)
    save_pbr_set("ground_dug_subsoil", alb3, h3, 0.52 + 0.28 * (1.0 - h3), 0.46 + 0.54 * h3, normal_strength=5.2)

    # 4. Saturated riverbed silt & alluvial ripples (2K)
    n_silt = tileable_fbm(GROUND_RES, 206, [(8, 0.40), (24, 0.30), (64, 0.20), (128, 0.10)])
    ripples = 0.5 + 0.5 * np.sin((x * 16.0 + n_silt * 1.5) * math.tau)
    h4 = np.clip(0.45 * n_silt + 0.55 * ripples, 0.0, 1.0)
    alb4 = np.array([0.12, 0.10, 0.075]) * (0.75 + 0.48 * h4[:, :, None])
    save_pbr_set("ground_riverbed_silt", alb4, h4, 0.26 + 0.22 * (1.0 - h4), 0.55 + 0.45 * h4, normal_strength=3.4)


def make_barks_1k() -> None:
    print("[TEX] Generating 1K (1024x1024) bark PBR sets ...")
    y, x = np.mgrid[0:DETAIL_RES, 0:DETAIL_RES].astype(np.float32) / DETAIL_RES

    n_base = tileable_fbm(DETAIL_RES, 101, [(8, 0.35), (20, 0.30), (48, 0.20), (96, 0.15)])
    furrow = np.power(0.5 + 0.5 * np.sin((x * 20.0 + n_base * 2.1) * math.tau), 0.62)
    h = np.clip(0.66 * furrow + 0.34 * n_base, 0.0, 1.0)
    moss = np.clip((tileable_fbm(DETAIL_RES, 102, [(6, 0.55), (18, 0.45)]) - 0.56) * 3.0, 0.0, 1.0)
    alb = np.array([0.23, 0.17, 0.13]) * (0.68 + 0.62 * h[:, :, None])
    alb = alb * (1.0 - 0.55 * moss[:, :, None]) + np.array([0.16, 0.26, 0.11]) * (0.55 * moss[:, :, None])
    save_pbr_set("bark_meranti", alb, h, 0.78 + 0.15 * (1.0 - h), 0.50 + 0.50 * h, normal_strength=6.8)

    n2 = tileable_fbm(DETAIL_RES, 103, [(8, 0.4), (24, 0.35), (64, 0.25)])
    stripes = 0.5 + 0.5 * np.sin((x * 26.0 + n2 * 1.4) * math.tau)
    h2 = np.clip(0.42 * stripes + 0.58 * n2, 0.0, 1.0)
    alb2 = np.array([0.36, 0.31, 0.25]) * (0.76 + 0.42 * h2[:, :, None])
    save_pbr_set("bark_pulai", alb2, h2, 0.70 + 0.18 * (1.0 - h2), 0.66 + 0.34 * h2, normal_strength=4.5)

    n3 = tileable_fbm(DETAIL_RES, 104, [(8, 0.45), (24, 0.30), (64, 0.25)])
    rings = np.power(0.5 + 0.5 * np.sin((y * 28.0 + n3 * 0.55) * math.tau), 2.2)
    h3 = np.clip(0.60 * (1.0 - rings) + 0.40 * n3, 0.0, 1.0)
    alb3 = np.array([0.30, 0.26, 0.21]) * (0.72 + 0.45 * (1.0 - rings[:, :, None]))
    save_pbr_set("bark_palm", alb3, h3, 0.75 + 0.15 * n3, 0.52 + 0.48 * h3, normal_strength=5.8)

    n4 = tileable_fbm(DETAIL_RES, 105, [(8, 0.40), (20, 0.35), (56, 0.25)])
    moss4 = np.clip((tileable_fbm(DETAIL_RES, 106, [(6, 0.55), (16, 0.45)]) - 0.36) * 2.7, 0.0, 1.0)
    alb4 = np.array([0.19, 0.13, 0.09]) * (0.70 + 0.55 * n4[:, :, None])
    alb4 = alb4 * (1.0 - moss4[:, :, None]) + np.array([0.17, 0.30, 0.10]) * (0.75 + 0.45 * n4[:, :, None]) * moss4[:, :, None]
    save_pbr_set("bark_mossy_log", alb4, 0.58 * n4 + 0.42 * moss4, 0.76 + 0.18 * moss4, 0.48 + 0.52 * n4, normal_strength=6.2)


def draw_leaf(dr, da, dh, cx, cy, length, width, angle, color, vein_h=215):
    pts = []
    for i in range(16):
        t = i / 16.0 * math.tau
        rx = math.cos(t) * length * 0.5
        ry = math.sin(t) * width * 0.5 * (1.0 - 0.34 * max(0.0, math.cos(t)))
        pts.append((cx + rx * math.cos(angle) - ry * math.sin(angle), cy + rx * math.sin(angle) + ry * math.cos(angle)))
    dr.polygon(pts, fill=color)
    da.polygon(pts, fill=255)
    dh.polygon(pts, fill=vein_h)
    vein_col = tuple(min(225, c + 20) for c in color)
    x0, y0 = cx - math.cos(angle) * length * 0.46, cy - math.sin(angle) * length * 0.46
    x1, y1 = cx + math.cos(angle) * length * 0.46, cy + math.sin(angle) * length * 0.46
    dr.line([(x0, y0), (x1, y1)], fill=vein_col, width=3)
    dh.line([(x0, y0), (x1, y1)], fill=250, width=3)
    # Lateral leaf veins
    for k in range(-3, 4):
        frac = k * 0.12
        vx, vy = cx + math.cos(angle) * length * frac, cy + math.sin(angle) * length * frac
        for side in (-1, 1):
            la = angle + side * 0.75
            ex, ey = vx + math.cos(la) * width * 0.34, vy + math.sin(la) * width * 0.34
            dr.line([(vx, vy), (ex, ey)], fill=vein_col, width=1)
            dh.line([(vx, vy), (ex, ey)], fill=236, width=1)


def make_foliage_branch(name: str, seed: int, count: int, leaf_len: tuple[float, float], leaf_w: tuple[float, float], base_rgb: tuple[int, int, int], flowers: bool = False) -> None:
    rng = np.random.default_rng(seed)
    rgb = Image.new("RGB", (DETAIL_RES, DETAIL_RES), base_rgb)
    alpha = Image.new("L", (DETAIL_RES, DETAIL_RES), 0)
    h_img = Image.new("L", (DETAIL_RES, DETAIL_RES), 100)
    dr, da, dh = ImageDraw.Draw(rgb), ImageDraw.Draw(alpha), ImageDraw.Draw(h_img)

    cx = DETAIL_RES * 0.5
    twig = [(cx, DETAIL_RES * 0.96), (cx - 20, DETAIL_RES * 0.65), (cx + 16, DETAIL_RES * 0.36), (cx, DETAIL_RES * 0.12)]
    dr.line(twig, fill=(82, 62, 42), width=10)
    da.line(twig, fill=255, width=10)
    dh.line(twig, fill=190, width=10)

    for i in range(count):
        t = float(rng.uniform(0.08, 0.94))
        sx = cx + math.sin(t * 5.0) * 34.0
        sy = DETAIL_RES * (0.90 - t * 0.76)
        side = -1 if i % 2 == 0 else 1
        ang = -math.pi * 0.5 + side * float(rng.uniform(0.32, 1.32)) + float(rng.uniform(-0.18, 0.18))
        ln = float(rng.uniform(leaf_len[0], leaf_len[1])) * (1.0 - 0.24 * t)
        wd = float(rng.uniform(leaf_w[0], leaf_w[1])) * (1.0 - 0.20 * t)
        ox, oy = sx + math.cos(ang) * ln * 0.48, sy + math.sin(ang) * ln * 0.48
        j = rng.integers(-18, 22, size=3)
        col = tuple(int(np.clip(base_rgb[k] + j[k], 26, 175)) for k in range(3))
        dr.line([(sx, sy), (ox, oy)], fill=(78, 66, 44), width=5)
        da.line([(sx, sy), (ox, oy)], fill=255, width=5)
        draw_leaf(dr, da, dh, ox, oy, ln, wd, ang, col, vein_h=int(rng.integers(175, 235)))

    if flowers:
        for _ in range(9):
            fx, fy = float(rng.uniform(DETAIL_RES * 0.22, DETAIL_RES * 0.78)), float(rng.uniform(DETAIL_RES * 0.16, DETAIL_RES * 0.62))
            for k in range(5):
                pa = k * (math.tau / 5.0) + 0.2
                px, py = fx + math.cos(pa) * 18.0, fy + math.sin(pa) * 18.0
                dr.ellipse([px - 14, py - 14, px + 14, py + 14], fill=(176, 98, 158))
                da.ellipse([px - 14, py - 14, px + 14, py + 14], fill=255)
                dh.ellipse([px - 14, py - 14, px + 14, py + 14], fill=242)
            dr.ellipse([fx - 8, fy - 8, fx + 8, fy + 8], fill=(216, 196, 94))
            da.ellipse([fx - 8, fy - 8, fx + 8, fy + 8], fill=255)

    rgba = np.dstack([np.asarray(rgb, dtype=np.float32) / 255.0, np.asarray(alpha, dtype=np.float32) / 255.0])
    h = np.asarray(h_img.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    save_pbr_set(name, rgba, h, 0.40 + 0.16 * (1.0 - h), 0.62 + 0.38 * h, normal_strength=2.8)


def make_pinnate_frond(name: str, seed: int, pairs: int, leaflet_w: float, base_rgb: tuple[int, int, int]) -> None:
    rng = np.random.default_rng(seed)
    rgb = Image.new("RGB", (DETAIL_RES, DETAIL_RES), base_rgb)
    alpha = Image.new("L", (DETAIL_RES, DETAIL_RES), 0)
    h_img = Image.new("L", (DETAIL_RES, DETAIL_RES), 100)
    dr, da, dh = ImageDraw.Draw(rgb), ImageDraw.Draw(alpha), ImageDraw.Draw(h_img)
    dr.line([(DETAIL_RES * 0.5, DETAIL_RES * 0.98), (DETAIL_RES * 0.5, DETAIL_RES * 0.04)], fill=(68, 88, 40), width=12)
    da.line([(DETAIL_RES * 0.5, DETAIL_RES * 0.98), (DETAIL_RES * 0.5, DETAIL_RES * 0.04)], fill=255, width=12)
    dh.line([(DETAIL_RES * 0.5, DETAIL_RES * 0.98), (DETAIL_RES * 0.5, DETAIL_RES * 0.04)], fill=220, width=12)
    for i in range(pairs):
        t = i / max(pairs - 1, 1)
        y = DETAIL_RES * (0.92 - t * 0.84)
        ln = DETAIL_RES * (0.12 + 0.34 * math.sin(min(1.0, max(0.08, t)) * math.pi * 0.95))
        for side in (-1, 1):
            ang = (-math.pi * 0.14 if side == 1 else math.pi + math.pi * 0.14) + float(rng.uniform(-0.04, 0.04))
            ox, oy = DETAIL_RES * 0.5 + math.cos(ang) * ln * 0.5, y + math.sin(ang) * ln * 0.5
            j = rng.integers(-14, 16, size=3)
            col = tuple(int(np.clip(base_rgb[k] + j[k], 28, 170)) for k in range(3))
            draw_leaf(dr, da, dh, ox, oy, ln, leaflet_w, ang, col, vein_h=215)
    rgba = np.dstack([np.asarray(rgb, dtype=np.float32) / 255.0, np.asarray(alpha, dtype=np.float32) / 255.0])
    h = np.asarray(h_img.filter(ImageFilter.GaussianBlur(0.6)), dtype=np.float32) / 255.0
    save_pbr_set(name, rgba, h, 0.38 + 0.16 * (1.0 - h), 0.64 + 0.36 * h, normal_strength=2.5)


def make_swamp_grass() -> None:
    rng = np.random.default_rng(309)
    rgb = Image.new("RGB", (DETAIL_RES, DETAIL_RES), (78, 108, 44))
    alpha = Image.new("L", (DETAIL_RES, DETAIL_RES), 0)
    h_img = Image.new("L", (DETAIL_RES, DETAIL_RES), 100)
    dr, da, dh = ImageDraw.Draw(rgb), ImageDraw.Draw(alpha), ImageDraw.Draw(h_img)
    for _ in range(42):
        x0, y0 = float(rng.uniform(DETAIL_RES * 0.12, DETAIL_RES * 0.88)), DETAIL_RES - 2
        lean = float(rng.uniform(-190, 190))
        height = float(rng.uniform(DETAIL_RES * 0.45, DETAIL_RES * 0.93))
        w0 = float(rng.uniform(14, 28))
        left_pts, right_pts = [], []
        for s in range(12):
            t = s / 11.0
            bx = x0 + lean * (t ** 1.65)
            by = y0 - height * t + (t ** 2.6) * abs(lean) * 0.25
            hw = w0 * 0.5 * (1.0 - t * 0.92)
            left_pts.append((bx - hw, by))
            right_pts.append((bx + hw, by))
        dry = float(rng.uniform(0.0, 0.45))
        col = (
            int(np.clip(62 + 88 * dry + rng.integers(-8, 12), 36, 178)),
            int(np.clip(98 + 42 * dry + rng.integers(-8, 12), 58, 166)),
            int(np.clip(36 + 18 * dry + rng.integers(-6, 8), 22, 82)),
        )
        dr.polygon(left_pts + right_pts[::-1], fill=col)
        da.polygon(left_pts + right_pts[::-1], fill=255)
        dh.polygon(left_pts + right_pts[::-1], fill=int(rng.integers(170, 240)))
    rgba = np.dstack([np.asarray(rgb, dtype=np.float32) / 255.0, np.asarray(alpha, dtype=np.float32) / 255.0])
    h = np.asarray(h_img.filter(ImageFilter.GaussianBlur(0.6)), dtype=np.float32) / 255.0
    save_pbr_set("foliage_swamp_grass", rgba, h, 0.48 + 0.16 * (1.0 - h), 0.60 + 0.40 * h, normal_strength=2.2)


def main() -> None:
    make_grounds_2k()
    make_water_normals()
    make_barks_1k()
    print("[TEX] Generating 1K (1024x1024) color-bled botanical foliage cutouts ...")
    make_foliage_branch("foliage_canopy", seed=301, count=28, leaf_len=(168, 256), leaf_w=(66, 108), base_rgb=(54, 92, 38))
    make_pinnate_frond("foliage_palm_frond", seed=302, pairs=21, leaflet_w=33.0, base_rgb=(58, 98, 39))
    make_foliage_branch("foliage_mahang", seed=303, count=20, leaf_len=(216, 308), leaf_w=(130, 194), base_rgb=(74, 116, 44))
    make_foliage_branch("foliage_karamunting", seed=304, count=32, leaf_len=(126, 194), leaf_w=(52, 84), base_rgb=(64, 100, 42), flowers=True)
    make_pinnate_frond("foliage_fern", seed=305, pairs=18, leaflet_w=44.0, base_rgb=(66, 114, 42))
    make_swamp_grass()
    print(f"TEXTURES_V2_OK count={len(list(TEX_DIR.glob('*.png')))} dir={TEX_DIR}")


if __name__ == "__main__":
    main()
