class_name AlterraActivityRegistry
extends RefCounted

## Extensible registry for second-life physical sandbox activities.
## Allows crafting, gardening, fishing, and any future activity to register
## its real-world tool requirements, physical medium, and SI interaction rules.

var _activities: Dictionary = {}

func _init() -> void:
	register_defaults()

func register_defaults() -> void:
	register_activity("crafting", {
		"display_name": "Crafting & Building",
		"required_tools": ["hand", "hammer", "saw", "workbench"],
		"surface_tags": ["wood", "stone", "metal", "soil"],
		"uses_real_mass": true,
		"uses_structural_load": true,
		"physics_mode": "rigid_joint_assembly",
	})
	register_activity("gardening", {
		"display_name": "Gardening & Cultivation",
		"required_tools": ["shovel", "watering_can", "seeds", "pruner"],
		"surface_tags": ["soil", "compost", "pot"],
		"uses_real_sun_irradiance": true,
		"uses_soil_moisture": true,
		"physics_mode": "environmental_growth_sim",
	})
	register_activity("fishing", {
		"display_name": "Fishing",
		"required_tools": ["fishing_rod", "line", "bobber", "bait"],
		"surface_tags": ["water_fresh", "water_salt"],
		"uses_buoyancy": true,
		"uses_hydrodynamic_drag": true,
		"physics_mode": "catenary_line_buoyancy",
	})

func register_activity(id: String, spec: Dictionary) -> void:
	_activities[id] = spec.duplicate(true)

func has_activity(id: String) -> bool:
	return _activities.has(id)

func get_activity(id: String) -> Dictionary:
	return _activities.get(id, {}).duplicate(true)

func list_activity_ids() -> PackedStringArray:
	var out := PackedStringArray()
	for k in _activities.keys():
		out.append(String(k))
	out.sort()
	return out
