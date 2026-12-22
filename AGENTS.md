# Alterra — Engineering & Realism Standards (`AGENTS.md`)

Alterra's #1 priority is **hyperrealistic graphics combined with 100% real-world physics and true-to-life proportions**. Follow these non-negotiable standards in every engine, asset, map, and script.

## 1. Strict Real-World SI Scale & Physics

- **Scale**: `1 unit = 1.0 meter` everywhere (Blender, Godot 4, Three.js; UE5 converts `1 m = 100 uu/cm`).
- **Gravity**: `g = 9.80665 m/s²` (`-980.665 cm/s²` in UE5).
- **Mass**: always derived from real geometry volume × real material density (`m = rho * V`). Never guess arbitrary unit weights.
- **Drag & Damping**: set engine linear damping to `0.0` on airborne/ballistic bodies and apply real quadratic aerodynamic drag (`F_d = 0.5 * rho_air * C_d * A * v^2`, `rho_air = 1.225 kg/m³`).
- **Timestep**: fixed physics rate of `120 Hz` (`dt = 1/120 s`) with visual interpolation enabled.
- **Mandatory verification**: verify free-fall kinematics (`y(1.0 s) ≈ 0` from `y₀ = 4.903325 m`, `v_y ≈ -9.80665 m/s`), conservation of momentum/energy, and resting stability.

## 2. Hyperrealistic PBR Modeling Standards

- **Blender 4 headless (`bpy`)**: system unit `METRIC`, `scale_length = 1.0`, applied transforms `(1,1,1)`, beveled edges (`2–3` segments + weighted normals), non-overlapping UVs.
- **Calibrated Principled BSDF**:
  - `Metallic` is binary (`0.0` dielectrics / `1.0` bare conductors).
  - Never use pure black `#000000` or pure white `#FFFFFF` albedo.
  - Color spaces: `Base Color` / `Emission` in `sRGB`; `Normal`, `Roughness`, `Metallic`, `AO`, `ORM`, `Height` in `Non-Color`.
  - Channel packing: `ORM` = `R: AO`, `G: Roughness`, `B: Metallic`.
- **Mandatory QA**: export `.glb` and render Cycles CPU studio QA via **Blender 4.2.23 LTS** (`use_denoising = True`, `denoiser = 'OPENIMAGEDENOISE'`, `AgX` view transform; use **MPFB2 v2.0.18** for realistic anatomical human characters — never primitive cylinder mannequins!), validate with `gltf-transform inspect` and `trimesh`/`pygltflib`, and visually inspect every render.

## 3. Multi-Engine Matrix

| Target | Role | Up | Forward | Unit | Normal Map | Physics Engine |
| --- | --- | --- | --- | --- | --- | --- |
| **Web 3D (Three.js `0.188` + WebGPU / TSL)** | **Primary Lightweight Photorealistic Runtime** | `+Y` | `-Z` | `1 m` | OpenGL (`+Y`) | Rapier3D WASM (`120 Hz`) |
| **Blender 4.2.23 LTS** | Asset Authoring, LODs & Cycles QA | `+Z` | `-Y` | `1 m` | OpenGL (`+Y`) | Cycles / Rigid Body |
| **Godot 4.8** | Headless SI Physics CI (`GUT` `36/36`) | `+Y` | `-Z` | `1 m` | OpenGL (`+Y`) | Jolt Physics |
| **Unreal Engine 5** | Optional Desktop Target (`Lumen/Nanite`) | `+Z` | `+X` | `1 cm` | DirectX (`-Y`) | Chaos Physics |

## 4. Available Toolchain & Skills

- **CLI tools**: `blender` (wrapper using system Python path to avoid `pyenv` conflicts), `godot4` / `godot` (4.8-stable), `gltf-transform`, `ffmpeg`, `assimp`, `vulkaninfo`, `clang++`, `ninja`.
- **Python venv**: `~/.venvs/gamedev/bin/python` (`numpy`, `scipy`, `trimesh`, `pygltflib`, `shapely`, `mapbox-earcut`, `rtree`, `Pillow`, `opencv-python-headless`, `imageio`, `scikit-image`, `matplotlib`, `pyproj`, `opensimplex`, `mujoco`).
- **Workspace Skills** (`.agents/skills/`):
  - `hyperreal-3d-modeling` — Blender 4 PBR modeling, baking, LODs, glTF/FBX/USD export, Cycles QA.
  - `real-scale-mapping` — 1:1 architectural ratios, 16-bit/float32 eroded heightmaps, GIS `pyproj`, physical sun/sky.
  - `realistic-physics-programming` — SI physics, density/friction/restitution constants, drag, vehicles, unit tests.
  - `multi-engine-game-pipeline` — Godot 4 + UE5 + Web 3D asset conversion, configs, and verification.
  - `real-world-gis-sandbox` — Google Earth WGS84 geo-anchor (`world/geo_anchor.json`), 6,500 m² parcel + 128 m chunk streaming, GIS/DEM/OSM/3D Tiles plugins, and extensible second-life activities (crafting, gardening, fishing).
- **Plugins Manifest**: `plugins.manifest.json` + idempotent installer `tools/install_plugins.sh` (Godot `Terrain3D`, `Sky3D`, `LimboAI`, `GUT`, `alterra_core`; Blender `BlenderGIS`; UE5 `Alterra.uproject`; Web 3D `3d-tiles-renderer`, `three-mesh-bvh`, `suncalc`; Python `rasterio`, `geopandas`, `osmnx`, `overpy`, `mercantile`, `astral`, `pysolar`).
