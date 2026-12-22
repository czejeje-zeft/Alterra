class_name AlterraStructuralSystem
extends Node

## Concrete curing (ACI-209), Kalbar peat bearing capacity (*cerucuk* friction piles, compaction,
## *sloof* footing load spreading), and static structural safety-factor checks.

const GRAVITY: float = 9.80665
const CERUCUK_FRICTION_CAPACITY_KN: float = 12.0  # 4 m Nibung/Ulin friction pile in peat-clay
const FORMWORK_MIN_AGE_DAYS: float = 3.0
const FORMWORK_MIN_STRENGTH_RATIO: float = 0.40

var elements: Dictionary = {}
var _next_id: int = 1

## ACI-209 Type I Portland Cement strength gain curve: fc(t) = fc_28d * t / (4.0 + 0.85 * t)
static func compute_cured_strength_mpa(fc_28d_mpa: float, age_days: float) -> float:
	if age_days <= 0.0 or fc_28d_mpa <= 0.0:
		return 0.0
	var ratio := age_days / (4.0 + 0.85 * age_days)
	return fc_28d_mpa * ratio

static func compute_cure_ratio(age_days: float) -> float:
	if age_days <= 0.0:
		return 0.0
	return age_days / (4.0 + 0.85 * age_days)

func place_concrete_element(
	name: String,
	world_pos: Vector3,
	mass_kg: float,
	fc_28d_mpa: float,
	footing_area_m2: float = 1.0,
	age_days: float = 0.0
) -> int:
	var id := _next_id
	_next_id += 1
	elements[id] = {
		"id": id,
		"name": name,
		"position": world_pos,
		"mass_kg": mass_kg,
		"fc_28d_mpa": fc_28d_mpa,
		"footing_area_m2": maxf(0.1, footing_area_m2),
		"age_days": maxf(0.0, age_days),
		"formwork_stripped": false,
	}
	return id

func advance_curing_days(delta_days: float) -> void:
	if delta_days <= 0.0:
		return
	for id in elements.keys():
		elements[id]["age_days"] = float(elements[id]["age_days"]) + delta_days

func can_strip_formwork(element_id: int) -> bool:
	if not elements.has(element_id):
		return false
	var el: Dictionary = elements[element_id]
	var age := float(el["age_days"])
	var ratio := compute_cure_ratio(age)
	return age >= FORMWORK_MIN_AGE_DAYS and ratio >= FORMWORK_MIN_STRENGTH_RATIO

func get_element_strength_mpa(element_id: int) -> float:
	if not elements.has(element_id):
		return 0.0
	var el: Dictionary = elements[element_id]
	return compute_cured_strength_mpa(float(el["fc_28d_mpa"]), float(el["age_days"]))

## Kalbar peat bearing capacity in kPa & total allowable load in kN.
func compute_soil_bearing_capacity(
	terrain: AlterraDiggableTerrain,
	hydrology: AlterraHydrologySystem,
	world_pos: Vector3,
	has_compaction: bool = false,
	cerucuk_count: int = 0,
	footing_area_m2: float = 1.0
) -> Dictionary:
	var elev := terrain.sample_height(world_pos.x, world_pos.z) if terrain != null else 1.8
	var wt := terrain.water_table_m if terrain != null else 1.10
	if hydrology != null:
		var w := hydrology.sample_water(world_pos.x, world_pos.z)
		if bool(w.get("is_submerged", false)):
			wt = float(w.get("water_surface_m", wt))

	var depth_to_water := elev - wt
	var base_kpa := 20.0 if depth_to_water < 0.80 else 35.0
	if has_compaction:
		base_kpa += 18.0
	var area := maxf(0.1, footing_area_m2)
	var soil_kn := base_kpa * area
	var pile_kn := float(max(0, cerucuk_count)) * CERUCUK_FRICTION_CAPACITY_KN
	var total_capacity_kn := soil_kn + pile_kn
	return {
		"base_soil_kpa": base_kpa,
		"effective_kpa": total_capacity_kn / area,
		"soil_capacity_kn": soil_kn,
		"cerucuk_capacity_kn": pile_kn,
		"total_capacity_kn": total_capacity_kn,
		"depth_to_water_m": depth_to_water,
	}

func evaluate_foundation_stability(
	dead_load_mass_kg: float,
	terrain: AlterraDiggableTerrain,
	hydrology: AlterraHydrologySystem,
	world_pos: Vector3,
	has_compaction: bool = false,
	cerucuk_count: int = 0,
	footing_area_m2: float = 1.0
) -> Dictionary:
	var load_kn := (maxf(0.0, dead_load_mass_kg) * GRAVITY) / 1000.0
	var cap := compute_soil_bearing_capacity(terrain, hydrology, world_pos, has_compaction, cerucuk_count, footing_area_m2)
	var total_cap_kn := float(cap["total_capacity_kn"])
	var sf := total_cap_kn / maxf(load_kn, 0.001)
	var status := "safe"
	if sf < 1.0:
		status = "collapse_risk"
	elif sf < 1.5:
		status = "marginal_settlement"
	return {
		"dead_load_kn": load_kn,
		"capacity_kn": total_cap_kn,
		"safety_factor": sf,
		"status": status,
		"stress_kpa": load_kn / maxf(0.1, footing_area_m2),
		"effective_bearing_kpa": float(cap["effective_kpa"]),
	}
