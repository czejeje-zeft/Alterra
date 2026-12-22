class_name AlterraSoilChemistry
extends Node

## Real-world Kalbar peatland soil chemistry & water balance per cultivation plot.
## Models acidic raw peat (pH ~3.8), dolomite CaMg(CO3)2 liming asymptote,
## compost NPK/humus enrichment, wood ash K boost, raised bed (bedengan) clearance
## above groundwater table, evapotranspiration, and crop suitability factors.

const RAW_PEAT_PH: float = 3.8
const DEFAULT_N: float = 0.25
const DEFAULT_P: float = 0.18
const DEFAULT_K: float = 0.20
const DEFAULT_ORGANIC_MATTER: float = 0.65
const DEFAULT_MOISTURE: float = 0.55

var _plots: Dictionary = {}

func create_plot(plot_id: String, world_pos: Vector3, area_m2: float = 4.0, raised_bed_height_m: float = 0.0) -> Dictionary:
	var safe_area := maxf(0.25, area_m2)
	var plot := {
		"id": plot_id,
		"world_pos": world_pos,
		"area_m2": safe_area,
		"raised_bed_height_m": maxf(0.0, raised_bed_height_m),
		"ph": RAW_PEAT_PH,
		"n": DEFAULT_N,
		"p": DEFAULT_P,
		"k": DEFAULT_K,
		"organic_matter": DEFAULT_ORGANIC_MATTER,
		"moisture": DEFAULT_MOISTURE,
		"root_clearance_m": 0.50 + maxf(0.0, raised_bed_height_m),
		"waterlog_index": 0.0,
	}
	_plots[plot_id] = plot
	return plot.duplicate(true)

func has_plot(plot_id: String) -> bool:
	return _plots.has(plot_id)

func get_plot(plot_id: String) -> Dictionary:
	return _plots.get(plot_id, {}).duplicate(true)

func build_raised_bed(plot_id: String, height_m: float = 0.35) -> Dictionary:
	if not _plots.has(plot_id):
		return {"ok": false, "reason": "plot_not_found"}
	var p: Dictionary = _plots[plot_id]
	p["raised_bed_height_m"] = maxf(0.0, height_m)
	p["moisture"] = clampf(float(p["moisture"]) - 0.08, 0.15, 0.90)
	_plots[plot_id] = p
	return {"ok": true, "raised_bed_height_m": p["raised_bed_height_m"]}

func apply_dolomite(plot_id: String, mass_kg: float) -> Dictionary:
	if not _plots.has(plot_id):
		return {"ok": false, "reason": "plot_not_found"}
	var p: Dictionary = _plots[plot_id]
	var dose_kg_m2 := maxf(0.0, mass_kg) / float(p["area_m2"])
	var ph := float(p["ph"])
	var delta := minf(7.4 - ph, dose_kg_m2 * 5.0 * clampf((7.4 - ph) / 3.6, 0.15, 1.0))
	p["ph"] = clampf(ph + delta, 3.2, 7.6)
	_plots[plot_id] = p
	return {"ok": true, "dose_kg_m2": dose_kg_m2, "ph_delta": delta, "ph": p["ph"]}

func apply_compost(plot_id: String, mass_kg: float) -> Dictionary:
	if not _plots.has(plot_id):
		return {"ok": false, "reason": "plot_not_found"}
	var p: Dictionary = _plots[plot_id]
	var dose_kg_m2 := maxf(0.0, mass_kg) / float(p["area_m2"])
	p["n"] = clampf(float(p["n"]) + dose_kg_m2 * 0.08, 0.0, 1.0)
	p["p"] = clampf(float(p["p"]) + dose_kg_m2 * 0.06, 0.0, 1.0)
	p["k"] = clampf(float(p["k"]) + dose_kg_m2 * 0.06, 0.0, 1.0)
	p["organic_matter"] = clampf(float(p["organic_matter"]) + dose_kg_m2 * 0.05, 0.0, 1.0)
	var ph := float(p["ph"])
	if ph < 6.5:
		p["ph"] = minf(6.5, ph + minf(0.15, dose_kg_m2 * 0.04))
	_plots[plot_id] = p
	return {"ok": true, "dose_kg_m2": dose_kg_m2, "n": p["n"], "p": p["p"], "k": p["k"], "ph": p["ph"]}

func apply_wood_ash(plot_id: String, mass_kg: float) -> Dictionary:
	if not _plots.has(plot_id):
		return {"ok": false, "reason": "plot_not_found"}
	var p: Dictionary = _plots[plot_id]
	var dose_kg_m2 := maxf(0.0, mass_kg) / float(p["area_m2"])
	p["k"] = clampf(float(p["k"]) + dose_kg_m2 * 0.14, 0.0, 1.0)
	p["p"] = clampf(float(p["p"]) + dose_kg_m2 * 0.04, 0.0, 1.0)
	var ph := float(p["ph"])
	var delta := minf(7.2 - ph, dose_kg_m2 * 1.8 * clampf((7.2 - ph) / 3.4, 0.15, 1.0))
	p["ph"] = clampf(ph + delta, 3.2, 7.6)
	_plots[plot_id] = p
	return {"ok": true, "dose_kg_m2": dose_kg_m2, "k": p["k"], "ph": p["ph"]}

func water_plot(plot_id: String, liters: float) -> Dictionary:
	if not _plots.has(plot_id):
		return {"ok": false, "reason": "plot_not_found"}
	var p: Dictionary = _plots[plot_id]
	var mm := maxf(0.0, liters) / float(p["area_m2"])
	p["moisture"] = clampf(float(p["moisture"]) + mm / 35.0, 0.0, 1.0)
	_plots[plot_id] = p
	return {"ok": true, "mm_added": mm, "moisture": p["moisture"]}

func modify_nutrients(plot_id: String, dn: float, dp: float, dk: float) -> void:
	if not _plots.has(plot_id):
		return
	var p: Dictionary = _plots[plot_id]
	p["n"] = clampf(float(p["n"]) + dn, 0.02, 1.0)
	p["p"] = clampf(float(p["p"]) + dp, 0.02, 1.0)
	p["k"] = clampf(float(p["k"]) + dk, 0.02, 1.0)
	_plots[plot_id] = p

func step_environment(
	dt_hours: float,
	terrain: AlterraDiggableTerrain = null,
	weather: AlterraWeatherEngine = null,
	hydrology: AlterraHydrologySystem = null
) -> void:
	var h := maxf(0.0, dt_hours)
	if h <= 0.0:
		return
	var rain_mm_hr := weather.rain_intensity_mm_hr if weather != null else 0.0
	var temp_c := weather.temperature_c if weather != null else 28.0
	var solar := weather.solar_irradiance_w_m2 if weather != null else 450.0
	# Realistic equatorial daily ET ~3.0–5.0 mm/day (~0.14–0.21 mm/hr mean)
	var et_mm_hr := 0.08 + clampf((temp_c - 20.0) / 18.0, 0.0, 1.0) * 0.08 + clampf(solar / 900.0, 0.0, 1.0) * 0.07

	for id in _plots.keys():
		var p: Dictionary = _plots[id]
		var wp: Vector3 = p["world_pos"]
		var bed_h := float(p["raised_bed_height_m"])
		var wt := terrain.water_table_m if terrain != null else 1.10
		var ground_elev := terrain.sample_height(wp.x, wp.z) if terrain != null else (wt + 0.50)

		if hydrology != null:
			var w := hydrology.sample_water(wp.x, wp.z)
			if bool(w.get("is_submerged", false)):
				wt = maxf(wt, float(w.get("water_surface_m", wt)))

		var clearance := (ground_elev + bed_h) - wt
		p["root_clearance_m"] = clearance

		var net_mm := (rain_mm_hr - et_mm_hr) * h
		var m := clampf(float(p["moisture"]) + net_mm / 35.0, 0.08, 1.0)
		# Capillary rise when roots sit close to water table
		if clearance < 0.25:
			m = maxf(m, clampf(0.95 - clearance * 1.2, 0.72, 1.0))
		p["moisture"] = m

		var wl := 0.0
		if clearance < 0.25:
			wl = clampf((0.25 - clearance) / 0.35, 0.0, 1.0)
		elif clearance >= 0.30 and m <= 0.85:
			wl = 0.0
		elif m > 0.85:
			wl = clampf((m - 0.85) / 0.15 * 0.65, 0.0, 0.65)
		p["waterlog_index"] = wl
		_plots[id] = p

func evaluate_crop_suitability(plot_id: String, species: Dictionary) -> Dictionary:
	if not _plots.has(plot_id):
		return {"ph_factor": 0.0, "moisture_factor": 0.0, "nutrient_factor": 0.0, "waterlog_factor": 0.0, "combined_factor": 0.0}
	var p: Dictionary = _plots[plot_id]
	var ph := float(p["ph"])
	var opt: Array = species.get("ph_opt", [5.5, 6.5])
	var tol: Array = species.get("ph_tol", [4.5, 7.5])
	var opt_lo := float(opt[0])
	var opt_hi := float(opt[1])
	var tol_lo := float(tol[0])
	var tol_hi := float(tol[1])

	var ph_f := 1.0
	if ph < opt_lo:
		if ph >= tol_lo:
			ph_f = lerpf(0.32, 1.0, (ph - tol_lo) / maxf(0.05, opt_lo - tol_lo))
		else:
			ph_f = clampf(0.20 * exp(-(tol_lo - ph) * 2.2), 0.02, 0.20)
	elif ph > opt_hi:
		if ph <= tol_hi:
			ph_f = lerpf(1.0, 0.32, (ph - opt_hi) / maxf(0.05, tol_hi - opt_hi))
		else:
			ph_f = clampf(0.20 * exp(-(ph - tol_hi) * 2.2), 0.02, 0.20)

	var m := float(p["moisture"])
	var moist_f := 1.0
	if m < 0.42:
		moist_f = clampf((m - 0.08) / 0.34, 0.10, 1.0)
	elif m > 0.85 and not bool(species.get("waterlog_tolerant", false)):
		moist_f = clampf(1.0 - (m - 0.85) * 3.0, 0.35, 1.0)

	var mean_npk := (float(p["n"]) + float(p["p"]) + float(p["k"])) / 3.0
	var nut_f := clampf(0.35 + mean_npk * 1.15, 0.35, 1.0)

	var wl := float(p["waterlog_index"])
	var wl_f := 1.0
	if bool(species.get("waterlog_tolerant", false)):
		wl_f = 1.0 - wl * 0.12
	else:
		wl_f = clampf(1.0 - wl * 0.82, 0.12, 1.0)

	var combined := clampf(ph_f * moist_f * nut_f * wl_f, 0.01, 1.0)
	return {
		"ph_factor": ph_f,
		"moisture_factor": moist_f,
		"nutrient_factor": nut_f,
		"waterlog_factor": wl_f,
		"combined_factor": combined,
	}
