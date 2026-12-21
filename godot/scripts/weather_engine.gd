class_name AlterraWeatherEngine
extends Node

## Real-season Bintang Mas, Rasau Jaya (Kubu Raya, Kalbar) dynamic weather engine.
## Loads 5-year Open-Meteo ERA5 climatology and drives a continuous moving-front /
## convective-cell weather simulation with exact equatorial solar ephemeris.
## Supports 1:1 real-time clock (default time_scale = 1.0) or any adjustable speed.

@export var climate_profile_path: String = "res://../world/climate/bintang_mas_climate_profile.json"
@export var time_scale: float = 1.0 # 1.0 = exact 1:1 real time!
@export var auto_advance: bool = true

const LAT_DEG: float = -0.2721116
const LON_DEG: float = 109.3026929
const UTC_OFFSET_H: float = 7.0 # WIB (Asia/Pontianak)

var is_loaded: bool = false
var _monthly: Array = []
var _diurnal: Array = []

# World calendar clock (local WIB time)
var world_unix_wib: float = 0.0
var weather_phase_pos := Vector2(0.0, 0.0) # Advected 2D convective front coordinate

# Live output weather state
var temperature_c: float = 27.0
var humidity_pct: float = 84.0
var pressure_hpa: float = 1010.0
var cloud_cover: float = 0.55 # 0..1
var rain_intensity_mm_hr: float = 0.0
var soil_wetness: float = 0.25 # 0..1 (gradual soak & evaporation)
var fog_density: float = 0.0008
var wind_velocity_m_s := Vector2(2.0, 0.0) # East(+X), South(+Z) in Godot XZ
var wind_speed_m_s: float = 2.0
var wind_gust_factor: float = 0.25
var weather_label: String = "Partly Cloudy"

# Live solar ephemeris outputs
var sun_altitude_deg: float = 45.0
var sun_azimuth_deg: float = 90.0
var sun_direction := Vector3(0.0, 1.0, 0.0) # Vector pointing TOWARD the sun
var solar_irradiance_w_m2: float = 650.0
var sun_color := Color(1.0, 0.96, 0.90)

var _sim_noise: FastNoiseLite
var _elapsed_real_s: float = 0.0

func _ready() -> void:
	_init_noise()
	load_climate_profile()
	if world_unix_wib == 0.0:
		sync_to_realtime_wib()
	evaluate_now(0.0)

func _init_noise() -> void:
	if _sim_noise == null:
		_sim_noise = FastNoiseLite.new()
		_sim_noise.seed = 490272
		_sim_noise.noise_type = FastNoiseLite.TYPE_SIMPLEX_SMOOTH
		_sim_noise.frequency = 0.00025

func load_climate_profile(p_path: String = "") -> bool:
	_init_noise()
	if not p_path.is_empty():
		climate_profile_path = p_path
	var abs_path := ProjectSettings.globalize_path(climate_profile_path)
	if not FileAccess.file_exists(abs_path):
		push_error("AlterraWeatherEngine missing climate profile: %s" % abs_path)
		return false
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(abs_path))
	if typeof(parsed) != TYPE_DICTIONARY:
		return false
	_monthly = parsed.get("monthly", [])
	_diurnal = parsed.get("diurnal_hourly", [])
	is_loaded = _monthly.size() == 12 and _diurnal.size() == 24
	return is_loaded

func set_time_scale(scale: float) -> void:
	time_scale = maxf(0.0, scale)

func sync_to_realtime_wib() -> void:
	var utc_unix := Time.get_unix_time_from_system()
	world_unix_wib = utc_unix + UTC_OFFSET_H * 3600.0
	evaluate_now(0.0)

func set_datetime(year: int, month: int, day: int, hour: int = 12, minute: int = 0, second: int = 0) -> void:
	var d := {
		"year": year,
		"month": clampi(month, 1, 12),
		"day": clampi(day, 1, 31),
		"hour": clampi(hour, 0, 23),
		"minute": clampi(minute, 0, 59),
		"second": clampi(second, 0, 59),
	}
	world_unix_wib = float(Time.get_unix_time_from_datetime_dict(d))
	evaluate_now(0.0)

func get_datetime_dict() -> Dictionary:
	return Time.get_datetime_dict_from_unix_time(int(floor(world_unix_wib)))

func advance_seconds(real_dt: float) -> void:
	var world_dt := real_dt * time_scale
	world_unix_wib += world_dt
	_elapsed_real_s += real_dt
	evaluate_now(world_dt)

func _process(delta: float) -> void:
	if auto_advance and is_loaded:
		advance_seconds(delta)

func _compute_day_of_year(dt: Dictionary) -> int:
	var month_days := [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
	var y := int(dt["year"])
	var is_leap := (y % 4 == 0 and y % 100 != 0) or (y % 400 == 0)
	if is_leap:
		month_days[1] = 29
	var doy := int(dt["day"])
	for i in range(int(dt["month"]) - 1):
		doy += month_days[i]
	return doy

## Exact astronomical solar position for Bintang Mas (NOAA approximation, < 0.2 deg error)
func _update_solar(dt: Dictionary) -> void:
	var doy := float(_compute_day_of_year(dt))
	var local_h := float(dt["hour"]) + float(dt["minute"]) / 60.0 + float(dt["second"]) / 3600.0
	var gamma := TAU / 365.0 * (doy - 1.0 + (local_h - 12.0) / 24.0)
	var eqtime_min := 229.18 * (
		0.000075
		+ 0.001868 * cos(gamma)
		- 0.032077 * sin(gamma)
		- 0.014615 * cos(2.0 * gamma)
		- 0.040849 * sin(2.0 * gamma)
	)
	var decl_rad := (
		0.006918
		- 0.399912 * cos(gamma)
		+ 0.070257 * sin(gamma)
		- 0.006758 * cos(2.0 * gamma)
		+ 0.000907 * sin(2.0 * gamma)
		- 0.002697 * cos(3.0 * gamma)
		+ 0.00148 * sin(3.0 * gamma)
	)
	var time_offset := eqtime_min + 4.0 * LON_DEG - 60.0 * UTC_OFFSET_H
	var tst := local_h * 60.0 + time_offset
	var ha_deg := tst / 4.0 - 180.0
	var ha_rad := deg_to_rad(ha_deg)
	var lat_rad := deg_to_rad(LAT_DEG)

	var sin_alt := clampf(sin(lat_rad) * sin(decl_rad) + cos(lat_rad) * cos(decl_rad) * cos(ha_rad), -1.0, 1.0)
	var alt_rad := asin(sin_alt)
	sun_altitude_deg = rad_to_deg(alt_rad)

	var cos_az := (sin(decl_rad) - sin(lat_rad) * sin_alt) / maxf(cos(lat_rad) * cos(alt_rad), 0.0001)
	var az_rad := acos(clampf(cos_az, -1.0, 1.0))
	if ha_deg > 0.0:
		az_rad = TAU - az_rad
	sun_azimuth_deg = rad_to_deg(az_rad)

	# Godot axes: +X East, +Y Up, -Z North
	sun_direction = Vector3(
		cos(alt_rad) * sin(az_rad),
		sin(alt_rad),
		-cos(alt_rad) * cos(az_rad)
	).normalized()

	var clear_sky_ghi := maxf(0.0, 1080.0 * pow(maxf(sin_alt, 0.0), 1.18))
	var cloud_atten := 1.0 - 0.72 * pow(cloud_cover, 1.6)
	solar_irradiance_w_m2 = clear_sky_ghi * cloud_atten

	# Physical color temperature shift (warm sunrise/sunset -> neutral noon -> overcast cool)
	var day_t := clampf((sun_altitude_deg + 2.0) / 32.0, 0.0, 1.0)
	var warm := Color(1.0, 0.62, 0.34)
	var noon := Color(1.0, 0.96, 0.90)
	var overcast := Color(0.76, 0.82, 0.88)
	sun_color = warm.lerp(noon, day_t).lerp(overcast, cloud_cover * 0.55)

func evaluate_now(world_dt: float = 0.0) -> void:
	_init_noise()
	var dt := get_datetime_dict()
	if not is_loaded:
		_update_solar(dt)
		return

	var m_idx := clampi(int(dt["month"]) - 1, 0, 11)
	var m_info: Dictionary = _monthly[m_idx]
	var h_f := float(dt["hour"]) + float(dt["minute"]) / 60.0 + float(dt["second"]) / 3600.0
	var h0: int = int(floor(h_f)) % 24
	var h1: int = (h0 + 1) % 24
	var hf: float = h_f - floor(h_f)
	var d0: Dictionary = _diurnal[h0]
	var d1: Dictionary = _diurnal[h1]

	# Prevailing seasonal wind vector ("from" meteorological angle -> "to" vector in Godot XZ)
	var dir_from_rad := deg_to_rad(float(m_info.get("wind_dir_from_deg", 180.0)))
	var dir_to := Vector2(-sin(dir_from_rad), cos(dir_from_rad)).normalized()
	var base_w_spd := lerpf(float(d0["wind_speed_m_s"]), float(d1["wind_speed_m_s"]), hf)
	var seasonal_w := float(m_info.get("wind_speed_mean_m_s", base_w_spd))
	var target_w_spd := 0.5 * base_w_spd + 0.5 * seasonal_w

	# Move 2D convective weather front continuously with prevailing wind speed
	weather_phase_pos += dir_to * (target_w_spd * maxf(world_dt, 0.0))
	var t_days := world_unix_wib / 86400.0
	var n_front := (_sim_noise.get_noise_2d(weather_phase_pos.x * 0.15 + t_days * 1800.0, weather_phase_pos.y * 0.15 + 310.0) + 1.0) * 0.5
	var n_cell := (_sim_noise.get_noise_2d(weather_phase_pos.x * 0.45 + t_days * 4800.0, weather_phase_pos.y * 0.45 - 520.0) + 1.0) * 0.5

	var season_rain_p := float(m_info.get("rain_day_prob", 0.55))
	var diurnal_rain_p := lerpf(float(d0["rain_prob"]), float(d1["rain_prob"]), hf)
	var rain_drive := 0.55 * n_front + 0.45 * n_cell
	var rain_threshold := clampf(1.0 - (0.35 + 0.50 * season_rain_p * (0.4 + 1.4 * diurnal_rain_p)), 0.32, 0.85)

	if rain_drive > rain_threshold:
		var excess := clampf((rain_drive - rain_threshold) / maxf(1.0 - rain_threshold, 0.05), 0.0, 1.0)
		var peak_mm_hr := maxf(float(m_info.get("mean_rain_intensity_mm_hr", 4.0)) * 3.8, 12.0)
		rain_intensity_mm_hr = pow(excess, 1.4) * peak_mm_hr
	else:
		rain_intensity_mm_hr = 0.0

	var base_cloud := lerpf(float(d0["cloud_cover_pct"]), float(d1["cloud_cover_pct"]), hf) / 100.0
	cloud_cover = clampf(base_cloud * 0.55 + n_front * 0.45 + (0.28 if rain_intensity_mm_hr > 0.2 else 0.0), 0.08, 1.0)

	var base_temp := lerpf(float(d0["temp_c"]), float(d1["temp_c"]), hf)
	var season_shift := float(m_info.get("temp_mean_c", 26.8)) - 26.8
	temperature_c = base_temp + season_shift - (2.4 if rain_intensity_mm_hr > 1.0 else 0.0)

	var base_hum := lerpf(float(d0["humidity_pct"]), float(d1["humidity_pct"]), hf)
	humidity_pct = clampf(base_hum + (12.0 if rain_intensity_mm_hr > 0.2 else 0.0), 52.0, 100.0)

	var base_pres := lerpf(float(d0["pressure_hpa"]), float(d1["pressure_hpa"]), hf)
	pressure_hpa = base_pres - (3.5 * clampf(rain_intensity_mm_hr / 15.0, 0.0, 1.0))

	# Dynamic wind acceleration during tropical rain squalls
	var gust_noise := (_sim_noise.get_noise_1d(world_unix_wib * 0.12) + 1.0) * 0.5
	var squall_boost := clampf(rain_intensity_mm_hr / 18.0, 0.0, 1.0) * 5.2
	wind_speed_m_s = clampf(target_w_spd * (0.65 + 0.85 * gust_noise) + squall_boost, 0.4, 16.0)
	wind_gust_factor = clampf(0.22 + 0.35 * gust_noise + squall_boost * 0.08, 0.15, 0.95)
	var veer_rad := (_sim_noise.get_noise_1d(t_days * 45.0) * 0.38)
	var v_dir := dir_to.rotated(veer_rad).normalized()
	wind_velocity_m_s = v_dir * wind_speed_m_s

	# Physical soil wetness soaking & evaporation balance
	if world_dt > 0.0:
		var soak_rate := clampf(rain_intensity_mm_hr / 10.0, 0.0, 1.0) * 0.0045
		var evap_rate := (1.0 - humidity_pct / 108.0) * 0.00055 * (1.0 + maxf(0.0, solar_irradiance_w_m2 / 900.0))
		soil_wetness = clampf(soil_wetness + (soak_rate - evap_rate) * world_dt, 0.08, 1.0)
	elif rain_intensity_mm_hr > 0.5:
		soil_wetness = clampf(soil_wetness + 0.15, 0.08, 1.0)

	# Humid equatorial dawn mist + heavy rain haze
	var dawn_mist := clampf(1.0 - abs(h_f - 6.0) / 3.0, 0.0, 1.0) * clampf((humidity_pct - 80.0) / 18.0, 0.0, 1.0)
	fog_density = 0.00045 + dawn_mist * 0.0045 + clampf(rain_intensity_mm_hr / 20.0, 0.0, 1.0) * 0.0065

	if rain_intensity_mm_hr >= 8.0:
		weather_label = "Heavy Tropical Rainstorm"
	elif rain_intensity_mm_hr >= 2.0:
		weather_label = "Rain"
	elif rain_intensity_mm_hr >= 0.2:
		weather_label = "Light Rain"
	elif dawn_mist > 0.35:
		weather_label = "Humid Morning Mist"
	elif cloud_cover > 0.72:
		weather_label = "Overcast"
	elif cloud_cover > 0.38:
		weather_label = "Partly Cloudy"
	else:
		weather_label = "Clear Equatorial Sun"

	_update_solar(dt)
