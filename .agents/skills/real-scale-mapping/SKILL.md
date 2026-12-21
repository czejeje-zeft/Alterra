---
name: real-scale-mapping
description: Real-world SI metric level design, architectural proportions, procedural/DEM terrain heightmap generation (16-bit PNG / float32 RAW with hydraulic and thermal erosion), PBR splatmaps, GIS WGS84/UTM projection (pyproj), physical sun/sky lighting, and foliage/prop density scattering. Use when building maps, environments, terrains, architecture, or outdoor scenes.
---

# Real-Scale Mapping & World Building (`1 unit = 1.0 meter`)

Build believable, grounded game worlds where every door, stair, road, building, tree, mountain, and sun angle obeys **real-world human and geographic ratios**.

## Core Rules

1. **Strict `1:1` Metric Scale**
   - Always enforce `1 unit = 1.0 m` in Blender, Godot 4, and Three.js (UE5 converts automatically to `1 uu = 1 cm`).
   - Before modeling a room or building block, place a `1.75 m` tall × `0.45 m` wide human scale mannequin (`eye height = 1.62 m`) to validate sightlines, clearances, and ergonomics.
   - Consult [references/real-world-dimensions.md](references/real-world-dimensions.md) for verified architectural, urban, vehicle, and prop dimensions.

2. **Terrain & Heightmap Pipeline**
   - Use **16-bit unsigned integer PNG** (`0–65535`) or **float32 RAW** heightmaps so terrain avoids 8-bit stair-stepping artifacts.
   - Always compute explicit `vertical_scale_m` (`max_elevation_m - min_elevation_m`) and `horizontal_spacing_m` (`world_size_m / (resolution - 1)`) and store them alongside the heightmap metadata JSON.
   - Power-of-two `+1` resolutions (`513×513`, `1025×1025`, `2049×2049`, `4097×4097`) match Godot/UE5 heightfield grids directly.
   - **Natural landform realism**: combine multi-octave Simplex/fBM noise with **hydraulic erosion** (droplet-based sediment transport for valleys/gullies) and **thermal erosion** (talus angle clamping ~`32°–38°` for scree slopes). Never leave raw Perlin bumps.

3. **Real-World GIS & Coordinate Projection**
   - For real geographic regions, project `WGS84 (EPSG:4326)` latitude/longitude into a local metric `UTM` zone using `pyproj.Transformer`, centered at the map origin `(0, 0)` to preserve float32 vertex precision.
   - For maps larger than `10 km × 10 km`, use world-origin rebasing / floating origin or double-precision physics coordinates (Godot 4 `double` build / UE5 Large World Coordinates) to eliminate jitter.

4. **Slope / Altitude / Curvature PBR Splatmaps**
   - Generate RGBA weight/splat maps directly from heightmap derivatives:
     - `slope < 18°`, low altitude → soil / grass / moss
     - `18° <= slope < 35°` → gravel / scree / sparse shrubs
     - `slope >= 35°` → exposed bedrock / stratified cliff (enable triplanar projection to eliminate UV stretching)
     - Concave curvature → sediment accumulation, puddles, damp soil, moss
     - Convex curvature (ridges) → wind-scoured rock, dry edges

5. **Physical Sun, Sky & Exposure**
   - Use physically based atmospheric scattering models:
     - Blender: `ShaderNodeTexSky` (`sky_type = 'NISHITA'`), realistic `sun_elevation`, `sun_rotation`, `altitude`, `air_density`, `dust_density`.
     - Godot 4: `PhysicalSkyMaterial` + `DirectionalLight3D` angled to real solar elevation + `VoxelGI` / `SDFGI` + `Tonemap = AgX` (or `ACES`).
     - UE5: `DirectionalLight` (`Atmosphere Sun Light`), `SkyAtmosphere`, `VolumetricCloud`, `ExponentialHeightFog`, `Lumen` GI/reflections.
     - Three.js: `Sky` atmospheric shader + PMREM environment map + `ACESFilmicToneMapping` + realistic exposure.
   - Never light an entire outdoor world uniformly from ambient fill. Real daylight contrast ratio between sunlit ground (~`80,000–100,000 lux`) and open shade (~`8,000–15,000 lux`) is roughly `6:1` to `10:1`.

6. **Real-Density Foliage & Prop Scattering**
   - Scatter trees, rocks, grass tufts, and clutter using Poisson-disk sampling driven by slope, moisture, altitude, and distance-to-road masks — never uniform random grids.
   - Apply realistic scale variation (`±15–25%`), random yaw (`0–360°`), slight terrain tilt (`0–20%` of surface normal for trees, `80–100%` for rocks/grass), and GPU instancing (`MultiMeshInstance3D` / `InstancedMesh` / UE5 Foliage / PCG).

## Verification Checklist

- [ ] Human mannequin (`1.75 m`) fits cleanly through all doors (`0.90 × 2.10 m`), stairs (`0.175 m` rise / `0.28 m` run), and ceilings (`>= 2.70 m`).
- [ ] Heightmap is 16-bit PNG or float32 RAW with zero 8-bit terracing and documented `metadata.json`.
- [ ] Cliff faces (`>= 35°`) use triplanar mapping or dedicated cliff meshes to prevent vertical UV stretching.
- [ ] Lighting uses calibrated physical sun/sky + realistic shadow contrast and AgX/ACES tone mapping.
- [ ] Static terrain/architecture collisions match rendered geometry closely (prefer heightfield shapes for terrain, simple boxes/hulls for walls).
