# Calibrated PBR Material Reference Table

All values are physically measured or standard industry calibrated ranges for **metallic-roughness PBR workflows** (Blender 4 Principled BSDF, Godot 4 `StandardMaterial3D`, UE5 PBR Material, Three.js `MeshStandardMaterial` / `MeshPhysicalMaterial`).

## Golden Rules

- **Dielectrics (`Metallic = 0.0`)**: reflectance `F0` is driven by `IOR` via `F0 = ((IOR - 1) / (IOR + 1))^2`. Default dielectric `IOR = 1.5` gives `F0 = 0.04` (4%).
- **Conductors (`Metallic = 1.0`)**: `Base Color` stores specular tint `F0` directly (high luminance, `0.50–0.98` linear). Diffuse reflectance is `0`.
- **No pure black / pure white albedo**: keep dielectrics inside linear luminance `[0.02, 0.85]` (~sRGB `38–235`).

## Dielectrics (`Metallic = 0.0`)

| Material | sRGB Hex (typ.) | Linear Albedo (RGB) | Roughness | IOR | Notes |
| --- | --- | --- | --- | --- | --- |
| Fresh Asphalt | `#3A3A3C` | `0.042, 0.042, 0.045` | `0.80–0.95` | `1.50` | Wet asphalt drops roughness to `0.10–0.25` |
| Weathered Asphalt | `#555558` | `0.091, 0.091, 0.098` | `0.85–0.97` | `1.50` | Add aggregate micro-normal |
| Concrete (raw) | `#9E9D99` | `0.34, 0.34, 0.32` | `0.80–0.95` | `1.50` | Strong AO crevices + efflorescence |
| Red Clay Brick | `#8B4A3A` | `0.26, 0.07, 0.04` | `0.82–0.95` | `1.50` | Mortar lighter (`#B2ADA4`), roughness `0.90` |
| Granite / Basalt | `#5A5D60` | `0.10, 0.11, 0.12` | `0.70–0.90` | `1.52` | Polished granite: `0.05–0.15` |
| Dry Soil / Dirt | `#6B533E` | `0.15, 0.09, 0.05` | `0.90–0.98` | `1.50` | Wet soil: darker ~0.5× albedo, roughness `0.25–0.45` |
| Beach Sand (dry) | `#C2B280` | `0.54, 0.45, 0.22` | `0.85–0.95` | `1.50` | Micro-glint specular optional |
| Fresh Snow | `#E6EBF0` | `0.79, 0.83, 0.87` | `0.55–0.80` | `1.31` | Subtle SSS weight `0.3–0.6` |
| Oak Wood (raw) | `#8A6642` | `0.25, 0.13, 0.05` | `0.65–0.85` | `1.50` | Varnished oak: add `Coat Weight = 1.0`, coat roughness `0.15` |
| Pine / Softwood | `#B99364` | `0.48, 0.29, 0.13` | `0.65–0.85` | `1.50` | Anisotropic grain normal |
| Matte Painted Wall | `#CBC8C1` | `0.60, 0.58, 0.53` | `0.75–0.92` | `1.50` | Eggshel/satin: `0.40–0.60` |
| Automotive Paint | (varies) | (varies) | `0.25–0.45` | `1.50` | `Coat Weight = 1.0`, coat roughness `0.04–0.08`, coat IOR `1.5` |
| Rubber (tire) | `#323335` | `0.032, 0.033, 0.036` | `0.72–0.90` | `1.52` | Never pure `#000000` |
| Matte Plastic (ABS) | (varies) | (varies) | `0.35–0.55` | `1.50–1.54` | Glossy plastic: `0.08–0.20` |
| Clear Water | `#FFFFFF` | `1.0, 1.0, 1.0` | `0.00–0.03` | `1.333` | Transmission `1.0`, subtle green-blue volume absorption |
| Window Glass (Soda-Lime) | `#F4FAF8` | `0.90, 0.95, 0.93` | `0.00–0.03` | `1.52` | Slight iron-oxide green tint on thick edges |
| Human Skin (fair–deep) | `#D1A084`–`#5A3B28` | varies | `0.35–0.55` | `1.40` | SSS essential (`radius ~ 1.0, 0.4, 0.2` cm) |
| Foliage / Leaves | `#4E6B32` | `0.08, 0.15, 0.03` | `0.40–0.65` | `1.45` | Enable translucency / backlit transmission |

## Bare Metals / Conductors (`Metallic = 1.0`)

| Metal | sRGB Hex (F0) | Linear Albedo (F0 RGB) | Roughness (Polished → Brushed) | Notes |
| --- | --- | --- | --- | --- |
| Iron | `#C4C7C7` | `0.56, 0.57, 0.58` | `0.15–0.45` | Oxidizes to matte dielectric rust (`Metallic = 0.0`, `#6B3423`) |
| Carbon / Brushed Steel | `#C1C4C8` | `0.53, 0.55, 0.58` | `0.18–0.42` | Anisotropic brushed streaks |
| Stainless Steel | `#D2D5D8` | `0.64, 0.67, 0.70` | `0.10–0.32` | Slightly warmer tint |
| Chrome | `#DEDEDE` | `0.73, 0.73, 0.73` | `0.02–0.08` | Near-mirror |
| Aluminum | `#F5F6F6` | `0.91, 0.92, 0.92` | `0.12–0.38` | Very high reflectance |
| Gold | `#FFD88C` | `1.00, 0.71, 0.29` | `0.05–0.30` | Warm yellow-orange F0 |
| Copper | `#FAD0C0` | `0.95, 0.64, 0.54` | `0.08–0.35` | Patina is dielectric blue-green |
| Brass | `#F4E19F` | `0.91, 0.78, 0.36` | `0.12–0.35` | Musical/architectural hardware |
| Silver | `#FCFAF5` | `0.97, 0.96, 0.91` | `0.02–0.18` | Highest visible reflectance |
| Titanium | `#C1B9AE` | `0.54, 0.50, 0.44` | `0.18–0.40` | Subtle warm gray |

## Channel Packing Standard (ORM)

For game engines, pack linear grayscale maps into a single RGB PNG (`Non-Color`):
- **Red (`R`)**: Ambient Occlusion (`AO`)
- **Green (`G`)**: Roughness
- **Blue (`B`)**: Metallic

## Normal Map Handedness

- **OpenGL (`+Y` up)**: Blender, Godot 4, Three.js, Unity
- **DirectX (`-Y` down)**: Unreal Engine 5 (invert green channel: `G' = 255 - G`)
