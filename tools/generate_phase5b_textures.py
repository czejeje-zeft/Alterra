"""Alterra Phase 5B — Generate 8 Calibrated 1K Industrial Heavy-Machinery PBR Texture Sets.

Outputs 24 PNGs (albedo sRGB, OpenGL +Y normal Non-Color, ORM R=AO/G=Rough/B=Metallic)
into `assets/textures/machinery/` strictly respecting AGENTS.md.
Uses smooth multi-octave micro-grain enamel (zero pixelated camo blotches).

Usage:
  ~/.venvs/gamedev/bin/python tools/generate_phase5b_textures.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "assets" / "textures" / "machinery"
SIZE = 1024


def fbm(rng: np.random.Generator, h: int, w: int, octaves: list[tuple[int, float]]) -> np.ndarray:
    acc = np.zeros((h, w), dtype=np.float32)
    amp_sum = 0.0
    for grid, amp in octaves:
        small = rng.random((grid, grid), dtype=np.float32)
        im = Image.fromarray((small * 255.0).astype(np.uint8), mode="L").resize((w, h), Image.Resampling.BICUBIC)
        if grid <= 24:
            im = im.filter(ImageFilter.GaussianBlur(radius=max(1.5, w / (grid * 2.5))))
        acc += (np.asarray(im, dtype=np.float32) / 255.0) * amp
        amp_sum += amp
    return np.clip(acc / max(amp_sum, 1e-6), 0.0, 1.0)


def fine_scratches(rng: np.random.Generator, size: int, count: int = 180) -> np.ndarray:
    """Subtle anisotropic micro-scratches on industrial steel/paint."""
    canvas = np.zeros((size, size), dtype=np.float32)
    yy = np.arange(size, dtype=np.float32)
    for _ in range(count):
        x0 = rng.uniform(0, size)
        y0 = rng.uniform(0, size)
        ang = rng.uniform(0, np.pi)
        length = rng.uniform(35, 180)
        strength = rng.uniform(0.18, 0.55)
        steps = int(length)
        ts = np.linspace(0, length, steps, dtype=np.float32)
        xs = (np.round(x0 + np.cos(ang) * ts).astype(np.int32)) % size
        ys = (np.round(y0 + np.sin(ang) * ts).astype(np.int32)) % size
        canvas[ys, xs] = np.maximum(canvas[ys, xs], strength)
    im = Image.fromarray((canvas * 255.0).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(radius=0.6))
    return np.asarray(im, dtype=np.float32) / 255.0


def height_to_normal(height: np.ndarray, strength: float = 1.6) -> np.ndarray:
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * strength
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * strength
    nx, ny, nz = -dx, dy, np.ones_like(height)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    rgb = np.stack([nx * inv_len * 0.5 + 0.5, ny * inv_len * 0.5 + 0.5, nz * inv_len * 0.5 + 0.5], axis=-1)
    return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)


def save_pbr(name: str, albedo: np.ndarray, height: np.ndarray, ao: np.ndarray, rough: np.ndarray, metallic: float, normal_strength: float = 1.4) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    alb = np.clip(albedo, 0.025, 0.93)
    Image.fromarray((alb * 255.0).astype(np.uint8), mode="RGB").save(OUT_DIR / f"{name}_albedo.png", optimize=True)
    Image.fromarray(height_to_normal(height, normal_strength), mode="RGB").save(OUT_DIR / f"{name}_normal.png", optimize=True)
    orm = np.stack([np.clip(ao, 0.25, 1.0), np.clip(rough, 0.06, 0.95), np.full_like(ao, 1.0 if metallic >= 0.5 else 0.0)], axis=-1)
    Image.fromarray((orm * 255.0).astype(np.uint8), mode="RGB").save(OUT_DIR / f"{name}_orm.png", optimize=True)


def main() -> None:
    rng = np.random.default_rng(508)
    y_g, x_g = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32) / float(SIZE)

    # 1. paint_excavator_yellow (clean Caterpillar/Kubota industrial yellow enamel w/ soft dust haze & fine scratches)
    macro = fbm(rng, SIZE, SIZE, [(6, 0.45), (18, 0.35), (64, 0.20)])
    micro = fbm(rng, SIZE, SIZE, [(96, 0.5), (256, 0.35), (512, 0.15)])
    scr = fine_scratches(rng, SIZE, 160)
    # Soft continuous dust modulation (NO hard camo cliff!)
    dust = np.power(np.clip((macro - 0.38) / 0.62, 0.0, 1.0), 1.8) * 0.14
    base_y = np.array([0.86, 0.62, 0.08], dtype=np.float32)
    dust_c = np.array([0.54, 0.46, 0.32], dtype=np.float32)
    alb = base_y * (1.0 + (micro[..., None] - 0.5) * 0.045)
    alb = alb * (1.0 - dust[..., None]) + dust_c * dust[..., None]
    alb = alb * (1.0 - scr[..., None] * 0.22) + np.array([0.62, 0.63, 0.64]) * (scr[..., None] * 0.14)
    h1 = 0.5 + 0.08 * micro + 0.06 * dust - 0.14 * scr
    save_pbr("paint_excavator_yellow", alb, h1, 0.90 + 0.10 * (1.0 - dust), 0.28 + 0.32 * dust + 0.08 * micro, 0.0, 0.75)

    # 2. paint_molen_orange (vermilion-orange industrial enamel w/ fine dusty cement film)
    m2 = fbm(rng, SIZE, SIZE, [(6, 0.5), (20, 0.3), (72, 0.2)])
    micro2 = fbm(rng, SIZE, SIZE, [(128, 0.55), (384, 0.45)])
    scr2 = fine_scratches(rng, SIZE, 140)
    cem = np.power(np.clip((m2 - 0.42) / 0.58, 0.0, 1.0), 2.0) * 0.16
    base_o = np.array([0.82, 0.29, 0.07], dtype=np.float32) * (1.0 + (micro2[..., None] - 0.5) * 0.04)
    cem_c = np.array([0.66, 0.65, 0.62], dtype=np.float32)
    alb2 = base_o * (1.0 - cem[..., None]) + cem_c * cem[..., None]
    alb2 = alb2 * (1.0 - scr2[..., None] * 0.16)
    save_pbr("paint_molen_orange", alb2, 0.5 + 0.10 * micro2 + 0.12 * cem - 0.10 * scr2, 0.88 + 0.12 * (1.0 - cem), 0.30 + 0.42 * cem + 0.08 * micro2, 0.0, 0.8)

    # 3. paint_arco_red (crimson powder-coated pressed-steel pan enamel w/ micro wear)
    m3 = fbm(rng, SIZE, SIZE, [(6, 0.45), (24, 0.35), (96, 0.2)])
    micro3 = fbm(rng, SIZE, SIZE, [(128, 0.6), (384, 0.4)])
    scr3 = fine_scratches(rng, SIZE, 180)
    wear = np.power(np.clip((m3 - 0.45) / 0.55, 0.0, 1.0), 2.0) * 0.12
    base_r = np.array([0.74, 0.11, 0.10], dtype=np.float32) * (1.0 + (micro3[..., None] - 0.5) * 0.04)
    alb3 = base_r * (1.0 - wear[..., None]) + np.array([0.52, 0.49, 0.47]) * wear[..., None]
    alb3 = alb3 * (1.0 - scr3[..., None] * 0.18) + np.array([0.66, 0.66, 0.68]) * (scr3[..., None] * 0.12)
    save_pbr("paint_arco_red", alb3, 0.5 + 0.06 * micro3 - 0.12 * scr3, 0.90 + 0.10 * (1.0 - wear), 0.28 + 0.30 * wear + 0.08 * micro3, 0.0, 0.7)

    # 4. paint_chainsaw_orange (matte-satin fiberglass/polymer safety orange housing)
    micro4 = fbm(rng, SIZE, SIZE, [(64, 0.35), (192, 0.4), (512, 0.25)])
    alb4 = np.array([0.88, 0.30, 0.06], dtype=np.float32) + (micro4[..., None] - 0.5) * 0.035
    save_pbr("paint_chainsaw_orange", alb4, 0.5 + 0.15 * micro4, 0.92 + 0.08 * micro4, 0.34 + 0.08 * (1.0 - micro4), 0.0, 0.45)

    # 5. steel_dark_chassis (heavy satin gunmetal powder-coated steel, Metallic=1.0)
    m5 = fbm(rng, SIZE, SIZE, [(8, 0.35), (48, 0.35), (192, 0.30)])
    scr5 = fine_scratches(rng, SIZE, 220)
    alb5 = np.array([0.16, 0.17, 0.19], dtype=np.float32) + np.array([0.09, 0.09, 0.10]) * m5[..., None] + 0.09 * scr5[..., None]
    save_pbr("steel_dark_chassis", alb5, 0.5 + 0.22 * m5 - 0.18 * scr5, 0.78 + 0.22 * m5, 0.38 + 0.22 * (1.0 - m5), 1.0, 1.35)

    # 6. steel_chrome_piston (mirror hydraulic piston rod, Metallic=1.0)
    n6 = fbm(rng, SIZE, SIZE, [(24, 0.35), (160, 0.65)])
    alb6 = np.array([0.84, 0.86, 0.89], dtype=np.float32) + (n6[..., None] - 0.5) * 0.025
    save_pbr("steel_chrome_piston", alb6, 0.5 + 0.05 * n6, 0.96 + 0.04 * n6, 0.07 + 0.04 * n6, 1.0, 0.15)

    # 7. rubber_heavy_track (vulcanized deep-lugged crawler rubber w/ muted dust in grooves)
    n7 = fbm(rng, SIZE, SIZE, [(24, 0.35), (96, 0.35), (256, 0.30)])
    ribs = np.clip(np.sin(y_g * np.pi * 24.0) * 2.5 + 0.5, 0.0, 1.0)
    h7 = np.clip(0.55 * ribs + 0.45 * n7, 0.0, 1.0)
    alb7 = np.array([0.072, 0.072, 0.076], dtype=np.float32) + np.array([0.055, 0.048, 0.038]) * (1.0 - ribs[..., None]) * n7[..., None]
    save_pbr("rubber_heavy_track", alb7, h7, 0.62 + 0.38 * h7, 0.82 + 0.11 * (1.0 - h7), 0.0, 2.4)

    # 8. steel_guide_bar (brushed alloy steel for chainsaw bar & stamper plate, Metallic=1.0)
    streak = fbm(rng, SIZE, 64, [(4, 0.3), (16, 0.4), (64, 0.3)])
    streak = np.asarray(Image.fromarray((streak * 255.0).astype(np.uint8), mode="L").resize((SIZE, SIZE), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
    scr8 = fine_scratches(rng, SIZE, 140)
    alb8 = np.array([0.62, 0.64, 0.67], dtype=np.float32) + np.array([0.14, 0.14, 0.14]) * streak[..., None] + 0.06 * scr8[..., None]
    save_pbr("steel_guide_bar", alb8, 0.5 + 0.25 * streak - 0.10 * scr8, 0.88 + 0.12 * streak, 0.24 + 0.16 * (1.0 - streak), 1.0, 0.9)

    count = len(list(OUT_DIR.glob("*.png")))
    print(f"PHASE5B_TEXTURES_OK count={count} dir={OUT_DIR}")


if __name__ == "__main__":
    main()
