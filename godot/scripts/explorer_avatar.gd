class_name AlterraExplorerAvatar
extends CharacterBody3D

## 1:1 SI real-scale human explorer avatar (height 1.75 m, eye 1.62 m, r 0.30 m, mass 75 kg).
## Obeys Earth gravity (9.80665 m/s²), Jolt trunk/log blocking (zero clipping),
## brush resistance in semak belukar, wading slowdown in water, and drives bush-parting uniform.

const HUMAN_HEIGHT_M: float = 1.75
const HUMAN_RADIUS_M: float = 0.30
const EYE_HEIGHT_M: float = 1.62
const HUMAN_MASS_KG: float = 75.0
const WALK_SPEED_M_S: float = 1.45
const JOG_SPEED_M_S: float = 3.5
const SPRINT_SPEED_M_S: float = 6.2
const JUMP_HEIGHT_M: float = 0.50
const GRAVITY: float = 9.80665

var flora_manager: AlterraWildernessFloraManager
var hydrology: AlterraHydrologySystem
var weather_engine: AlterraWeatherEngine
var camera: Camera3D

var _col: CollisionShape3D
var _yaw: float = 0.0
var _pitch: float = 0.0

func _ready() -> void:
	collision_layer = 1
	collision_mask = 1
	floor_max_angle = deg_to_rad(35.0)
	floor_snap_length = 0.25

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

func bind_world(p_flora: AlterraWildernessFloraManager, p_hydro: AlterraHydrologySystem = null, p_weather: AlterraWeatherEngine = null) -> void:
	flora_manager = p_flora
	hydrology = p_hydro
	weather_engine = p_weather

func move_step(dir_xz: Vector3, speed_m_s: float, delta: float) -> void:
	var flat_dir := Vector3(dir_xz.x, 0.0, dir_xz.z)
	if flat_dir.length() > 1.0:
		flat_dir = flat_dir.normalized()

	var speed_mult := 1.0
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
	if is_on_floor() and Input.is_key_pressed(KEY_SPACE):
		velocity.y = sqrt(2.0 * GRAVITY * JUMP_HEIGHT_M)
	move_step(move, spd, delta)

func _unhandled_input(event: InputEvent) -> void:
	if DisplayServer.get_name() == "headless" or weather_engine == null:
		return
	if event is InputEventKey and event.pressed:
		match event.keycode:
			KEY_1: weather_engine.set_time_scale(1.0)      # 1:1 Real time
			KEY_2: weather_engine.set_time_scale(60.0)     # 1 min / sec
			KEY_3: weather_engine.set_time_scale(600.0)    # 10 min / sec
			KEY_4: weather_engine.set_time_scale(3600.0)   # 1 hour / sec
			KEY_R: weather_engine.sync_to_realtime_wib()
