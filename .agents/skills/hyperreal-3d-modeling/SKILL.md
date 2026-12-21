---
name: hyperreal-3d-modeling
description: End-to-end Blender 4 headless (bpy) hyperrealistic 3D modeling, UV unwrapping, calibrated PBR Principled BSDF authoring, high-to-low poly map baking, ORM packing, LOD chain generation, glTF/FBX/USD export, and mandatory Cycles CPU studio turntable QA verification. Use when creating, editing, optimizing, baking, or auditing 3D models and PBR materials.
---

# Hyperrealistic 3D Modeling & PBR Pipeline (Blender 4 Headless)

Produce film- and AAA-grade 3D assets strictly in **real-world SI metric scale** (`1 Blender unit = 1.0 meter`, unit scale `1.0`, scene unit system `METRIC`). Every asset must be verified geometrically, mathematically, and visually via Cycles CPU raytraced renders before delivery.

## Core Standards

1. **Real-World Scale & Origin**
   - Always configure `scene.unit_settings.system = 'METRIC'` and `scene.unit_settings.scale_length = 1.0`.
   - Measure every hero prop against real-world dimensions before finalizing (see `real-scale-mapping/references/real-world-dimensions.md`).
   - Apply transforms (`bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)`) before UV unwrapping, baking, or exporting. Scale must be `(1.0, 1.0, 1.0)`.
   - Place the object origin at a logical physical pivot: ground contact center (`Z = 0`) for static props, buildings, trees, and characters; hinge axis for doors/latches; center of mass (`COM`) for rigid-body debris or dynamic simulation pieces when exported separately.

2. **Topology & Shading**
   - Hero assets: clean quad-dominant topology, supporting bevel loops (`Bevel` modifier with `2–3` segments + `Weighted Normal` modifier) so edges catch specular highlights realistically — real-world objects never have infinitely sharp 90° edges.
   - Smooth shading with sharp edges marked by angle (30°–45°) or crease/weighted normals; zero inverted normals (`bpy.ops.mesh.normals_make_consistent(inside=False)`).
   - No zero-area faces, non-manifold stray geometry, or unmerged duplicate vertices (`merge_by_distance` at `1e-5` m).
   - Every object must have at least one non-overlapping UV channel (`UVMap`) in `[0, 1]` space with consistent texel density (target: `10.24 px/cm` for hero props, `5.12 px/cm` for mid-ground architecture, `2.56 px/cm` for distant structures).

3. **Physically Accurate PBR Authoring (Principled BSDF)**
   - Consult [references/pbr-materials-table.md](references/pbr-materials-table.md) for calibrated albedo, roughness, IOR, and metalness ranges.
   - **Metalness is binary**: `0.0` for dielectrics (concrete, wood, plastic, skin, fabric, painted surfaces, stone, water, glass) and `1.0` for bare conductors (steel, iron, aluminum, copper, gold, brass). Intermediate values only exist along painted/oxidized/dusty transition masks.
   - **Albedo / Base Color limits (sRGB)**: never use pure black `#000000` (minimum charcoal ~`0.04` linear / `#323232` sRGB) or pure white `#FFFFFF` (maximum fresh snow ~`0.81` linear / `#E8E8E8` sRGB). Base color must contain zero baked lighting or directional shadows.
   - **Color space rules**:
     - `Base Color` and `Emission` → `sRGB`
     - `Normal`, `Roughness`, `Metallic`, `Ambient Occlusion`, `Displacement`, `ORM` → `Non-Color` (linear)
   - **Micro-surface storytelling**: never ship flat single-value roughness. Layer subtle noise, edge wear, grime in crevices (using `Ambient Occlusion` node or curvature), subtle dust accumulation on upward-facing normals (`Normal.Z`), and micro-normal detail.

4. **High-to-Low Poly Baking & Channel Packing**
   - Bake textures cleanly in Cycles (`bpy.context.scene.render.engine = 'CYCLES'`, `device = 'CPU'`) with cage/ray distance matched to geometry thickness and `margin = 8–16 px` (`margin_type = 'EXTEND'`).
   - Required PBR texture set (power-of-two resolutions: `1024`, `2048`, or `4096`):
     - `T_<Asset>_Albedo.png` (sRGB, 8-bit)
     - `T_<Asset>_Normal_GL.png` (Non-Color, 16-bit source -> 8/16-bit PNG, OpenGL `+Y` up for Blender/Godot/Three.js)
     - `T_<Asset>_Normal_DX.png` (Green channel inverted `-Y` for Unreal Engine 5)
     - `T_<Asset>_ORM.png` (Non-Color, **R = Ambient Occlusion**, **G = Roughness**, **B = Metallic**)
     - Optional: `T_<Asset>_Height.png` (16-bit grayscale), `T_<Asset>_Emissive.png` (sRGB)

5. **LOD Chain Generation**
   - Generate deterministic LODs when shipping hero/mid-ground meshes:
     - `LOD0`: 100% triangles (hero close-up)
     - `LOD1`: ~50% triangles (planar/collapse decimate preserving UVs & silhouette)
     - `LOD2`: ~25% triangles
     - `LOD3`: ~10–12% triangles (distant / silhouette)

6. **Export Matrix**
   - **Godot 4 & Web 3D (Three.js)**: glTF 2.0 binary (`.glb`) with `export_yup=True`, `export_apply=True`, `export_normals=True`, `export_tangents=True`, `export_texcoords=True`, `export_materials='EXPORT'`. Optimize web delivery with `gltf-transform optimize` / `inspect`.
   - **Unreal Engine 5**: FBX (`.fbx`) or USD (`.usd`/`.usda`), smoothing groups enabled (`mesh_smooth_type='FACE'`), tangent space exported, paired with DirectX `-Y` normal map and `ORM` texture. (See `multi-engine-game-pipeline` for exact axis/scale conversions.)

## Mandatory Visual & Technical QA Workflow

Every modeled asset must pass **all three** checks before completion:

1. **Automated Geometry & Scale QA**: run the bundled [scripts/studio_qa.py](scripts/studio_qa.py) via Blender headless:
   ```bash
   blender --background --python <skill-dir>/scripts/studio_qa.py -- \
     --input path/to/asset.glb \
     --output path/to/asset_qa_render.png \
     --samples 32 --res 640x480
   ```
   Verify the JSON metrics output reports expected bounding box meters, scale `(1,1,1)`, non-empty UVs, and valid normals.
2. **External glTF & Mesh Validation**:
   ```bash
   gltf-transform inspect path/to/asset.glb
   /home/antigravity/.venvs/gamedev/bin/python -c "import trimesh; s=trimesh.load('path/to/asset.glb'); print(s.bounds, s.extents)"
   ```
3. **Visual Inspection**: inspect the Cycles CPU render image (`view_file`) to confirm realistic silhouette, beveled specular highlights, calibrated material response (metals vs dielectrics), zero UV stretching, and zero dark/inverted normal artifacts.

## Blender 4 Headless Compatibility Notes

- Ubuntu 24.04 ships Blender `4.0.x`: in `Principled BSDF`, use `'Specular IOR Level'` (not `'Specular'`), `'Coat Weight'` (not `'Clearcoat'`), `'Sheen Weight'` (not `'Sheen'`), `'Transmission Weight'` (not `'Transmission'`), and `'Subsurface Weight'` (not `'Subsurface'`).
- Always set `scene.cycles.use_denoising = False` on Ubuntu 24.04 Blender builds (which are compiled without OpenImageDenoiser); compensate by raising Cycles samples slightly (e.g., `48–96` for final QA renders).
- Ensure `blender` uses the system Python path (our `~/.local/bin/blender` wrapper enforces `PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin` to avoid `pyenv` `_ctypes` mismatch during glTF 2.0 export).
- Use `scene.view_settings.view_transform = 'AgX'` (fallback `'Filmic'`) and `look = 'None'` or `'AgX - Medium High Contrast'` for accurate photoreal highlight roll-off.
