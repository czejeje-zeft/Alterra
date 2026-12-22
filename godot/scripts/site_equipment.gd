class_name AlterraSiteEquipment
extends RefCounted

## Site equipment physics models for Phase 5B:
##   - WheelbarrowArco: 90 L / 180 kg max payload, 2nd-class lever load factor (0.34x)
##   - PlateCompactorStamper: 90 kg / 15 kN vibratory compactor (+18 kPa over 4 passes)
##   - ChainsawTool: 62 cc / 3.4 kW (6.0x felling speed vs manual axe, real 2-stroke fuel burn)

class WheelbarrowArco extends RefCounted:
	const EMPTY_MASS_KG: float = 16.5
	const MAX_PAYLOAD_KG: float = 180.0
	const LEVER_LOAD_FACTOR: float = 0.34

	var payload_mass_kg: float = 0.0
	var payload_item_id: String = ""

	func load_cargo(item_id: String, mass_kg: float) -> Dictionary:
		if mass_kg <= 0.0:
			return {"ok": false, "reason": "invalid_mass"}
		if payload_mass_kg + mass_kg > MAX_PAYLOAD_KG:
			return {"ok": false, "reason": "overweight", "max_kg": MAX_PAYLOAD_KG}
		payload_item_id = item_id
		payload_mass_kg += mass_kg
		return {"ok": true, "payload_kg": payload_mass_kg, "handle_lift_kg": get_handle_lift_force_kg()}

	func get_handle_lift_force_kg() -> float:
		return (EMPTY_MASS_KG + payload_mass_kg) * LEVER_LOAD_FACTOR

	func can_solo_push(avatar_max_carry_kg: float = 65.0) -> bool:
		return get_handle_lift_force_kg() <= avatar_max_carry_kg

	func unload() -> float:
		var out := payload_mass_kg
		payload_mass_kg = 0.0
		payload_item_id = ""
		return out

class PlateCompactorStamper extends RefCounted:
	const MAX_PASSES: int = 4
	const MAX_BONUS_KPA: float = 18.0
	const FUEL_BURN_L_PER_HR: float = 1.1

	var fuel_level_l: float = 3.6
	var _passes: Dictionary = {}  # cell_key -> int passes

	func _cell_key(pos: Vector3) -> String:
		return "%d_%d" % [int(floor(pos.x)), int(floor(pos.z))]

	func compact_pass(world_pos: Vector3, duration_s: float = 12.0) -> Dictionary:
		if fuel_level_l <= 0.0:
			return {"ok": false, "reason": "out_of_fuel"}
		fuel_level_l = maxf(0.0, fuel_level_l - FUEL_BURN_L_PER_HR * (maxf(0.0, duration_s) / 3600.0))
		var key := _cell_key(world_pos)
		var count: int = min(MAX_PASSES, int(_passes.get(key, 0)) + 1)
		_passes[key] = count
		return {
			"ok": true,
			"passes": count,
			"bearing_bonus_kpa": get_bearing_bonus_kpa(world_pos),
			"fully_compacted": count >= MAX_PASSES,
		}

	func get_bearing_bonus_kpa(world_pos: Vector3) -> float:
		var count: int = int(_passes.get(_cell_key(world_pos), 0))
		return (float(count) / float(MAX_PASSES)) * MAX_BONUS_KPA

class ChainsawTool extends RefCounted:
	const FUEL_TANK_L: float = 0.55
	const FUEL_BURN_L_PER_HR: float = 0.65
	const FELLING_SPEED_MULT: float = 6.0

	var fuel_level_l: float = FUEL_TANK_L

	func refuel(liters: float) -> float:
		fuel_level_l = clampf(fuel_level_l + maxf(0.0, liters), 0.0, FUEL_TANK_L)
		return fuel_level_l

	func cut_step(seconds: float) -> Dictionary:
		var dt := maxf(0.0, seconds)
		var need := FUEL_BURN_L_PER_HR * (dt / 3600.0)
		if fuel_level_l < need or fuel_level_l <= 0.0001:
			fuel_level_l = 0.0
			return {"ok": false, "reason": "out_of_fuel", "speed_mult": 0.0}
		fuel_level_l -= need
		return {"ok": true, "speed_mult": FELLING_SPEED_MULT, "fuel_left_l": fuel_level_l}
