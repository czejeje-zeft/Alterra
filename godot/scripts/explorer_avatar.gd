class_name AlterraExplorerAvatar
extends CharacterBody3D

## 1:1 SI real-scale human explorer avatar (height 1.75 m, eye 1.62 m, r 0.30 m, mass 75 kg).
## Includes:
##   - Jolt trunk/log blocking (zero clipping)
##   - Biomechanical load encumbrance & solo carry limit (65 kg max)
##   - Two-bone terrain-adaptive Foot IK offsets on uneven peat & dug parit banks
##   - Tool binding (Parang, Kapak, Cangkul), brush resistance, water wading, bush-parting uniform

const HUMAN_HEIGHT_M: float = 1.75
const HUMAN_RADIUS_M: float = 0.30
const EYE_HEIGHT_M: float = 1.62
const HUMAN_MASS_KG: float = 75.0
const MAX_CARRY_MASS_KG: float = 65.0
const WALK_SPEED_M_S: float = 1.45
const JOG_SPEED_M_S: float = 3.5
const SPRINT_SPEED_M_S: float = 6.2
const JUMP_HEIGHT_M: float = 0.50
const GRAVITY: float = 9.80665

var flora_manager: AlterraWildernessFloraManager
var hydrology: AlterraHydrologySystem
var weather_engine: AlterraWeatherEngine
var terrain: AlterraDiggableTerrain
var tool_system: AlterraToolSystem
var world_root: Node3D
var camera: Camera3D

var carried_log: AlterraTimberLog = null
var carried_mass_kg: float = 0.0
var stamina_j: float = 12000.0
var max_stamina_j: float = 12000.0
var third_person: bool = false
var motion_controller: AlterraAvatarMotionController

var _col: CollisionShape3D

func _ready() -> void:
	collision_layer = 1
	collision_mask = 1
	floor_max_angle = deg_to_rad(35.0)
	floor_snap_length = 0.25

	if motion_controller == null:
		motion_controller = AlterraAvatarMotionController.new()
		motion_controller.name = "MotionController"
		add_child(motion_controller)

	if _col == null:
		_col = CollisionShape3D.new()
		var cap := CapsuleShape3D.new()
		cap.radius = HUMAN_RADIUS_M
		cap.height = HUMAN_HEIGHT_M
		_col.shape = cap
		_col.position = Vector3(0.0, HUMAN_HEIGHT_M * 0.5, 0.0)
		add_child(_col)
	if camera == null and DisplayServer.get_name() != "headless":
		camera = Camera3D.new()
		camera.position = Vector3(0.0, EYE_HEIGHT_M, 0.0)
		camera.fov = 65.0
		camera.far = 2500.0
		add_child(camera)

func bind_world(
	p_flora: AlterraWildernessFloraManager,
	p_hydro: AlterraHydrologySystem = null,
	p_weather: AlterraWeatherEngine = null,
	p_terrain: AlterraDiggableTerrain = null,
	p_tools: AlterraToolSystem = null,
	p_world_root: Node3D = null
) -> void:
	flora_manager = p_flora
	hydrology = p_hydro
	weather_engine = p_weather
	terrain = p_terrain
	tool_system = p_tools
	world_root = p_world_root

func get_carry_speed_multiplier() -> float:
	if carried_mass_kg <= 0.01:
		return 1.0
	return clampf(1.0 - 0.55 * (carried_mass_kg / MAX_CARRY_MASS_KG), 0.35, 1.0)

func pickup_log(log_body: AlterraTimberLog) -> Dictionary:
	if carried_log != null:
		return {"ok": false, "reason": "hands_full"}
	if log_body == null or not is_instance_valid(log_body):
		return {"ok": false, "reason": "invalid_log"}
	if log_body.mass > MAX_CARRY_MASS_KG:
		return {"ok": false, "reason": "too_heavy", "mass_kg": log_body.mass, "max_kg": MAX_CARRY_MASS_KG}
	carried_log = log_body
	carried_mass_kg = log_body.mass
	log_body.is_carried = true
	log_body.freeze = true
	log_body.collision_layer = 0
	log_body.collision_mask = 0
	log_body.global_position = global_position + Vector3(0.28, 1.48, 0.0)
	return {"ok": true, "mass_kg": carried_mass_kg, "speed_mult": get_carry_speed_multiplier()}

func drop_carried_log() -> bool:
	if carried_log == null or not is_instance_valid(carried_log):
		carried_log = null
		carried_mass_kg = 0.0
		return false
	var fwd := -global_transform.basis.z.normalized()
	carried_log.global_position = global_position + fwd * 0.95 + Vector3(0.0, 0.85, 0.0)
	carried_log.collision_layer = 2
	carried_log.collision_mask = 3
	carried_log.freeze = false
	carried_log.is_carried = false
	carried_log = null
	carried_mass_kg = 0.0
	return true

## Samples real terrain elevations under left/right feet (±0.14 m lateral) for Foot IK grounding.
func compute_foot_ik_offsets() -> Dictionary:
	if terrain == null:
		return {"left_foot_offset_y": 0.0, "right_foot_offset_y": 0.0, "pelvis_drop_y": 0.0, "slope_deg": 0.0}
	var right_dir := global_transform.basis.x.normalized()
	var l_pos := global_position - right_dir * 0.14
	var r_pos := global_position + right_dir * 0.14
	var h_l := terrain.sample_height(l_pos.x, l_pos.z)
	var h_r := terrain.sample_height(r_pos.x, r_pos.z)
	var off_l := clampf(h_l - global_position.y, -0.45, 0.45)
	var off_r := clampf(h_r - global_position.y, -0.45, 0.45)
	var pelvis_drop := minf(off_l, off_r)
	var slope_deg := rad_to_deg(atan2(absf(h_r - h_l), 0.28))
	return {
		"left_foot_offset_y": off_l,
		"right_foot_offset_y": off_r,
		"pelvis_drop_y": pelvis_drop,
		"slope_deg": slope_deg,
	}

func move_step(dir_xz: Vector3, speed_m_s: float, delta: float) -> void:
	var flat_dir := Vector3(dir_xz.x, 0.0, dir_xz.z)
	if flat_dir.length() > 1.0:
		flat_dir = flat_dir.normalized()

	var speed_mult := get_carry_speed_multiplier()
	if flora_manager != null:
		speed_mult *= (1.0 - flora_manager.get_brush_resistance_at(global_position))
	if hydrology != null:
		var w := hydrology.sample_water(global_position.x, global_position.z)
		if bool(w["is_submerged"]):
			speed_mult *= clampf(1.0 - float(w["depth_m"]) * 0.48, 0.35, 1.0)

	velocity.x = flat_dir.x * speed_m_s * speed_mult
	velocity.z = flat_dir.z * speed_m_s * speed_mult
	if not is_on_floor():
		velocity.y -= GRAVITY * delta
	elif velocity.y < 0.0:
		velocity.y = 0.0

	move_and_slide()

	if carried_log != null and is_instance_valid(carried_log):
		carried_log.global_position = global_position + Vector3(0.28, 1.48, 0.0)

	if motion_controller != null:
		motion_controller.update_motion(velocity, -global_transform.basis.z, carried_mass_kg, MAX_CARRY_MASS_KG, delta)

	if DisplayServer.get_name() != "headless":
		RenderingServer.global_shader_parameter_set("alterra_avatar_pos", global_position)

func _physics_process(delta: float) -> void:
	if DisplayServer.get_name() == "headless":
		return
	var move := Vector3.ZERO
	if Input.is_key_pressed(KEY_W): move -= transform.basis.z
	if Input.is_key_pressed(KEY_S): move += transform.basis.z
	if Input.is_key_pressed(KEY_A): move -= transform.basis.x
	if Input.is_key_pressed(KEY_D): move += transform.basis.x
	var spd := SPRINT_SPEED_M_S if Input.is_key_pressed(KEY_SHIFT) else JOG_SPEED_M_S
	if is_on_floor() and Input.is_key_pressed(KEY_SPACE) and carried_mass_kg <= 45.0:
		velocity.y = sqrt(2.0 * GRAVITY * JUMP_HEIGHT_M)
	move_step(move, spd, delta)

func _unhandled_input(event: InputEvent) -> void:
	if DisplayServer.get_name() == "headless":
		return
	if event is InputEventKey and event.pressed:
		match event.keycode:
			KEY_1:
				if weather_engine: weather_engine.set_time_scale(1.0)
			KEY_2:
				if weather_engine: weather_engine.set_time_scale(60.0)
			KEY_3:
				if weather_engine: weather_engine.set_time_scale(600.0)
			KEY_4:
				if weather_engine: weather_engine.set_time_scale(3600.0)
			KEY_R:
				if weather_engine: weather_engine.sync_to_realtime_wib()
			KEY_5:
				if tool_system: tool_system.equip(AlterraToolSystem.ToolType.HAND)
			KEY_6:
				if tool_system: tool_system.equip(AlterraToolSystem.ToolType.PARANG)
			KEY_7:
				if tool_system: tool_system.equip(AlterraToolSystem.ToolType.KAPAK)
			KEY_8:
				if tool_system: tool_system.equip(AlterraToolSystem.ToolType.CANGKUL)
			KEY_E, KEY_F:
				if tool_system:
					tool_system.use_primary(global_position, -global_transform.basis.z, terrain, flora_manager, hydrology, world_root)
					if motion_controller != null:
						if tool_system.active_tool == AlterraToolSystem.ToolType.CANGKUL:
							motion_controller.trigger_action(AlterraAvatarMotionController.ANIM_DIG_LIFT, 1.35)
						else:
							motion_controller.trigger_action(AlterraAvatarMotionController.ANIM_SWING_PARANG, 0.95)
			KEY_G:
				if carried_log != null:
					drop_carried_log()
				elif tool_system:
					tool_system.use_secondary(global_position, -global_transform.basis.z, terrain)
			KEY_V:
				third_person = not third_person
				if camera != null:
					camera.position = Vector3(0.45, 2.05, 3.2) if third_person else Vector3(0.0, EYE_HEIGHT_M, 0.0)
