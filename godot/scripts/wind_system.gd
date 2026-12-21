class_name AlterraWindSystem
extends Node

## Publishes live wind, gust wave, elapsed time, and wetness to global shaders
## and provides exact SI aerodynamic drag force (F_d = 0.5 * rho_air * C_d * A * |v_rel| * v_rel).

const AIR_DENSITY_KG_M3: float = 1.225

var weather_engine: AlterraWeatherEngine
var current_wind_dir := Vector2(1.0, 0.0)
var current_wind_speed: float = 2.0
var current_gust_factor: float = 0.25
var _sim_time_s: float = 0.0

func bind_weather(engine: AlterraWeatherEngine) -> void:
	weather_engine = engine

func _process(delta: float) -> void:
	step_wind(delta)

func step_wind(delta: float) -> void:
	_sim_time_s += delta
	var wetness := 0.0
	if weather_engine != null:
		var vel := weather_engine.wind_velocity_m_s
		current_wind_speed = weather_engine.wind_speed_m_s
		current_wind_dir = vel.normalized() if vel.length() > 0.001 else Vector2(1.0, 0.0)
		current_gust_factor = weather_engine.wind_gust_factor
		wetness = weather_engine.soil_wetness

	if DisplayServer.get_name() != "headless":
		RenderingServer.global_shader_parameter_set("alterra_wind_dir", current_wind_dir)
		RenderingServer.global_shader_parameter_set("alterra_wind_speed", current_wind_speed)
		RenderingServer.global_shader_parameter_set("alterra_wind_gust", current_gust_factor)
		RenderingServer.global_shader_parameter_set("alterra_time", _sim_time_s)
		RenderingServer.global_shader_parameter_set("alterra_rain_wetness", wetness)

## Returns local 3D wind vector (m/s) including traveling sinusoidal gust wave.
func sample_wind_at(world_pos: Vector3) -> Vector3:
	var wave := sin(world_pos.x * current_wind_dir.x * 0.16 + world_pos.z * current_wind_dir.y * 0.16 - _sim_time_s * (1.2 + current_wind_speed * 0.14))
	var spd := maxf(0.0, current_wind_speed * (1.0 + current_gust_factor * wave * 0.45))
	return Vector3(current_wind_dir.x * spd, 0.0, current_wind_dir.y * spd)

## Exact quadratic aerodynamic drag force in Newtons (SI).
func compute_wind_drag_force(body_velocity_m_s: Vector3, frontal_area_m2: float, cd: float, world_pos: Vector3 = Vector3.ZERO, override_wind: Vector3 = Vector3.INF) -> Vector3:
	var wind := override_wind if override_wind != Vector3.INF else sample_wind_at(world_pos)
	var v_rel := wind - body_velocity_m_s
	var speed := v_rel.length()
	if speed < 1e-6:
		return Vector3.ZERO
	var mag := 0.5 * AIR_DENSITY_KG_M3 * cd * frontal_area_m2 * speed * speed
	return v_rel * (mag / speed)
