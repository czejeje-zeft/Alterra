"""Alterra Phase 5A — Generate 9 Calibrated 1K PBR Construction Material Texture Sets.

Outputs albedo (sRGB), OpenGL normal (+Y, Non-Color), and ORM (R=AO, G=Roughness, B=Metallic)
into `assets/textures/construction/` strictly respecting AGENTS.md:
  - No pure #000000 or pure #FFFFFF albedo
  - Binary metallic (0.0 dielectrics, 1.0 bare conductors)
  - Crisp readable Indonesian stencil on cement_kraft_sack

Usage:
  ~/.venvs/gamedev/bin/python tools/generate_phase5a_textures.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "assets" / "textures" / "construction"
SIZE = 1024


def fbm(rng: np.random.Generator, h: int, w: int, octaves: list[tuple[int, float]]) -> np.ndarray:
    acc = np.zeros((h, w), dtype=np.float32)
    amp_sum = 0.0
    for grid, amp in octaves:
        small = rng.random((grid, grid), dtype=np.float32)
        im = Image.fromarray((small * 255.0).astype(np.uint8), mode="L").resize((w, h), Image.Resampling.BICUBIC)
        acc += (np.asarray(im, dtype=np.float32) / 255.0) * amp
        amp_sum += amp
    return np.clip(acc / max(amp_sum, 1e-6), 0.0, 1.0)


def height_to_normal(height: np.ndarray, strength: float = 2.0) -> np.ndarray:
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * strength
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * strength
    nx = -dx
    ny = dy  # OpenGL +Y up
    nz = np.ones_like(height)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    rgb = np.stack([nx * inv_len * 0.5 + 0.5, ny * inv_len * 0.5 + 0.5, nz * inv_len * 0.5 + 0.5], axis=-1)
    return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)


def save_pbr(name: str, albedo: np.ndarray, height: np.ndarray, ao: np.ndarray, rough: np.ndarray, metallic: float, normal_strength: float = 2.2) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    # Enforce AGENTS.md albedo range (never pure #000000 or #FFFFFF)
    alb_u8 = np.clip(albedo, 0.02, 0.94)
    Image.fromarray((alb_u8 * 255.0).astype(np.uint8), mode="RGB").save(OUT_DIR / f"{name}_albedo.png", optimize=True)
    Image.fromarray(height_to_normal(height, normal_strength), mode="RGB").save(OUT_DIR / f"{name}_normal.png", optimize=True)
    met_val = 1.0 if metallic >= 0.5 else 0.0
    orm = np.stack([
        np.clip(ao, 0.15, 1.0),
        np.clip(rough, 0.05, 0.98),
        np.full_like(ao, met_val),
    ], axis=-1)
    Image.fromarray((orm * 255.0).astype(np.uint8), mode="RGB").save(OUT_DIR / f"{name}_orm.png", optimize=True)


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for p in [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def main() -> None:
    rng = np.random.default_rng(505)
    y_g, x_g = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32) / float(SIZE)

    # 1. timber_meranti_sawn (warm reddish-brown planed Borneo Shorea wood)
    n1 = fbm(rng, SIZE, SIZE, [(8, 0.5), (24, 0.3), (64, 0.2)])
    n2 = fbm(rng, SIZE, SIZE, [(16, 0.6), (96, 0.4)])
    rings = 0.5 + 0.5 * np.sin((x_g * 22.0 + n1 * 4.2) * np.pi * 2.0)
    fibers = np.sin((x_g * 190.0 + n2 * 6.0)) * 0.5 + 0.5
    h = np.clip(0.55 * rings + 0.30 * fibers + 0.15 * n2, 0.0, 1.0)
    c_lo = np.array([0.36, 0.19, 0.11], dtype=np.float32)
    c_hi = np.array([0.58, 0.35, 0.20], dtype=np.float32)
    alb = c_lo + (c_hi - c_lo) * h[..., None]
    save_pbr("timber_meranti_sawn", alb, h, 0.78 + 0.22 * h, 0.68 - 0.16 * h, 0.0, 1.6)

    # 2. timber_plywood_bekisting (birch/meranti rotary-cut phenolic formwork plywood)
    p1 = fbm(rng, SIZE, SIZE, [(6, 0.5), (18, 0.3), (64, 0.2)])
    grain = 0.5 + 0.5 * np.sin((y_g * 14.0 + p1 * 5.8) * np.pi * 2.0)
    h = np.clip(0.65 * grain + 0.35 * p1, 0.0, 1.0)
    alb = np.array([0.46, 0.34, 0.22]) + np.array([0.22, 0.16, 0.10]) * h[..., None]
    save_pbr("timber_plywood_bekisting", alb, h, 0.80 + 0.20 * h, 0.72 - 0.15 * h, 0.0, 1.4)

    # 3. cement_kraft_sack (multi-ply kraft paper + crisp Indonesian stencil!)
    k1 = fbm(rng, SIZE, SIZE, [(12, 0.45), (48, 0.35), (128, 0.20)])
    creases = np.sin(y_g * np.pi * 10.0 + k1 * 2.5) * 0.08
    h = np.clip(0.55 + (k1 - 0.5) * 0.55 + creases, 0.0, 1.0)
    alb = np.array([0.62, 0.50, 0.34]) + np.array([0.14, 0.12, 0.09]) * (h[..., None] - 0.5)
    im_s = Image.fromarray((np.clip(alb, 0.03, 0.92) * 255.0).astype(np.uint8), mode="RGB")
    dr = ImageDraw.Draw(im_s)
    # Bold red/dark-slate industrial cement bands & Indonesian typography centered cleanly
    dr.rectangle([0, 90, SIZE, 180], fill=(158, 38, 32))
    dr.rectangle([0, 825, SIZE, 905], fill=(38, 52, 68))
    dr.rectangle([70, 230, SIZE - 70, 770], outline=(42, 46, 52), width=12)
    f_big = load_font(92)
    f_med = load_font(58)
    f_sm = load_font(38)
    dr.text((SIZE // 2, 135), "SNI 2049 : 2015", fill=(236, 228, 214), font=f_sm, anchor="mm")
    dr.text((SIZE // 2, 340), "SEMEN", fill=(158, 36, 30), font=f_big, anchor="mm")
    dr.text((SIZE // 2, 445), "PORTLAND", fill=(36, 40, 46), font=f_big, anchor="mm")
    dr.line([160, 525, SIZE - 160, 525], fill=(158, 36, 30), width=10)
    dr.text((SIZE // 2, 600), "BERAT BERSIH 50 KG", fill=(36, 40, 46), font=f_med, anchor="mm")
    dr.text((SIZE // 2, 690), "ALTERRA KALBAR PCC", fill=(54, 62, 70), font=f_sm, anchor="mm")
    dr.text((SIZE // 2, 865), "SIMPAN DI TEMPAT KERING", fill=(232, 224, 210), font=f_sm, anchor="mm")
    alb_sack = np.asarray(im_s, dtype=np.float32) / 255.0
    save_pbr("cement_kraft_sack", alb_sack, h, 0.82 + 0.18 * h, 0.88 - 0.08 * h, 0.0, 1.5)

    # 4. clay_brick_bata (fired terracotta Kalbar clay brick with kiln pits)
    b1 = fbm(rng, SIZE, SIZE, [(8, 0.45), (32, 0.35), (128, 0.20)])
    pits = (fbm(rng, SIZE, SIZE, [(64, 0.5), (192, 0.5)]) < 0.28).astype(np.float32)
    h = np.clip(b1 - 0.28 * pits, 0.0, 1.0)
    alb = np.array([0.46, 0.19, 0.12]) + np.array([0.24, 0.12, 0.07]) * h[..., None]
    save_pbr("clay_brick_bata", alb, h, 0.65 + 0.35 * (1.0 - pits), 0.90 - 0.10 * h, 0.0, 3.2)

    # 5. concrete_batako (coarse grey cement aggregate block)
    c1 = fbm(rng, SIZE, SIZE, [(16, 0.4), (64, 0.35), (200, 0.25)])
    specks = rng.normal(0.0, 0.08, (SIZE, SIZE)).astype(np.float32)
    h = np.clip(c1 + specks, 0.0, 1.0)
    alb = np.array([0.36, 0.37, 0.36]) + np.array([0.20, 0.20, 0.19]) * h[..., None]
    save_pbr("concrete_batako", alb, h, 0.70 + 0.30 * h, 0.92 - 0.08 * h, 0.0, 3.6)

    # 6. steel_rebar_ribbed (dark oxidized hot-rolled steel, Metallic=1.0)
    r1 = fbm(rng, SIZE, SIZE, [(16, 0.5), (64, 0.5)])
    ribs = 0.5 + 0.5 * np.sin((y_g * 54.0 + x_g * 4.0) * np.pi * 2.0)
    h = np.clip(0.70 * ribs + 0.30 * r1, 0.0, 1.0)
    alb = np.array([0.24, 0.21, 0.19]) + np.array([0.16, 0.14, 0.12]) * h[..., None]
    save_pbr("steel_rebar_ribbed", alb, h, 0.62 + 0.38 * h, 0.46 + 0.18 * (1.0 - h), 1.0, 4.2)

    # 7. steel_tool_brushed (forged brushed hand-tool steel, Metallic=1.0)
    br = fbm(rng, SIZE, SIZE, [(8, 0.4), (48, 0.6)])
    scratches = fbm(rng, SIZE, SIZE, [(16, 0.3), (128, 0.7)])
    brush_lines = np.mean(np.roll(scratches, 1, axis=1) + scratches, axis=0, keepdims=True)
    h = np.clip(0.55 * scratches + 0.25 * br + 0.20 * brush_lines, 0.0, 1.0)
    alb = np.array([0.56, 0.58, 0.60]) + np.array([0.20, 0.20, 0.20]) * h[..., None]
    save_pbr("steel_tool_brushed", alb, h, 0.85 + 0.15 * h, 0.26 + 0.16 * (1.0 - h), 1.0, 1.4)

    # 8. aluminum_anodized_yellow (anodized spirit-level frame, Metallic=1.0)
    al_n = fbm(rng, SIZE, SIZE, [(12, 0.5), (64, 0.5)])
    h = np.clip(0.5 + 0.25 * (al_n - 0.5), 0.0, 1.0)
    alb = np.array([0.78, 0.60, 0.14]) + np.array([0.10, 0.08, 0.04]) * al_n[..., None]
    save_pbr("aluminum_anodized_yellow", alb, h, 0.90 + 0.10 * h, 0.28 + 0.12 * (1.0 - al_n), 1.0, 0.6)

    # 9. wood_ulin_grip (dense dark Borneo ironwood tool handle)
    u1 = fbm(rng, SIZE, SIZE, [(10, 0.5), (36, 0.3), (112, 0.2)])
    ug = 0.5 + 0.5 * np.sin((x_g * 28.0 + u1 * 3.8) * np.pi * 2.0)
    h = np.clip(0.6 * ug + 0.4 * u1, 0.0, 1.0)
    alb = np.array([0.19, 0.12, 0.08]) + np.array([0.14, 0.09, 0.05]) * h[..., None]
    save_pbr("wood_ulin_grip", alb, h, 0.80 + 0.20 * h, 0.56 - 0.12 * h, 0.0, 1.8)

    count = len(list(OUT_DIR.glob("*.png")))
    print(f"PHASE5A_TEXTURES_OK count={count} dir={OUT_DIR}")


if __name__ == "__main__":
    main()
