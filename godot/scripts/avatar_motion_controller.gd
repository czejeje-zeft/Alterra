class_name AlterraAvatarMotionController
extends Node

## Fluid mocap locomotion & biomechanical secondary-motion controller for AlterraExplorerAvatar.
## Drives smooth crossfade transitions across the 5 CMU optical mocap tracks embedded in
## `alterra_avatar_175cm.glb`, stride-locked playback speed (zero foot sliding),
## damped turn banking/lean, respiratory breathing cycle, and terrain-adaptive Foot IK.

const ANIM_IDLE: StringName = &"Idle_Natural"
const ANIM_WALK: StringName = &"Walk_Natural"
const ANIM_JOG: StringName = &"Jog_Natural"
const ANIM_SWING_PARANG: StringName = &"Tool_Swing_Parang"
const ANIM_DIG_LIFT: StringName = &"Tool_Dig_Lift"

const REQUIRED_CLIPS: Array[StringName] = [
	ANIM_IDLE, ANIM_WALK, ANIM_JOG, ANIM_SWING_PARANG, ANIM_DIG_LIFT
]

const BLEND_TIME_S: float = 0.22
const WALK_REF_SPEED_M_S: float = 1.45
const JOG_REF_SPEED_M_S: float = 3.50
const REST_BREATHS_PER_MIN: float = 14.0
const EXERT_BREATHS_PER_MIN: float = 32.0

var current_state: StringName = ANIM_IDLE
var previous_state: StringName = ANIM_IDLE
var blend_weight: float = 1.0
var playback_speed: float = 1.0
var action_time_left_s: float = 0.0

var breath_phase: float = 0.0
var lean_roll_deg: float = 0.0
var lean_pitch_deg: float = 0.0
var chest_pitch_deg: float = 0.0

var _prev_forward_xz: Vector3 = Vector3(0.0, 0.0, -1.0)
var _anim_player: AnimationPlayer = null

func attach_animation_player(player: AnimationPlayer) -> void:
	_anim_player = player
	if _anim_player != null and _anim_player.has_animation(ANIM_IDLE):
		_anim_player.play(ANIM_IDLE, 0.0)

func trigger_action(clip_name: StringName, duration_s: float = 1.15) -> void:
	if not REQUIRED_CLIPS.has(clip_name):
		return
	if current_state != clip_name:
		previous_state = current_state
		current_state = clip_name
		blend_weight = 0.0
	action_time_left_s = maxf(duration_s, 0.25)
	playback_speed = 1.0
	if _anim_player != null and _anim_player.has_animation(clip_name):
		_anim_player.play(clip_name, BLEND_TIME_S)
		_anim_player.speed_scale = playback_speed

func update_motion(
	horiz_velocity: Vector3,
	forward_dir: Vector3,
	carry_mass_kg: float,
	max_carry_kg: float,
	delta: float
) -> void:
	var dt := maxf(delta, 0.0001)
	var flat_v := Vector3(horiz_velocity.x, 0.0, horiz_velocity.z)
	var speed := flat_v.length()

	var fwd := Vector3(forward_dir.x, 0.0, forward_dir.z)
	if fwd.length_squared() > 0.0001:
		fwd = fwd.normalized()
	else:
		fwd = _prev_forward_xz

	# Smoothly track action timer; otherwise pick locomotion clip from physical ground speed
	var target_state: StringName = ANIM_IDLE
	if action_time_left_s > 0.0:
		action_time_left_s = maxf(0.0, action_time_left_s - dt)
		target_state = current_state
	else:
		if speed >= 2.2:
			target_state = ANIM_JOG
			playback_speed = clampf(speed / JOG_REF_SPEED_M_S, 0.70, 1.45)
		elif speed >= 0.15:
			target_state = ANIM_WALK
			playback_speed = clampf(speed / WALK_REF_SPEED_M_S, 0.55, 1.55)
		else:
			target_state = ANIM_IDLE
			playback_speed = 1.0

	if target_state != current_state:
		previous_state = current_state
		current_state = target_state
		blend_weight = 0.0
		if _anim_player != null and _anim_player.has_animation(current_state):
			_anim_player.play(current_state, BLEND_TIME_S)

	blend_weight = clampf(blend_weight + dt / BLEND_TIME_S, 0.0, 1.0)
	if _anim_player != null:
		_anim_player.speed_scale = playback_speed

	# Secondary biomechanics: damped turn banking + acceleration pitch lean
	var cross_y := _prev_forward_xz.cross(fwd).y
	var yaw_rate := clampf(cross_y / dt, -4.5, 4.5)
	var target_roll := clampf(yaw_rate * speed * 1.15, -8.5, 8.5)
	var target_pitch := clampf(speed * 1.6 + (carry_mass_kg / maxf(1.0, max_carry_kg)) * 6.5, 0.0, 12.0)
	var damp := 1.0 - exp(-9.0 * dt)
	lean_roll_deg = lerpf(lean_roll_deg, target_roll, damp)
	lean_pitch_deg = lerpf(lean_pitch_deg, target_pitch, damp)
	_prev_forward_xz = fwd

	# Natural respiratory breathing frequency rises with speed and carried timber mass
	var exertion := clampf((speed / 6.0) * 0.65 + (carry_mass_kg / maxf(1.0, max_carry_kg)) * 0.55, 0.0, 1.0)
	var bpm := lerpf(REST_BREATHS_PER_MIN, EXERT_BREATHS_PER_MIN, exertion)
	breath_phase = fmod(breath_phase + (bpm / 60.0) * TAU * dt, TAU)
	chest_pitch_deg = sin(breath_phase) * lerpf(1.2, 3.6, exertion)

func get_procedural_pose_offsets() -> Dictionary:
	return {
		"state": current_state,
		"previous_state": previous_state,
		"blend_weight": blend_weight,
		"playback_speed": playback_speed,
		"lean_roll_deg": lean_roll_deg,
		"lean_pitch_deg": lean_pitch_deg,
		"chest_pitch_deg": chest_pitch_deg,
		"breath_phase": breath_phase,
	}
