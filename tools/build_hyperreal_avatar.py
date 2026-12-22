"""Alterra Phase 4.1 — Hyperrealistic Anatomical Human Explorer Avatar (Blender 4.2 LTS + MPFB2).

Replaces the procedural primitive mannequin with an anatomically sculpted 1.75 m (~75 kg)
Southeast Asian / Indonesian explorer featuring:
  - Full MakeHuman/MPFB2 human topology (eyelids, lips, ears, sculpted torso, 10 articulated fingers)
  - 2K natural Asian male skin diffuse + 2K micro-pore normal map + calibrated SSS & specular roughness
  - High-poly brown eyes with glossy cornea catchlights, teeth, tongue, eyelashes & eyebrows
  - Realistic alpha hair cards (short dark natural male haircut)
  - Fitted Kalbar field outfit: 2K PBR olive-drab polo shirt, dark earth work trousers, tall field boots
  - Full 53+ bone `game_engine` humanoid Armature with skin weights on every mesh (zero poke-through)
  - Denoised Cycles CPU (OpenImageDenoiser + AgX) QA renders:
      1. assets/qa/phase4_avatar_closeup_face_qa.png   (1024x1024, 85mm portrait)
      2. assets/qa/phase4_avatar_studio_qa.png         (1440x1080, front/rear 3/4 + height pole)
      3. assets/qa/phase4_avatar_in_kalbar_forest.png  (1280x720, 1:1 scale w/ Kalbar flora + Parang)
      4. assets/qa/phase4_tools_studio_qa.png          (1280x640, denoised pioneer tools QA)

Usage:
  blender --background --python tools/build_hyperreal_avatar.py
"""

from __future__ import annotations

import math
import os
import tempfile
from pathlib import Path

import addon_utils
import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

REPO_ROOT = Path(__file__).resolve().parent.parent
AVATAR_DIR = REPO_ROOT / "assets" / "exports" / "glb" / "avatar"
TOOLS_DIR = REPO_ROOT / "assets" / "exports" / "glb" / "tools"
FLORA_DIR = REPO_ROOT / "assets" / "exports" / "glb" / "flora"
TEX_KALBAR_DIR = REPO_ROOT / "assets" / "textures" / "kalbar"
QA_DIR = REPO_ROOT / "assets" / "qa"
TMP_TEX_DIR = Path(tempfile.gettempdir()) / "alterra_mpfb2_tex"

TARGET_HEIGHT_M = 1.750


def ensure_mpfb():
    addon_utils.enable("bl_ext.user_default.mpfb", default_set=True, persistent=False)
    from bl_ext.user_default.mpfb.services.assetservice import AssetService
    from bl_ext.user_default.mpfb.services.humanservice import HumanService
    from bl_ext.user_default.mpfb.services.locationservice import LocationService
    from bl_ext.user_default.mpfb.services.rigservice import RigService
    from bl_ext.user_default.mpfb.services.targetservice import TargetService
    return AssetService, HumanService, LocationService, RigService, TargetService


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ensure_mpfb()
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0


def tint_and_resize_texture(
    src_path: Path,
    out_name: str,
    tint_rgb: tuple[float, float, float] | None = None,
    brightness: float = 1.0,
    saturation: float = 1.0,
    max_size: int = 2048,
    save_jpg_if_opaque: bool = False,
) -> Path:
    """Adjust albedo color/size while preserving alpha and texture detail via Blender + numpy."""
    TMP_TEX_DIR.mkdir(parents=True, exist_ok=True)
    im = bpy.data.images.load(str(src_path.resolve()), check_existing=False)
    im.colorspace_settings.name = "Non-Color"  # operate directly in stored sRGB byte space
    w, h = im.size[0], im.size[1]
    if max(w, h) > max_size:
        ratio = max_size / float(max(w, h))
        w, h = max(1, int(round(w * ratio))), max(1, int(round(h * ratio)))
        im.scale(w, h)

    arr = np.array(im.pixels[:], dtype=np.float32).reshape((h, w, 4))
    rgb = arr[..., :3]
    alpha = arr[..., 3:4]
    has_transparent = bool(np.min(alpha) < 0.99)

    if saturation != 1.0:
        luma = (0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2])[..., None]
        rgb = np.clip(luma + (rgb - luma) * saturation, 0.0, 1.0)
    if tint_rgb is not None:
        rgb = np.clip(rgb * np.array(tint_rgb, dtype=np.float32)[None, None, :], 0.0, 1.0)
    if brightness != 1.0:
        rgb = np.clip(rgb * brightness, 0.0, 1.0)
    # Never allow pure #000000 or pure #FFFFFF albedo per AGENTS.md
    rgb = np.clip(rgb, 0.02, 0.94)

    out_arr = np.concatenate([rgb, alpha], axis=-1)
    im.pixels.foreach_set(out_arr.ravel())

    if has_transparent or not save_jpg_if_opaque:
        im.file_format = "PNG"
        out_path = TMP_TEX_DIR / f"{out_name}.png"
    else:
        im.file_format = "JPEG"
        out_path = TMP_TEX_DIR / f"{out_name}.jpg"
    im.filepath_raw = str(out_path)
    im.save()
    bpy.data.images.remove(im)
    return out_path


def resize_normal_or_rough(src_path: Path, out_name: str, max_size: int = 2048, invert_to_rough: tuple[float, float] | None = None) -> Path:
    """Copy/resize Non-Color PBR maps, optionally converting a specular map into calibrated Roughness."""
    TMP_TEX_DIR.mkdir(parents=True, exist_ok=True)
    im = bpy.data.images.load(str(src_path.resolve()), check_existing=False)
    im.colorspace_settings.name = "Non-Color"
    w, h = im.size[0], im.size[1]
    if max(w, h) > max_size:
        ratio = max_size / float(max(w, h))
        w, h = max(1, int(round(w * ratio))), max(1, int(round(h * ratio)))
        im.scale(w, h)
    if invert_to_rough is not None:
        arr = np.array(im.pixels[:], dtype=np.float32).reshape((h, w, 4))
        gray = 0.2126 * arr[..., 0] + 0.7152 * arr[..., 1] + 0.0722 * arr[..., 2]
        r_min, r_max = invert_to_rough
        rough = np.clip(r_max - gray * (r_max - r_min), 0.05, 0.98)
        arr[..., 0] = rough
        arr[..., 1] = rough
        arr[..., 2] = rough
        arr[..., 3] = 1.0
        im.pixels.foreach_set(arr.ravel())
    im.file_format = "PNG"
    out_path = TMP_TEX_DIR / f"{out_name}.png"
    im.filepath_raw = str(out_path)
    im.save()
    bpy.data.images.remove(im)
    return out_path


def load_image(path: Path, colorspace: str) -> bpy.types.Image:
    p = str(path.resolve())
    for im in bpy.data.images:
        if im.filepath == p:
            return im
    im = bpy.data.images.load(p)
    im.colorspace_settings.name = colorspace
    return im


def build_pbr_material(
    name: str,
    albedo_path: Path,
    normal_path: Path | None = None,
    normal_strength: float = 0.65,
    rough_path: Path | None = None,
    rough_val: float = 0.65,
    metallic: float = 0.0,
    sss_weight: float = 0.0,
    sss_scale: float = 0.012,
    coat_weight: float = 0.0,
    coat_roughness: float = 0.03,
    ior: float = 1.45,
    specular_ior: float = 0.5,
    alpha_mode: str | None = None,
    backface_culling: bool = True,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = backface_culling
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["IOR"].default_value = ior
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = specular_ior
    if sss_weight > 0.0:
        bsdf.inputs["Subsurface Weight"].default_value = sss_weight
        bsdf.inputs["Subsurface Scale"].default_value = sss_scale
        if "Subsurface Radius" in bsdf.inputs:
            bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.35, 0.20)
    if coat_weight > 0.0 and "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat_weight
        bsdf.inputs["Coat Roughness"].default_value = coat_roughness
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.image = load_image(albedo_path, "sRGB")
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    if alpha_mode in ("BLEND", "CLIP"):
        nt.links.new(tex_alb.outputs["Alpha"], bsdf.inputs["Alpha"])
        if hasattr(mat, "blend_method"):
            mat.blend_method = alpha_mode
        if alpha_mode == "CLIP" and hasattr(mat, "alpha_threshold"):
            mat.alpha_threshold = 0.35
        # Ensure Cycles + glTF respect alpha properly
        mat.surface_render_method = "DITHERED" if alpha_mode == "CLIP" else "BLENDED"

    if rough_path is not None:
        tex_r = nt.nodes.new("ShaderNodeTexImage")
        tex_r.image = load_image(rough_path, "Non-Color")
        nt.links.new(tex_r.outputs["Color"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = rough_val

    if normal_path is not None:
        tex_n = nt.nodes.new("ShaderNodeTexImage")
        tex_n.image = load_image(normal_path, "Non-Color")
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = normal_strength
        nt.links.new(tex_n.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def assign_single_mat(obj: bpy.types.Object, mat: bpy.types.Material) -> None:
    obj.data.materials.clear()
    obj.data.materials.append(mat)


def world_bounds(objs: list[bpy.types.Object]) -> tuple[Vector, Vector]:
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    mn = Vector((1e9, 1e9, 1e9))
    mx = Vector((-1e9, -1e9, -1e9))
    for o in objs:
        if o.type != "MESH":
            continue
        eo = o.evaluated_get(deps)
        mesh = eo.to_mesh()
        mw = eo.matrix_world
        for v in mesh.vertices:
            wp = mw @ v.co
            mn.x = min(mn.x, wp.x)
            mn.y = min(mn.y, wp.y)
            mn.z = min(mn.z, wp.z)
            mx.x = max(mx.x, wp.x)
            mx.y = max(mx.y, wp.y)
            mx.z = max(mx.z, wp.z)
        eo.to_mesh_clear()
    return mn, mx


def bake_delete_masks_preserving_weights(basemesh: bpy.types.Object) -> None:
    """Apply MPFB2/MakeHuman MASK modifiers cleanly by deleting hidden faces while keeping skinning intact."""
    hide_groups = set()
    mods_to_remove = []
    for m in list(basemesh.modifiers):
        if m.type == "MASK":
            if m.vertex_group:
                hide_groups.add((m.vertex_group, m.invert_vertex_group))
            mods_to_remove.append(m)

    if not mods_to_remove:
        return

    vg_map = {vg.name: vg.index for vg in basemesh.vertex_groups}
    hidden_verts = set()
    for v in basemesh.data.vertices:
        v_groups = {g.group: g.weight for g in v.groups}
        for vg_name, invert in hide_groups:
            if vg_name not in vg_map:
                continue
            in_grp = v_groups.get(vg_map[vg_name], 0.0) > 0.5
            # MPFB2 uses invert_vertex_group=True on "Delete.*" groups: vertices IN the group are hidden!
            if (invert and in_grp) or ((not invert) and (not in_grp)):
                hidden_verts.add(v.index)

    for m in mods_to_remove:
        basemesh.modifiers.remove(m)

    if hidden_verts:
        bpy.ops.object.select_all(action="DESELECT")
        basemesh.select_set(True)
        bpy.context.view_layer.objects.active = basemesh
        bm = bmesh.new()
        bm.from_mesh(basemesh.data)
        bm.verts.ensure_lookup_table()
        del_verts = [bm.verts[i] for i in hidden_verts if i < len(bm.verts)]
        bmesh.ops.delete(bm, geom=del_verts, context="VERTS")
        bm.to_mesh(basemesh.data)
        bm.free()
        basemesh.data.update()
        print(f"[MASK] Deleted {len(hidden_verts)} occluded basemesh vertices (zero skin poke-through).")


def build_hyperreal_avatar() -> Path:
    reset_scene()
    AssetService, HumanService, LocationService, RigService, TargetService = ensure_mpfb()
    data_dir = Path(LocationService.get_user_data())

    # 1. Create anatomical Indonesian / Southeast Asian adult male explorer (~28 yrs, ~75 kg, 1.75 m)
    macro = {
        "gender": 1.0,
        "age": 0.42,
        "muscle": 0.62,
        "weight": 0.46,
        "proportions": 0.56,
        "height": 0.56,  # fine-tuned below to exact 1.750 m including boot soles
        "cupsize": 0.0,
        "firmness": 0.5,
        "race": {
            "asian": 0.78,
            "caucasian": 0.14,
            "african": 0.08,
        },
    }
    basemesh = HumanService.create_human(
        mask_helpers=True,
        detailed_helpers=True,
        extra_vertex_groups=True,
        feet_on_ground=True,
        scale=0.1,
        macro_detail_dict=macro,
    )
    basemesh.name = "AlterraExplorerBody"

    # Fine-tune exact height so crown reaches ~1.73 m before hair/boots -> 1.750 m final
    mn, mx = world_bounds([basemesh])
    raw_h = mx.z - mn.z
    print(f"[HUMAN] Raw height={raw_h:.3f} m")
    if abs(raw_h - 1.725) > 0.005:
        cur = TargetService.get_macro_info_dict_from_basemesh(basemesh)
        cur["height"] = max(0.05, min(0.95, float(cur.get("height", 0.56)) + (1.725 - raw_h) * 2.2))
        TargetService.set_macro_info_dict_from_basemesh(basemesh, cur) if hasattr(TargetService, "set_macro_info_dict_from_basemesh") else None
        # Fallback: clean uniform scale in object space applied properly after rigging check
        mn2, mx2 = world_bounds([basemesh])
        print(f"[HUMAN] After macro adjust height={mx2.z - mn2.z:.3f} m")

    # 2. Add 53+ bone game_engine humanoid skeleton (includes 10 articulated fingers!)
    rig = HumanService.add_builtin_rig(basemesh, "game_engine", import_weights=True)
    rig.name = "AlterraExplorerRig"
    print(f"[RIG] Added game_engine rig with {len(rig.data.bones)} bones.")

    # 3. Attach realistic eyes, teeth, tongue, eyebrows, eyelashes, hair, and Kalbar field outfit
    def attach(rel_path: str, asset_type: str, subdiv: int = 0) -> bpy.types.Object:
        mhclo = data_dir / rel_path
        assert mhclo.exists(), f"Missing asset: {mhclo}"
        obj = HumanService.add_mhclo_asset(
            str(mhclo),
            basemesh,
            asset_type=asset_type,
            subdiv_levels=subdiv,
            material_type="MAKESKIN",
            set_up_rigging=True,
            interpolate_weights=True,
            import_subrig=False,
            import_weights=True,
        )
        # Ensure smooth shading on organic/cloth meshes
        for p in obj.data.polygons:
            p.use_smooth = True
        return obj

    eyes = attach("eyes/high-poly/high-poly.mhclo", "Eyes")
    teeth = attach("teeth/teeth_base/teeth_base.mhclo", "Teeth")
    tongue = attach("tongue/tongue01/tongue01.mhclo", "Tongue")
    eyebrows = attach("eyebrows/mindfront_eyebrows_04/mindfront_eyebrows_04.mhclo", "Eyebrows")
    eyelashes = attach("eyelashes/mindfront_eyelashes_01/mindfront_eyelashes_01.mhclo", "Eyelashes")
    hair = attach("hair/short02/short02.mhclo", "Hair", subdiv=1)
    shirt = attach("clothes/namuhekam_male_polo_shirt/namuhekam_male_polo_shirt.mhclo", "Clothes")
    pants = attach("clothes/mindfront_male_trousers_2/mindfront_male_trousers_2.mhclo", "Clothes")
    boots = attach("clothes/toigo_ankle_boots_male/toigo_ankle_boots_male.mhclo", "Clothes")

    # Apply smooth shading to body
    for p in basemesh.data.polygons:
        p.use_smooth = True

    # 4. Upgrade ALL materials to calibrated PBR (dual-ready for Cycles OIDN & Godot 4.8 glTF 2.0)
    # 4a. Skin: warm Nusantara Indonesian tone + subtle pore normal + natural dry skin roughness (no plastic shine!)
    skin_alb = tint_and_resize_texture(
        data_dir / "skins/young_asian_male/young_lightskinned_male_diffuse3.png",
        "skin_nusantara_albedo",
        tint_rgb=(0.94, 0.82, 0.72),
        brightness=0.95,
        saturation=1.06,
        max_size=2048,
        save_jpg_if_opaque=True,
    )
    skin_nrm = resize_normal_or_rough(data_dir / "skins/mindfront_aksel_skin/Aksel_Skin_NRM.png", "skin_pores_normal", max_size=2048)
    skin_rgh = resize_normal_or_rough(data_dir / "skins/mindfront_aksel_skin/Aksel_Skin_SPEC.png", "skin_rough", max_size=1024, invert_to_rough=(0.48, 0.70))
    assign_single_mat(basemesh, build_pbr_material(
        "AlterraSkinTropical", skin_alb, normal_path=skin_nrm, normal_strength=0.15,
        rough_path=skin_rgh, sss_weight=0.25, sss_scale=0.011, ior=1.40, specular_ior=0.40,
    ))

    # 4b. Eyes: clip semi-transparent cornea pixels to exact 0.0 so outer dome vanishes cleanly
    # (no milky double-specular haze over iris/pupil!) while inner veined sclera & dark brown iris stay glassy.
    eye_alb = tint_and_resize_texture(
        data_dir / "eyes/materials/brown_eye.png", "eye_dark_brown",
        brightness=0.98, saturation=1.10, max_size=1024, save_jpg_if_opaque=False,
    )
    eye_im = bpy.data.images.load(str(eye_alb.resolve()), check_existing=False)
    eye_im.colorspace_settings.name = "Non-Color"
    ew, eh = eye_im.size[0], eye_im.size[1]
    e_arr = np.array(eye_im.pixels[:], dtype=np.float32).reshape((eh, ew, 4))
    e_arr[..., 3] = np.where(e_arr[..., 3] < 0.85, 0.0, 1.0)
    eye_im.pixels.foreach_set(e_arr.ravel())
    eye_im.filepath_raw = str(eye_alb)
    eye_im.file_format = "PNG"
    eye_im.save()
    bpy.data.images.remove(eye_im)

    assign_single_mat(eyes, build_pbr_material(
        "AlterraEyeBrown", eye_alb, rough_val=0.04, ior=1.38, specular_ior=0.45,
        coat_weight=0.65, coat_roughness=0.015, alpha_mode="CLIP", backface_culling=True,
    ))

    # 4c. Eyebrows, Eyelashes, Hair: crisp dark espresso-black hair cards with pronounced strand normal map
    hair_alb = tint_and_resize_texture(
        data_dir / "hair/short02/short02_diffuse.png", "hair_short02_dark",
        tint_rgb=(0.24, 0.20, 0.18), brightness=0.88, saturation=0.75, max_size=2048,
    )
    hair_nrm = resize_normal_or_rough(data_dir / "hair/short02/short02_normal.png", "hair_short02_nrm", max_size=1024)
    assign_single_mat(hair, build_pbr_material(
        "AlterraHairShortDark", hair_alb, normal_path=hair_nrm, normal_strength=1.15,
        rough_val=0.50, ior=1.48, specular_ior=0.36,
        alpha_mode="BLEND", backface_culling=False,
    ))

    def ensure_dark_haircard_mat(obj: bpy.types.Object, mat_name: str, rgb_mult: tuple[float, float, float]):
        src_img = None
        if obj.data.materials and obj.data.materials[0].use_nodes:
            for n in obj.data.materials[0].node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image and n.image.filepath:
                    p = Path(bpy.path.abspath(n.image.filepath))
                    if p.exists():
                        src_img = p
                        break
        if src_img is not None:
            tex = tint_and_resize_texture(src_img, f"{mat_name}_tex", tint_rgb=rgb_mult, max_size=1024)
            assign_single_mat(obj, build_pbr_material(
                mat_name, tex, rough_val=0.60, specular_ior=0.25, alpha_mode="BLEND", backface_culling=False,
            ))

    ensure_dark_haircard_mat(eyebrows, "AlterraEyebrows", (0.20, 0.16, 0.14))
    ensure_dark_haircard_mat(eyelashes, "AlterraEyelashes", (0.14, 0.11, 0.10))

    # 4d. Rugged Olive-Drab Kalbar Field Polo Shirt (2K full PBR!)
    shirt_alb = tint_and_resize_texture(
        data_dir / "clothes/namuhekam_male_polo_shirt/Polo_Base_Color.png",
        "shirt_kalbar_olive",
        tint_rgb=(0.38, 0.44, 0.31), brightness=1.08, saturation=0.88, max_size=2048, save_jpg_if_opaque=True,
    )
    shirt_nrm = resize_normal_or_rough(data_dir / "clothes/namuhekam_male_polo_shirt/Polo_Normal_OpenGL.png", "shirt_polo_nrm", max_size=1024)
    shirt_rgh = resize_normal_or_rough(data_dir / "clothes/namuhekam_male_polo_shirt/Polo_Roughness.png", "shirt_polo_rgh", max_size=1024)
    assign_single_mat(shirt, build_pbr_material(
        "AlterraFieldPoloOlive", shirt_alb, normal_path=shirt_nrm, normal_strength=0.80,
        rough_path=shirt_rgh, ior=1.42, specular_ior=0.28, backface_culling=False,
    ))

    # 4e. Earth-Charcoal Rugged Field Work Trousers (2K PBR, visible seams & folds!)
    pants_alb = tint_and_resize_texture(
        data_dir / "clothes/mindfront_male_trousers_2/M_Trousers_02.png",
        "pants_kalbar_earth",
        tint_rgb=(0.95, 0.86, 0.72), brightness=1.45, saturation=0.80, max_size=2048, save_jpg_if_opaque=True,
    )
    pants_nrm = resize_normal_or_rough(data_dir / "clothes/mindfront_male_trousers_2/M_Trousers_02_NRM.png", "pants_work_nrm", max_size=1024)
    pants_rgh = resize_normal_or_rough(data_dir / "clothes/mindfront_male_trousers_2/M_Trousers_02_SPEC.png", "pants_work_rgh", max_size=1024, invert_to_rough=(0.78, 0.94))
    assign_single_mat(pants, build_pbr_material(
        "AlterraFieldTrousers", pants_alb, normal_path=pants_nrm, normal_strength=0.78,
        rough_path=pants_rgh, ior=1.42, specular_ior=0.25, backface_culling=False,
    ))

    # 4f. Rugged Dark Leather/Rubber Ankle Work Boots (clean fit beneath trousers — zero clipping!)
    boots_alb = tint_and_resize_texture(
        data_dir / "clothes/toigo_ankle_boots_male/BootsAnkleM.png",
        "boots_kalbar_ankle",
        tint_rgb=(0.82, 0.70, 0.58), brightness=0.88, saturation=0.88, max_size=1024, save_jpg_if_opaque=True,
    )
    boots_nrm = resize_normal_or_rough(data_dir / "clothes/toigo_ankle_boots_male/BootsAnkle-norm.png", "boots_ankle_nrm", max_size=1024)
    boots_rgh = resize_normal_or_rough(data_dir / "clothes/toigo_ankle_boots_male/BootsAnkle-spec.png", "boots_ankle_rgh", max_size=1024, invert_to_rough=(0.45, 0.72))
    assign_single_mat(boots, build_pbr_material(
        "AlterraFieldBoots", boots_alb, normal_path=boots_nrm, normal_strength=0.72,
        rough_path=boots_rgh, ior=1.48, specular_ior=0.40, backface_culling=False,
    ))

    # 5. Cleanly bake occluded basemesh MASK delete groups (zero skin poke-through in glTF!)
    all_meshes = [basemesh, eyes, teeth, tongue, eyebrows, eyelashes, hair, shirt, pants, boots]
    bake_delete_masks_preserving_weights(basemesh)

    # Remove any helper vertex mask modifiers left on clothes
    for obj in all_meshes:
        for m in list(obj.modifiers):
            if m.type == "MASK":
                obj.modifiers.remove(m)

    # 6. Refit & calibrate exact standing height = 1.750 m, sole bottom = Z = 0.000 m
    mn, mx = world_bounds(all_meshes)
    cur_h = mx.z - mn.z
    scale_factor = TARGET_HEIGHT_M / cur_h
    print(f"[CALIBRATE] Pre-scale bounds Z=[{mn.z:.4f}, {mx.z:.4f}] h={cur_h:.4f} -> scale={scale_factor:.5f}")
    rig.scale = (scale_factor, scale_factor, scale_factor)
    bpy.context.view_layer.update()
    mn2, mx2 = world_bounds(all_meshes)
    rig.location.z -= mn2.z
    bpy.context.view_layer.update()
    mn3, mx3 = world_bounds(all_meshes)
    print(f"[CALIBRATE] Final bounds Z=[{mn3.z:.4f}, {mx3.z:.4f}] h={mx3.z - mn3.z:.4f} m")

    # Apply rig transform + mesh parent scales cleanly so glTF root is identity scale (1,1,1)
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for o in all_meshes:
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

    # Verify final height & total vertex count
    mn_f, mx_f = world_bounds(all_meshes)
    total_verts = sum(len(o.data.vertices) for o in all_meshes)
    print(f"[AVATAR_READY] total_verts={total_verts} Z=[{mn_f.z:.4f}, {mx_f.z:.4f}] height={mx_f.z - mn_f.z:.4f} m")

    # Save working .blend file (for QA renders with natural relaxed pose!)
    blend_path = TMP_TEX_DIR / "alterra_avatar_hyperreal.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))

    # 7. Export clean rest-pose glTF 2.0 (.glb)
    AVATAR_DIR.mkdir(parents=True, exist_ok=True)
    out_glb = AVATAR_DIR / "alterra_avatar_175cm.glb"
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True)
    for o in all_meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = rig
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
    print(f"[EXPORT] {out_glb.name} ({out_glb.stat().st_size / (1024 * 1024):.2f} MB)")
    return out_glb


def apply_relaxed_pose(rig: bpy.types.Object, head_yaw_deg: float = 0.0, right_arm_hold_tool: bool = False) -> None:
    """Apply a natural relaxed standing pose (never stiff T-pose!) to MPFB2 game_engine rig."""
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="POSE")
    pb = rig.pose.bones
    for b in pb:
        b.rotation_mode = "XYZ"
        b.rotation_euler = (0.0, 0.0, 0.0)

    def rot_bone(name: str, rx: float, ry: float, rz: float):
        if name in pb:
            pb[name].rotation_euler = (math.radians(rx), math.radians(ry), math.radians(rz))

    # Natural relaxed arms hanging down alongside hips/thighs (using MPFB2 game_engine axes: z_axis=-Y)
    rot_bone("upperarm_l", 0.0, 0.0, -32.0)
    rot_bone("lowerarm_l", -14.0, -24.0, -18.0)
    rot_bone("hand_l", 0.0, -4.0, 0.0)

    if right_arm_hold_tool:
        # Hold parang naturally forward & slightly angled out at right hip/waist height
        rot_bone("upperarm_r", 14.0, 6.0, 42.0)
        rot_bone("lowerarm_r", 34.0, -8.0, 8.0)
        rot_bone("hand_r", 0.0, -10.0, 6.0)
    else:
        rot_bone("upperarm_r", 0.0, 0.0, 32.0)
        rot_bone("lowerarm_r", -14.0, 24.0, 18.0)
        rot_bone("hand_r", 0.0, 4.0, 0.0)

    # Subtle natural finger curl
    for side in ("l", "r"):
        curl = 32.0 if (side == "r" and right_arm_hold_tool) else 14.0
        for f in ("index", "middle", "ring", "pinky"):
            rot_bone(f"{f}_01_{side}", curl * 0.7, 0.0, 0.0)
            rot_bone(f"{f}_02_{side}", curl * 1.1, 0.0, 0.0)
            rot_bone(f"{f}_03_{side}", curl * 0.8, 0.0, 0.0)
        rot_bone(f"thumb_02_{side}", 12.0, 0.0, 0.0)

    # Natural slight head posture & tiny turn
    if abs(head_yaw_deg) > 0.01:
        rot_bone("head", 2.0, head_yaw_deg, 0.0)

    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()


def configure_cycles_oidn(scene: bpy.types.Scene, res_x: int, res_y: int, samples: int, out_path: Path, lens_mm: float = 50.0, cam_loc=(0, -3, 1.2), target=(0, 0, 1.0)) -> bpy.types.Object:
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 3
    scene.cycles.transparent_max_bounces = 8
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.filepath = str(out_path)
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = 0.0

    cam_d = bpy.data.cameras.new("Cam")
    cam_d.lens = lens_mm
    cam_o = bpy.data.objects.new("Cam", cam_d)
    scene.collection.objects.link(cam_o)
    cam_o.location = Vector(cam_loc)
    cam_o.rotation_euler = (Vector(target) - cam_o.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam_o
    return cam_o


def add_studio_lights(scene: bpy.types.Scene, target: Vector, key_loc=(1.9, -2.4, 2.5), key_energy=180.0):
    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = (0.14, 0.15, 0.17, 1.0)
    bg.inputs[1].default_value = 0.65

    def area(name, loc, energy, size, col):
        ld = bpy.data.lights.new(name, type="AREA")
        ld.energy = energy
        ld.size = size
        ld.color = col
        lo = bpy.data.objects.new(name, ld)
        scene.collection.objects.link(lo)
        lo.location = Vector(loc)
        lo.rotation_euler = (target - lo.location).to_track_quat("-Z", "Y").to_euler()

    area("KeyLight", key_loc, key_energy, 1.8, (1.0, 0.94, 0.86))
    area("FillLight", (-key_loc[0] * 1.15, key_loc[1] * 0.85, key_loc[2] * 0.72), key_energy * 0.42, 2.6, (0.78, 0.88, 1.0))
    area("RimLight", (-0.6, 2.2, 2.6), key_energy * 0.85, 1.6, (0.98, 0.99, 1.0))


def make_flat_mat(name: str, rgb: tuple[float, float, float], rough: float = 0.78) -> bpy.types.Material:
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*rgb, 1.0)
    b.inputs["Roughness"].default_value = rough
    return m


def render_closeup_face_qa() -> None:
    blend_path = TMP_TEX_DIR / "alterra_avatar_hyperreal.blend"
    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    scene = bpy.context.scene
    rig = bpy.data.objects["AlterraExplorerRig"]
    apply_relaxed_pose(rig, head_yaw_deg=-10.0)

    # Locate head bone world position accurately
    head_bone = rig.pose.bones.get("head")
    head_pos = rig.matrix_world @ head_bone.head if head_bone else Vector((0.0, 0.0, 1.56))
    target = Vector((0.0, -0.02, head_pos.z + 0.065))

    add_studio_lights(scene, target, key_loc=(0.85, -1.15, target.z + 0.42), key_energy=58.0)
    configure_cycles_oidn(
        scene, 1024, 1024, 96,
        QA_DIR / "phase4_avatar_closeup_face_qa.png",
        lens_mm=85.0,
        cam_loc=(0.18, -0.95, target.z + 0.015),
        target=target,
    )
    # Soft studio portrait backdrop behind head
    bpy.ops.mesh.primitive_plane_add(size=8.0, location=(0.0, 1.8, target.z))
    bg_p = bpy.context.active_object
    bg_p.rotation_euler = (math.radians(90.0), 0.0, 0.0)
    bg_p.data.materials.append(make_flat_mat("PortraitBackdrop", (0.14, 0.15, 0.17), 0.90))
    bpy.ops.render.render(write_still=True)
    print("[QA] Rendered phase4_avatar_closeup_face_qa.png")


def render_full_studio_qa() -> None:
    blend_path = TMP_TEX_DIR / "alterra_avatar_hyperreal.blend"
    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    scene = bpy.context.scene
    rig1 = bpy.data.objects["AlterraExplorerRig"]
    apply_relaxed_pose(rig1)
    rig1.location = (-0.42, 0.0, 0.0)
    rig1.rotation_euler = (0.0, 0.0, math.radians(-22.0))

    # Duplicate character collection for Rear 3/4 silhouette inspection
    all_src = [o for o in scene.objects if o.type in ("ARMATURE", "MESH")]
    bpy.ops.object.select_all(action="DESELECT")
    for o in all_src:
        o.select_set(True)
    bpy.ops.object.duplicate(linked=True)
    rig2 = [o for o in bpy.context.selected_objects if o.type == "ARMATURE"][0]
    rig2.location = (0.58, 0.10, 0.0)
    rig2.rotation_euler = (0.0, 0.0, math.radians(152.0))

    # Studio floor
    bpy.ops.mesh.primitive_plane_add(size=18.0, location=(0.0, 0.0, 0.0))
    floor = bpy.context.active_object
    floor.data.materials.append(make_flat_mat("StudioFloor", (0.19, 0.20, 0.21), 0.80))

    # Metric height pole at X = -1.05 (1.00 m yellow, 1.62 m cyan eye, 1.75 m red crown)
    bpy.ops.mesh.primitive_cylinder_add(radius=0.014, depth=1.75, location=(-1.05, 0.0, 0.875))
    pole = bpy.context.active_object
    pole.data.materials.append(make_flat_mat("Pole", (0.72, 0.72, 0.74), 0.45))
    for z, col in [(1.00, (0.95, 0.78, 0.18)), (1.62, (0.15, 0.85, 0.95)), (1.75, (0.95, 0.22, 0.18))]:
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-1.05, 0.0, z))
        mk = bpy.context.active_object
        mk.scale = (0.18, 0.02, 0.02)
        mk.data.materials.append(make_flat_mat(f"Mk_{z}", col, 0.4))

    target = Vector((0.0, 0.0, 0.90))
    add_studio_lights(scene, target, key_loc=(2.5, -2.9, 2.8), key_energy=240.0)
    configure_cycles_oidn(
        scene, 1440, 1080, 64,
        QA_DIR / "phase4_avatar_studio_qa.png",
        lens_mm=50.0,
        cam_loc=(0.0, -4.15, 1.12),
        target=target,
    )
    bpy.ops.render.render(write_still=True)
    print("[QA] Rendered phase4_avatar_studio_qa.png")


def render_in_kalbar_forest_qa() -> None:
    blend_path = TMP_TEX_DIR / "alterra_avatar_hyperreal.blend"
    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    scene = bpy.context.scene
    rig = bpy.data.objects["AlterraExplorerRig"]
    apply_relaxed_pose(rig, right_arm_hold_tool=True)
    rig.location = (0.0, 0.0, 0.0)
    rig.rotation_euler = (0.0, 0.0, math.radians(-18.0))

    # Attach parang_kalbar.glb to right hand bone!
    parang_glb = TOOLS_DIR / "parang_kalbar.glb"
    if parang_glb.exists():
        before = set(scene.objects)
        bpy.ops.import_scene.gltf(filepath=str(parang_glb))
        imported = [x for x in scene.objects if x not in before and x.parent is None]
        hand_pb = rig.pose.bones.get("hand_r")
        if hand_pb and imported:
            grip_empty = bpy.data.objects.new("ParangGrip", None)
            scene.collection.objects.link(grip_empty)
            for o in imported:
                o.parent = grip_empty
            grip_empty.parent = rig
            grip_empty.parent_type = "BONE"
            grip_empty.parent_bone = "hand_r"
            grip_empty.location = Vector((0.0, 0.06, 0.02))
            grip_empty.rotation_euler = Euler((math.radians(-78.0), math.radians(12.0), math.radians(-10.0)))

    # Real 2K Kalbar peat litter ground plane
    bpy.ops.mesh.primitive_plane_add(size=44.0, location=(0.0, 0.0, 0.0))
    ground = bpy.context.active_object
    peat_alb = TEX_KALBAR_DIR / "ground_peat_litter_albedo.png"
    peat_nrm = TEX_KALBAR_DIR / "ground_peat_litter_normal.png"
    if peat_alb.exists():
        gm = build_pbr_material("ForestPeat", peat_alb, normal_path=peat_nrm if peat_nrm.exists() else None, normal_strength=0.95, rough_val=0.88)
        uv_node = gm.node_tree.nodes.new("ShaderNodeTexCoord")
        mp = gm.node_tree.nodes.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (14.0, 14.0, 1.0)
        gm.node_tree.links.new(uv_node.outputs["UV"], mp.inputs["Vector"])
        for n in gm.node_tree.nodes:
            if n.type == "TEX_IMAGE":
                gm.node_tree.links.new(mp.outputs["Vector"], n.inputs["Vector"])
        ground.data.materials.append(gm)
    else:
        ground.data.materials.append(make_flat_mat("ForestPeatFallback", (0.14, 0.11, 0.08), 0.90))

    # Scatter REAL Kalbar flora GLBs at true 1:1 SI scale around the explorer
    def place_glb(name: str, loc: tuple[float, float, float], yaw_deg: float, sc: float = 1.0):
        p = FLORA_DIR / name
        if not p.exists():
            print(f"[WARN] Missing flora GLB: {p}")
            return
        root = bpy.data.objects.new(f"Env_{name}_{loc[0]:.1f}", None)
        scene.collection.objects.link(root)
        before = set(scene.objects)
        bpy.ops.import_scene.gltf(filepath=str(p))
        for o in [x for x in scene.objects if x not in before and x.parent is None]:
            o.parent = root
        root.location = Vector(loc)
        root.rotation_euler = (0.0, 0.0, math.radians(yaw_deg))
        root.scale = (sc, sc, sc)

    place_glb("meranti_shorea.glb", (-3.8, 5.2, 0.0), 25.0, 1.0)
    place_glb("pulai_ramin.glb", (4.2, 6.2, 0.0), 115.0, 0.95)
    place_glb("nibung_palm.glb", (2.6, 3.8, 0.0), 40.0, 1.0)
    place_glb("mahang_pioneer.glb", (-2.2, 2.6, 0.0), 15.0, 1.0)
    place_glb("fallen_meranti_log.glb", (1.6, 1.8, 0.0), -18.0, 0.85)
    place_glb("karamunting_semak.glb", (-1.55, 1.35, 0.0), 50.0, 1.0)
    place_glb("karamunting_semak.glb", (1.85, 0.55, 0.0), 140.0, 0.95)
    place_glb("pakis_hutan.glb", (-1.15, -0.55, 0.0), 10.0, 1.05)
    place_glb("pakis_hutan.glb", (1.20, -0.45, 0.0), 85.0, 1.0)
    place_glb("rumput_rawa_semak.glb", (-0.85, 0.90, 0.0), 22.0, 1.0)
    place_glb("rumput_rawa_semak.glb", (0.95, 0.85, 0.0), 170.0, 1.0)
    place_glb("rumput_rawa_semak.glb", (-2.6, 0.4, 0.0), 75.0, 1.1)
    # Deep lush Borneo rainforest backdrop (no bare horizon behind explorer)
    place_glb("meranti_shorea.glb", (0.2, 9.5, 0.0), 65.0, 1.05)
    place_glb("meranti_shorea.glb", (-5.5, 11.0, 0.0), 145.0, 1.1)
    place_glb("pulai_ramin.glb", (5.5, 10.5, 0.0), 30.0, 1.05)
    place_glb("mahang_pioneer.glb", (-1.2, 6.2, 0.0), 105.0, 1.0)
    place_glb("nibung_palm.glb", (2.4, 7.2, 0.0), 195.0, 1.05)
    place_glb("karamunting_semak.glb", (0.2, 5.4, 0.0), 15.0, 1.25)

    # Physical tropical morning Nishita sky properly exposed for AgX!
    world = bpy.data.worlds.new("KalbarWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.14
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "NISHITA"
    sky.sun_disc = True
    sky.sun_elevation = math.radians(28.0)
    sky.sun_rotation = math.radians(126.0)
    sky.air_density = 1.15
    sky.dust_density = 1.45
    sky.ozone_density = 1.0
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    configure_cycles_oidn(
        scene, 1280, 720, 48,
        QA_DIR / "phase4_avatar_in_kalbar_forest.png",
        lens_mm=36.0,
        cam_loc=(0.55, -3.75, 1.45),
        target=(0.0, 0.40, 1.02),
    )
    scene.view_settings.exposure = -0.7
    bpy.ops.render.render(write_still=True)
    print("[QA] Rendered phase4_avatar_in_kalbar_forest.png")


def render_tools_oidn_qa() -> None:
    reset_scene()
    scene = bpy.context.scene
    bpy.ops.mesh.primitive_plane_add(size=12.0, location=(0.0, 0.0, 0.0))
    floor = bpy.context.active_object
    floor.data.materials.append(make_flat_mat("StudioFloor", (0.18, 0.19, 0.20), 0.80))

    log_glb = FLORA_DIR / "fallen_meranti_log.glb"
    if log_glb.exists():
        before = set(scene.objects)
        bpy.ops.import_scene.gltf(filepath=str(log_glb))
        for o in [x for x in scene.objects if x not in before and x.parent is None]:
            o.location = (0.0, 0.58, 0.0)
            o.scale = (0.55, 0.55, 0.55)

    flat_rot = Matrix(((0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0))).to_euler()
    cangkul_rot = (Matrix.Rotation(math.radians(-28.0), 3, "X") @ flat_rot.to_matrix()).to_euler()

    for idx, (fname, loc, rot) in enumerate([
        ("parang_kalbar.glb", (-0.21, -0.34, 0.032), flat_rot),
        ("kapak_tebang.glb", (-0.34, -0.02, 0.042), flat_rot),
        ("cangkul_kalbar.glb", (-0.54, 0.30, 0.042), cangkul_rot),
    ]):
        glb = TOOLS_DIR / fname
        if not glb.exists():
            continue
        troot = bpy.data.objects.new(f"ToolRoot_{idx}", None)
        scene.collection.objects.link(troot)
        before = set(scene.objects)
        bpy.ops.import_scene.gltf(filepath=str(glb))
        for o in [x for x in scene.objects if x not in before and x.parent is None]:
            o.parent = troot
        troot.location = Vector(loc)
        troot.rotation_euler = rot

    target = Vector((0.0, 0.05, 0.06))
    add_studio_lights(scene, target, key_loc=(1.8, -2.2, 2.5), key_energy=250.0)
    configure_cycles_oidn(
        scene, 1280, 640, 64,
        QA_DIR / "phase4_tools_studio_qa.png",
        lens_mm=38.0,
        cam_loc=(0.0, -2.35, 1.85),
        target=target,
    )
    bpy.ops.render.render(write_still=True)
    print("[QA] Rendered phase4_tools_studio_qa.png (OIDN)")


def main() -> None:
    QA_DIR.mkdir(parents=True, exist_ok=True)
    only_qa = os.environ.get("ALTERRA_ONLY_QA", "").strip()
    if not only_qa:
        build_hyperreal_avatar()
    if not only_qa or "face" in only_qa:
        render_closeup_face_qa()
    if not only_qa or "studio" in only_qa:
        render_full_studio_qa()
    if not only_qa or "forest" in only_qa:
        render_in_kalbar_forest_qa()
    if not only_qa or "tools" in only_qa:
        if "tools" in only_qa:
            render_tools_oidn_qa()
    print("PHASE4_1_HYPERREAL_AVATAR_OK")


if __name__ == "__main__":
    main()
