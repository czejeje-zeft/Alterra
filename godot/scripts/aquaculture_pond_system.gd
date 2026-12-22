class_name AlterraAquaculturePondSystem
extends Node

## Real-SI aquaculture pond simulation built strictly on player-dug parit/ponds
## below the Kalbar groundwater table. Enforces real water volume, pH tolerance,
## stocking density limits, FCR feed->biomass conversion, and rain aeration (DO).

var _ponds: Dictionary = {}

func register_dug_pond(
	pond_id: String,
	center_world: Vector3,
	radius_m: float,
	terrain: AlterraDiggableTerrain,
	hydrology: AlterraHydrologySystem = null,
	initial_ph: float = 4.2
) -> Dictionary:
	if terrain == null or radius_m <= 0.5:
		return {"ok": false, "reason": "invalid_input"}
	var wt := terrain.water_table_m
	var samples := 9
	var step := (radius_m * 2.0) / float(samples - 1)
	var cell_area := step * step
	var volume_m3 := 0.0
	var max_depth := 0.0
	var wet_area := 0.0
	for iz in range(samples):
		for ix in range(samples):
			var wx := center_world.x - radius_m + float(ix) * step
			var wz := center_world.z - radius_m + float(iz) * step
			if Vector2(wx - center_world.x, wz - center_world.z).length() > radius_m:
				continue
			var d := maxf(0.0, wt - terrain.sample_height(wx, wz))
			if hydrology != null:
				var w := hydrology.sample_water(wx, wz)
				if bool(w.get("is_submerged", false)):
					d = maxf(d, float(w.get("depth_m", d)))
			if d > 0.01:
				wet_area += cell_area
				volume_m3 += d * cell_area
				max_depth = maxf(max_depth, d)
	if volume_m3 <= 0.1:
		return {"ok": false, "reason": "dry_ground", "volume_m3": volume_m3}
	var pond := {
		"id": pond_id,
		"center_world": center_world,
		"radius_m": radius_m,
		"area_m2": wet_area,
		"volume_m3": volume_m3,
		"max_depth_m": max_depth,
		"ph": initial_ph,
		"do_mg_l": 5.2,
		"fish_spec": {},
		"fish_count": 0,
		"biomass_kg": 0.0,
		"age_days": 0.0,
	}
	_ponds[pond_id] = pond
	return {"ok": true, "volume_m3": volume_m3, "max_depth_m": max_depth, "ph": initial_ph}

func get_pond(pond_id: String) -> Dictionary:
	return _ponds.get(pond_id, {}).duplicate(true)

func lime_pond_water(pond_id: String, dolomite_kg: float) -> Dictionary:
	if not _ponds.has(pond_id):
		return {"ok": false, "reason": "pond_not_found"}
	var p: Dictionary = _ponds[pond_id]
	var dose_kg_m3 := maxf(0.0, dolomite_kg) / maxf(1.0, float(p["volume_m3"]))
	var ph := float(p["ph"])
	var delta := minf(7.2 - ph, dose_kg_m3 * 12.0 * clampf((7.2 - ph) / 3.0, 0.2, 1.0))
	p["ph"] = clampf(ph + delta, 3.2, 7.6)
	_ponds[pond_id] = p
	return {"ok": true, "ph": p["ph"], "ph_delta": delta}

func stock_fish(pond_id: String, fish_spec: Dictionary, count: int) -> Dictionary:
	if not _ponds.has(pond_id):
		return {"ok": false, "reason": "pond_not_found"}
	var p: Dictionary = _ponds[pond_id]
	var min_depth := float(fish_spec.get("min_depth_m", 0.5))
	if float(p["max_depth_m"]) < min_depth:
		return {"ok": false, "reason": "too_shallow", "max_depth_m": p["max_depth_m"], "min_depth_m": min_depth}
	var tol: Array = fish_spec.get("ph_tol", [5.0, 8.0])
	var ph := float(p["ph"])
	if ph < float(tol[0]) or ph > float(tol[1]):
		return {"ok": false, "reason": "ph_out_of_tolerance", "ph": ph}
	var max_fish := int(floor(float(fish_spec.get("max_density_fish_m3", 10.0)) * float(p["volume_m3"])))
	if count <= 0 or count > max_fish:
		return {"ok": false, "reason": "density_exceeded", "max_fish": max_fish}
	p["fish_spec"] = fish_spec.duplicate(true)
	p["fish_count"] = count
	# Initial fingerling biomass (~5% of harvest mass)
	p["biomass_kg"] = float(count) * float(fish_spec.get("harvest_mass_kg", 0.3)) * 0.05
	p["age_days"] = 0.0
	_ponds[pond_id] = p
	return {"ok": true, "fish_count": count, "initial_biomass_kg": p["biomass_kg"], "max_fish": max_fish}

func feed_pond(pond_id: String, pellet_kg: float) -> Dictionary:
	if not _ponds.has(pond_id):
		return {"ok": false, "reason": "pond_not_found"}
	var p: Dictionary = _ponds[pond_id]
	if int(p["fish_count"]) <= 0:
		return {"ok": false, "reason": "no_fish"}
	var sp: Dictionary = p["fish_spec"]
	var fcr := maxf(0.8, float(sp.get("fcr", 1.3)))
	var max_bio := float(p["fish_count"]) * float(sp.get("harvest_mass_kg", 0.3))
	var gain_kg := minf(max_bio - float(p["biomass_kg"]), maxf(0.0, pellet_kg) / fcr)
	p["biomass_kg"] = float(p["biomass_kg"]) + gain_kg
	p["do_mg_l"] = maxf(1.2, float(p["do_mg_l"]) - pellet_kg * 0.025)
	_ponds[pond_id] = p
	return {"ok": true, "biomass_gain_kg": gain_kg, "biomass_kg": p["biomass_kg"], "do_mg_l": p["do_mg_l"]}

func step_pond(dt_days: float, weather: AlterraWeatherEngine = null) -> void:
	var rain := weather.rain_intensity_mm_hr if weather != null else 0.0
	for id in _ponds.keys():
		var p: Dictionary = _ponds[id]
		p["age_days"] = float(p["age_days"]) + maxf(0.0, dt_days)
		# Rain drops aerate dissolved oxygen toward natural tropical equilibrium (~6.2 mg/L)
		var target_do := 6.8 if rain >= 4.0 else 5.4
		p["do_mg_l"] = lerpf(float(p["do_mg_l"]), target_do, clampf(0.3 * dt_days, 0.0, 1.0))
		_ponds[id] = p

func harvest_pond(pond_id: String) -> Dictionary:
	if not _ponds.has(pond_id):
		return {"ok": false, "reason": "pond_not_found"}
	var p: Dictionary = _ponds[pond_id]
	var cnt := int(p["fish_count"])
	var bio := float(p["biomass_kg"])
	p["fish_count"] = 0
	p["biomass_kg"] = 0.0
	_ponds[pond_id] = p
	return {"ok": true, "fish_count": cnt, "biomass_kg": bio}
