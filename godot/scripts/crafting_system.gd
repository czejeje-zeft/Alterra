class_name AlterraCraftingSystem
extends Node

## Real-mass stockpile, mass-conserved timber milling, Abrams' Law concrete mix chemistry,
## and modular construction recipe execution for Alterra Phase 5A.

const RHO_WATER_KG_M3: float = 998.2
const RHO_CEMENT_SG_KG_M3: float = 3150.0
const RHO_AGGREGATE_SG_KG_M3: float = 2650.0
const ABRAMS_A_MPA: float = 96.5
const ABRAMS_B_BASE: float = 7.2

var db: AlterraMaterialDatabase
var stockpile: Dictionary = {}  # item_id -> float quantity

func _ready() -> void:
	if db == null:
		db = AlterraMaterialDatabase.new()
		db.load_databases()

func bind_database(p_db: AlterraMaterialDatabase) -> void:
	db = p_db

func add_item(item_id: String, qty: float) -> void:
	if qty <= 0.0:
		return
	stockpile[item_id] = float(stockpile.get(item_id, 0.0)) + qty

func get_qty(item_id: String) -> float:
	return float(stockpile.get(item_id, 0.0))

func remove_item(item_id: String, qty: float) -> bool:
	if qty <= 0.0:
		return true
	var cur := get_qty(item_id)
	if cur + 1e-6 < qty:
		return false
	var rem := maxf(0.0, cur - qty)
	if rem < 1e-6:
		stockpile.erase(item_id)
	else:
		stockpile[item_id] = rem
	return true

func get_total_mass_kg() -> float:
	if db == null:
		return 0.0
	var total := 0.0
	for id in stockpile.keys():
		total += db.compute_mass_kg(String(id), float(stockpile[id]))
	return total

## Mass-conserved log milling: yields integer sawn products + exact sawdust remainder so
## (count * product_unit_mass + sawdust_kg == log_mass_kg) within floating-point precision.
func mill_log(product_id: String, log_mass_kg: float, kerf_loss_ratio: float = 0.22) -> Dictionary:
	if db == null or not db.has_material(product_id) or log_mass_kg <= 0.0:
		return {"ok": false, "reason": "invalid_input"}
	var prod := db.get_material(product_id)
	var unit_mass := float(prod.get("unit_mass_kg", 0.0))
	if unit_mass <= 0.0:
		return {"ok": false, "reason": "zero_unit_mass"}

	var usable_mass := log_mass_kg * clampf(1.0 - kerf_loss_ratio, 0.45, 0.96)
	var count := int(floor(usable_mass / unit_mass))
	var product_mass := float(count) * unit_mass
	var sawdust_kg := maxf(0.0, log_mass_kg - product_mass)
	return {
		"ok": count > 0,
		"product_id": product_id,
		"count": count,
		"product_mass_kg": product_mass,
		"sawdust_kg": sawdust_kg,
		"total_out_mass_kg": product_mass + sawdust_kg,
		"yield_efficiency": product_mass / maxf(log_mass_kg, 0.001),
	}

## Abrams' Law concrete mix chemistry (w/c ratio -> 28-day compressive strength fc_28d, slump & wet density).
func mix_concrete(cement_kg: float, sand_kg: float, gravel_kg: float, water_kg: float) -> Dictionary:
	if cement_kg <= 0.0 or water_kg <= 0.0 or sand_kg < 0.0 or gravel_kg < 0.0:
		return {"ok": false, "reason": "invalid_mix_mass"}
	var wc_ratio := water_kg / cement_kg
	var total_mass := cement_kg + sand_kg + gravel_kg + water_kg
	# Absolute solid volume + ~2% entrapped air
	var vol_solid := (cement_kg / RHO_CEMENT_SG_KG_M3) + ((sand_kg + gravel_kg) / RHO_AGGREGATE_SG_KG_M3) + (water_kg / RHO_WATER_KG_M3)
	var volume_m3 := vol_solid * 1.02
	var wet_density := total_mass / maxf(volume_m3, 1e-6)
	# Abrams' Law: fc_28d = A / (B ^ (w/c))
	var fc_28d_mpa := clampf(ABRAMS_A_MPA / pow(ABRAMS_B_BASE, wc_ratio), 4.0, 65.0)
	# Approximate workability slump (cm) from w/c ratio
	var slump_cm := clampf((wc_ratio - 0.30) * 38.0, 1.0, 22.0)
	var grade := "K-100"
	if fc_28d_mpa >= 28.0: grade = "K-350"
	elif fc_28d_mpa >= 24.0: grade = "K-300"
	elif fc_28d_mpa >= 20.5: grade = "K-250"
	elif fc_28d_mpa >= 18.0: grade = "K-225"
	elif fc_28d_mpa >= 14.5: grade = "K-175"

	var workability := "optimal"
	if wc_ratio < 0.38: workability = "too_stiff"
	elif wc_ratio > 0.65: workability = "too_watery_weak"

	return {
		"ok": true,
		"wc_ratio": wc_ratio,
		"total_mass_kg": total_mass,
		"volume_m3": volume_m3,
		"wet_density_kg_m3": wet_density,
		"fc_28d_mpa": fc_28d_mpa,
		"slump_cm": slump_cm,
		"grade": grade,
		"workability": workability,
	}

func craft_recipe(recipe_id: String) -> Dictionary:
	if db == null:
		return {"ok": false, "reason": "no_database"}
	var rec := db.get_recipe(recipe_id)
	if rec.is_empty():
		return {"ok": false, "reason": "unknown_recipe"}
	var inputs: Dictionary = rec.get("inputs", {})
	for k in inputs.keys():
		if get_qty(String(k)) + 1e-6 < float(inputs[k]):
			return {"ok": false, "reason": "missing_input", "item_id": String(k)}
	for k in inputs.keys():
		remove_item(String(k), float(inputs[k]))
	var outputs: Dictionary = rec.get("outputs", {})
	for k in outputs.keys():
		add_item(String(k), float(outputs[k]))
	return {"ok": true, "recipe_id": recipe_id, "outputs": outputs.duplicate(true)}
