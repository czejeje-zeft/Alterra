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
	register_activity("sawmill_carpentry", {
		"display_name": "Timber Milling & Carpentry",
		"required_tools": ["hand_saw", "claw_hammer", "spirit_level", "parang"],
		"surface_tags": ["wood", "meranti", "ulin", "nibung"],
		"uses_real_mass": true,
		"conserves_sawdust_mass": true,
		"physics_mode": "mass_conserved_milling",
	})
	register_activity("masonry_concrete", {
		"display_name": "Masonry & Concrete Chemistry",
		"required_tools": ["mason_trowel", "cangkul", "spirit_level", "bekisting"],
		"surface_tags": ["cement", "sand", "gravel", "brick", "batako", "water_fresh"],
		"uses_real_mass": true,
		"uses_abrams_law": true,
		"physics_mode": "hydration_curing_sim",
	})
	register_activity("structural_engineering", {
		"display_name": "Peat Foundations & Structural Load",
		"required_tools": ["cerucuk", "rebar", "formwork", "spirit_level"],
		"surface_tags": ["peat", "soil", "concrete", "steel"],
		"uses_real_mass": true,
		"uses_structural_load": true,
		"physics_mode": "peat_bearing_friction_pile",
	})
	register_activity("heavy_earthworks", {
		"display_name": "Heavy Machinery & Trench Excavation",
		"required_tools": ["mini_excavator", "stamper_kodok", "gerobak_arco", "chainsaw"],
		"surface_tags": ["peat", "soil", "timber_mat"],
		"uses_real_mass": true,
		"uses_ground_pressure": true,
		"uses_fuel_burn": true,
		"physics_mode": "hydraulic_arm_and_peat_pressure",
	})
	register_activity("mechanized_concreting", {
		"display_name": "Mechanized Concrete Mixing (Molen 350L)",
		"required_tools": ["molen_cor_350l", "gerobak_arco", "bekisting", "mason_trowel"],
		"surface_tags": ["cement", "sand", "gravel", "water_fresh"],
		"uses_real_mass": true,
		"uses_abrams_law": true,
		"uses_homogeneity": true,
		"physics_mode": "drum_mixing_hydration_sim",
	})
	register_activity("tropical_agronomy", {
		"display_name": "Kalbar Seed Bank & Peat Agronomy",
		"required_tools": ["watering_can_gembor", "hand_trowel", "pruning_shears", "knapsack_sprayer", "dolomite"],
		"surface_tags": ["peat", "bedengan", "compost", "polybag"],
		"uses_real_sun_irradiance": true,
		"uses_soil_moisture": true,
		"uses_soil_ph": true,
		"physics_mode": "peat_ph_moisture_growth_sim",
	})
	register_activity("livestock_husbandry", {
		"display_name": "Kalbar Livestock Husbandry (LimboAI)",
		"required_tools": ["feed_trough", "water_trough", "pellet_sack"],
		"surface_tags": ["soil", "grass", "shelter", "water_fresh"],
		"uses_real_mass": true,
		"uses_limboai_bt": true,
		"closes_compost_loop": true,
		"physics_mode": "bt_metabolism_compost_sim",
	})
	register_activity("aquaculture_pond", {
		"display_name": "Parit Aquaculture Pond Farming",
		"required_tools": ["pellet_sack", "dolomite", "fishing_rod"],
		"surface_tags": ["water_fresh", "peat_pond"],
		"uses_buoyancy": true,
		"uses_water_ph": true,
		"uses_fcr_biomass": true,
		"physics_mode": "fcr_do_ph_pond_sim",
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
