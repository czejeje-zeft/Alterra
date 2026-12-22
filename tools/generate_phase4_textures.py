#!/usr/bin/env python3
"""Alterra Phase 4 — Generate 1K Calibrated PBR Textures for Avatar & Kalbar Pioneer Tools.

Outputs seamless 1024x1024 PBR sets (albedo sRGB, OpenGL +Y normal, ORM R=AO G=Rough B=Metal)
under `assets/textures/avatar_tools/`:
  - skin_tropical      (warm Indonesian skin, pores, dielectric metallic=0)
  - fabric_field_shirt (woven olive-khaki ripstop cotton twill)
  - fabric_cargo_pants (rugged dark-earth canvas weave)
  - rubber_field_boots (dark charcoal-olive waterproof plantation rubber)
  - steel_forged_blade (bare forged carbon steel, METALLIC=1.0 / B=255!)
  - wood_ulin_handle   (Kalimantan Ulin ironwood tool handle)
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import sobel

REPO_ROOT = Path(__file__).resolve().parent.parent
TEX_DIR = REPO_ROOT / "assets" / "textures" / "avatar_tools"
RES = 1024


def tileable_fbm(res: int, seed: int, octaves: list[tuple[int, float]]) -> np.ndarray:
    rng = np.random.default_rng(seed)
    acc = np.zeros((res, res), dtype=np.float32)
    tw = 0.0
    for freq, w in octaves:
        g = rng.random((freq, freq), dtype=np.float32)
        pad = 2
        tiled = np.pad(g, pad, mode="wrap")
        up_sz = int(res * (freq + 2 * pad) / freq)
        up = np.asarray(
            Image.fromarray(tiled, mode="F").resize((up_sz, up_sz), resample=Image.Resampling.BICUBIC),
            dtype=np.float32,
        )
        m = int(round(res * pad / freq))
        crop = up[m : m + res, m : m + res]
        if crop.shape != (res, res):
            crop = np.asarray(Image.fromarray(crop, mode="F").resize((res, res), Image.Resampling.BILINEAR))
        acc += crop * w
        tw += w
    acc /= max(tw, 1e-6)
    return (acc - acc.min()) / max(acc.max() - acc.min(), 1e-6)


def height_to_normal_gl(h: np.ndarray, strength: float = 3.0) -> np.ndarray:
    dx = sobel(h.astype(np.float32), axis=1, mode="wrap") * strength
    dy = sobel(h.astype(np.float32), axis=0, mode="wrap") * strength
    nx, ny, nz = -dx, dy, np.ones_like(h, dtype=np.float32)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    rgb = np.stack([nx * inv * 0.5 + 0.5, ny * inv * 0.5 + 0.5, nz * inv * 0.5 + 0.5], axis=-1)
    return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)


def save_pbr(name: str, alb: np.ndarray, h: np.ndarray, rough: np.ndarray, ao: np.ndarray, metal: float = 0.0, n_str: float = 3.0) -> None:
    TEX_DIR.mkdir(parents=True, exist_ok=True)
    # Enforce calibrated non-pure-black/white sRGB range
    lo, hi = (40, 236) if metal > 0.5 else (26, 230)
    Image.fromarray(np.clip(alb * 255.0, lo, hi).astype(np.uint8)).save(TEX_DIR / f"{name}_albedo.png", optimize=True)
    Image.fromarray(height_to_normal_gl(h, strength=n_str)).save(TEX_DIR / f"{name}_normal.png", optimize=True)
    m_ch = np.full_like(ao, 255.0 if metal > 0.5 else 0.0)
    orm = np.stack([
        np.clip(ao * 255.0, 48, 255),
        np.clip(rough * 255.0, 32, 248),
        m_ch,
    ], axis=-1).astype(np.uint8)
    Image.fromarray(orm).save(TEX_DIR / f"{name}_orm.png", optimize=True)


def main() -> None:
    y, x = np.mgrid[0:RES, 0:RES].astype(np.float32) / RES

    # 1. Warm Indonesian tropical skin (pores + subtle melanin micro-variation)
    n_tone = tileable_fbm(RES, 401, [(6, 0.5), (16, 0.3), (48, 0.2)])
    n_pore = tileable_fbm(RES, 402, [(64, 0.55), (128, 0.45)])
    skin_base = np.array([0.71, 0.50, 0.37]) * (0.90 + 0.16 * n_tone[:, :, None] + 0.04 * n_pore[:, :, None])
    save_pbr("skin_tropical", skin_base, 0.55 * n_pore + 0.45 * n_tone, 0.43 + 0.10 * (1.0 - n_pore), 0.86 + 0.14 * n_pore, metal=0.0, n_str=1.6)

    # 2. Woven olive-khaki ripstop field shirt
    warp = 0.5 + 0.5 * np.sin(x * 160.0 * math.tau)
    weft = 0.5 + 0.5 * np.sin(y * 160.0 * math.tau)
    rip = np.maximum((np.abs(np.sin(x * 20.0 * math.pi)) > 0.96).astype(np.float32),
                     (np.abs(np.sin(y * 20.0 * math.pi)) > 0.96).astype(np.float32))
    weave = 0.5 * warp * (1.0 - weft * 0.4) + 0.5 * weft * (1.0 - warp * 0.4)
    n_sh = tileable_fbm(RES, 403, [(8, 0.55), (24, 0.45)])
    h_sh = np.clip(0.55 * weave + 0.25 * rip + 0.20 * n_sh, 0.0, 1.0)
    alb_sh = np.array([0.34, 0.37, 0.25]) * (0.82 + 0.26 * h_sh[:, :, None])
    save_pbr("fabric_field_shirt", alb_sh, h_sh, 0.80 + 0.10 * (1.0 - weave), 0.72 + 0.28 * h_sh, metal=0.0, n_str=2.6)

    # 3. Dark-earth rugged canvas cargo pants
    twill = 0.5 + 0.5 * np.sin((x * 130.0 + y * 130.0) * math.tau)
    n_p = tileable_fbm(RES, 404, [(8, 0.55), (32, 0.45)])
    h_p = np.clip(0.58 * twill + 0.42 * n_p, 0.0, 1.0)
    alb_p = np.array([0.23, 0.20, 0.16]) * (0.80 + 0.30 * h_p[:, :, None])
    save_pbr("fabric_cargo_pants", alb_p, h_p, 0.82 + 0.11 * (1.0 - twill), 0.70 + 0.30 * h_p, metal=0.0, n_str=2.8)

    # 4. Plantation waterproof rubber boots
    n_rb = tileable_fbm(RES, 405, [(12, 0.5), (32, 0.3), (80, 0.2)])
    mud = np.clip((tileable_fbm(RES, 406, [(6, 0.6), (18, 0.4)]) - 0.55) * 2.5, 0.0, 1.0)
    rb_col = np.array([0.20, 0.21, 0.19]) * (0.86 + 0.24 * n_rb[:, :, None])
    alb_rb = rb_col * (1.0 - 0.45 * mud[:, :, None]) + np.array([0.24, 0.17, 0.11]) * (0.45 * mud[:, :, None])
    save_pbr("rubber_field_boots", alb_rb, n_rb, 0.54 + 0.28 * mud, 0.76 + 0.24 * n_rb, metal=0.0, n_str=2.0)

    # 5. Hand-forged carbon steel blade (METALLIC = 1.0, F0 ~ #BFC3C8)
    n_hammer = tileable_fbm(RES, 407, [(12, 0.45), (28, 0.35), (64, 0.20)])
    brush = tileable_fbm(RES, 408, [(4, 0.3), (12, 0.3)]) * 0.4 + 0.6 * (0.5 + 0.5 * np.sin(x * 190.0 * math.tau + n_hammer * 0.8))
    h_st = np.clip(0.65 * n_hammer + 0.35 * brush, 0.0, 1.0)
    # Bright polished F0 base color for bare conductor metal
    alb_st = np.array([0.74, 0.76, 0.79]) * (0.84 + 0.22 * h_st[:, :, None])
    rough_st = 0.17 + 0.26 * (1.0 - brush)
    save_pbr("steel_forged_blade", alb_st, h_st, rough_st, 0.78 + 0.22 * h_st, metal=1.0, n_str=3.2)

    # 6. Kalimantan Ulin ironwood tool handle
    n_wd = tileable_fbm(RES, 409, [(6, 0.45), (20, 0.35), (48, 0.20)])
    grain = 0.5 + 0.5 * np.sin((x * 18.0 + n_wd * 2.4) * math.tau)
    h_wd = np.clip(0.62 * grain + 0.38 * n_wd, 0.0, 1.0)
    alb_wd = np.array([0.34, 0.22, 0.13]) * (0.72 + 0.48 * h_wd[:, :, None])
    save_pbr("wood_ulin_handle", alb_wd, h_wd, 0.46 + 0.18 * (1.0 - grain), 0.68 + 0.32 * h_wd, metal=0.0, n_str=2.6)

    print(f"PHASE4_TEXTURES_OK count={len(list(TEX_DIR.glob('*.png')))} dir={TEX_DIR}")


if __name__ == "__main__":
    main()
