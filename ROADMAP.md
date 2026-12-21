# Alterra — Development Roadmap & World Bible

## Core Creative Rule (Non-Negotiable)

> **`plot land first` (`64,630.31 m²` / `6.463 ha`, Bintang Mas, Rasau Jaya, Kubu Raya, Kalimantan Barat) starts 100% untamed wild West Kalimantan bush & secondary rainforest (*semak², pakis, karamunting, rumput rawa, Meranti, Pulai, Palem Nibung, Mahang, kayu tumbang berlumut*).**
>
> **ZERO pre-built houses, fences, roads, or artificial canals inside the parcel.** Clearing vegetation, digging *parit*/ponds down to the groundwater table, farming, fishing, and constructing buildings are performed **in-game by the player's avatar** under strict 1:1 SI physics (`g = 9.80665 m/s²`, `m = ρV`).

## Milestone Phases

| Phase | Status | Scope & Verified Deliverables |
| --- | --- | --- |
| **Phase 1 — Real-World GIS Survey & Toolchain** | **Done** (`main`) | Environment + plugins (`Terrain3D`, `Sky3D`, `LimboAI`, `GUT`, `BlenderGIS`, `Three.js + Rapier3D`, `UE5` manifest), exact KML anchor (`UTM 49S / EPSG:32749`), Copernicus GLO-30 DEM, Esri z12/z17/z18 imagery, 10 km OSM context (Sungai Kapuas `614.7 m` E, `1,855` waterways, `1,256` roads, `9` settlements). |
| **Phase 2 — Untamed Kalbar Wilderness Foundation** | **In Progress** | Bare-earth diggable DTM (`1,024 × 1,024 m`, peat/alluvial ground + groundwater table `1.10 m` MSL), calibrated PBR bark/foliage/peat textures, **8 botanically authentic Kalbar flora `.glb` assets**, CHM-driven Poisson scatter strictly inside `plot land first`, Cycles CPU eye-level & aerial renders, Godot 4.8 `AlterraDiggableTerrain` + `AlterraWildernessFloraManager` + GUT tests. |
| **Phase 3 — Living Atmosphere, Water & 10 km Horizon** | Planned | Real-time `Sky3D` Bintang Mas equatorial sun/clouds/rain, hydrodynamic water shaders + Archimedes buoyancy, Sungai Kapuas macro horizon & surrounding Rasau Jaya canals outside the plot, ambient rainforest/bird/insect audio. |
| **Phase 4 — Hyperrealistic Avatar & Tool Physics** | Planned | `1.75 m` (`70–85 kg`) human avatar with skin SSS, hair, two-bone foot/hand IK, physical tool swings (machete, axe, shovel), real tree-felling physics, timber log carrying (`m = ρV`), and terrain excavation VFX. |
| **Phase 5 — Flexible Second-Life Activities** | Planned | Modular `AlterraActivityRegistry` gameplay: **Digging & Earthworks** (digging *parit* fills with real groundwater), **Gardening** (soil moisture + equatorial solar irradiance), **Fishing** (catenary line + buoyant bobber + `LimboAI` fish), **Crafting & Building** (structural joints & load checks). |
| **Phase 6 — Tiled Chunk Expansion & Multi-Engine Sync** | Planned | `128 m` streaming chunk expansion toward the `10 km` Sungai Kapuas ecosystem + synchronized Web 3D (`Three.js + Rapier3D`) and Unreal Engine 5 (`CesiumForUnreal + MetaHuman + Lumen/Nanite`) builds. |
