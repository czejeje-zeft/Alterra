extends GutTest

func test_raw_materials_catalog_and_si_mass_accuracy() -> void:
	var db := AlterraMaterialDatabase.new()
	assert_true(db.load_databases(), "Raw materials and recipes JSON must load cleanly")
	assert_eq(db.count_materials(), 30, "Phase 5A catalog must include all 30 authentic Kalbar SI items")
	assert_gte(db.count_recipes(), 12, "Recipes JSON must cover milling, concrete, formwork, and structural modules")

	var cement := db.get_material("cement_portland_50kg")
	assert_almost_eq(float(cement["unit_mass_kg"]), 50.0, 0.001)
	var bata := db.get_material("brick_bata_merah")
	assert_almost_eq(float(bata["unit_mass_kg"]), 1.80, 0.01)
	var ulin := db.get_material("log_ulin")
	assert_true(bool(ulin["rot_resistant_peat"]), "Ulin ironwood must resist Kalbar peat rot")
	assert_gt(float(ulin["density_kg_m3"]), 1000.0, "Ulin density must exceed water (sinks)")

func test_log_milling_conserves_mass_to_planks_and_sawdust() -> void:
	var db := AlterraMaterialDatabase.new()
	assert_true(db.load_databases())
	var craft := AlterraCraftingSystem.new()
	add_child_autofree(craft)
	craft.bind_database(db)

	var log_mass := 198.0
	var res := craft.mill_log("plank_meranti_2x20x400", log_mass, 0.22)
	assert_true(bool(res["ok"]), "Meranti log must mill into sawn planks")
	assert_gt(int(res["count"]), 10, "198 kg Meranti log should yield >10 2x20x400 cm planks")
	assert_almost_eq(float(res["total_out_mass_kg"]), log_mass, 0.01, "Planks + sawdust must conserve 100% of input log mass")
	assert_gt(float(res["sawdust_kg"]), 10.0, "Milling kerf must produce sawdust byproduct")

	# Stockpile recipe conservation check
	craft.add_item("log_meranti", 1.0)
	var cr := craft.craft_recipe("mill_meranti_planks")
	assert_true(bool(cr["ok"]))
	assert_almost_eq(craft.get_total_mass_kg(), 198.0, 0.05, "Stockpile milling recipe must conserve exact 198 kg mass")

func test_concrete_abrams_law_and_28day_curing_curve() -> void:
	var craft := AlterraCraftingSystem.new()
	add_child_autofree(craft)
	# Strong K-225+ mix (w/c = 0.50) vs overly watery weak mix (w/c = 0.85)
	var strong := craft.mix_concrete(100.0, 224.0, 319.0, 50.0)
	var weak := craft.mix_concrete(100.0, 224.0, 319.0, 85.0)
	assert_true(bool(strong["ok"]))
	assert_almost_eq(float(strong["wc_ratio"]), 0.50, 0.001)
	assert_gt(float(strong["fc_28d_mpa"]), 25.0, "w/c=0.50 concrete must achieve >25 MPa strength")
	assert_gt(float(strong["fc_28d_mpa"]), float(weak["fc_28d_mpa"]) + 10.0, "Abrams' Law: excess water must drastically weaken concrete")
	assert_eq(String(weak["workability"]), "too_watery_weak")
	assert_between(float(strong["wet_density_kg_m3"]), 2200.0, 2550.0, "Wet concrete density must match real ~2350-2450 kg/m³")

	# ACI-209 curing curve & formwork strip safety rule
	var struct_sys := AlterraStructuralSystem.new()
	add_child_autofree(struct_sys)
	var eid := struct_sys.place_concrete_element("sloof_test", Vector3.ZERO, 240.0, float(strong["fc_28d_mpa"]), 0.5, 0.0)
	assert_false(struct_sys.can_strip_formwork(eid), "Fresh poured concrete cannot strip formwork on day 0")
	struct_sys.advance_curing_days(1.0)
	assert_false(struct_sys.can_strip_formwork(eid), "Day-1 concrete must remain inside bekisting")
	struct_sys.advance_curing_days(6.0)  # Day 7
	assert_true(struct_sys.can_strip_formwork(eid), "Day-7 concrete (>60% strength) must safely allow formwork strip")
	var s7 := struct_sys.get_element_strength_mpa(eid)
	struct_sys.advance_curing_days(21.0)  # Day 28
	var s28 := struct_sys.get_element_strength_mpa(eid)
	assert_gt(s28, s7, "Strength must keep rising from Day 7 to Day 28")
	assert_almost_eq(s28 / float(strong["fc_28d_mpa"]), 1.0, 0.03, "Day 28 strength must match design fc_28d")

func test_kalbar_peat_bearing_requires_cerucuk_for_heavy_structure() -> void:
	var struct_sys := AlterraStructuralSystem.new()
	add_child_autofree(struct_sys)
	var terrain := AlterraDiggableTerrain.new()
	add_child_autofree(terrain)
	assert_true(terrain.load_terrain("res://../world/terrain/parcel_1km_dtm_metadata.json", "res://../world/terrain/parcel_1km_dtm_heightmap_16bit.png", 129))
	# Excavate slightly so peat is saturated (depth_to_water < 0.8 m)
	terrain.excavate(Vector3(0.0, 2.0, 0.0), 4.0, 1.0)

	# 15 metric ton masonry wall load on 2 m² footing without cerucuk piles -> MUST risk collapse!
	var bare := struct_sys.evaluate_foundation_stability(15000.0, terrain, null, Vector3.ZERO, false, 0, 2.0)
	assert_eq(String(bare["status"]), "collapse_risk", "15 t structure on raw saturated Kalbar peat without cerucuk must fail")
	assert_lt(float(bare["safety_factor"]), 1.0)

	# Same 15 t structure WITH compaction + 20 Nibung cerucuk friction piles -> SAFE!
	var piled := struct_sys.evaluate_foundation_stability(15000.0, terrain, null, Vector3.ZERO, true, 20, 2.0)
	assert_eq(String(piled["status"]), "safe", "Compaction + 20 Nibung cerucuk piles must safely support 15 t load")
	assert_gt(float(piled["safety_factor"]), 1.5)

func test_activity_registry_registers_phase5a_mechanics() -> void:
	var reg := AlterraActivityRegistry.new()
	assert_true(reg.has_activity("sawmill_carpentry"))
	assert_true(reg.has_activity("masonry_concrete"))
	assert_true(reg.has_activity("structural_engineering"))
	assert_true(bool(reg.get_activity("masonry_concrete").get("uses_abrams_law", false)))
