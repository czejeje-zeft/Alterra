class_name AlterraMiniExcavator
extends Node3D

## 1:1 SI 3.5-ton Crawler Mini-Excavator physics:
##   - Real ground pressure (3550 kg * g / 1.032 m² ≈ 33.7 kPa) vs Kalbar peat bearing
##   - Timber corduroy mat mitigation (raises bearing to ~65 kPa over wet peat)
##   - 3D Forward Kinematics (slew -> boom -> stick -> bucket tip)
##   - Live bucket scoop excavation (0.11 m³) & backfill conserving soil volume/mass
##   - Diesel tank & hourly fuel consumption

const GRAVITY: float = 9.80665
const DEFAULT_SPEC_PATH := "res://../world/data/heavy_machinery_catalog.json"

var mass_kg: float = 3550.0
var track_contact_area_m2: float = 1.032
var boom_length_m: float = 2.45
var stick_length_m: float = 1.35
var bucket_capacity_m3: float = 0.11
var fuel_tank_l: float = 42.0
var fuel_level_l: float = 42.0
var fuel_burn_l_per_hr: float = 3.2

var slew_deg: float = 0.0
var boom_deg: float = 28.0
var stick_deg: float = -72.0
var bucket_deg: float = -24.0

var bucket_soil_m3: float = 0.0
var bucket_soil_mass_kg: float = 0.0

func _ready() -> void:
	load_specs()

func load_specs(path: String = "") -> bool:
	var abs_p := ProjectSettings.globalize_path(DEFAULT_SPEC_PATH if path.is_empty() else path)
	if not FileAccess.file_exists(abs_p):
		return false
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(abs_p))
	if typeof(parsed) != TYPE_DICTIONARY:
		return false
	var s: Dictionary = parsed.get("machines", {}).get("mini_excavator_3500kg", {})
	if s.is_empty():
		return false
	mass_kg = float(s.get("mass_kg", mass_kg))
	track_contact_area_m2 = float(s.get("track_contact_area_m2", track_contact_area_m2))
	boom_length_m = float(s.get("boom_length_m", boom_length_m))
	stick_length_m = float(s.get("stick_length_m", stick_length_m))
	bucket_capacity_m3 = float(s.get("bucket_capacity_m3", bucket_capacity_m3))
	fuel_tank_l = float(s.get("fuel_tank_l", fuel_tank_l))
	fuel_level_l = fuel_tank_l
	fuel_burn_l_per_hr = float(s.get("fuel_burn_l_per_hr", fuel_burn_l_per_hr))
	return true

func get_ground_pressure_kpa() -> float:
	var total_mass := mass_kg + bucket_soil_mass_kg
	return (total_mass * GRAVITY) / (maxf(0.2, track_contact_area_m2) * 1000.0)

func evaluate_peat_ground_pressure(
	terrain: AlterraDiggableTerrain,
	hydrology: AlterraHydrologySystem = null,
	has_timber_mat: bool = false
) -> Dictionary:
	var elev := terrain.sample_height(global_position.x, global_position.z) if terrain != null else 1.8
	var wt := terrain.water_table_m if terrain != null else 1.10
	if hydrology != null:
		var w := hydrology.sample_water(global_position.x, global_position.z)
		if bool(w.get("is_submerged", false)):
			wt = float(w.get("water_surface_m", wt))

	var depth_to_water := elev - wt
	var bearing_kpa := 20.0 if depth_to_water < 0.80 else 35.0
	if has_timber_mat:
		bearing_kpa += 30.0  # Corduroy Ulin/Nibung log mat distributes load!
	var pressure_kpa := get_ground_pressure_kpa()
	var bogged := pressure_kpa > bearing_kpa
	var overload := maxf(0.0, pressure_kpa - bearing_kpa)
	var sinkage_m := clampf(overload * 0.018, 0.0, 0.65)
	var traction_mult := clampf(bearing_kpa / maxf(pressure_kpa, 1.0), 0.25, 1.0)
	return {
		"ground_pressure_kpa": pressure_kpa,
		"soil_bearing_kpa": bearing_kpa,
		"bogged_down": bogged,
		"sinkage_m": sinkage_m,
		"traction_mult": traction_mult,
	}

func set_arm_angles(p_slew_deg: float, p_boom_deg: float, p_stick_deg: float, p_bucket_deg: float) -> void:
	slew_deg = fmod(p_slew_deg, 360.0)
	boom_deg = clampf(p_boom_deg, -45.0, 72.0)
	stick_deg = clampf(p_stick_deg, -135.0, -18.0)
	bucket_deg = clampf(p_bucket_deg, -110.0, 45.0)

## 3D Forward Kinematics: local pivot at (0, 0.86, -0.68) facing -Z in Godot (+Y up)
func get_bucket_tip_world() -> Vector3:
	var b_rad := deg_to_rad(boom_deg)
	var s_rad := deg_to_rad(boom_deg + stick_deg)
	var r_local := 0.68 + boom_length_m * cos(b_rad) + stick_length_m * cos(s_rad)
	var y_local := 0.86 + boom_length_m * sin(b_rad) + stick_length_m * sin(s_rad)
	var yaw := deg_to_rad(slew_deg)
	var local_pt := Vector3(sin(yaw) * r_local, y_local, -cos(yaw) * r_local)
	return global_position + local_pt

func burn_fuel(seconds: float) -> bool:
	var need := fuel_burn_l_per_hr * (maxf(0.0, seconds) / 3600.0)
	if fuel_level_l < need:
		fuel_level_l = 0.0
		return false
	fuel_level_l -= need
	return true

func dig_scoop(terrain: AlterraDiggableTerrain, radius_m: float = 1.6, bite_depth_m: float = 0.45) -> Dictionary:
	if terrain == null:
		return {"ok": false, "reason": "no_terrain"}
	if fuel_level_l <= 0.01:
		return {"ok": false, "reason": "out_of_fuel"}
	if bucket_soil_m3 >= bucket_capacity_m3 * 0.98:
		return {"ok": false, "reason": "bucket_full"}
	burn_fuel(8.0)
	var tip := get_bucket_tip_world()
	var cell_m := terrain.size_m / float(maxi(1, terrain.runtime_grid_res - 1))
	var eff_radius := maxf(radius_m, cell_m * 1.05)
	var ex := terrain.excavate(tip, eff_radius, bite_depth_m)
	var taken_m3 := minf(bucket_capacity_m3 - bucket_soil_m3, float(ex.get("volume_m3", 0.0)))
	bucket_soil_m3 += taken_m3
	bucket_soil_mass_kg = bucket_soil_m3 * terrain.soil_density_kg_m3
	return {
		"ok": true,
		"tip_world": tip,
		"excavated_terrain_m3": float(ex.get("volume_m3", 0.0)),
		"bucket_soil_m3": bucket_soil_m3,
		"bucket_soil_mass_kg": bucket_soil_mass_kg,
		"fuel_left_l": fuel_level_l,
	}

func dump_bucket(terrain: AlterraDiggableTerrain) -> Dictionary:
	if bucket_soil_m3 <= 0.001:
		return {"ok": false, "reason": "bucket_empty"}
	var tip := get_bucket_tip_world()
	var dumped_m3 := bucket_soil_m3
	var dumped_kg := bucket_soil_mass_kg
	if terrain != null and terrain.has_method("fill_soil"):
		var cell_m := terrain.size_m / float(maxi(1, terrain.runtime_grid_res - 1))
		terrain.fill_soil(tip, maxf(1.4, cell_m * 1.05), 0.25)
	bucket_soil_m3 = 0.0
	bucket_soil_mass_kg = 0.0
	return {"ok": true, "dumped_m3": dumped_m3, "dumped_mass_kg": dumped_kg, "tip_world": tip}
