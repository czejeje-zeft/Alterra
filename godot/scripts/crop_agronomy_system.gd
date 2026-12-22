class_name AlterraCropAgronomySystem
extends Node

## Tropical crop growth, spacing enforcement, phenology stages, legume N-fixation,
## harvest yield scaling, seed recovery, and perennial regrowth simulation.

var db: AlterraSeedBankDatabase
var soil: AlterraSoilChemistry
var _plants: Dictionary = {}
var _next_id: int = 1

func initialize(p_db: AlterraSeedBankDatabase, p_soil: AlterraSoilChemistry) -> void:
	db = p_db
	soil = p_soil

func plant_seed(plot_id: String, species_id: String, world_pos: Vector3) -> Dictionary:
	if db == null or soil == null:
		return {"ok": false, "reason": "not_initialized"}
	if not soil.has_plot(plot_id):
		return {"ok": false, "reason": "plot_not_found"}
	if not db.has_species(species_id):
		return {"ok": false, "reason": "unknown_species"}

	var sp := db.get_species(species_id)
	var min_space := float(sp.get("spacing_m", 0.3))
	for pid in _plants.keys():
		var other: Dictionary = _plants[pid]
		if String(other["plot_id"]) != plot_id:
			continue
		var d := Vector2(world_pos.x - other["world_pos"].x, world_pos.z - other["world_pos"].z).length()
		if d < min_space * 0.99:
			return {"ok": false, "reason": "spacing_violation", "min_spacing_m": min_space, "distance_m": d}

	var id := "plant_%d" % _next_id
	_next_id += 1
	var plant := {
		"id": id,
		"plot_id": plot_id,
		"species_id": species_id,
		"world_pos": world_pos,
		"stage": "seed",
		"progress": 0.0,
		"health": 1.0,
		"age_days": 0.0,
		"harvest_count": 0,
	}
	_plants[id] = plant
	return {"ok": true, "plant_id": id, "plant": plant.duplicate(true)}

func get_plant(plant_id: String) -> Dictionary:
	return _plants.get(plant_id, {}).duplicate(true)

func _stage_for_progress(p: float) -> String:
	if p < 0.12:
		return "seed"
	if p < 0.28:
		return "germinating"
	if p < 0.65:
		return "vegetative"
	if p < 1.0:
		return "flowering"
	return "harvestable"

func step_growth(
	dt_days: float,
	weather: AlterraWeatherEngine = null,
	terrain: AlterraDiggableTerrain = null,
	hydrology: AlterraHydrologySystem = null
) -> void:
	if db == null or soil == null or dt_days <= 0.0:
		return

	# Step soil environment gently (use weather if present; otherwise apply mild diurnal step)
	if weather != null or terrain != null or hydrology != null:
		soil.step_environment(dt_days * 24.0, terrain, weather, hydrology)

	var solar := weather.solar_irradiance_w_m2 if weather != null else 520.0
	for id in _plants.keys():
		var pl: Dictionary = _plants[id]
		var sp := db.get_species(String(pl["species_id"]))
		var plot_id := String(pl["plot_id"])
		var suit := soil.evaluate_crop_suitability(plot_id, sp)
		var comb := float(suit["combined_factor"])

		var light_opt := maxf(200.0, float(sp.get("light_opt_w_m2", 520.0)))
		var light_f := clampf(solar / light_opt, 0.35, 1.0)
		if bool(sp.get("shade_tolerant", false)):
			light_f = maxf(light_f, 0.78)

		var mature_days := maxf(1.0, float(sp.get("mature_days", 60.0)))
		var prog := float(pl["progress"]) + (dt_days / mature_days) * comb * light_f
		pl["progress"] = clampf(prog, 0.0, 1.0)
		pl["age_days"] = float(pl["age_days"]) + dt_days
		pl["stage"] = _stage_for_progress(float(pl["progress"]))

		var h := float(pl["health"])
		if comb >= 0.45:
			h = minf(1.0, h + 0.02 * dt_days)
		else:
			h = maxf(0.10, h - (0.45 - comb) * 0.08 * dt_days)
		pl["health"] = h
		_plants[id] = pl

		if bool(sp.get("nitrogen_fixer", false)):
			soil.modify_nutrients(plot_id, 0.004 * dt_days, -0.0006 * dt_days, -0.0006 * dt_days)
		else:
			soil.modify_nutrients(plot_id, -0.0015 * dt_days, -0.0008 * dt_days, -0.0008 * dt_days)

func harvest_crop(plant_id: String) -> Dictionary:
	if not _plants.has(plant_id):
		return {"ok": false, "reason": "plant_not_found"}
	var pl: Dictionary = _plants[plant_id]
	if float(pl["progress"]) < 1.0:
		return {"ok": false, "reason": "not_mature", "progress": float(pl["progress"])}

	var sp := db.get_species(String(pl["species_id"]))
	var yield_kg := float(sp.get("yield_kg", 1.0)) * clampf(float(pl["health"]), 0.25, 1.0)
	var seeds := maxi(1, int(round(float(sp.get("seeds_per_harvest", 4)) * clampf(float(pl["health"]), 0.4, 1.0))))
	var is_perennial := bool(sp.get("perennial", false))
	pl["harvest_count"] = int(pl["harvest_count"]) + 1

	if is_perennial:
		pl["progress"] = 0.65
		pl["stage"] = "flowering"
		_plants[plant_id] = pl
	else:
		_plants.erase(plant_id)

	return {
		"ok": true,
		"species_id": String(sp["id"]),
		"yield_kg": yield_kg,
		"seeds_recovered": seeds,
		"perennial_regrowth": is_perennial,
	}
