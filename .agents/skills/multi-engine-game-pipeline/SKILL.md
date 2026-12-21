---
name: multi-engine-game-pipeline
description: Unified multi-engine production architecture for Alterra spanning Godot 4 (Forward+ Vulkan + Jolt Physics), Unreal Engine 5 (C++ / Lumen / Nanite / Chaos Physics), and Web 3D (Three.js / WebGPU + Rapier3D). Covers coordinate-system/unit/normal-map conversion matrix, ORM packing, headless Godot 4 verification, UE5 C++ conventions, and Web 3D glTF optimization. Use when integrating assets, setting up engine projects, converting formats, or running cross-engine builds and tests.
---

# Multi-Engine Game Pipeline (Godot 4 + UE5 + Web 3D)

Alterra shares **one single source of truth** for 3D assets (Blender 4 `.blend` + `.glb`/textures) and physical constants (SI units JSON/tables), cleanly exported to three target engines with zero scale or shading mismatch.

## Coordinate System, Unit & Normal Map Matrix

| Engine / Tool | Up Axis | Forward Axis | Handedness | Unit Scale | Normal Map | Physics Engine |
| --- | --- | --- | --- | --- | --- | --- |
| **Blender 4** (authoring) | `+Z` | `-Y` (`+Y` back) | Right-handed | `1 unit = 1 m` | OpenGL (`+Y` up) | Cycles / Rigid Body |
| **Godot 4.8** | `+Y` | `-Z` | Right-handed | `1 unit = 1 m` | OpenGL (`+Y` up) | **Jolt Physics** |
| **Unreal Engine 5** | `+Z` | `+X` | Left-handed | `1 unit = 1 cm` (`×100`) | DirectX (`-Y` down) | **Chaos Physics** |
| **Web 3D (Three.js)** | `+Y` | `-Z` | Right-handed | `1 unit = 1 m` | OpenGL (`+Y` up) | **Rapier3D** (WASM) |

### Conversion Checklist

- **Blender → Godot 4 / Three.js**: export `.glb` with `export_yup=True`, `export_apply=True`, `export_normals=True`, `export_tangents=True`. Keep OpenGL `+Y` normals as-is.
- **Blender → Unreal Engine 5**: export `.fbx` (or `.usd`) with scale `1.0` (UE5 converts meters → centimeters automatically on import; verify asset bounds in cm = `100 × m`). Invert green channel of normal map (`G' = 255 - G`) or enable **Flip Green Channel** in UE5 Texture Editor.
- **ORM Packed Texture**: `R = Ambient Occlusion`, `G = Roughness`, `B = Metallic`, Color Space = **Non-Color / Linear** (`sRGB = false`).

## Engine 1: Godot 4.8 (Forward+ Vulkan + Jolt Physics)

- **Mandatory `project.godot` settings**:
  ```ini
  [physics]
  common/physics_ticks_per_second=120
  common/physics_interpolation=true
  3d/physics_engine="Jolt Physics"
  3d/default_gravity=9.80665
  3d/default_linear_damp=0.0
  3d/default_angular_damp=0.0

  [rendering]
  renderer/rendering_method="forward_plus"
  textures/vram_compression/import_s3tc_bptc=true
  ```
- **Headless physics / logic tests** (runs fast in cloud VM with zero GPU):
  ```bash
  godot4 --headless --path path/to/godot_project
  ```
- **Software Vulkan visual verification** (using Mesa `lavapipe`):
  ```bash
  xvfb-run -a godot4 --rendering-driver vulkan --path path/to/godot_project --quit-after 30
  ```
- **Rendering quality**: `WorldEnvironment` with `PhysicalSkyMaterial`, `SDFGI` (or baked `LightmapGI`), `SSR`, `SSAO`, `SSIL`, `Glow`, and `AgX` / `ACES` tonemapping.

## Engine 2: Unreal Engine 5 (C++ / Lumen / Nanite / Chaos)

- **Environment note**: cloud Linux VM is CPU-only without Unreal Editor installed; author clean UE5 C++ source (`Source/<Module>/`), `.uproject`, `.Build.cs`, physics data tables, Blender `.fbx`/`.usd` assets, and DirectX `-Y` PBR textures here, ready to open/compile on a local GPU workstation.
- **C++ Standards**:
  - Prefix classes correctly (`AActor`, `UActorComponent`, `USceneComponent`, `UObject`, `FStruct`, `EVerb`).
  - Use `UCLASS()`, `UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Physics")`, `UFUNCTION()`, and forward declarations in headers.
  - Keep physics math in SI helper functions (`SI_To_UU(m) = m * 100.0`, `UU_To_SI(uu) = uu * 0.01`, `GravityZ = -980.665f`).
  - Enable `Chaos` physical materials (`UPhysicalMaterial`), async physics tick (`1/120 s`), `Lumen` Dynamic Global Illumination & Reflections, and `Nanite` virtualized geometry for high-poly static meshes.

## Engine 3: Web 3D (Three.js / WebGPU + Rapier3D)

- **Stack**: Vite + TypeScript + `three` + `@dimforge/rapier3d-compat` (optionally `three/webgpu` when WebGPU is available, automatic WebGL2 fallback).
- **Rendering Realism**:
  - `renderer.toneMapping = THREE.ACESFilmicToneMapping` (or `AgXToneMapping`), `renderer.toneMappingExposure = 1.0`.
  - `renderer.shadowMap.enabled = true`, `THREE.PCFSoftShadowMap`, cascaded/tight shadow camera frustum.
  - `PMREMGenerator` generating IBL reflections from equirectangular HDRI or procedural atmospheric sky shader.
  - Use `MeshPhysicalMaterial` for glass (`transmission`, `ior: 1.52`, `thickness`), clearcoat paint (`clearcoat: 1.0`, `clearcoatRoughness: 0.05`), and water.
- **Asset Optimization for Web**:
  ```bash
  gltf-transform inspect model.glb
  gltf-transform optimize model.glb model_opt.glb --texture-compress webp --compress meshopt
  ```
- **Deterministic Physics Loop**:
  ```ts
  const FIXED_DT = 1 / 120;
  world.timestep = FIXED_DT;
  let accumulator = 0;
  // inside requestAnimationFrame:
  accumulator += Math.min(frameDt, 0.05);
  while (accumulator >= FIXED_DT) {
    world.step();
    accumulator -= FIXED_DT;
  }
  ```

## Shared Asset Directory Layout

```text
Alterra/
├── assets/
│   ├── source/          # Blender .blend files & raw high-poly sculpts
│   ├── exports/
│   │   ├── glb/         # Godot 4 + Three.js (Y-up m, OpenGL +Y normal)
│   │   ├── ue5/         # UE5 FBX/USD (cm, DirectX -Y normal)
│   │   └── terrain/     # 16-bit PNG / float32 RAW heightmaps + metadata.json
│   └── textures/        # Calibrated PBR maps (Albedo sRGB, Normal GL/DX, ORM)
├── godot/               # Godot 4.8 project (Forward+ Vulkan + Jolt)
├── unreal/              # UE5 C++ source, Config, Content specs
├── web/                 # Vite + TypeScript + Three.js + Rapier3D
└── tools/               # Python/Blender procedural modeling, baking, QA scripts
```
