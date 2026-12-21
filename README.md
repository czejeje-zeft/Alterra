# Alterra

A hyperrealistic 3D game project built on **100% real-world SI physics** and **true 1:1 metric proportions** (`1 unit = 1.0 meter`, $g = 9.80665\text{ m/s}^2$, $m = \rho V$).

## Target Multi-Engine Stack

- **Godot 4.8** (Forward+ Vulkan + **Jolt Physics**)
- **Unreal Engine 5** (C++ / Lumen / Nanite / **Chaos Physics**)
- **Web 3D** (Three.js / WebGPU + **Rapier3D** WASM)
- **Blender 4** (headless `bpy` procedural modeling, calibrated Principled BSDF PBR, Cycles CPU QA, glTF 2.0 / FBX / USD export)

## Environment Setup

This repository includes `.agents/environment.json` and `.agents/scripts/install-env.sh` to automatically configure the complete 3D modeling, PBR, mapping, and physics toolchain in compatible remote/Linux environments:

```bash
bash .agents/scripts/install-env.sh
```

See [AGENTS.md](AGENTS.md) and `.agents/skills/` for Alterra's modeling, mapping, physics, and multi-engine pipeline standards.
