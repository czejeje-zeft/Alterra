class_name AlterraConcreteMixer
extends Node3D

## Molen Cor 350 L Concrete Mixer physics:
##   - Max batch volume 0.24 m³ inside 350 L rotating drum (24 rpm)
##   - Homogenization progress (0.0 -> 1.0 over 90 s optimal mix time)
##   - Real Abrams' Law fc_28d strength penalty if discharged prematurely

const MAX_BATCH_M3: float = 0.24
const DRUM_RPM: float = 24.0
const OPTIMAL_MIX_TIME_S: float = 90.0
const FUEL_BURN_L_PER_HR: float = 1.4

var fuel_level_l: float = 5.5
var is_loaded: bool = false
var is_running: bool = false
var mix_elapsed_s: float = 0.0
var homogeneity: float = 0.0
var drum_angle_rad: float = 0.0

var _cement_kg: float = 0.0
var _sand_kg: float = 0.0
var _gravel_kg: float = 0.0
var _water_kg: float = 0.0
var _batch_vol_m3: float = 0.0

func load_batch(cement_kg: float, sand_kg: float, gravel_kg: float, water_kg: float) -> Dictionary:
	if is_loaded:
		return {"ok": false, "reason": "drum_already_loaded"}
	if cement_kg <= 0.0 or water_kg <= 0.0:
		return {"ok": false, "reason": "invalid_ingredients"}
	var est_vol := ((cement_kg / 3150.0) + ((sand_kg + gravel_kg) / 2650.0) + (water_kg / 998.2)) * 1.02
	if est_vol > MAX_BATCH_M3:
		return {"ok": false, "reason": "exceeds_drum_capacity", "volume_m3": est_vol, "max_m3": MAX_BATCH_M3}
	_cement_kg = cement_kg
	_sand_kg = sand_kg
	_gravel_kg = gravel_kg
	_water_kg = water_kg
	_batch_vol_m3 = est_vol
	is_loaded = true
	mix_elapsed_s = 0.0
	homogeneity = 0.0
	return {"ok": true, "volume_m3": _batch_vol_m3}

func step_mixing(delta_s: float) -> void:
	if not is_loaded or fuel_level_l <= 0.0:
		is_running = false
		return
	var dt := maxf(0.0, delta_s)
	is_running = true
	fuel_level_l = maxf(0.0, fuel_level_l - FUEL_BURN_L_PER_HR * (dt / 3600.0))
	drum_angle_rad = fmod(drum_angle_rad + (DRUM_RPM / 60.0) * TAU * dt, TAU)
	mix_elapsed_s += dt
	homogeneity = clampf(mix_elapsed_s / OPTIMAL_MIX_TIME_S, 0.0, 1.0)

func discharge_batch(crafting: AlterraCraftingSystem = null) -> Dictionary:
	if not is_loaded:
		return {"ok": false, "reason": "drum_empty"}
	var base_mix: Dictionary
	if crafting != null:
		base_mix = crafting.mix_concrete(_cement_kg, _sand_kg, _gravel_kg, _water_kg)
	else:
		var tmp := AlterraCraftingSystem.new()
		base_mix = tmp.mix_concrete(_cement_kg, _sand_kg, _gravel_kg, _water_kg)
		tmp.free()

	# Incomplete mixing reduces effective 28-day strength realistically
	var mix_factor := 0.45 + 0.55 * homogeneity
	var effective_fc_mpa := float(base_mix.get("fc_28d_mpa", 18.0)) * mix_factor
	var quality := "homogeneous" if homogeneity >= 0.85 else "under_mixed_weak"
	var out_vol := _batch_vol_m3
	if crafting != null:
		crafting.add_item("concrete_wet_m3", out_vol)

	is_loaded = false
	is_running = false
	var h_out := homogeneity
	_cement_kg = 0.0; _sand_kg = 0.0; _gravel_kg = 0.0; _water_kg = 0.0; _batch_vol_m3 = 0.0
	mix_elapsed_s = 0.0; homogeneity = 0.0
	return {
		"ok": true,
		"volume_m3": out_vol,
		"homogeneity": h_out,
		"quality": quality,
		"design_fc_28d_mpa": float(base_mix.get("fc_28d_mpa", 0.0)),
		"effective_fc_28d_mpa": effective_fc_mpa,
		"wc_ratio": float(base_mix.get("wc_ratio", 0.0)),
	}
