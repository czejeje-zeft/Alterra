#!/usr/bin/env python3
"""Alterra Phase 2 — Procedural Calibrated PBR Texture Generator for Kalbar Flora & Peat Soil.

Generates seamless 512x512 sRGB albedo (calibrated, no pure black/white),
OpenGL +Y normal maps (derived from heightfields via Sobel gradients), and
channel-packed ORM maps (R=AO, G=Roughness, B=Metallic=0 for dielectrics).
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy.ndimage import gaussian_filter, sobel

REPO_ROOT = Path(__file__).resolve().parent.parent
TEX_DIR = REPO_ROOT / "assets" / "textures" / "kalbar"
SIZE = 512


def tileable_fbm(res: int, seed: int, octaves: list[tuple[int, float]]) -> np.ndarray:
    """Fast seamless periodic fBM noise in [0, 1]."""
    rng = np.random.default_rng(seed)
    acc = np.zeros((res, res), dtype=np.float32)
    total_w = 0.0
    for freq, weight in octaves:
        grid = rng.random((freq, freq), dtype=np.float32)
        # Tile-wrap via FFT/bicubic padding
        pad = 2
        tiled = np.pad(grid, pad, mode="wrap")
        up = np.asarray(
            Image.fromarray(tiled, mode="F").resize(
                (int(res * (freq + 2 * pad) / freq), int(res * (freq + 2 * pad) / freq)),
                resample=Image.Resampling.BICUBIC,
            ),
            dtype=np.float32,
        )
        margin = int(round(res * pad / freq))
        crop = up[margin : margin + res, margin : margin + res]
        if crop.shape != (res, res):
            crop = np.asarray(Image.fromarray(crop, mode="F").resize((res, res), Image.Resampling.BILINEAR))
        acc += crop * weight
        total_w += weight
    acc /= max(total_w, 1e-6)
    acc = (acc - acc.min()) / max(acc.max() - acc.min(), 1e-6)
    return acc


def height_to_normal_gl(height: np.ndarray, strength: float = 4.0) -> np.ndarray:
    """Convert [0,1] heightmap to OpenGL +Y tangent-space normal map uint8 RGB."""
    dx = sobel(height.astype(np.float32), axis=1, mode="wrap") * strength
    dy = sobel(height.astype(np.float32), axis=0, mode="wrap") * strength
    nx = -dx
    ny = dy  # OpenGL +Y up (row index increases downward)
    nz = np.ones_like(height, dtype=np.float32)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    rgb = np.stack([(nx * inv_len * 0.5 + 0.5), (ny * inv_len * 0.5 + 0.5), (nz * inv_len * 0.5 + 0.5)], axis=-1)
    return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)


def save_pbr_set(name: str, albedo_rgb: np.ndarray, height: np.ndarray, roughness: np.ndarray, ao: np.ndarray, normal_strength: float = 4.0) -> None:
    TEX_DIR.mkdir(parents=True, exist_ok=True)
    # Enforce dielectric albedo limits (avoid pure #000000 / #FFFFFF)
    if albedo_rgb.shape[2] == 3:
        alb_u8 = np.clip(albedo_rgb * 255.0, 18, 232).astype(np.uint8)
        Image.fromarray(alb_u8).save(TEX_DIR / f"{name}_albedo.png")
    else:
        alb_rgb = np.clip(albedo_rgb[:, :, :3] * 255.0, 18, 232).astype(np.uint8)
        alpha = np.clip(albedo_rgb[:, :, 3] * 255.0, 0, 255).astype(np.uint8)
        Image.fromarray(np.dstack([alb_rgb, alpha])).save(TEX_DIR / f"{name}_albedo.png")

    norm_u8 = height_to_normal_gl(height, strength=normal_strength)
    Image.fromarray(norm_u8).save(TEX_DIR / f"{name}_normal.png")

    orm = np.stack(
        [
            np.clip(ao * 255.0, 40, 255),
            np.clip(roughness * 255.0, 35, 250),
            np.zeros_like(ao),  # Dielectric metallic = 0
        ],
        axis=-1,
    ).astype(np.uint8)
    Image.fromarray(orm).save(TEX_DIR / f"{name}_orm.png")


def make_barks() -> None:
    y, x = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32) / SIZE

    # 1. Meranti (deeply furrowed dark brown-gray dipterocarp bark + lower moss tint)
    n_base = tileable_fbm(SIZE, 101, [(8, 0.45), (16, 0.30), (32, 0.15), (64, 0.10)])
    furrow = 0.5 + 0.5 * np.sin((x * 18.0 + n_base * 2.2) * 2.0 * math.pi)
    furrow = np.power(furrow, 0.65)
    h = np.clip(0.65 * furrow + 0.35 * n_base, 0.0, 1.0)
    moss = np.clip((tileable_fbm(SIZE, 102, [(6, 0.6), (16, 0.4)]) - 0.58) * 3.0, 0.0, 1.0)
    bark_col = np.array([0.23, 0.17, 0.13]) * (0.68 + 0.62 * h[:, :, None])
    moss_col = np.array([0.16, 0.25, 0.11])
    alb = bark_col * (1.0 - 0.55 * moss[:, :, None]) + moss_col * (0.55 * moss[:, :, None])
    save_pbr_set("bark_meranti", alb, h, 0.80 + 0.13 * (1.0 - h), 0.55 + 0.45 * h, normal_strength=6.5)

    # 2. Pulai / Ramin (paler warm gray-tan bark with fine lenticels)
    n2 = tileable_fbm(SIZE, 103, [(6, 0.4), (16, 0.35), (48, 0.25)])
    stripes = 0.5 + 0.5 * np.sin((x * 24.0 + n2 * 1.4) * 2.0 * math.pi)
    h2 = np.clip(0.45 * stripes + 0.55 * n2, 0.0, 1.0)
    alb2 = np.array([0.36, 0.31, 0.25]) * (0.76 + 0.42 * h2[:, :, None])
    save_pbr_set("bark_pulai", alb2, h2, 0.72 + 0.16 * (1.0 - h2), 0.68 + 0.32 * h2, normal_strength=4.2)

    # 3. Nibung Palm (distinct horizontal leaf-scar rings)
    n3 = tileable_fbm(SIZE, 104, [(8, 0.5), (24, 0.3), (64, 0.2)])
    rings = 0.5 + 0.5 * np.sin((y * 26.0 + n3 * 0.6) * 2.0 * math.pi)
    rings = np.power(rings, 2.2)
    h3 = np.clip(0.60 * (1.0 - rings) + 0.40 * n3, 0.0, 1.0)
    alb3 = np.array([0.30, 0.26, 0.21]) * (0.72 + 0.45 * (1.0 - rings[:, :, None]))
    save_pbr_set("bark_palm", alb3, h3, 0.76 + 0.14 * n3, 0.55 + 0.45 * h3, normal_strength=5.5)

    # 4. Fallen mossy decaying log
    n4 = tileable_fbm(SIZE, 105, [(6, 0.45), (16, 0.35), (48, 0.20)])
    moss4 = np.clip((tileable_fbm(SIZE, 106, [(5, 0.55), (12, 0.45)]) - 0.38) * 2.6, 0.0, 1.0)
    bark4 = np.array([0.19, 0.13, 0.09]) * (0.70 + 0.55 * n4[:, :, None])
    moss_c4 = np.array([0.17, 0.29, 0.10]) * (0.75 + 0.45 * n4[:, :, None])
    alb4 = bark4 * (1.0 - moss4[:, :, None]) + moss_c4 * moss4[:, :, None]
    save_pbr_set("bark_mossy_log", alb4, 0.6 * n4 + 0.4 * moss4, 0.78 + 0.16 * moss4, 0.50 + 0.50 * n4, normal_strength=6.0)


def make_grounds() -> None:
    rng = np.random.default_rng(202)
    # 1. Tropical peat soil + fallen brown rainforest leaf litter
    n_soil = tileable_fbm(SIZE, 201, [(6, 0.45), (16, 0.30), (32, 0.15), (64, 0.10)])
    base = np.array([0.21, 0.15, 0.10]) * (0.68 + 0.62 * n_soil[:, :, None])
    img = Image.fromarray(np.clip(base * 255, 18, 220).astype(np.uint8))
    h_img = Image.fromarray(np.clip(n_soil * 180, 0, 255).astype(np.uint8))
    draw = ImageDraw.Draw(img)
    hdraw = ImageDraw.Draw(h_img)
    for _ in range(420):
        cx, cy = int(rng.integers(0, SIZE)), int(rng.integers(0, SIZE))
        ang = float(rng.uniform(0, math.pi * 2))
        ln = float(rng.uniform(10, 28))
        wd = float(rng.uniform(4, 10))
        pts = []
        for k in range(8):
            t = k / 8.0 * 2.0 * math.pi
            lx = math.cos(t) * ln * 0.5
            ly = math.sin(t) * wd * 0.5
            px = cx + lx * math.cos(ang) - ly * math.sin(ang)
            py = cy + lx * math.sin(ang) + ly * math.cos(ang)
            pts.append((px, py))
        col_r = int(rng.integers(62, 128))
        col_g = int(rng.integers(48, 96))
        col_b = int(rng.integers(24, 52))
        for ox in (-SIZE, 0, SIZE):
            for oy in (-SIZE, 0, SIZE):
                spts = [(p[0] + ox, p[1] + oy) for p in pts]
                draw.polygon(spts, fill=(col_r, col_g, col_b))
                hdraw.polygon(spts, fill=int(rng.integers(140, 240)))
    alb = np.asarray(img, dtype=np.float32) / 255.0
    h = np.asarray(h_img.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    save_pbr_set("ground_peat_litter", alb, h, 0.78 + 0.17 * (1.0 - h), 0.50 + 0.50 * h, normal_strength=4.5)

    # 2. Wild bush moss & grassy loam
    n_g = tileable_fbm(SIZE, 203, [(6, 0.4), (16, 0.35), (48, 0.25)])
    n_m = tileable_fbm(SIZE, 204, [(8, 0.55), (24, 0.45)])
    soil_c = np.array([0.23, 0.18, 0.11])
    moss_c = np.array([0.20, 0.31, 0.12])
    mix = np.clip((n_m - 0.22) * 1.65, 0.0, 1.0)
    alb_g = (soil_c * (1.0 - mix[:, :, None]) + moss_c * mix[:, :, None]) * (0.75 + 0.48 * n_g[:, :, None])
    save_pbr_set("ground_moss_loam", alb_g, n_g, 0.80 + 0.15 * (1.0 - n_g), 0.58 + 0.42 * n_g, normal_strength=3.8)


def draw_leaf_shape(draw_rgb, draw_a, draw_h, cx, cy, length, width, angle, color, vein_h=210):
    pts = []
    n = 14
    for i in range(n):
        t = i / n * 2.0 * math.pi
        # Pointed elliptical tropical leaf
        rx = math.cos(t) * length * 0.5
        taper = 1.0 - 0.32 * max(0.0, math.cos(t))
        ry = math.sin(t) * width * 0.5 * taper
        px = cx + rx * math.cos(angle) - ry * math.sin(angle)
        py = cy + rx * math.sin(angle) + ry * math.cos(angle)
        pts.append((px, py))
    draw_rgb.polygon(pts, fill=color)
    draw_a.polygon(pts, fill=255)
    draw_h.polygon(pts, fill=vein_h)
    # Central midrib vein
    x0 = cx - math.cos(angle) * length * 0.45
    y0 = cy - math.sin(angle) * length * 0.45
    x1 = cx + math.cos(angle) * length * 0.46
    y1 = cy + math.sin(angle) * length * 0.46
    vein_col = tuple(min(230, c + 18) for c in color)
    draw_rgb.line([(x0, y0), (x1, y1)], fill=vein_col, width=2)
    draw_h.line([(x0, y0), (x1, y1)], fill=250, width=2)


def make_foliage_branch_spray(name: str, seed: int, count: int, leaf_len: tuple[float, float], leaf_w: tuple[float, float], base_rgb: tuple[int, int, int], flowers: bool = False) -> None:
    rng = np.random.default_rng(seed)
    rgb = Image.new("RGB", (SIZE, SIZE), base_rgb)
    alpha = Image.new("L", (SIZE, SIZE), 0)
    h_img = Image.new("L", (SIZE, SIZE), 100)
    dr, da, dh = ImageDraw.Draw(rgb), ImageDraw.Draw(alpha), ImageDraw.Draw(h_img)

    # Central woody twig curving up
    cx, cy = SIZE * 0.5, SIZE * 0.94
    twig_pts = [(cx, cy), (cx - 10, SIZE * 0.65), (cx + 8, SIZE * 0.36), (cx, SIZE * 0.14)]
    dr.line(twig_pts, fill=(78, 60, 42), width=6)
    da.line(twig_pts, fill=255, width=6)
    dh.line(twig_pts, fill=190, width=6)

    for i in range(count):
        t = float(rng.uniform(0.08, 0.94))
        sx = cx + math.sin(t * 5.0) * 18.0
        sy = SIZE * (0.90 - t * 0.76)
        side = -1 if i % 2 == 0 else 1
        ang = -math.pi * 0.5 + side * float(rng.uniform(0.32, 1.32)) + float(rng.uniform(-0.18, 0.18))
        ln = float(rng.uniform(leaf_len[0], leaf_len[1])) * (1.0 - 0.25 * t)
        wd = float(rng.uniform(leaf_w[0], leaf_w[1])) * (1.0 - 0.20 * t)
        ox = sx + math.cos(ang) * ln * 0.48
        oy = sy + math.sin(ang) * ln * 0.48
        jitter = rng.integers(-18, 22, size=3)
        col = (
            int(np.clip(base_rgb[0] + jitter[0], 26, 130)),
            int(np.clip(base_rgb[1] + jitter[1], 46, 165)),
            int(np.clip(base_rgb[2] + jitter[2], 18, 95)),
        )
        dr.line([(sx, sy), (ox, oy)], fill=(78, 66, 44), width=3)
        da.line([(sx, sy), (ox, oy)], fill=255, width=3)
        draw_leaf_shape(dr, da, dh, ox, oy, ln, wd, ang, col, vein_h=int(rng.integers(175, 235)))

    if flowers:
        # Subtle wild violet-pink Melastoma (Karamunting) blossoms
        for _ in range(7):
            fx = float(rng.uniform(SIZE * 0.25, SIZE * 0.75))
            fy = float(rng.uniform(SIZE * 0.18, SIZE * 0.60))
            for k in range(5):
                pa = k * (2.0 * math.pi / 5.0) + 0.2
                px = fx + math.cos(pa) * 9.0
                py = fy + math.sin(pa) * 9.0
                dr.ellipse([px - 7, py - 7, px + 7, py + 7], fill=(168, 96, 152))
                da.ellipse([px - 7, py - 7, px + 7, py + 7], fill=255)
                dh.ellipse([px - 7, py - 7, px + 7, py + 7], fill=240)
            dr.ellipse([fx - 4, fy - 4, fx + 4, fy + 4], fill=(210, 192, 92))
            da.ellipse([fx - 4, fy - 4, fx + 4, fy + 4], fill=255)

    # Bleed leaf color into transparent background so mipmaps never get dark halos
    rgba = np.dstack([np.asarray(rgb, dtype=np.float32) / 255.0, np.asarray(alpha, dtype=np.float32) / 255.0])
    h = np.asarray(h_img.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    save_pbr_set(name, rgba, h, 0.44 + 0.14 * (1.0 - h), 0.62 + 0.38 * h, normal_strength=2.8)


def make_pinnate_frond(name: str, seed: int, pairs: int, leaflet_w: float, base_rgb: tuple[int, int, int]) -> None:
    rng = np.random.default_rng(seed)
    rgb = Image.new("RGB", (SIZE, SIZE), base_rgb)
    alpha = Image.new("L", (SIZE, SIZE), 0)
    h_img = Image.new("L", (SIZE, SIZE), 100)
    dr, da, dh = ImageDraw.Draw(rgb), ImageDraw.Draw(alpha), ImageDraw.Draw(h_img)

    # Central rachis stem
    dr.line([(SIZE * 0.5, SIZE * 0.98), (SIZE * 0.5, SIZE * 0.04)], fill=(68, 86, 40), width=7)
    da.line([(SIZE * 0.5, SIZE * 0.98), (SIZE * 0.5, SIZE * 0.04)], fill=255, width=7)
    dh.line([(SIZE * 0.5, SIZE * 0.98), (SIZE * 0.5, SIZE * 0.04)], fill=220, width=7)

    for i in range(pairs):
        t = i / max(pairs - 1, 1)
        y = SIZE * (0.92 - t * 0.84)
        envelope = math.sin(min(1.0, max(0.08, t)) * math.pi * 0.95)
        ln = SIZE * (0.12 + 0.34 * envelope)
        for side in (-1, 1):
            ang = (-math.pi * 0.14 if side == 1 else math.pi + math.pi * 0.14) + float(rng.uniform(-0.04, 0.04))
            ox = SIZE * 0.5 + math.cos(ang) * ln * 0.5
            oy = y + math.sin(ang) * ln * 0.5
            j = rng.integers(-14, 16, size=3)
            col = (
                int(np.clip(base_rgb[0] + j[0], 28, 128)),
                int(np.clip(base_rgb[1] + j[1], 52, 168)),
                int(np.clip(base_rgb[2] + j[2], 20, 88)),
            )
            draw_leaf_shape(dr, da, dh, ox, oy, ln, leaflet_w, ang, col, vein_h=215)

    rgba = np.dstack([np.asarray(rgb, dtype=np.float32) / 255.0, np.asarray(alpha, dtype=np.float32) / 255.0])
    h = np.asarray(h_img.filter(ImageFilter.GaussianBlur(0.6)), dtype=np.float32) / 255.0
    save_pbr_set(name, rgba, h, 0.42 + 0.15 * (1.0 - h), 0.65 + 0.35 * h, normal_strength=2.5)


def make_swamp_grass() -> None:
    rng = np.random.default_rng(309)
    base_rgb = (78, 108, 44)
    rgb = Image.new("RGB", (SIZE, SIZE), base_rgb)
    alpha = Image.new("L", (SIZE, SIZE), 0)
    h_img = Image.new("L", (SIZE, SIZE), 100)
    dr, da, dh = ImageDraw.Draw(rgb), ImageDraw.Draw(alpha), ImageDraw.Draw(h_img)

    for _ in range(34):
        x0 = float(rng.uniform(SIZE * 0.14, SIZE * 0.86))
        y0 = SIZE - 2
        lean = float(rng.uniform(-95, 95))
        height = float(rng.uniform(SIZE * 0.45, SIZE * 0.92))
        w0 = float(rng.uniform(8, 16))
        segs = 10
        left_pts, right_pts = [], []
        for s in range(segs + 1):
            t = s / segs
            bx = x0 + lean * (t ** 1.65)
            by = y0 - height * t + (t ** 2.6) * abs(lean) * 0.25
            hw = w0 * 0.5 * (1.0 - t * 0.92)
            left_pts.append((bx - hw, by))
            right_pts.append((bx + hw, by))
        poly = left_pts + right_pts[::-1]
        # Golden-olive wild alang-alang tint variance
        dry = float(rng.uniform(0.0, 0.45))
        col = (
            int(np.clip(62 + 88 * dry + rng.integers(-8, 12), 36, 178)),
            int(np.clip(98 + 42 * dry + rng.integers(-8, 12), 58, 166)),
            int(np.clip(36 + 18 * dry + rng.integers(-6, 8), 22, 82)),
        )
        dr.polygon(poly, fill=col)
        da.polygon(poly, fill=255)
        dh.polygon(poly, fill=int(rng.integers(170, 240)))

    rgba = np.dstack([np.asarray(rgb, dtype=np.float32) / 255.0, np.asarray(alpha, dtype=np.float32) / 255.0])
    h = np.asarray(h_img.filter(ImageFilter.GaussianBlur(0.6)), dtype=np.float32) / 255.0
    save_pbr_set("foliage_swamp_grass", rgba, h, 0.52 + 0.16 * (1.0 - h), 0.60 + 0.40 * h, normal_strength=2.2)


def main() -> None:
    make_barks()
    make_grounds()
    make_foliage_branch_spray("foliage_canopy", seed=301, count=26, leaf_len=(85, 130), leaf_w=(34, 54), base_rgb=(54, 90, 38))
    make_pinnate_frond("foliage_palm_frond", seed=302, pairs=19, leaflet_w=17.0, base_rgb=(58, 96, 39))
    make_foliage_branch_spray("foliage_mahang", seed=303, count=18, leaf_len=(110, 155), leaf_w=(66, 98), base_rgb=(74, 114, 44))
    make_foliage_branch_spray("foliage_karamunting", seed=304, count=30, leaf_len=(64, 98), leaf_w=(26, 42), base_rgb=(64, 98, 42), flowers=True)
    make_pinnate_frond("foliage_fern", seed=305, pairs=16, leaflet_w=23.0, base_rgb=(66, 112, 42))
    make_swamp_grass()
    print(f"TEXTURES_OK count={len(list(TEX_DIR.glob('*.png')))} dir={TEX_DIR}")


if __name__ == "__main__":
    main()
