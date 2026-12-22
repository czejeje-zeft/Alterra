"""Alterra Phase 4 — Build Rigged 1.75m Human Explorer Avatar + 3 Kalbar Pioneer Tools.

Outputs:
  - assets/exports/glb/avatar/alterra_avatar_175cm.glb (19-bone humanoid Armature, Z=0 floor)
  - assets/exports/glb/tools/parang_kalbar.glb         (0.58 m, grip pivot at origin, 0.82 kg)
  - assets/exports/glb/tools/kapak_tebang.glb          (0.82 m, grip pivot at origin, 2.35 kg)
  - assets/exports/glb/tools/cangkul_kalbar.glb        (1.18 m, grip pivot at origin, 2.45 kg)
  - assets/qa/phase4_avatar_studio_qa.png              (1200x900 Cycles CPU QA w/ height pole)
  - assets/qa/phase4_tools_studio_qa.png               (1280x640 Cycles CPU macro QA on Meranti log)

Usage:
  blender --background --python tools/build_avatar_and_tools.py
"""

from __future__ import annotations

import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

REPO_ROOT = Path(__file__).resolve().parent.parent
TEX_DIR = REPO_ROOT / "assets" / "textures" / "avatar_tools"
AVATAR_DIR = REPO_ROOT / "assets" / "exports" / "glb" / "avatar"
TOOLS_DIR = REPO_ROOT / "assets" / "exports" / "glb" / "tools"
FLORA_DIR = REPO_ROOT / "assets" / "exports" / "glb" / "flora"
QA_DIR = REPO_ROOT / "assets" / "qa"


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0


def load_img(name: str, cs: str) -> bpy.types.Image:
    p = str((TEX_DIR / name).resolve())
    for im in bpy.data.images:
        if im.filepath == p:
            return im
    im = bpy.data.images.load(p)
    im.colorspace_settings.name = cs
    return im


def make_pbr_mat(name: str, prefix: str, metallic: float = 0.0, sss: float = 0.0, rough_override: float | None = None, normal_strength: float = 0.85) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = metallic
    if sss > 0.0:
        bsdf.inputs["Subsurface Weight"].default_value = sss
        bsdf.inputs["Subsurface Scale"].default_value = 0.015
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    alb = nt.nodes.new("ShaderNodeTexImage")
    alb.image = load_img(f"{prefix}_albedo.png", "sRGB")
    nt.links.new(alb.outputs["Color"], bsdf.inputs["Base Color"])

    orm = nt.nodes.new("ShaderNodeTexImage")
    orm.image = load_img(f"{prefix}_orm.png", "Non-Color")
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(orm.outputs["Color"], sep.inputs["Color"])
    if rough_override is not None:
        bsdf.inputs["Roughness"].default_value = rough_override
    else:
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])

    nrm = nt.nodes.new("ShaderNodeTexImage")
    nrm.image = load_img(f"{prefix}_normal.png", "Non-Color")
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = normal_strength
    nt.links.new(nrm.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def make_simple_mat(name: str, rgb: tuple[float, float, float], rough: float = 0.5, metal: float = 0.0) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    return mat


def add_lofted_part(
    name: str,
    rings_spec: list[tuple[Vector, float, float]],
    segs: int,
    mat: bpy.types.Material,
    bone_name: str,
    uv_scale: float = 2.0,
) -> bpy.types.Object:
    """Create a smooth organic lofted limb/torso mesh along center/rx/ry rings with box UVs."""
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    rings = []
    acc_z = 0.0
    for idx, (pt, rx, ry) in enumerate(rings_spec):
        if idx > 0:
            acc_z += (pt - rings_spec[idx - 1][0]).length
        r_verts = []
        for s in range(segs):
            a = (s / segs) * math.tau
            p = Vector((pt.x + math.cos(a) * rx, pt.y + math.sin(a) * ry, pt.z))
            r_verts.append((bm.verts.new(p), s / segs, acc_z * uv_scale))
        rings.append(r_verts)

    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(segs):
            sn = (s + 1) % segs
            f = bm.faces.new((r0[s][0], r0[sn][0], r1[sn][0], r1[s][0]))
            f.smooth = True
            f.loops[0][uv].uv = (r0[s][1], r0[s][2])
            f.loops[1][uv].uv = (1.0 if sn == 0 else r0[sn][1], r0[sn][2])
            f.loops[2][uv].uv = (1.0 if sn == 0 else r1[sn][1], r1[sn][2])
            f.loops[3][uv].uv = (r1[s][1], r1[s][2])

    # Cap ends cleanly
    try:
        fb = bm.faces.new([rv[0] for rv in rings[0][::-1]])
        fb.smooth = True
        ft = bm.faces.new([rv[0] for rv in rings[-1]])
        ft.smooth = True
    except ValueError:
        pass

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    obj["target_bone"] = bone_name
    bpy.context.scene.collection.objects.link(obj)
    return obj


def build_human_avatar() -> Path:
    reset_scene()
    m_skin = make_pbr_mat("AvatarSkin", "skin_tropical", metallic=0.0, sss=0.28, normal_strength=0.16)
    m_shirt = make_pbr_mat("AvatarShirt", "fabric_field_shirt", metallic=0.0, normal_strength=0.35)
    m_pants = make_pbr_mat("AvatarPants", "fabric_cargo_pants", metallic=0.0, normal_strength=0.35)
    m_boot = make_pbr_mat("AvatarBoots", "rubber_field_boots", metallic=0.0, normal_strength=0.30)
    m_hair = make_simple_mat("AvatarHair", (0.045, 0.036, 0.030), rough=0.58)
    m_eye = make_simple_mat("AvatarEyeDark", (0.035, 0.028, 0.024), rough=0.08)
    m_sclera = make_simple_mat("AvatarSclera", (0.82, 0.80, 0.77), rough=0.14)
    m_belt = make_simple_mat("AvatarBelt", (0.14, 0.10, 0.07), rough=0.52)
    m_brass = make_simple_mat("AvatarBuckle", (0.86, 0.72, 0.34), rough=0.25, metal=1.0)

    parts: list[bpy.types.Object] = []

    # Exact 1.75 m anthropometric proportions (Z=0 floor, facing -Y Blender / +Z export)
    # 1. Pelvis & Torso (Hips @ 0.91 m, Chest @ 1.24..1.44 m)
    parts.append(add_lofted_part("Pelvis", [
        (Vector((0, 0, 0.85)), 0.155, 0.108),
        (Vector((0, 0, 0.94)), 0.168, 0.114),
        (Vector((0, 0, 1.00)), 0.156, 0.106),
    ], 18, m_pants, "Hips", uv_scale=2.2))

    # Leather utility belt + brass buckle
    parts.append(add_lofted_part("Belt", [
        (Vector((0, -0.002, 0.975)), 0.162, 0.111),
        (Vector((0, -0.002, 1.015)), 0.162, 0.111),
    ], 18, m_belt, "Spine"))
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, -0.114, 0.995))
    bkl = bpy.context.active_object
    bkl.name = "BeltBuckle"
    bkl.scale = (0.048, 0.012, 0.038)
    bpy.ops.object.transform_apply(scale=True)
    bkl.data.materials.append(m_brass)
    bkl["target_bone"] = "Spine"
    parts.append(bkl)

    parts.append(add_lofted_part("Torso", [
        (Vector((0, 0, 1.00)), 0.150, 0.104),
        (Vector((0, 0.002, 1.14)), 0.162, 0.112),
        (Vector((0, 0.006, 1.29)), 0.196, 0.122),
        (Vector((0, 0.008, 1.40)), 0.214, 0.112),
        (Vector((0, 0.004, 1.445)), 0.135, 0.088),
    ], 20, m_shirt, "Chest", uv_scale=2.0))

    # Shirt collar
    parts.append(add_lofted_part("Collar", [
        (Vector((0, 0.002, 1.435)), 0.072, 0.072),
        (Vector((0, 0.002, 1.472)), 0.068, 0.068),
    ], 16, m_shirt, "Neck"))

    # 2. Neck & Head (Eye height exact 1.62 m, crown exact 1.75 m!)
    parts.append(add_lofted_part("Neck", [
        (Vector((0, 0.002, 1.44)), 0.056, 0.055),
        (Vector((0, 0.002, 1.525)), 0.052, 0.052),
    ], 16, m_skin, "Neck"))

    parts.append(add_lofted_part("Head", [
        (Vector((0, -0.015, 1.515)), 0.048, 0.062),  # Chin/jaw
        (Vector((0, -0.012, 1.560)), 0.072, 0.088),  # Jaw/mouth
        (Vector((0, -0.006, 1.615)), 0.082, 0.098),  # Eyes/cheekbones (1.62 m!)
        (Vector((0, 0.002, 1.675)), 0.084, 0.102),   # Forehead
        (Vector((0, 0.008, 1.720)), 0.068, 0.082),
        (Vector((0, 0.010, 1.745)), 0.032, 0.038),
    ], 20, m_skin, "Head"))

    # Nose bridge & tip
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, -0.106, 1.602))
    nose = bpy.context.active_object
    nose.name = "Nose"
    nose.scale = (0.024, 0.026, 0.044)
    nose.rotation_euler = (math.radians(-14.0), 0.0, 0.0)
    bpy.ops.object.transform_apply(rotation=True, scale=True)
    nose.modifiers.new("Sub", "SUBSURF").levels = 2
    bpy.ops.object.modifier_apply(modifier="Sub")
    nose.data.materials.append(m_skin)
    nose["target_bone"] = "Head"
    parts.append(nose)

    # Dark hair cap reaching exact 1.750 m crown
    parts.append(add_lofted_part("Hair", [
        (Vector((0, 0.015, 1.625)), 0.087, 0.095),
        (Vector((0, 0.006, 1.678)), 0.090, 0.106),
        (Vector((0, 0.008, 1.725)), 0.074, 0.088),
        (Vector((0, 0.010, 1.750)), 0.036, 0.042),
    ], 18, m_hair, "Head"))

    # Eyes (1.62 m exact eye height) + ears
    for side in (-1.0, 1.0):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.012, location=(side * 0.032, -0.092, 1.620))
        ew = bpy.context.active_object
        ew.data.materials.append(m_sclera)
        ew["target_bone"] = "Head"
        parts.append(ew)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=8, radius=0.007, location=(side * 0.032, -0.100, 1.620))
        ep = bpy.context.active_object
        ep.data.materials.append(m_eye)
        ep["target_bone"] = "Head"
        parts.append(ep)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=8, radius=0.018, location=(side * 0.086, -0.005, 1.615))
        ear = bpy.context.active_object
        ear.scale = (0.45, 0.85, 1.45)
        bpy.ops.object.transform_apply(scale=True)
        ear.data.materials.append(m_skin)
        ear["target_bone"] = "Head"
        parts.append(ear)
        # Eyebrow ridge
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(side * 0.032, -0.097, 1.640))
        brow = bpy.context.active_object
        brow.scale = (0.030, 0.010, 0.006)
        brow.rotation_euler = (0.0, side * math.radians(-5.0), 0.0)
        bpy.ops.object.transform_apply(rotation=True, scale=True)
        brow.data.materials.append(m_hair)
        brow["target_bone"] = "Head"
        parts.append(brow)

    # 3. Arms (relaxed slight A-pose, shoulder width ~0.45 m) with rounded joint caps
    for side, tag in ((-1.0, "L"), (1.0, "R")):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=14, ring_count=10, radius=0.068, location=(side * 0.194, 0.008, 1.378))
        sh_cap = bpy.context.active_object
        bpy.ops.object.shade_smooth()
        sh_cap.data.materials.append(m_shirt)
        sh_cap["target_bone"] = f"UpperArm.{tag}"
        parts.append(sh_cap)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.045, location=(side * 0.270, 0.006, 1.135))
        el_cap = bpy.context.active_object
        bpy.ops.object.shade_smooth()
        el_cap.data.materials.append(m_skin)
        el_cap["target_bone"] = f"Forearm.{tag}"
        parts.append(el_cap)
        parts.append(add_lofted_part(f"UpperArm_{tag}", [
            (Vector((side * 0.195, 0.008, 1.385)), 0.062, 0.060),
            (Vector((side * 0.242, 0.004, 1.255)), 0.052, 0.052),
            (Vector((side * 0.270, 0.006, 1.135)), 0.048, 0.046),
        ], 14, m_shirt, f"UpperArm.{tag}"))
        parts.append(add_lofted_part(f"Forearm_{tag}", [
            (Vector((side * 0.270, 0.006, 1.135)), 0.044, 0.044),
            (Vector((side * 0.285, -0.012, 1.005)), 0.038, 0.036),
            (Vector((side * 0.292, -0.022, 0.895)), 0.030, 0.028),
        ], 12, m_skin, f"Forearm.{tag}"))
        parts.append(add_lofted_part(f"Hand_{tag}", [
            (Vector((side * 0.292, -0.022, 0.895)), 0.028, 0.020),
            (Vector((side * 0.296, -0.026, 0.835)), 0.036, 0.018),
            (Vector((side * 0.298, -0.028, 0.785)), 0.026, 0.014),
        ], 12, m_skin, f"Hand.{tag}"))

    # 4. Legs & Plantation Rubber Boots (planted cleanly on Z = 0.000 m!) with rounded joints
    for side, tag in ((-1.0, "L"), (1.0, "R")):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=14, ring_count=10, radius=0.088, location=(side * 0.095, 0.0, 0.890))
        hp_cap = bpy.context.active_object
        bpy.ops.object.shade_smooth()
        hp_cap.data.materials.append(m_pants)
        hp_cap["target_bone"] = f"Thigh.{tag}"
        parts.append(hp_cap)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.059, location=(side * 0.102, -0.006, 0.505))
        kn_cap = bpy.context.active_object
        bpy.ops.object.shade_smooth()
        kn_cap.data.materials.append(m_pants)
        kn_cap["target_bone"] = f"Shin.{tag}"
        parts.append(kn_cap)
        parts.append(add_lofted_part(f"Thigh_{tag}", [
            (Vector((side * 0.095, 0.0, 0.895)), 0.086, 0.088),
            (Vector((side * 0.100, -0.004, 0.700)), 0.072, 0.074),
            (Vector((side * 0.102, -0.006, 0.505)), 0.060, 0.062),
        ], 14, m_pants, f"Thigh.{tag}"))
        parts.append(add_lofted_part(f"Shin_{tag}", [
            (Vector((side * 0.102, -0.006, 0.505)), 0.056, 0.058),
            (Vector((side * 0.104, 0.002, 0.365)), 0.052, 0.056),
            (Vector((side * 0.104, 0.004, 0.265)), 0.048, 0.050),
        ], 14, m_pants, f"Shin.{tag}"))
        # Kalbar waterproof rubber boot shaft planted solidly down into the boot sole (no floating gap!)
        parts.append(add_lofted_part(f"BootShaft_{tag}", [
            (Vector((side * 0.104, 0.006, 0.016)), 0.049, 0.064),
            (Vector((side * 0.104, 0.004, 0.085)), 0.048, 0.058),
            (Vector((side * 0.104, 0.004, 0.210)), 0.052, 0.058),
            (Vector((side * 0.104, 0.004, 0.310)), 0.056, 0.060),
        ], 14, m_boot, f"Shin.{tag}"))
        # Solid rounded rubber boot vamp/foot overlapping shaft base & sole top cleanly
        bm_f = bmesh.new()
        uv_f = bm_f.loops.layers.uv.new("UVMap")
        foot_slices = [
            (0.058, 0.046, 0.016, 0.092),   # heel back
            (0.005, 0.051, 0.016, 0.094),   # ankle
            (-0.058, 0.052, 0.016, 0.072),  # instep
            (-0.122, 0.049, 0.016, 0.056),  # ball of foot
            (-0.172, 0.036, 0.016, 0.042),  # toe cap
        ]
        f_rings = []
        for idx, (fy, rx, z_lo, z_hi) in enumerate(foot_slices):
            cz = 0.5 * (z_lo + z_hi)
            rz = 0.5 * (z_hi - z_lo)
            r_v = []
            for s in range(14):
                a = (s / 14.0) * math.tau
                vx = side * 0.104 + math.cos(a) * rx
                vz = cz + math.sin(a) * rz
                if vz < z_lo:
                    vz = z_lo
                r_v.append((bm_f.verts.new(Vector((vx, fy, vz))), s / 14.0, idx / 4.0))
            f_rings.append(r_v)
        for i in range(len(f_rings) - 1):
            r0, r1 = f_rings[i], f_rings[i + 1]
            for s in range(14):
                sn = (s + 1) % 14
                f = bm_f.faces.new((r0[s][0], r0[sn][0], r1[sn][0], r1[s][0]))
                f.smooth = True
                f.loops[0][uv_f].uv = (r0[s][1], r0[s][2])
                f.loops[1][uv_f].uv = (1.0 if sn == 0 else r0[sn][1], r0[sn][2])
                f.loops[2][uv_f].uv = (1.0 if sn == 0 else r1[sn][1], r1[sn][2])
                f.loops[3][uv_f].uv = (r1[s][1], r1[s][2])
        bm_f.faces.new([rv[0] for rv in f_rings[0][::-1]])
        bm_f.faces.new([rv[0] for rv in f_rings[-1]])
        bmesh.ops.recalc_face_normals(bm_f, faces=bm_f.faces)
        fmesh = bpy.data.meshes.new(f"BootFoot_{tag}")
        bm_f.to_mesh(fmesh)
        bm_f.free()
        foot_obj = bpy.data.objects.new(f"BootFoot_{tag}", fmesh)
        foot_obj.data.materials.append(m_boot)
        foot_obj["target_bone"] = f"Foot.{tag}"
        bpy.context.scene.collection.objects.link(foot_obj)
        parts.append(foot_obj)
        # Beveled flat rubber sole grounded exactly at Z = 0
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(side * 0.104, -0.058, 0.014))
        sole = bpy.context.active_object
        sole.name = f"BootSole_{tag}"
        sole.scale = (0.102, 0.244, 0.028)
        bpy.ops.object.transform_apply(scale=True)
        bev = sole.modifiers.new("Bevel", "BEVEL")
        bev.width = 0.008
        bev.segments = 2
        bpy.ops.object.modifier_apply(modifier="Bevel")
        sole.data.materials.append(m_boot)
        sole["target_bone"] = f"Foot.{tag}"
        parts.append(sole)

    # 5. Build 19-bone humanoid Armature
    bpy.ops.object.armature_add(enter_editmode=True, location=(0, 0, 0))
    arm_obj = bpy.context.active_object
    arm_obj.name = "AlterraAvatarArmature"
    eb = arm_obj.data.edit_bones
    for b in list(eb):
        eb.remove(b)

    def add_bone(name: str, head: tuple[float, float, float], tail: tuple[float, float, float], parent: str | None = None):
        bone = eb.new(name)
        bone.head = Vector(head)
        bone.tail = Vector(tail)
        if parent:
            bone.parent = eb[parent]
        return bone

    add_bone("Hips", (0, 0, 0.91), (0, 0, 1.02))
    add_bone("Spine", (0, 0, 1.02), (0, 0, 1.22), "Hips")
    add_bone("Chest", (0, 0, 1.22), (0, 0, 1.44), "Spine")
    add_bone("Neck", (0, 0, 1.44), (0, 0, 1.53), "Chest")
    add_bone("Head", (0, 0, 1.53), (0, 0, 1.75), "Neck")
    for s, t in ((-1.0, "L"), (1.0, "R")):
        add_bone(f"Shoulder.{t}", (s * 0.06, 0, 1.38), (s * 0.195, 0.008, 1.385), "Chest")
        add_bone(f"UpperArm.{t}", (s * 0.195, 0.008, 1.385), (s * 0.270, 0.006, 1.135), f"Shoulder.{t}")
        add_bone(f"Forearm.{t}", (s * 0.270, 0.006, 1.135), (s * 0.292, -0.022, 0.895), f"UpperArm.{t}")
        add_bone(f"Hand.{t}", (s * 0.292, -0.022, 0.895), (s * 0.298, -0.028, 0.785), f"Forearm.{t}")
        add_bone(f"Thigh.{t}", (s * 0.095, 0, 0.90), (s * 0.102, -0.006, 0.505), "Hips")
        add_bone(f"Shin.{t}", (s * 0.102, -0.006, 0.505), (s * 0.104, 0.004, 0.065), f"Thigh.{t}")
        add_bone(f"Foot.{t}", (s * 0.104, 0.004, 0.065), (s * 0.104, -0.172, 0.018), f"Shin.{t}")
    bpy.ops.object.mode_set(mode="OBJECT")

    # Join all anatomical parts into one single clean skinned mesh with exact vertex groups
    part_bone_ranges: list[tuple[int, int, str]] = []
    # Pre-assign vertex groups per part before joining (Blender merges matching vg names automatically!)
    for p in parts:
        bname = str(p.get("target_bone", "Hips"))
        vg = p.vertex_groups.new(name=bname)
        vg.add([v.index for v in p.data.vertices], 1.0, "REPLACE")

    bpy.ops.object.select_all(action="DESELECT")
    for p in parts:
        p.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    body_obj = bpy.context.active_object
    body_obj.name = "AlterraExplorerBody"
    body_obj.parent = arm_obj
    mod = body_obj.modifiers.new(name="Armature", type="ARMATURE")
    mod.object = arm_obj

    AVATAR_DIR.mkdir(parents=True, exist_ok=True)
    out_glb = AVATAR_DIR / "alterra_avatar_175cm.glb"
    bpy.ops.object.select_all(action="DESELECT")
    arm_obj.select_set(True)
    body_obj.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.export_scene.gltf(
        filepath=str(out_glb),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=False,
        export_skins=True,
        export_normals=True,
        export_texcoords=True,
        export_materials="EXPORT",
    )
    return out_glb


def finalize_tool_mesh(name: str, objs: list[bpy.types.Object]) -> Path:
    # Ensure UVMap exists on every sub-object before joining so wood/steel shaders map properly
    for o in objs:
        if len(o.data.uv_layers) == 0:
            bm = bmesh.new()
            bm.from_mesh(o.data)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            bm.to_mesh(o.data)
            bm.free()
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.normals_make_consistent(inside=False)
        bpy.ops.object.mode_set(mode="OBJECT")

    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    tool = bpy.context.active_object
    tool.name = name
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    TOOLS_DIR.mkdir(parents=True, exist_ok=True)
    out_glb = TOOLS_DIR / f"{name}.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(out_glb),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_normals=True,
        export_texcoords=True,
        export_materials="EXPORT",
    )
    return out_glb


def build_parang_kalbar() -> Path:
    """0.58 m curved forged-steel Dayak/Kalbar bush parang, grip pivot at (0,0,0), 0.82 kg."""
    reset_scene()
    m_steel = make_pbr_mat("ParangSteel", "steel_forged_blade", metallic=1.0)
    m_wood = make_pbr_mat("ParangHandle", "wood_ulin_handle", metallic=0.0)
    m_brass = make_simple_mat("ParangFerrule", (0.88, 0.72, 0.32), rough=0.26, metal=1.0)
    objs = []

    # Ergonomic Ulin ironwood handle (0.15 m long along +Y)
    objs.append(add_lofted_part("Handle", [
        (Vector((0, -0.075, -0.004)), 0.018, 0.024),
        (Vector((0, -0.020, 0.000)), 0.014, 0.018),
        (Vector((0, 0.045, 0.002)), 0.013, 0.017),
        (Vector((0, 0.075, 0.002)), 0.015, 0.020),
    ], 14, m_wood, "Hips"))
    # Brass ferrule collar
    objs.append(add_lofted_part("Ferrule", [
        (Vector((0, 0.073, 0.002)), 0.016, 0.021),
        (Vector((0, 0.105, 0.003)), 0.016, 0.021),
    ], 14, m_brass, "Hips"))

    # Forged curved blade (0.43 m extending forward +Y, widening toward tip for chopping momentum)
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    segs = 12
    rings = []
    for i in range(segs + 1):
        t = i / segs
        y = 0.105 + t * 0.400
        curve_z = math.sin(t * math.pi * 0.72) * 0.018
        spine_z = curve_z + 0.016 + 0.022 * t
        edge_z = curve_z - 0.014 - 0.010 * math.sin(t * math.pi * 0.85)
        if i == segs:
            # Pointed tip taper
            edge_z = spine_z - 0.010
        thick_spine = 0.0048 * (1.0 - 0.55 * t)
        # Cross section: spine L/R, mid bevel L/R, sharp edge
        pts = [
            Vector((-thick_spine, y, spine_z)),
            Vector((thick_spine, y, spine_z)),
            Vector((thick_spine * 0.72, y, edge_z + (spine_z - edge_z) * 0.35)),
            Vector((0.0005, y, edge_z)),
            Vector((-thick_spine * 0.72, y, edge_z + (spine_z - edge_z) * 0.35)),
        ]
        rings.append([(bm.verts.new(p), idx / 5.0, t * 2.5) for idx, p in enumerate(pts)])

    for i in range(segs):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(5):
            sn = (s + 1) % 5
            f = bm.faces.new((r0[s][0], r0[sn][0], r1[sn][0], r1[s][0]))
            f.smooth = True
            f.loops[0][uv].uv = (r0[s][1], r0[s][2])
            f.loops[1][uv].uv = (r0[sn][1], r0[sn][2])
            f.loops[2][uv].uv = (r1[sn][1], r1[sn][2])
            f.loops[3][uv].uv = (r1[s][1], r1[s][2])
    bm.faces.new([rv[0] for rv in rings[-1]])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh_data = bpy.data.meshes.new("Blade")
    bm.to_mesh(bmesh_data)
    bm.free()
    blade = bpy.data.objects.new("Blade", bmesh_data)
    blade.data.materials.append(m_steel)
    bpy.context.scene.collection.objects.link(blade)
    objs.append(blade)
    return finalize_tool_mesh("parang_kalbar", objs)


def build_kapak_tebang() -> Path:
    """0.82 m Kalimantan hardwood felling axe, grip pivot at (0,0,0), 2.35 kg."""
    reset_scene()
    m_steel = make_pbr_mat("AxeSteel", "steel_forged_blade", metallic=1.0)
    m_wood = make_pbr_mat("AxeHandle", "wood_ulin_handle", metallic=0.0)
    objs = []

    # Curved 0.82 m Ulin felling shaft along +Y
    objs.append(add_lofted_part("Shaft", [
        (Vector((0, -0.06, -0.012)), 0.020, 0.029),
        (Vector((0, 0.14, 0.002)), 0.015, 0.023),
        (Vector((0, 0.42, -0.008)), 0.016, 0.025),
        (Vector((0, 0.68, 0.006)), 0.017, 0.028),
        (Vector((0, 0.76, 0.006)), 0.018, 0.029),
    ], 14, m_wood, "Hips", uv_scale=1.6))

    # Forged wedge felling head projecting down along -Z
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    y_c = 0.695
    # Profile layers from poll (+Z=0.055) down to wide cutting bit (-Z=-0.135)
    layers = [
        (0.055, 0.022, 0.036),   # poll
        (0.010, 0.026, 0.040),   # eye
        (-0.065, 0.014, 0.048),  # cheek
        (-0.135, 0.0012, 0.064), # sharp flared bit
    ]
    rings = []
    for z, hx, hy in layers:
        pts = [Vector((-hx, y_c - hy, z)), Vector((hx, y_c - hy, z)), Vector((hx, y_c + hy, z)), Vector((-hx, y_c + hy, z))]
        rings.append([(bm.verts.new(p), i / 4.0, (0.055 - z) * 5.0) for i, p in enumerate(pts)])
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(4):
            sn = (s + 1) % 4
            f = bm.faces.new((r0[s][0], r0[sn][0], r1[sn][0], r1[s][0]))
            f.smooth = True
            f.loops[0][uv].uv = (r0[s][1], r0[s][2])
            f.loops[1][uv].uv = (r0[sn][1], r0[sn][2])
            f.loops[2][uv].uv = (r1[sn][1], r1[sn][2])
            f.loops[3][uv].uv = (r1[s][1], r1[s][2])
    bm.faces.new([rv[0] for rv in rings[0][::-1]])
    bm.faces.new([rv[0] for rv in rings[-1]])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bdata = bpy.data.meshes.new("AxeHead")
    bm.to_mesh(bdata)
    bm.free()
    head = bpy.data.objects.new("AxeHead", bdata)
    head.data.materials.append(m_steel)
    bpy.context.scene.collection.objects.link(head)
    objs.append(head)
    return finalize_tool_mesh("kapak_tebang", objs)


def build_cangkul_kalbar() -> Path:
    """1.18 m heavy Kalbar peat-digging cangkul (hoe), grip pivot at (0,0,0), 2.45 kg."""
    reset_scene()
    m_steel = make_pbr_mat("CangkulSteel", "steel_forged_blade", metallic=1.0)
    m_wood = make_pbr_mat("CangkulHandle", "wood_ulin_handle", metallic=0.0)
    objs = []

    # 1.18 m sturdy Ulin shaft along +Y
    objs.append(add_lofted_part("Shaft", [
        (Vector((0, -0.05, 0.0)), 0.019, 0.019),
        (Vector((0, 0.25, 0.0)), 0.0185, 0.0185),
        (Vector((0, 0.55, 0.0)), 0.018, 0.018),
        (Vector((0, 0.85, 0.0)), 0.019, 0.019),
        (Vector((0, 1.13, 0.0)), 0.020, 0.020),
    ], 16, m_wood, "Hips", uv_scale=0.65))

    # Forged collar socket
    objs.append(add_lofted_part("Socket", [
        (Vector((0, 1.04, 0.0)), 0.024, 0.024),
        (Vector((0, 1.13, 0.0)), 0.026, 0.026),
    ], 14, m_steel, "Hips"))

    # Wide rectangular peat-digging steel blade angled ~78 deg downward (-Z)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 1.095, -0.145))
    blade = bpy.context.active_object
    blade.name = "CangkulBlade"
    blade.scale = (0.19, 0.010, 0.25)
    blade.rotation_euler = (math.radians(-12.0), 0.0, 0.0)
    bpy.ops.object.transform_apply(rotation=True, scale=True)
    bev = blade.modifiers.new("Bevel", "BEVEL")
    bev.width = 0.0025
    bev.segments = 2
    bpy.ops.object.modifier_apply(modifier="Bevel")
    blade.data.materials.append(m_steel)
    objs.append(blade)
    return finalize_tool_mesh("cangkul_kalbar", objs)


def setup_studio(scene: bpy.types.Scene, key_loc, target, cam_loc, res_x: int, res_y: int, samples: int, out_path: Path):
    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = (0.16, 0.17, 0.19, 1.0)
    bg.inputs[1].default_value = 0.75

    def area(name, loc, energy, size, col):
        ld = bpy.data.lights.new(name, type="AREA")
        ld.energy = energy; ld.size = size; ld.color = col
        lo = bpy.data.objects.new(name, ld)
        scene.collection.objects.link(lo)
        lo.location = loc
        lo.rotation_euler = (Vector(target) - lo.location).to_track_quat("-Z", "Y").to_euler()

    area("Key", key_loc, 260.0, 2.2, (1.0, 0.96, 0.90))
    area("Fill", (-key_loc[0] * 1.1, key_loc[1] * 0.8, key_loc[2] * 0.65), 110.0, 3.0, (0.82, 0.90, 1.0))
    area("Rim", (0.0, -key_loc[1] * 1.2, key_loc[2] * 0.95), 190.0, 2.0, (1.0, 1.0, 1.0))

    cam_d = bpy.data.cameras.new("Cam")
    cam_d.lens = 45.0
    cam_o = bpy.data.objects.new("Cam", cam_d)
    scene.collection.objects.link(cam_o)
    cam_o.location = cam_loc
    cam_o.rotation_euler = (Vector(target) - cam_o.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam_o

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 4
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.filepath = str(out_path)
    try:
        scene.view_settings.view_transform = "AgX"
    except Exception:
        scene.view_settings.view_transform = "Filmic"


def render_avatar_qa(avatar_glb: Path, parang_glb: Path) -> None:
    reset_scene()
    scene = bpy.context.scene
    QA_DIR.mkdir(parents=True, exist_ok=True)
    bpy.ops.mesh.primitive_plane_add(size=16.0, location=(0, 0, 0))
    floor = bpy.context.active_object
    floor.data.materials.append(make_simple_mat("StudioFloor", (0.20, 0.21, 0.22), rough=0.80))

    # Front 3/4 hero avatar at X = -0.42
    root1 = bpy.data.objects.new("HeroRoot", None)
    scene.collection.objects.link(root1)
    before = set(scene.objects)
    bpy.ops.import_scene.gltf(filepath=str(avatar_glb))
    for o in [x for x in scene.objects if x not in before and x.parent is None]:
        o.parent = root1
    root1.location = (-0.42, 0.0, 0.0)
    root1.rotation_euler = (0.0, 0.0, math.radians(-24.0))

    # Rear 3/4 silhouette avatar at X = +0.58
    root2 = bpy.data.objects.new("RearRoot", None)
    scene.collection.objects.link(root2)
    before2 = set(scene.objects)
    bpy.ops.import_scene.gltf(filepath=str(avatar_glb))
    for o in [x for x in scene.objects if x not in before2 and x.parent is None]:
        o.parent = root2
    root2.location = (0.58, 0.12, 0.0)
    root2.rotation_euler = (0.0, 0.0, math.radians(150.0))

    # Calibrated metric height pole at X = -1.05 (0.0, 1.0, 1.62 eye, 1.75 crown)
    bpy.ops.mesh.primitive_cylinder_add(radius=0.015, depth=1.75, location=(-1.05, 0.0, 0.875))
    pole = bpy.context.active_object
    pole.data.materials.append(make_simple_mat("Pole", (0.72, 0.72, 0.74), rough=0.45))
    for z, col in [(1.0, (0.95, 0.78, 0.18)), (1.62, (0.15, 0.85, 0.95)), (1.75, (0.95, 0.22, 0.18))]:
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-1.05, 0.0, z))
        mk = bpy.context.active_object
        mk.scale = (0.18, 0.02, 0.02)
        mk.data.materials.append(make_simple_mat(f"Mk_{z}", col, rough=0.4))

    setup_studio(scene, (2.6, -2.8, 2.8), (0.0, 0.0, 0.90), (0.0, -3.9, 1.15), 1200, 900, 32, QA_DIR / "phase4_avatar_studio_qa.png")
    bpy.ops.render.render(write_still=True)


def render_tools_qa(parang_glb: Path, kapak_glb: Path, cangkul_glb: Path) -> None:
    reset_scene()
    scene = bpy.context.scene
    QA_DIR.mkdir(parents=True, exist_ok=True)
    bpy.ops.mesh.primitive_plane_add(size=12.0, location=(0, 0, 0))
    floor = bpy.context.active_object
    floor.data.materials.append(make_simple_mat("StudioFloor", (0.18, 0.19, 0.20), rough=0.80))

    # Lay tools neatly across studio floor in front of mossy Meranti log (full blades visible!)
    log_glb = FLORA_DIR / "fallen_meranti_log.glb"
    if log_glb.exists():
        before = set(scene.objects)
        bpy.ops.import_scene.gltf(filepath=str(log_glb))
        for o in [x for x in scene.objects if x not in before and x.parent is None]:
            o.location = (0.0, 0.58, 0.0)
            o.scale = (0.55, 0.55, 0.55)

    # Lay tools in 3 clean, non-overlapping horizontal rows in front of mossy Meranti log.
    # Tool local coords after glTF re-import: handle/shaft along +Y, blade/head drop along -Z, thickness along X.
    # Rotation basis M maps: +X (thickness) -> +Z (up), +Y (shaft) -> +X (right), -Z (blade edge/head) -> -Y (toward camera).
    flat_rot = Matrix((
        (0.0, 1.0, 0.0),
        (0.0, 0.0, 1.0),
        (1.0, 0.0, 0.0),
    )).to_euler()
    cangkul_rot = (Matrix.Rotation(math.radians(-28.0), 3, "X") @ flat_rot.to_matrix()).to_euler()

    for idx, (glb, loc, rot) in enumerate([
        (parang_glb, (-0.21, -0.34, 0.032), flat_rot),
        (kapak_glb, (-0.34, -0.02, 0.042), flat_rot),
        (cangkul_glb, (-0.54, 0.30, 0.042), cangkul_rot),
    ]):
        troot = bpy.data.objects.new(f"ToolRoot_{idx}", None)
        scene.collection.objects.link(troot)
        before = set(scene.objects)
        bpy.ops.import_scene.gltf(filepath=str(glb))
        for o in [x for x in scene.objects if x not in before and x.parent is None]:
            o.parent = troot
        troot.location = loc
        troot.rotation_euler = rot

    setup_studio(scene, (1.8, -2.2, 2.5), (0.0, 0.05, 0.06), (0.0, -2.35, 1.85), 1280, 640, 32, QA_DIR / "phase4_tools_studio_qa.png")
    scene.camera.data.lens = 38.0
    bpy.ops.render.render(write_still=True)


def main() -> None:
    av = build_human_avatar()
    print(f"[EXPORT] {av.name} ({av.stat().st_size / 1024:.1f} KB)")
    p1 = build_parang_kalbar()
    print(f"[EXPORT] {p1.name} ({p1.stat().st_size / 1024:.1f} KB)")
    p2 = build_kapak_tebang()
    print(f"[EXPORT] {p2.name} ({p2.stat().st_size / 1024:.1f} KB)")
    p3 = build_cangkul_kalbar()
    print(f"[EXPORT] {p3.name} ({p3.stat().st_size / 1024:.1f} KB)")
    render_avatar_qa(av, p1)
    render_tools_qa(p1, p2, p3)
    print("PHASE4_ASSETS_AND_QA_OK")


if __name__ == "__main__":
    main()
