---
name: real-world-gis-sandbox
description: End-to-end architecture for recreating real-world locations (starting from a 6,500 m² parcel anchored to Google Earth WGS84 coordinates) with future-sight tiled chunk expansion, real solar/weather synchronization, hyperrealistic human avatar setup, and an extensible second-life physical activity sandbox (crafting, gardening, fishing, and more). Use when configuring coordinates, ingesting GIS/DEM/OSM/3D Tiles data, building real-scale parcels, or implementing avatar/sandbox activities.
---

# Real-World GIS Recreation & Second-Life Sandbox (`Alterra`)

Recreate real places on Earth at **1:1 metric precision** (`1 unit = 1.0 m`) starting from a **6,500 m²** parcel (~`80.62 m × 80.62 m` equivalent footprint) while keeping the coordinate system, terrain streaming, and activity framework architected to expand seamlessly to **multiple km²** in the future.

## 1. Geographic Anchor & Future-Sight Expansion

- Single source of truth: [`world/geo_anchor.json`](../../../world/geo_anchor.json).
- Record exact **Google Earth** `latitude`, `longitude`, `elevation_m`, `timezone`, and optional `parcel_polygon_wgs84` (list of `[lon, lat]` WGS84 vertices from a KML/GeoJSON export).
- Convert `WGS84 (EPSG:4326)` → local metric tangent / centered UTM (`auto_utm_centered`) so the parcel center sits near `(0, 0, 0)` with full float32 vertex precision.
- Use a fixed **`128.0 m` streaming chunk grid** (`AlterraGeoAnchor.local_to_chunk`) and origin rebasing threshold (`2,048.0 m`) from day one so expanding from `6,500 m²` to a neighborhood, city, or region never breaks coordinates or physics stability.
- Always store terrain heightmaps in **32-bit float** (or 16-bit PNG with documented `vertical_scale_m`).

## 2. Real-World Data Ingestion Plugins

| Layer | Godot 4.8 | Unreal Engine 5 | Web 3D | Blender / Python |
| --- | --- | --- | --- | --- |
| **Google Earth / Photoreal 3D Tiles** | Reference mesh baked/imported via `.glb` | `CesiumForUnreal` + Google Map Tiles API | `3d-tiles-renderer` | Reference basemap via `BlenderGIS` |
| **DEM Elevation & Terrain** | `Terrain3D` v1.1 (regions + ocean) | `Landmass` + Landscape | `three-mesh-bvh` + heightfield | `rasterio` + `BlenderGIS` |
| **Vectors (Roads, Buildings, Water)** | Imported 1:1 `.glb` + `Terrain3D` masks | `PCG` splines & meshes | GeoJSON → extruded meshes | `osmnx` + `overpy` + `shapely` |
| **Real Sun / Sky / Ephemeris** | `Sky3D` v2.1 (lat/lon/date/time) | `SunPosition` + `SkyAtmosphere` | `suncalc` + Sky shader | `astral` + `pysolar` |
| **Water / Buoyancy** | `Terrain3D` ocean + custom Archimedes | `Water` plugin | Gerstner shader + Rapier3D buoyancy | Fluid density constants (`998.2` / `1,025 kg/m³`) |
| **AI (Fish, Wildlife, NPCs)** | `LimboAI` v1.9 (Behavior Trees) | Behavior Trees / Mass / ControlRig | State/behavior modules | — |
| **Tests** | `GUT` v9.7 headless unit tests | Automation Tests | Node ESM + Rapier checks | `pytest` / `trimesh` |

> **Security**: Never commit Google Maps Platform API keys or Cesium Ion tokens. Load them from local environment variables or untracked local config files.

## 3. Hyperrealistic Second-Life Avatar Standards

- **True human proportions**: `1.75 m` height (configurable per user), `eye height = 1.62 m`, `mass = 70–85 kg` derived from body volume × `985 kg/m³` average human density, standing capsule collider `r = 0.30 m, h = 1.75 m`.
- **Visual fidelity**:
  - **UE5**: `MetaHuman` + `HairStrands` (Groom) + `ControlRig` / `IKRig` (full-body & hand IK for holding tools/fishing rods) + `PhysicsControl`.
  - **Godot 4 / Web 3D**: PBR skin with subsurface scattering (`SSS`), layered anisotropic hair cards/strands, eye refraction, cloth physics, and two-bone foot/hand IK matched to real terrain slope.

## 4. Extensible Activity Architecture (`AlterraActivityRegistry`)

Design every life activity as a **modular physical simulation contract** registered in `AlterraActivityRegistry` (never hard-coded spaghetti) so new activities plug in cleanly:

1. **Crafting & Building (`crafting`)**
   - Snap/joint assemblies respecting **real mass (`m = ρV`)**, center of mass, friction, and load/support checks (wood `500–750 kg/m³`, brick `1,920 kg/m³`, concrete `2,400 kg/m³`, steel `7,850 kg/m³`).
2. **Gardening & Cultivation (`gardening`)**
   - Coupled directly to `Sky3D` / `suncalc` **solar irradiance** (computed from real latitude, day-of-year, and local time), soil moisture balance (evaporation vs rain/watering volume in liters), soil pH/nutrients, and real plant growth stages.
3. **Fishing (`fishing`)**
   - Real rod flex + **catenary line tension**, buoyant bobber (`F_b = ρ_water · V_submerged · g`), hydrodynamic drag, and fish AI driven by `LimboAI` Behavior Trees reacting to time-of-day, water depth, bait, and lure motion.
4. **Future Activities** (cooking thermodynamics, foraging, woodworking, vehicles, diving, carpentry, etc.)
   - Register via `AlterraActivityRegistry.register_activity(id, spec)` declaring required tools, surface/fluid tags, and physical simulation mode.

## 5. Verification Workflow

After editing coordinates, plugins, or core scripts:
1. Run `bash tools/install_plugins.sh` to verify plugin installation.
2. Run Godot headless unit tests:
   ```bash
   godot4 --headless --path godot -s res://addons/gut/gut_cmdln.gd -gdir=res://tests -gexit
   ```
3. Run Web 3D plugin verification:
   ```bash
   npm --prefix web run verify:plugins
   ```
4. Verify Python GIS/solar calculations in `~/.venvs/gamedev/bin/python`.
