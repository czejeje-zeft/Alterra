# Alterra — Unreal Engine 5 Setup

This folder holds the Unreal Engine 5.5+ project manifest ([`Alterra.uproject`](Alterra.uproject)) pre-configured with plugins for Alterra's real-world recreation and hyperrealistic avatar sandbox:

- **Georeference & Real World**: `CesiumForUnreal` (Google Maps Photorealistic 3D Tiles + WGS84 anchor), `SunPosition` (exact lat/lon sun sky).
- **Terrain, Water & Ecosystem**: `Landmass`, `Water` (buoyancy/fishing), `PCG` + `PCGGeometryScriptInterop`.
- **Hyperrealistic Avatar**: `MetaHuman`, `HairStrands` (Groom), `ControlRig`, `IKRig`, `PhysicsControl`.
- **SI Physics & Vehicles**: `ChaosVehiclesPlugin`, `ModelingToolsEditorMode`.

## Opening Locally (GPU Workstation)

1. Install **Unreal Engine 5.5+** and add **Cesium for Unreal** from Fab (if using live Google Earth / Photorealistic 3D Tiles).
2. Double-click `Alterra.uproject` to load all enabled plugins.
3. Mirror `../world/geo_anchor.json` (`origin.latitude`, `origin.longitude`, `origin.elevation_m`) onto your `CesiumGeoreference` and `SunSky` actors.
4. Configure Google Maps Platform Map Tiles API key locally (never commit keys to git).
5. Enable `Lumen`, `Nanite`, `GravityZ = -980.665`, and async physics substepping (`1/120 s`).
