"""Alterra Phase 5C — Generate 8 Calibrated 1K Agronomy & Nursery PBR Texture Sets.

Outputs 24 PNGs (albedo sRGB, OpenGL +Y normal Non-Color, ORM R=AO/G=Rough/B=Metallic)
into `assets/textures/agronomy/` strictly respecting AGENTS.md.
Includes crisp printed Indonesian sack stencils via Pillow ImageDraw.

Usage:
  ~/.venvs/gamedev/bin/python tools/generate_phase5c_textures.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "assets" / "textures" / "agronomy"
SIZE = 1024
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def fbm(rng: np.random.Generator, h: int, w: int, octaves: list[tuple[int, float]]) -> np.ndarray:
    acc = np.zeros((h, w), dtype=np.float32)
    amp_sum = 0.0
    for grid, amp in octaves:
        small = rng.random((grid, grid), dtype=np.float32)
        im = Image.fromarray((small * 255.0).astype(np.uint8), mode="L").resize((w, h), Image.Resampling.BICUBIC)
        if grid <= 24:
            im = im.filter(ImageFilter.GaussianBlur(radius=max(1.2, w / (grid * 2.5))))
        acc += (np.asarray(im, dtype=np.float32) / 255.0) * amp
        amp_sum += amp
    return np.clip(acc / max(amp_sum, 1e-6), 0.0, 1.0)


def height_to_normal(height: np.ndarray, strength: float = 1.6) -> np.ndarray:
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * strength
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * strength
    nx, ny, nz = -dx, dy, np.ones_like(height)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    rgb = np.stack([nx * inv_len * 0.5 + 0.5, ny * inv_len * 0.5 + 0.5, nz * inv_len * 0.5 + 0.5], axis=-1)
    return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)


def save_pbr(name: str, albedo: np.ndarray, height: np.ndarray, ao: np.ndarray, rough: np.ndarray, metallic: float, normal_strength: float = 1.5) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    alb = np.clip(albedo, 0.028, 0.92)
    Image.fromarray((alb * 255.0).astype(np.uint8), mode="RGB").save(OUT_DIR / f"{name}_albedo.png", optimize=True)
    Image.fromarray(height_to_normal(height, normal_strength), mode="RGB").save(OUT_DIR / f"{name}_normal.png", optimize=True)
    orm = np.stack([np.clip(ao, 0.25, 1.0), np.clip(rough, 0.06, 0.95), np.full_like(ao, 1.0 if metallic >= 0.5 else 0.0)], axis=-1)
    Image.fromarray((orm * 255.0).astype(np.uint8), mode="RGB").save(OUT_DIR / f"{name}_orm.png", optimize=True)


def weave_pattern(size: int, freq: float = 64.0) -> np.ndarray:
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / float(size)
    wx = np.sin(xx * freq * np.pi * 2.0) * 0.5 + 0.5
    wy = np.sin(yy * freq * np.pi * 2.0) * 0.5 + 0.5
    return np.clip(0.55 * np.maximum(wx, wy) + 0.45 * wx * wy, 0.0, 1.0)


def draw_centered(draw: ImageDraw.ImageDraw, y: int, text: str, font: ImageFont.FreeTypeFont, color: tuple[int, int, int]) -> None:
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    draw.text(((SIZE - tw) // 2, y), text, font=font, fill=color)


def make_dolomite_sack(rng: np.random.Generator) -> None:
    wv = weave_pattern(SIZE, 92.0)
    n = fbm(rng, SIZE, SIZE, [(12, 0.45), (64, 0.35), (256, 0.20)])
    base = np.array([0.84, 0.82, 0.75], dtype=np.float32)
    alb = base * (0.93 + 0.07 * wv[..., None]) * (0.94 + 0.08 * n[..., None])
    img = Image.fromarray((np.clip(alb, 0.03, 0.92) * 255).astype(np.uint8), mode="RGB")
    dr = ImageDraw.Draw(img)

    # Crisp green/teal framing bands & typography
    green_dark = (22, 92, 62)
    teal = (30, 128, 96)
    charcoal = (42, 48, 44)
    dr.rectangle([60, 120, SIZE - 60, 152], fill=green_dark)
    dr.rectangle([60, SIZE - 152, SIZE - 60, SIZE - 120], fill=green_dark)
    dr.rectangle([80, 170, SIZE - 80, 180], fill=teal)
    dr.rectangle([80, SIZE - 180, SIZE - 80, SIZE - 170], fill=teal)

    f_sm = ImageFont.truetype(FONT_BOLD, 42)
    f_lg = ImageFont.truetype(FONT_BOLD, 122)
    f_md = ImageFont.truetype(FONT_BOLD, 48)
    f_xs = ImageFont.truetype(FONT_REG, 36)

    draw_centered(dr, 235, "KAPUR PERTANIAN", f_sm, green_dark)
    draw_centered(dr, 325, "DOLOMIT", f_lg, teal)
    dr.rectangle([160, 490, SIZE - 160, 502], fill=green_dark)
    draw_centered(dr, 540, "CaMg(CO3)2  •  50 KG", f_md, charcoal)
    draw_centered(dr, 635, "NETRALISIR pH GAMBUT", f_sm, green_dark)
    draw_centered(dr, 720, "KUBU RAYA  •  KALIMANTAN BARAT", f_xs, (82, 88, 82))

    # Slight fabric print bleed/variation from weave
    arr = np.asarray(img, dtype=np.float32) / 255.0
    arr = arr * (0.94 + 0.06 * wv[..., None])
    h = 0.55 * wv + 0.45 * n
    save_pbr("sack_dolomite_50kg", arr, h, 0.84 + 0.16 * wv, 0.78 + 0.14 * (1.0 - wv), 0.0, 1.35)


def make_compost_sack(rng: np.random.Generator) -> None:
    wv = weave_pattern(SIZE, 78.0)
    n = fbm(rng, SIZE, SIZE, [(10, 0.4), (48, 0.35), (220, 0.25)])
    base = np.array([0.64, 0.50, 0.35], dtype=np.float32)
    alb = base * (0.91 + 0.09 * wv[..., None]) * (0.92 + 0.10 * n[..., None])
    img = Image.fromarray((np.clip(alb, 0.03, 0.90) * 255).astype(np.uint8), mode="RGB")
    dr = ImageDraw.Draw(img)

    brown = (68, 42, 24)
    leaf_g = (38, 96, 40)
    cream = (224, 214, 192)
    dr.rectangle([60, 125, SIZE - 60, 165], fill=leaf_g)
    dr.rectangle([60, SIZE - 165, SIZE - 60, SIZE - 125], fill=leaf_g)
    dr.rounded_rectangle([120, 290, SIZE - 120, 540], radius=24, fill=leaf_g)

    f_sm = ImageFont.truetype(FONT_BOLD, 44)
    f_lg = ImageFont.truetype(FONT_BOLD, 92)
    f_md = ImageFont.truetype(FONT_BOLD, 50)
    f_xs = ImageFont.truetype(FONT_REG, 36)

    draw_centered(dr, 210, "PUPUK ORGANIK ALAMI", f_sm, brown)
    draw_centered(dr, 325, "PUPUK KOMPOS", f_lg, cream)
    draw_centered(dr, 445, "ORGANIK KALBAR", f_md, (212, 230, 194))
    draw_centered(dr, 590, "NETTO 25 KG", f_md, brown)
    draw_centered(dr, 680, "HUMUS ALAMI  •  KAYA MIKROBA", f_xs, (54, 72, 42))

    # Leaf emblem
    dr.ellipse([482, 748, 542, 788], fill=leaf_g)
    dr.line([486, 784, 538, 752], fill=cream, width=4)

    arr = np.asarray(img, dtype=np.float32) / 255.0
    arr = arr * (0.92 + 0.08 * wv[..., None])
    h = 0.6 * wv + 0.4 * n
    save_pbr("sack_compost_25kg", arr, h, 0.80 + 0.20 * wv, 0.82 + 0.12 * (1.0 - wv), 0.0, 1.45)


def make_leaf_texture(rng: np.random.Generator) -> None:
    yy, xx = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32) / float(SIZE)
    micro = fbm(rng, SIZE, SIZE, [(32, 0.45), (128, 0.35), (384, 0.20)])
    # Central midrib along x = 0.5
    mid_dist = np.abs(xx - 0.5)
    midrib = np.exp(-((mid_dist / 0.016) ** 2))
    # Pinnate secondary veins arching upward
    vein_phase = (yy * 14.0 - mid_dist * 10.5) * np.pi * 2.0
    veins = np.power(np.clip(np.cos(vein_phase), 0.0, 1.0), 10.0) * np.exp(-mid_dist * 2.2)
    vein_mask = np.clip(np.maximum(midrib, veins * 0.72), 0.0, 1.0)

    dark_g = np.array([0.12, 0.30, 0.09], dtype=np.float32)
    bright_g = np.array([0.23, 0.47, 0.15], dtype=np.float32)
    vein_c = np.array([0.34, 0.54, 0.20], dtype=np.float32)
    alb = dark_g * (1.0 - micro[..., None]) + bright_g * micro[..., None]
    alb = alb * (1.0 - vein_mask[..., None] * 0.65) + vein_c * (vein_mask[..., None] * 0.65)
    h = 0.45 + 0.30 * vein_mask + 0.25 * micro
    save_pbr("leaf_tropical_seedling", alb, h, 0.80 + 0.20 * (1.0 - midrib * 0.4), 0.38 + 0.14 * (1.0 - micro), 0.0, 1.35)


def make_galvanized_spangle(rng: np.random.Generator) -> None:
    # Subtle crystalline zinc spangle cells
    n_pts = 110
    pts_y = rng.uniform(0, SIZE, n_pts).astype(np.float32)
    pts_x = rng.uniform(0, SIZE, n_pts).astype(np.float32)
    vals = rng.uniform(0.54, 0.78, n_pts).astype(np.float32)
    # Compute Voronoi on 256x256 then upscale for crisp metallic speed
    low = 256
    yy, xx = np.mgrid[0:low, 0:low].astype(np.float32) * (SIZE / low)
    best_d = np.full((low, low), 1e12, dtype=np.float32)
    best_v = np.zeros((low, low), dtype=np.float32)
    for px, py, v in zip(pts_x, pts_y, vals):
        dx = np.abs(xx - px)
        dy = np.abs(yy - py)
        dx = np.minimum(dx, SIZE - dx)
        dy = np.minimum(dy, SIZE - dy)
        d = dx * dx + dy * dy
        m = d < best_d
        best_d[m] = d[m]
        best_v[m] = v
    spangle = np.asarray(
        Image.fromarray((best_v * 255).astype(np.uint8), mode="L").resize((SIZE, SIZE), Image.Resampling.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    micro = fbm(rng, SIZE, SIZE, [(32, 0.5), (192, 0.5)])
    gray = 0.58 + (spangle - 0.66) * 0.62 + (micro - 0.5) * 0.06
    alb = np.stack([gray * 0.97, gray * 0.99, gray * 1.02], axis=-1)
    rough = 0.22 + (0.80 - spangle) * 0.42 + 0.06 * micro
    save_pbr("metal_galvanized_gembor", alb, 0.6 * spangle + 0.4 * micro, 0.88 + 0.12 * micro, rough, 1.0, 0.65)


def main() -> None:
    rng = np.random.default_rng(513)

    # 1 & 2. Printed dolomite & compost sacks
    make_dolomite_sack(rng)
    make_compost_sack(rng)

    # 3. polybag_black_hdpe
    n3 = fbm(rng, SIZE, SIZE, [(12, 0.4), (48, 0.35), (192, 0.25)])
    crinkle = fbm(rng, SIZE, SIZE, [(8, 0.5), (24, 0.5)])
    alb3 = np.array([0.075, 0.078, 0.082], dtype=np.float32) + (n3[..., None] - 0.5) * 0.025
    save_pbr("polybag_black_hdpe", alb3, 0.65 * crinkle + 0.35 * n3, 0.78 + 0.22 * crinkle, 0.40 + 0.16 * (1.0 - n3), 0.0, 1.8)

    # 4. soil_bedengan_tilled (dark moist peat-loam + fine crumbs + dolomite white flecks)
    n4 = fbm(rng, SIZE, SIZE, [(18, 0.35), (72, 0.35), (256, 0.30)])
    crumbs = fbm(rng, SIZE, SIZE, [(96, 0.5), (384, 0.5)])
    flecks = (rng.random((SIZE, SIZE)) > 0.993).astype(np.float32)
    flecks = np.asarray(Image.fromarray((flecks * 255).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    base_soil = np.array([0.14, 0.10, 0.07], dtype=np.float32) + np.array([0.11, 0.08, 0.05]) * n4[..., None]
    alb4 = base_soil * (1.0 - flecks[..., None] * 0.72) + np.array([0.78, 0.76, 0.70]) * (flecks[..., None] * 0.72)
    save_pbr("soil_bedengan_tilled", alb4, 0.55 * n4 + 0.45 * crumbs, 0.62 + 0.38 * n4, 0.78 + 0.15 * (1.0 - crumbs), 0.0, 2.8)

    # 5. leaf_tropical_seedling
    make_leaf_texture(rng)

    # 6. metal_galvanized_gembor
    make_galvanized_spangle(rng)

    # 7. plastic_sprayer_blue
    n7 = fbm(rng, SIZE, SIZE, [(24, 0.4), (96, 0.35), (320, 0.25)])
    alb7 = np.array([0.10, 0.34, 0.64], dtype=np.float32) + (n7[..., None] - 0.5) * 0.04
    save_pbr("plastic_sprayer_blue", alb7, 0.5 + 0.15 * n7, 0.90 + 0.10 * n7, 0.30 + 0.12 * (1.0 - n7), 0.0, 0.5)

    # 8. wood_nursery_crate (warm Meranti slatted grain)
    streak = fbm(rng, SIZE, 96, [(4, 0.25), (16, 0.4), (64, 0.35)])
    streak = np.asarray(Image.fromarray((streak * 255).astype(np.uint8), mode="L").resize((SIZE, SIZE), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
    yy, xx = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32) / float(SIZE)
    rings = np.sin((yy * 20.0 + streak * 3.5) * np.pi) * 0.5 + 0.5
    alb8 = np.array([0.46, 0.29, 0.16], dtype=np.float32) * (0.78 + 0.28 * rings[..., None]) * (0.90 + 0.18 * streak[..., None])
    save_pbr("wood_nursery_crate", alb8, 0.55 * rings + 0.45 * streak, 0.78 + 0.22 * rings, 0.66 + 0.18 * (1.0 - rings), 0.0, 1.45)

    count = len(list(OUT_DIR.glob("*.png")))
    print(f"PHASE5C_TEXTURES_OK count={count} dir={OUT_DIR}")


if __name__ == "__main__":
    main()
