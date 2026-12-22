"""Alterra Phase 4.2 — Exact World-Space Quaternion CMU Mocap Retargeting -> MPFB2 53-Bone Avatar.

Retargets 5 real optical motion-capture BVH clips from the CMU Graphics Lab Motion Capture Database
onto Alterra's 53-bone `game_engine` human explorer rig (`AlterraExplorerRig`), bakes all 5 named
animations into `assets/exports/glb/avatar/alterra_avatar_175cm.glb`, and renders:
  1. assets/qa/phase4_avatar_studio_qa.png         (1440x1080, OIDN, contrapposto Idle_Natural front/rear)
  2. assets/qa/phase4_avatar_in_kalbar_forest.png  (1280x720, OIDN, dynamic action pose w/ Parang in Kalbar)
  3. assets/qa/phase4_avatar_motion_sheet.png      (1600x900, 2x3 multi-pose Cycles OIDN contact sheet)
  4. assets/qa/phase4_avatar_walk_preview.mp4      (640x480, 24 fps seamless Walk_Natural loop)

Usage:
  blender --background --python tools/retarget_mocap_avatar.py
"""

from __future__ import annotations

import math
import os
import subprocess
import tempfile
from pathlib import Path

import addon_utils
import bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector

REPO_ROOT = Path(__file__).resolve().parent.parent
MOCAP_DIR = REPO_ROOT / "assets" / "mocap" / "cmu"
AVATAR_GLB = REPO_ROOT / "assets" / "exports" / "glb" / "avatar" / "alterra_avatar_175cm.glb"
TOOLS_DIR = REPO_ROOT / "assets" / "exports" / "glb" / "tools"
FLORA_DIR = REPO_ROOT / "assets" / "exports" / "glb" / "flora"
TEX_KALBAR_DIR = REPO_ROOT / "assets" / "textures" / "kalbar"
QA_DIR = REPO_ROOT / "assets" / "qa"
TMP_DIR = Path(tempfile.gettempdir()) / "alterra_mpfb2_tex"
BASE_BLEND = TMP_DIR / "alterra_avatar_hyperreal.blend"
ANIM_BLEND = TMP_DIR / "alterra_avatar_animated.blend"

# Strictly top-down hierarchy mapping (CMU BVH -> MPFB2 game_engine)
BONE_MAP: list[tuple[str, str]] = [
    ("Hips", "pelvis"),
    ("LowerBack", "spine_01"),
    ("Spine", "spine_02"),
    ("Spine1", "spine_03"),
    ("Neck", "neck_01"),
    ("Head", "head"),
    ("LeftShoulder", "clavicle_l"),
    ("LeftArm", "upperarm_l"),
    ("LeftForeArm", "lowerarm_l"),
    ("LeftHand", "hand_l"),
    ("RightShoulder", "clavicle_r"),
    ("RightArm", "upperarm_r"),
    ("RightForeArm", "lowerarm_r"),
    ("RightHand", "hand_r"),
    ("LeftUpLeg", "thigh_l"),
    ("LeftLeg", "calf_l"),
    ("LeftFoot", "foot_l"),
    ("LeftToeBase", "ball_l"),
    ("RightUpLeg", "thigh_r"),
    ("RightLeg", "calf_r"),
    ("RightFoot", "foot_r"),
    ("RightToeBase", "ball_r"),
]

# Parent mapping within our target rig for world-space top-down conversion
DST_PARENT_IN_MAP: dict[str, str | None] = {
    "pelvis": None,
    "spine_01": "pelvis",
    "spine_02": "spine_01",
    "spine_03": "spine_02",
    "neck_01": "spine_03",
    "head": "neck_01",
    "clavicle_l": "spine_03",
    "upperarm_l": "clavicle_l",
    "lowerarm_l": "upperarm_l",
    "hand_l": "lowerarm_l",
    "clavicle_r": "spine_03",
    "upperarm_r": "clavicle_r",
    "lowerarm_r": "upperarm_r",
    "hand_r": "lowerarm_r",
    "thigh_l": "pelvis",
    "calf_l": "thigh_l",
    "foot_l": "calf_l",
    "ball_l": "foot_l",
    "thigh_r": "pelvis",
    "calf_r": "thigh_r",
    "foot_r": "calf_r",
    "ball_r": "foot_r",
}

# (action_name, bvh_filename, start_src_frame, end_src_frame, step_src, remove_linear_xy, loop_crossfade_frames, finger_mode)
CLIP_SPECS = [
    ("Idle_Natural", "40_10_idle.bvh", 841, 1201, 4, True, 8, "relaxed"),
    ("Walk_Natural", "07_01_walk.bvh", 25, 295, 4, True, 6, "relaxed"),
    ("Jog_Natural", "02_03_jog.bvh", 10, 170, 3, True, 5, "jog"),
    ("Tool_Swing_Parang", "64_01_swing.bvh", 160, 420, 5, True, 0, "grip_r"),
    ("Tool_Dig_Lift", "02_06_dig_lift.bvh", 1610, 1970, 5, True, 0, "grip_both"),
]


def ensure_mpfb() -> None:
    try:
        addon_utils.enable("bl_ext.user_default.mpfb", default_set=True, persistent=False)
    except Exception:
        pass


def find_best_walk_loop(src_rig: bpy.types.Object, start_f: int, end_f: int) -> tuple[int, int]:
    """Find a clean 1-full-stride cycle by matching LeftFoot-minus-RightFoot forward phase & hip Z."""
    scene = bpy.context.scene
    samples = []
    for fr in range(start_f, end_f + 1, 2):
        scene.frame_set(fr)
        lh = src_rig.matrix_world @ src_rig.pose.bones["LeftFoot"].head
        rh = src_rig.matrix_world @ src_rig.pose.bones["RightFoot"].head
        hp = src_rig.matrix_world @ src_rig.pose.bones["Hips"].head
        samples.append((fr, lh.y - rh.y, hp.z))
    if len(samples) < 30:
        return start_f, end_f
    # Find frame near first minimum of (lh.y - rh.y) -> left heel forward (-Y)
    mid_idx = len(samples) // 3
    best_a = min(samples[4:mid_idx], key=lambda s: s[1])
    # Next matching minimum 95..195 CMU frames later (0.8..1.6 s @ 120 Hz)
    cands = [s for s in samples if best_a[0] + 95 <= s[0] <= best_a[0] + 195]
    if not cands:
        return start_f, end_f
    best_b = min(cands, key=lambda s: abs(s[1] - best_a[1]) + 0.5 * abs(s[2] - best_a[2]))
    return best_a[0], best_b[0]


def apply_finger_cascade(dst_rig: bpy.types.Object, frame: int, mode: str) -> None:
    """Keyframe all 10 articulated fingers naturally instead of freezing them straight."""
    pb = dst_rig.pose.bones
    for side in ("l", "r"):
        if mode == "relaxed":
            curl_deg = 16.0
        elif mode == "jog":
            curl_deg = 32.0
        elif mode == "grip_r":
            curl_deg = 62.0 if side == "r" else 20.0
        elif mode == "grip_both":
            curl_deg = 58.0
        else:
            curl_deg = 14.0
        for fname in ("index", "middle", "ring", "pinky"):
            scale_f = {"index": 0.85, "middle": 1.0, "ring": 1.12, "pinky": 1.24}[fname]
            for seg, seg_mult in (("01", 0.72), ("02", 1.08), ("03", 0.78)):
                bname = f"{fname}_{seg}_{side}"
                if bname in pb:
                    b = pb[bname]
                    b.rotation_mode = "QUATERNION"
                    ang = math.radians(curl_deg * scale_f * seg_mult)
                    # Gentle natural curl around bone local X (check visually in motion sheet!)
                    q = Euler((ang, 0.0, 0.0), "XYZ").to_quaternion()
                    b.rotation_quaternion = q
                    b.keyframe_insert(data_path="rotation_quaternion", frame=frame)
        tb = pb.get(f"thumb_02_{side}")
        if tb:
            tb.rotation_mode = "QUATERNION"
            tb.rotation_quaternion = Euler((math.radians(curl_deg * 0.45), 0.0, 0.0), "XYZ").to_quaternion()
            tb.keyframe_insert(data_path="rotation_quaternion", frame=frame)


def retarget_bvh_to_action(
    dst_rig: bpy.types.Object,
    bvh_path: Path,
    action_name: str,
    src_start: int,
    src_end: int,
    src_step: int,
    remove_linear_xy: bool,
    loop_crossfade: int,
    finger_mode: str,
) -> bpy.types.Action:
    scene = bpy.context.scene
    bpy.ops.object.select_all(action="DESELECT")
    bpy.ops.import_anim.bvh(
        filepath=str(bvh_path),
        axis_forward="-Z",
        axis_up="Y",
        update_scene_fps=False,
        update_scene_duration=False,
    )
    src_rig = bpy.context.object
    src_rig.name = f"TMP_{action_name}"
    bpy.context.view_layer.update()

    # Auto-orient source BVH armature to face -Y (matching AlterraExplorerRig)
    lf = src_rig.data.bones["LeftFoot"].head_local
    lt = src_rig.data.bones["LeftToeBase"].tail_local
    toe_world = src_rig.matrix_world.to_3x3() @ (lt - lf)
    if toe_world.y > 0.0:
        src_rig.rotation_euler.z += math.pi
        bpy.context.view_layer.update()

    # Auto-detect seamless stride loop for walk/jog clips
    if action_name == "Walk_Natural":
        src_start, src_end = find_best_walk_loop(src_rig, src_start, src_end)
        print(f"[LOOP] {action_name}: auto-matched CMU frames [{src_start}, {src_end}]")
    elif action_name == "Jog_Natural":
        # Grab ~1 full jog cycle (typically ~80-110 CMU frames at 120 Hz)
        src_start, src_end = find_best_walk_loop(src_rig, src_start, min(src_end, src_start + 150))
        if src_end - src_start < 60:
            src_start, src_end = 10, 118
        print(f"[LOOP] {action_name}: auto-matched CMU frames [{src_start}, {src_end}]")

    # Precompute rest matrices and world-space aim alignment quaternions (T-pose <-> A-pose!)
    src_obj_r = src_rig.matrix_world.to_3x3().normalized()
    dst_obj_r = dst_rig.matrix_world.to_3x3().normalized()
    dst_obj_r_inv = dst_obj_r.inverted()

    r_src_rest: dict[str, Matrix] = {}
    r_dst_rest: dict[str, Matrix] = {}
    r_dst_aligned: dict[str, Matrix] = {}
    r_local_rest: dict[str, Matrix] = {}

    for s_name, d_name in BONE_MAP:
        sb = src_rig.data.bones[s_name]
        db = dst_rig.data.bones[d_name]
        r_s = src_obj_r @ sb.matrix_local.to_3x3().normalized()
        r_d = dst_obj_r @ db.matrix_local.to_3x3().normalized()
        r_src_rest[s_name] = r_s
        r_dst_rest[d_name] = r_d

        # Keep upright natural posture on axial & clavicle bones (prevents MPFB2 neck pitch / shoulder shrug!)
        if d_name in ("pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "head", "clavicle_l", "clavicle_r"):
            q_align = Quaternion((1.0, 0.0, 0.0, 0.0))
        else:
            u_src = (src_obj_r @ (sb.tail_local - sb.head_local)).normalized()
            u_dst = (dst_obj_r @ (db.tail_local - db.head_local)).normalized()
            q_align = u_dst.rotation_difference(u_src)
        r_dst_aligned[d_name] = q_align.to_matrix() @ r_d

    for _, d_name in BONE_MAP:
        p_name = DST_PARENT_IN_MAP[d_name]
        if p_name is None:
            r_local_rest[d_name] = r_dst_rest[d_name].copy()
        else:
            r_local_rest[d_name] = r_dst_rest[p_name].inverted() @ r_dst_rest[d_name]

    # Measure vertical hip scale from actual leg length (robust even when BVH rest Hips is at origin!)
    dst_pelvis_rest_z = (dst_rig.matrix_world @ dst_rig.data.bones["pelvis"].head_local).z
    dst_foot_rest_z = (dst_rig.matrix_world @ dst_rig.data.bones["foot_l"].head_local).z
    dst_leg_len = max(0.3, dst_pelvis_rest_z - dst_foot_rest_z)

    scene.frame_set(src_start)
    src_hips_0 = src_rig.matrix_world @ src_rig.pose.bones["Hips"].head
    src_foot_0 = src_rig.matrix_world @ src_rig.pose.bones["LeftFoot"].head
    src_leg_len = max(0.1, abs(src_hips_0.z - src_foot_0.z))
    h_scale = dst_leg_len / src_leg_len

    # Sample source frames -> store per-bone local quaternions & root pelvis world positions
    src_frames = list(range(src_start, src_end + 1, src_step))
    n_f = len(src_frames)
    sampled_quats: dict[str, list[Quaternion]] = {d_name: [] for _, d_name in BONE_MAP}
    sampled_hip_pos: list[Vector] = []
    sampled_min_foot_z: list[float] = []

    prev_q: dict[str, Quaternion] = {}
    for fr in src_frames:
        scene.frame_set(fr)
        bpy.context.view_layer.update()

        hp = src_rig.matrix_world @ src_rig.pose.bones["Hips"].head
        sampled_hip_pos.append(hp.copy())

        # Track lowest BVH foot/toe height for grounding later
        foot_zs = [
            (src_rig.matrix_world @ src_rig.pose.bones[n].head).z
            for n in ("LeftFoot", "RightFoot", "LeftToeBase", "RightToeBase")
        ]
        sampled_min_foot_z.append(min(foot_zs))

        r_dst_world_frame: dict[str, Matrix] = {}
        for s_name, d_name in BONE_MAP:
            spb = src_rig.pose.bones[s_name]
            r_src_w = src_obj_r @ spb.matrix.to_3x3().normalized()
            r_dst_w = r_src_w @ r_src_rest[s_name].inverted() @ r_dst_aligned[d_name]

            p_name = DST_PARENT_IN_MAP[d_name]
            if p_name is None:
                r_parent_w = dst_obj_r
            else:
                r_parent_w = r_dst_world_frame[p_name]

            r_basis = (r_parent_w @ r_local_rest[d_name]).inverted() @ r_dst_w
            q = r_basis.to_quaternion().normalized()
            # Damp clavicle rotation delta so shoulders stay relaxed & broad (never shrugged into ears!)
            if d_name in ("clavicle_l", "clavicle_r"):
                q = Quaternion((1.0, 0.0, 0.0, 0.0)).slerp(q, 0.35).normalized()
                r_dst_w = r_parent_w @ r_local_rest[d_name] @ q.to_matrix()
            r_dst_world_frame[d_name] = r_dst_w
            if d_name in prev_q and q.dot(prev_q[d_name]) < 0.0:
                q = -q
            prev_q[d_name] = q
            sampled_quats[d_name].append(q)

    # Remove linear horizontal travel so Walk_Natural / Jog_Natural cycle cleanly in place
    p0 = sampled_hip_pos[0]
    p1 = sampled_hip_pos[-1]
    hip_offsets_world: list[Vector] = []
    mean_x = sum(p.x for p in sampled_hip_pos) / max(1, n_f)
    mean_y = sum(p.y for p in sampled_hip_pos) / max(1, n_f)
    # Approximate pelvis vertical offset keeping real bounce while grounding lowest foot at Z=0
    base_min_foot_z = float(np.percentile(sampled_min_foot_z, 5))
    dst_boot_sole_z = 0.024  # tighter boot sole grounding
    for i, hp in enumerate(sampled_hip_pos):
        t = i / max(1, n_f - 1)
        if remove_linear_xy:
            if action_name in ("Walk_Natural", "Jog_Natural"):
                lin_x = p0.x + (p1.x - p0.x) * t
                lin_y = p0.y + (p1.y - p0.y) * t
                dx = (hp.x - lin_x) * h_scale
                dy = (hp.y - lin_y) * h_scale
            else:
                dx = (hp.x - mean_x) * h_scale
                dy = (hp.y - mean_y) * h_scale
        else:
            dx = (hp.x - p0.x) * h_scale
            dy = (hp.y - p0.y) * h_scale
        # Keep feet planted firmly on standing/swinging clips while preserving jog airborne phase
        if action_name in ("Idle_Natural", "Tool_Swing_Parang"):
            target_pelvis_z = (hp.z - sampled_min_foot_z[i]) * h_scale + dst_boot_sole_z
        else:
            target_pelvis_z = (hp.z - base_min_foot_z) * h_scale + dst_boot_sole_z
        dz = target_pelvis_z - dst_pelvis_rest_z
        hip_offsets_world.append(Vector((dx, dy, dz)))

    # Optional smooth loop crossfade at clip end so cycles wrap invisibly
    if loop_crossfade > 0 and n_f > loop_crossfade * 2:
        for k in range(loop_crossfade):
            w = (k + 1) / float(loop_crossfade + 1)  # approaches 1.0 at end
            idx = n_f - loop_crossfade + k
            for _, d_name in BONE_MAP:
                q_a = sampled_quats[d_name][idx]
                q_b = sampled_quats[d_name][0]
                if q_a.dot(q_b) < 0.0:
                    q_b = -q_b
                sampled_quats[d_name][idx] = q_a.slerp(q_b, w)
            hip_offsets_world[idx] = hip_offsets_world[idx].lerp(hip_offsets_world[0], w)

    # Create Action and keyframe AlterraExplorerRig cleanly
    act = bpy.data.actions.new(name=action_name)
    act.use_fake_user = True
    if not dst_rig.animation_data:
        dst_rig.animation_data_create()
    dst_rig.animation_data.action = act

    # Precompute pelvis local matrix for world delta -> pose bone location
    pelvis_pb = dst_rig.pose.bones["pelvis"]
    pelvis_rest_m3_inv = (dst_rig.matrix_world.to_3x3() @ dst_rig.data.bones["pelvis"].matrix_local.to_3x3()).inverted()

    for i in range(n_f):
        kf = i + 1
        for _, d_name in BONE_MAP:
            pb = dst_rig.pose.bones[d_name]
            pb.rotation_mode = "QUATERNION"
            pb.rotation_quaternion = sampled_quats[d_name][i]
            pb.keyframe_insert(data_path="rotation_quaternion", frame=kf)
        # Pelvis world delta in pose-bone local space
        pelvis_pb.location = pelvis_rest_m3_inv @ hip_offsets_world[i]
        pelvis_pb.keyframe_insert(data_path="location", frame=kf)
        apply_finger_cascade(dst_rig, kf, finger_mode)

    # Remove temporary BVH armature AND its orphan raw Action (keep GLB clean w/ exact 5 clips!)
    src_action = src_rig.animation_data.action if src_rig.animation_data else None
    bpy.data.objects.remove(src_rig, do_unlink=True)
    if src_action is not None and src_action != act:
        bpy.data.actions.remove(src_action, do_unlink=True)
    # Push action to its own NLA track (muted for now so clips stay cleanly isolated)
    track = dst_rig.animation_data.nla_tracks.new()
    track.name = action_name
    strip = track.strips.new(action_name, 1, act)
    strip.name = action_name
    track.mute = True
    dst_rig.animation_data.action = None
    print(f"[ACTION] {action_name}: {n_f} frames @ 30 fps ({n_f / 30.0:.2f} s), h_scale={h_scale:.4f}")
    return act


def build_animated_avatar() -> list[str]:
    assert BASE_BLEND.exists(), f"Missing base avatar blend: {BASE_BLEND}"
    bpy.ops.wm.open_mainfile(filepath=str(BASE_BLEND))
    ensure_mpfb()
    scene = bpy.context.scene
    scene.render.fps = 30
    dst_rig = bpy.data.objects["AlterraExplorerRig"]

    # Ensure Root/all bones default to clean quaternion rest
    for pb in dst_rig.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
        pb.location = Vector((0.0, 0.0, 0.0))

    if dst_rig.animation_data:
        dst_rig.animation_data_clear()

    action_names = []
    for spec in CLIP_SPECS:
        name, fname, s0, s1, step, rm_xy, xfade, fmode = spec
        bvh_p = MOCAP_DIR / fname
        assert bvh_p.exists(), f"Missing BVH: {bvh_p}"
        retarget_bvh_to_action(dst_rig, bvh_p, name, s0, s1, step, rm_xy, xfade, fmode)
        action_names.append(name)

    # Set clean pose reset and save animated blend
    for pb in dst_rig.pose.bones:
        pb.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
        pb.location = Vector((0.0, 0.0, 0.0))
    bpy.ops.wm.save_as_mainfile(filepath=str(ANIM_BLEND))

    # Export GLB with ALL 5 NLA tracks baked as named glTF 2.0 animations
    for tr in dst_rig.animation_data.nla_tracks:
        tr.mute = False
    all_objs = [dst_rig] + [o for o in scene.objects if o.type == "MESH" and o.parent == dst_rig]
    bpy.ops.object.select_all(action="DESELECT")
    for o in all_objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = dst_rig

    bpy.ops.export_scene.gltf(
        filepath=str(AVATAR_GLB),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=False,
        export_skins=True,
        export_normals=True,
        export_texcoords=True,
        export_materials="EXPORT",
        export_animations=True,
        export_nla_strips=True,
        export_force_sampling=True,
        export_frame_step=1,
    )
    print(f"[EXPORT] {AVATAR_GLB.name} ({AVATAR_GLB.stat().st_size / (1024 * 1024):.2f} MB), clips={action_names}")
    return action_names


def set_rig_action_frame(rig: bpy.types.Object, action_name: str, frame: int) -> None:
    if not rig.animation_data:
        rig.animation_data_create()
    for tr in rig.animation_data.nla_tracks:
        tr.mute = True
    rig.animation_data.action = bpy.data.actions[action_name]
    bpy.context.scene.frame_set(frame)
    bpy.context.view_layer.update()


def configure_oidn(scene: bpy.types.Scene, res_x: int, res_y: int, samples: int, out_path: Path, lens_mm: float = 50.0, cam_loc=(0, -3.5, 1.1), target=(0, 0, 0.95)):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.max_bounces = 5
    scene.cycles.transparent_max_bounces = 8
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.filepath = str(out_path)
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    cam_d = bpy.data.cameras.new("Cam")
    cam_d.lens = lens_mm
    cam_o = bpy.data.objects.new("Cam", cam_d)
    scene.collection.objects.link(cam_o)
    cam_o.location = Vector(cam_loc)
    cam_o.rotation_euler = (Vector(target) - cam_o.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam_o


def add_studio_lights(scene: bpy.types.Scene, target: Vector, key_loc=(2.5, -2.9, 2.8), key_energy=240.0):
    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = (0.14, 0.15, 0.17, 1.0)
    bg.inputs[1].default_value = 0.65

    def area(name, loc, energy, size, col):
        ld = bpy.data.lights.new(name, type="AREA")
        ld.energy = energy; ld.size = size; ld.color = col
        lo = bpy.data.objects.new(name, ld)
        scene.collection.objects.link(lo)
        lo.location = Vector(loc)
        lo.rotation_euler = (target - lo.location).to_track_quat("-Z", "Y").to_euler()

    area("Key", key_loc, key_energy, 1.8, (1.0, 0.94, 0.86))
    area("Fill", (-key_loc[0] * 1.15, key_loc[1] * 0.85, key_loc[2] * 0.72), key_energy * 0.42, 2.6, (0.78, 0.88, 1.0))
    area("Rim", (-0.6, 2.2, 2.6), key_energy * 0.85, 1.6, (0.98, 0.99, 1.0))


def flat_mat(name: str, rgb: tuple[float, float, float], rough: float = 0.78) -> bpy.types.Material:
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*rgb, 1.0)
    b.inputs["Roughness"].default_value = rough
    return m


def render_contrapposto_studio_qa() -> None:
    bpy.ops.wm.open_mainfile(filepath=str(ANIM_BLEND))
    scene = bpy.context.scene
    rig1 = bpy.data.objects["AlterraExplorerRig"]
    set_rig_action_frame(rig1, "Idle_Natural", 32)
    rig1.location = (-0.42, 0.0, -0.039)
    rig1.rotation_euler = (0.0, 0.0, math.radians(156.0))

    # Duplicate character for Rear 3/4 silhouette inspection
    all_src = [o for o in scene.objects if o.type in ("ARMATURE", "MESH")]
    bpy.ops.object.select_all(action="DESELECT")
    for o in all_src:
        o.select_set(True)
    bpy.ops.object.duplicate(linked=True)
    rig2 = [o for o in bpy.context.selected_objects if o.type == "ARMATURE"][0]
    set_rig_action_frame(rig2, "Idle_Natural", 32)
    rig2.location = (0.58, 0.10, -0.039)
    rig2.rotation_euler = (0.0, 0.0, math.radians(-24.0))

    bpy.ops.mesh.primitive_plane_add(size=18.0, location=(0.0, 0.0, 0.0))
    bpy.context.active_object.data.materials.append(flat_mat("StudioFloor", (0.19, 0.20, 0.21), 0.80))

    bpy.ops.mesh.primitive_cylinder_add(radius=0.014, depth=1.75, location=(-1.05, 0.0, 0.875))
    bpy.context.active_object.data.materials.append(flat_mat("Pole", (0.72, 0.72, 0.74), 0.45))
    for z, col in [(1.00, (0.95, 0.78, 0.18)), (1.62, (0.15, 0.85, 0.95)), (1.75, (0.95, 0.22, 0.18))]:
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-1.05, 0.0, z))
        mk = bpy.context.active_object
        mk.scale = (0.18, 0.02, 0.02)
        mk.data.materials.append(flat_mat(f"Mk_{z}", col, 0.4))

    target = Vector((0.0, 0.0, 0.90))
    add_studio_lights(scene, target)
    configure_oidn(scene, 1440, 1080, 48, QA_DIR / "phase4_avatar_studio_qa.png", 50.0, (0.0, -4.15, 1.12), target)
    bpy.ops.render.render(write_still=True)
    print("[QA] Rendered contrapposto phase4_avatar_studio_qa.png")


def render_motion_sheet() -> None:
    """Render 6 crisp OIDN panels (Idle, Walk Strike, Walk Pass, Jog, Parang Swing, Dig/Lift) and composite."""
    panels_spec = [
        ("Idle_Natural", 32, -24.0, "Idle_Natural (Contrapposto)"),
        ("Walk_Natural", 4, -52.0, "Walk_Natural (Heel Strike)"),
        ("Walk_Natural", 18, -52.0, "Walk_Natural (Mid-Stride)"),
        ("Jog_Natural", 10, -56.0, "Jog_Natural (Trail Stride)"),
        ("Tool_Swing_Parang", 28, -32.0, "Tool_Swing_Parang (Action)"),
        ("Tool_Dig_Lift", 32, -46.0, "Tool_Dig_Lift (Hip-Hinge)"),
    ]
    panel_paths = []
    for idx, (act_name, fr, yaw_deg, label) in enumerate(panels_spec):
        bpy.ops.wm.open_mainfile(filepath=str(ANIM_BLEND))
        scene = bpy.context.scene
        rig = bpy.data.objects["AlterraExplorerRig"]
        act = bpy.data.actions[act_name]
        f_clamped = max(1, min(int(act.frame_range[1]), fr))
        set_rig_action_frame(rig, act_name, f_clamped)
        rig.rotation_euler = (0.0, 0.0, math.radians(yaw_deg))

        if act_name == "Tool_Swing_Parang":
            parang_glb = TOOLS_DIR / "parang_kalbar.glb"
            if parang_glb.exists():
                before = set(scene.objects)
                bpy.ops.import_scene.gltf(filepath=str(parang_glb))
                imp = [x for x in scene.objects if x not in before and x.parent is None]
                g = bpy.data.objects.new("ParangGrip", None)
                scene.collection.objects.link(g)
                for o in imp:
                    o.parent = g
                g.parent = rig
                g.parent_type = "BONE"
                g.parent_bone = "hand_r"
                g.location = Vector((0.0, 0.06, 0.02))
                g.rotation_euler = Euler((math.radians(-78.0), math.radians(12.0), math.radians(-10.0)))

        bpy.ops.mesh.primitive_plane_add(size=12.0, location=(0.0, 0.0, 0.0))
        bpy.context.active_object.data.materials.append(flat_mat("StudioFloor", (0.18, 0.19, 0.21), 0.80))
        target = Vector((0.0, 0.0, 0.88))
        add_studio_lights(scene, target, (2.2, -2.6, 2.6), 210.0)
        p_out = TMP_DIR / f"motion_panel_{idx}.png"
        cam_y = -4.35 if act_name == "Tool_Swing_Parang" else -3.55
        tgt_z = 1.02 if act_name == "Tool_Swing_Parang" else 0.88
        configure_oidn(scene, 534, 450, 24, p_out, 45.0, (0.0, cam_y, 1.12), Vector((0.0, 0.0, tgt_z)))
        bpy.ops.render.render(write_still=True)
        panel_paths.append((p_out, label))
        print(f"[PANEL {idx+1}/6] {label} (f={f_clamped})")

    # Composite cleanly into 1600x900 2x3 contact sheet using system Python venv (Pillow)
    out_sheet = QA_DIR / "phase4_avatar_motion_sheet.png"
    py_venv = str(Path.home() / ".venvs" / "gamedev" / "bin" / "python")
    script = f"""
from PIL import Image, ImageDraw
panels = {[(str(p), l) for p, l in panel_paths]!r}
sheet = Image.new("RGB", (1602, 900), (24, 26, 30))
draw = ImageDraw.Draw(sheet)
for i, (path, label) in enumerate(panels):
    im = Image.open(path).convert("RGB").resize((534, 450))
    r, c = divmod(i, 3)
    x0, y0 = c * 534, r * 450
    sheet.paste(im, (x0, y0))
    draw.rectangle([x0 + 8, y0 + 8, x0 + 270, y0 + 34], fill=(16, 18, 22))
    draw.text((x0 + 16, y0 + 14), label, fill=(240, 244, 248))
sheet.save({str(out_sheet)!r})
print("SHEET_OK", {str(out_sheet)!r})
"""
    subprocess.run([py_venv, "-c", script], check=True)


def render_forest_action_qa() -> None:
    bpy.ops.wm.open_mainfile(filepath=str(ANIM_BLEND))
    scene = bpy.context.scene
    rig = bpy.data.objects["AlterraExplorerRig"]
    act = bpy.data.actions["Tool_Swing_Parang"]
    set_rig_action_frame(rig, "Tool_Swing_Parang", max(1, min(int(act.frame_range[1]), 22)))
    rig.location = (0.0, 0.0, 0.0)
    rig.rotation_euler = (0.0, 0.0, math.radians(-24.0))

    parang_glb = TOOLS_DIR / "parang_kalbar.glb"
    if parang_glb.exists():
        before = set(scene.objects)
        bpy.ops.import_scene.gltf(filepath=str(parang_glb))
        imp = [x for x in scene.objects if x not in before and x.parent is None]
        g = bpy.data.objects.new("ParangGrip", None)
        scene.collection.objects.link(g)
        for o in imp:
            o.parent = g
        g.parent = rig
        g.parent_type = "BONE"
        g.parent_bone = "hand_r"
        g.location = Vector((0.0, 0.06, 0.02))
        g.rotation_euler = Euler((math.radians(-78.0), math.radians(12.0), math.radians(-10.0)))

    # 2K Kalbar peat litter ground
    bpy.ops.mesh.primitive_plane_add(size=44.0, location=(0.0, 0.0, 0.0))
    ground = bpy.context.active_object
    gm = bpy.data.materials.new("ForestPeat")
    gm.use_nodes = True
    nt = gm.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = 0.88
    uv = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (14.0, 14.0, 1.0)
    nt.links.new(uv.outputs["UV"], mp.inputs["Vector"])
    ta = nt.nodes.new("ShaderNodeTexImage")
    ta.image = bpy.data.images.load(str((TEX_KALBAR_DIR / "ground_peat_litter_albedo.png").resolve()))
    nt.links.new(mp.outputs["Vector"], ta.inputs["Vector"])
    nt.links.new(ta.outputs["Color"], bsdf.inputs["Base Color"])
    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.image = bpy.data.images.load(str((TEX_KALBAR_DIR / "ground_peat_litter_normal.png").resolve()))
    tn.image.colorspace_settings.name = "Non-Color"
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = 0.95
    nt.links.new(mp.outputs["Vector"], tn.inputs["Vector"])
    nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    ground.data.materials.append(gm)

    def place_glb(name: str, loc: tuple[float, float, float], yaw_deg: float, sc: float = 1.0):
        p = FLORA_DIR / name
        if not p.exists():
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
    place_glb("karamunting_semak.glb", (-1.65, 1.35, 0.0), 50.0, 1.0)
    place_glb("karamunting_semak.glb", (1.85, 0.55, 0.0), 140.0, 0.95)
    place_glb("pakis_hutan.glb", (-1.15, -0.55, 0.0), 10.0, 1.05)
    place_glb("pakis_hutan.glb", (1.20, -0.45, 0.0), 85.0, 1.0)
    place_glb("rumput_rawa_semak.glb", (-0.85, 0.90, 0.0), 22.0, 1.0)
    place_glb("rumput_rawa_semak.glb", (0.95, 0.85, 0.0), 170.0, 1.0)
    place_glb("meranti_shorea.glb", (0.2, 9.5, 0.0), 65.0, 1.05)
    place_glb("pulai_ramin.glb", (5.5, 10.5, 0.0), 30.0, 1.05)
    place_glb("mahang_pioneer.glb", (-1.2, 6.2, 0.0), 105.0, 1.0)
    place_glb("nibung_palm.glb", (2.4, 7.2, 0.0), 195.0, 1.05)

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
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    configure_oidn(scene, 1280, 720, 40, QA_DIR / "phase4_avatar_in_kalbar_forest.png", 36.0, (0.55, -3.85, 1.45), (0.0, 0.35, 1.02))
    scene.view_settings.exposure = -0.7
    bpy.ops.render.render(write_still=True)
    print("[QA] Rendered dynamic action phase4_avatar_in_kalbar_forest.png")


def render_walk_preview_mp4() -> None:
    bpy.ops.wm.open_mainfile(filepath=str(ANIM_BLEND))
    scene = bpy.context.scene
    rig = bpy.data.objects["AlterraExplorerRig"]
    act = bpy.data.actions["Walk_Natural"]
    total_f = int(act.frame_range[1])
    set_rig_action_frame(rig, "Walk_Natural", 1)
    rig.rotation_euler = (0.0, 0.0, math.radians(-52.0))

    bpy.ops.mesh.primitive_plane_add(size=12.0, location=(0.0, 0.0, 0.0))
    bpy.context.active_object.data.materials.append(flat_mat("StudioFloor", (0.18, 0.19, 0.21), 0.80))
    target = Vector((0.0, 0.0, 0.90))
    add_studio_lights(scene, target, (2.2, -2.6, 2.6), 210.0)
    frames_dir = TMP_DIR / "walk_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    for f_old in frames_dir.glob("*.png"):
        f_old.unlink()

    configure_oidn(scene, 640, 480, 12, frames_dir / "f_0001.png", 45.0, (0.0, -3.65, 1.08), target)
    sample_count = 24
    for i in range(sample_count):
        fr = 1 + int(round(i * (total_f - 1) / max(1, sample_count)))
        scene.frame_set(fr)
        scene.render.filepath = str(frames_dir / f"f_{i+1:04d}.png")
        bpy.ops.render.render(write_still=True)

    out_mp4 = QA_DIR / "phase4_avatar_walk_preview.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-framerate", "24",
        "-i", str(frames_dir / "f_%04d.png"),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(out_mp4),
    ], check=True)
    print(f"[VIDEO] Saved {out_mp4.name} ({out_mp4.stat().st_size / 1024:.1f} KB)")


def main() -> None:
    QA_DIR.mkdir(parents=True, exist_ok=True)
    mode = os.environ.get("ALTERRA_MOCAP_STAGE", "all").strip()
    if mode in ("all", "retarget"):
        build_animated_avatar()
    if mode in ("all", "studio"):
        render_contrapposto_studio_qa()
    if mode in ("all", "sheet"):
        render_motion_sheet()
    if mode in ("all", "forest"):
        render_forest_action_qa()
    if mode in ("all", "video"):
        render_walk_preview_mp4()
    print("PHASE4_2_MOCAP_OK")


if __name__ == "__main__":
    main()
