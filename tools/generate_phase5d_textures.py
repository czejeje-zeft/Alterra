"""Alterra Phase 5D — Generate 8 Calibrated 1K Livestock, Fish & Fishing PBR Texture Sets.

Outputs 24 PNGs (albedo sRGB, OpenGL +Y normal Non-Color, ORM R=AO/G=Rough/B=Metallic)
into `assets/textures/livestock/` strictly respecting AGENTS.md.
Includes crisp printed Indonesian pellet feed sack stencil via Pillow ImageDraw.

Usage:
  ~/.venvs/gamedev/bin/python tools/generate_phase5d_textures.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "assets" / "textures" / "livestock"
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


def save_pbr(name: str, albedo: np.ndarray, height: np.ndarray, ao: np.ndarray, rough: np.ndarray, metallic: float, normal_strength: float = 1.45) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    alb = np.clip(albedo, 0.03, 0.92)
    Image.fromarray((alb * 255.0).astype(np.uint8), mode="RGB").save(OUT_DIR / f"{name}_albedo.png", optimize=True)
    Image.fromarray(height_to_normal(height, normal_strength), mode="RGB").save(OUT_DIR / f"{name}_normal.png", optimize=True)
    orm = np.stack([np.clip(ao, 0.25, 1.0), np.clip(rough, 0.08, 0.95), np.full_like(ao, 1.0 if metallic >= 0.5 else 0.0)], axis=-1)
    Image.fromarray((orm * 255.0).astype(np.uint8), mode="RGB").save(OUT_DIR / f"{name}_orm.png", optimize=True)


def directional_fibers(rng: np.random.Generator, size: int, stretch_x: int = 32) -> np.ndarray:
    small = rng.random((size // 4, stretch_x), dtype=np.float32)
    return np.asarray(
        Image.fromarray((small * 255.0).astype(np.uint8), mode="L").resize((size, size), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0


def draw_centered(draw: ImageDraw.ImageDraw, y: int, text: str, font: ImageFont.FreeTypeFont, color: tuple[int, int, int]) -> None:
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    draw.text(((SIZE - tw) // 2, y), text, font=font, fill=color)


def make_feed_sack(rng: np.random.Generator) -> None:
    yy, xx = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32) / float(SIZE)
    wx = np.sin(xx * 88.0 * np.pi * 2.0) * 0.5 + 0.5
    wy = np.sin(yy * 88.0 * np.pi * 2.0) * 0.5 + 0.5
    wv = np.clip(0.55 * np.maximum(wx, wy) + 0.45 * wx * wy, 0.0, 1.0)
    n = fbm(rng, SIZE, SIZE, [(12, 0.4), (64, 0.35), (256, 0.25)])
    base = np.array([0.84, 0.77, 0.60], dtype=np.float32)
    alb = base * (0.93 + 0.07 * wv[..., None]) * (0.94 + 0.08 * n[..., None])
    img = Image.fromarray((np.clip(alb, 0.03, 0.91) * 255).astype(np.uint8), mode="RGB")
    dr = ImageDraw.Draw(img)

    navy = (28, 56, 94)
    amber = (196, 118, 22)
    dark = (42, 36, 28)
    dr.rectangle([58, 115, SIZE - 58, 152], fill=navy)
    dr.rectangle([58, SIZE - 152, SIZE - 58, SIZE - 115], fill=navy)
    dr.rounded_rectangle([100, 275, SIZE - 100, 520], radius=22, fill=navy)

    f_sm = ImageFont.truetype(FONT_BOLD, 42)
    f_lg = ImageFont.truetype(FONT_BOLD, 80)
    f_md = ImageFont.truetype(FONT_BOLD, 48)
    f_xs = ImageFont.truetype(FONT_REG, 36)

    draw_centered(dr, 198, "PAKAN TERNAK & IKAN", f_sm, amber)
    draw_centered(dr, 315, "PELET HI-PRO", f_lg, (238, 228, 196))
    draw_centered(dr, 430, "NETTO 25 KG", f_md, (242, 184, 62))
    draw_centered(dr, 575, "AYAM • ITIK • LELE • PATIN", f_sm, dark)
    draw_centered(dr, 665, "KALIMANTAN BARAT", f_xs, navy)

    arr = np.asarray(img, dtype=np.float32) / 255.0
    arr = arr * (0.94 + 0.06 * wv[..., None])
    h = 0.58 * wv + 0.42 * n
    save_pbr("sack_pakan_ternak_25kg", arr, h, 0.82 + 0.18 * wv, 0.78 + 0.14 * (1.0 - wv), 0.0, 1.35)


def make_fish_scales(rng: np.random.Generator) -> None:
    yy, xx = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32) / float(SIZE)
    rows, cols = 24.0, 32.0
    row_id = np.floor(yy * rows)
    fx = (xx * cols + (row_id % 2.0) * 0.5) % 1.0 - 0.5
    fy = (yy * rows) % 1.0
    dist = np.sqrt(fx * fx * 1.4 + (fy - 0.2) ** 2)
    scale_h = np.clip(1.0 - dist * 1.35, 0.0, 1.0)
    micro = fbm(rng, SIZE, SIZE, [(32, 0.5), (192, 0.5)])
    # Neutral silvery-olive wet scale albedo (tinted cleanly per species in Blender!)
    base = np.array([0.46, 0.50, 0.48], dtype=np.float32)
    sheen = np.array([0.74, 0.78, 0.76], dtype=np.float32)
    alb = base * (1.0 - scale_h[..., None] * 0.65) + sheen * (scale_h[..., None] * 0.65)
    alb *= (0.90 + 0.16 * micro[..., None])
    save_pbr("scales_ikan_kalbar", alb, 0.75 * scale_h + 0.25 * micro, 0.68 + 0.32 * scale_h, 0.18 + 0.10 * (1.0 - scale_h), 0.0, 2.2)

    # glTF-native pre-tinted skins for Lele, Patin, and Nila (avoids ShaderNodeMix export loss)
    base_arr = np.clip(alb, 0.03, 0.92)
    flat_nrm = Image.new("RGB", (SIZE, SIZE), (128, 128, 255))
    src_nrm = Image.open(OUT_DIR / "scales_ikan_kalbar_normal.png")
    src_orm = Image.open(OUT_DIR / "scales_ikan_kalbar_orm.png")
    for sname, tint, smooth_nrm in [
        ("scales_lele_dark", np.array([0.24, 0.27, 0.22], dtype=np.float32), True),
        ("scales_patin_silver", np.array([0.74, 0.84, 0.90], dtype=np.float32), True),
        ("scales_nila_red", np.array([0.88, 0.42, 0.24], dtype=np.float32), False),
    ]:
        t_alb = np.clip(base_arr * tint * 1.45, 0.03, 0.90)
        Image.fromarray((t_alb * 255.0).astype(np.uint8), mode="RGB").save(OUT_DIR / f"{sname}_albedo.png", optimize=True)
        (flat_nrm if smooth_nrm else src_nrm).save(OUT_DIR / f"{sname}_normal.png", optimize=True)
        src_orm.save(OUT_DIR / f"{sname}_orm.png", optimize=True)


def main() -> None:
    rng = np.random.default_rng(523)
    yy, xx = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32) / float(SIZE)

    # 1. feather_ayam_kampung (mahogany-russet/buff directional plumage)
    barbs = directional_fibers(rng, SIZE, 44)
    m1 = fbm(rng, SIZE, SIZE, [(8, 0.45), (36, 0.35), (128, 0.20)])
    sc = np.sin((yy * 18.0 + np.sin(xx * 26.0 * np.pi) * 0.22) * np.pi) * 0.5 + 0.5
    c_dark = np.array([0.34, 0.15, 0.07], dtype=np.float32)
    c_buff = np.array([0.66, 0.36, 0.13], dtype=np.float32)
    alb1 = c_dark * (1.0 - m1[..., None]) + c_buff * m1[..., None]
    alb1 *= 0.80 + 0.28 * (0.6 * barbs[..., None] + 0.4 * sc[..., None])
    save_pbr("feather_ayam_kampung", alb1, 0.55 * barbs + 0.30 * sc + 0.15 * m1, 0.72 + 0.28 * sc, 0.64 + 0.18 * (1.0 - barbs), 0.0, 1.8)

    # 2. feather_itik_alabio (mottled Borneo khaki-brown & slate duck feathers)
    barbs2 = directional_fibers(rng, SIZE, 40)
    m2 = fbm(rng, SIZE, SIZE, [(10, 0.45), (42, 0.35), (144, 0.20)])
    c_k1 = np.array([0.32, 0.26, 0.18], dtype=np.float32)
    c_k2 = np.array([0.58, 0.48, 0.34], dtype=np.float32)
    alb2 = c_k1 * (1.0 - m2[..., None]) + c_k2 * m2[..., None]
    alb2 *= 0.84 + 0.24 * barbs2[..., None]
    save_pbr("feather_itik_alabio", alb2, 0.6 * barbs2 + 0.4 * m2, 0.76 + 0.24 * barbs2, 0.54 + 0.20 * (1.0 - barbs2), 0.0, 1.65)

    # 3. coat_kambing_kacang (coarse brown-cream-charcoal goat hair)
    hair3 = directional_fibers(rng, SIZE, 64)
    m3 = fbm(rng, SIZE, SIZE, [(8, 0.5), (32, 0.35), (128, 0.15)])
    c_g1 = np.array([0.28, 0.20, 0.14], dtype=np.float32)
    c_g2 = np.array([0.56, 0.46, 0.35], dtype=np.float32)
    alb3 = c_g1 * (1.0 - m3[..., None]) + c_g2 * m3[..., None]
    alb3 *= 0.86 + 0.22 * hair3[..., None]
    save_pbr("coat_kambing_kacang", alb3, 0.65 * hair3 + 0.35 * m3, 0.76 + 0.24 * hair3, 0.76 + 0.14 * (1.0 - hair3), 0.0, 1.75)

    # 4. hide_sapi_bali (sleek warm chestnut-cinnamon coat)
    hair4 = directional_fibers(rng, SIZE, 72)
    m4 = fbm(rng, SIZE, SIZE, [(6, 0.45), (28, 0.35), (112, 0.20)])
    c_b1 = np.array([0.46, 0.25, 0.12], dtype=np.float32)
    c_b2 = np.array([0.64, 0.38, 0.20], dtype=np.float32)
    alb4 = c_b1 * (1.0 - m4[..., None]) + c_b2 * m4[..., None]
    alb4 *= 0.90 + 0.16 * hair4[..., None]
    save_pbr("hide_sapi_bali", alb4, 0.55 * hair4 + 0.45 * m4, 0.82 + 0.18 * m4, 0.56 + 0.16 * (1.0 - hair4), 0.0, 1.15)

    # 5. scales_ikan_kalbar
    make_fish_scales(rng)

    # 6. sack_pakan_ternak_25kg
    make_feed_sack(rng)

    # 7. bamboo_rod_carbon (satin-gloss carbon-bamboo weave)
    weave7 = (np.sin(xx * 64.0 * np.pi) * np.sin(yy * 64.0 * np.pi)) * 0.5 + 0.5
    n7 = fbm(rng, SIZE, SIZE, [(12, 0.5), (96, 0.5)])
    alb7 = np.array([0.14, 0.15, 0.13], dtype=np.float32) + np.array([0.12, 0.11, 0.07]) * weave7[..., None] * 0.65
    save_pbr("bamboo_rod_carbon", alb7, 0.55 * weave7 + 0.45 * n7, 0.86 + 0.14 * weave7, 0.22 + 0.10 * (1.0 - weave7), 0.0, 0.95)

    # 8. trough_wood_meranti
    streak = fbm(rng, SIZE, 96, [(4, 0.25), (16, 0.4), (64, 0.35)])
    streak = np.asarray(Image.fromarray((streak * 255.0).astype(np.uint8), mode="L").resize((SIZE, SIZE), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
    rings = np.sin((yy * 22.0 + streak * 3.2) * np.pi) * 0.5 + 0.5
    alb8 = np.array([0.42, 0.27, 0.15], dtype=np.float32) * (0.78 + 0.28 * rings[..., None]) * (0.90 + 0.16 * streak[..., None])
    save_pbr("trough_wood_meranti", alb8, 0.55 * rings + 0.45 * streak, 0.78 + 0.22 * rings, 0.66 + 0.16 * (1.0 - rings), 0.0, 1.45)

    count = len(list(OUT_DIR.glob("*.png")))
    print(f"PHASE5D_TEXTURES_OK count={count} dir={OUT_DIR}")


if __name__ == "__main__":
    main()
