extends GutTest

func test_livestock_aquaculture_catalog_loads_all_si_species() -> void:
	var db := AlterraLivestockDatabase.new()
	assert_true(db.load_catalog(), "Livestock/aquaculture catalog JSON must load")
	assert_eq(db.count_livestock(), 4)
	assert_eq(db.count_fish(), 4)
	assert_almost_eq(float(db.get_livestock("sapi_bali")["adult_mass_kg"]), 380.0, 0.1)
	assert_almost_eq(float(db.get_fish("ikan_patin")["harvest_mass_kg"]), 1.25, 0.01)
	assert_almost_eq(float(db.get_fishing_gear("joran_pancing_kalbar")["rod_length_m"]), 2.40, 0.01)

	var reg := AlterraActivityRegistry.new()
	assert_true(reg.has_activity("livestock_husbandry"))
	assert_true(reg.has_activity("aquaculture_pond"))

func test_limboai_behavior_tree_drives_livestock_shelter_drink_and_forage() -> void:
	var db := AlterraLivestockDatabase.new()
	db.load_catalog()

	var hen := AlterraLivestockAgent.new()
	add_child_autofree(hen)
	hen.setup("ayam_kampung", db.get_livestock("ayam_kampung"))
	assert_not_null(hen.bt_player, "Livestock agent must run native LimboAI BTPlayer")

	var weather := AlterraWeatherEngine.new()
	add_child_autofree(weather)
	weather.rain_intensity_mm_hr = 14.0
	assert_eq(hen.tick_ai(0.1, weather, true, true), "seek_shelter", "Rain-averse hen must seek shelter in heavy rain")

	weather.rain_intensity_mm_hr = 0.0
	hen.thirst = 0.80
	hen.hunger = 0.20
	assert_eq(hen.tick_ai(0.1, weather, true, true), "drink_parit", "Thirsty hen must drink from dug parit")
	assert_lt(hen.thirst, 0.80)

	hen.thirst = 0.10
	hen.hunger = 0.78
	assert_eq(hen.tick_ai(0.1, weather, true, true), "forage_feed", "Hungry hen must forage feed trough")
	assert_lt(hen.hunger, 0.78)

	var duck := AlterraLivestockAgent.new()
	add_child_autofree(duck)
	duck.setup("itik_alabio", db.get_livestock("itik_alabio"))
	duck.thirst = 0.10
	duck.hunger = 0.10
	weather.rain_intensity_mm_hr = 14.0
	assert_eq(duck.tick_ai(0.1, weather, true, true), "swim_parit", "Water-loving Borneo duck swims even in tropical rain")

func test_livestock_metabolism_and_manure_to_compost_agronomy_loop() -> void:
	var db := AlterraLivestockDatabase.new()
	db.load_catalog()
	var cow := AlterraLivestockAgent.new()
	add_child_autofree(cow)
	cow.setup("sapi_bali", db.get_livestock("sapi_bali"))

	var met := cow.step_metabolism(24.0, 20.0, 50.0)
	assert_almost_eq(float(met["feed_eaten_kg"]), 11.5, 0.05)
	assert_almost_eq(float(met["milk_gained_l"]), 4.5, 0.05)
	assert_almost_eq(float(met["manure_gained_kg"]), 14.5, 0.05)

	var soil := AlterraSoilChemistry.new()
	add_child_autofree(soil)
	soil.create_plot("veg_bed", Vector3.ZERO, 4.0, 0.35)
	var n0 := float(soil.get_plot("veg_bed")["n"])
	var comp := cow.collect_manure_to_compost(soil, "veg_bed")
	assert_true(bool(comp["ok"]))
	assert_almost_eq(float(comp["compost_kg"]), 14.5 * 0.45, 0.05)
	assert_gt(float(soil.get_plot("veg_bed")["n"]), n0 + 0.10, "Cow manure->compost must visibly enrich garden bed N")
	assert_almost_eq(cow.manure_buffer_kg, 0.0, 0.001)

func test_dug_parit_aquaculture_pond_ph_stocking_and_fcr_biomass() -> void:
	var db := AlterraLivestockDatabase.new()
	db.load_catalog()
	var terrain := AlterraDiggableTerrain.new()
	add_child_autofree(terrain)
	assert_true(terrain.load_terrain("res://../world/terrain/parcel_1km_dtm_metadata.json", "res://../world/terrain/parcel_1km_dtm_heightmap_16bit.png", 129))

	var pond_sys := AlterraAquaculturePondSystem.new()
	add_child_autofree(pond_sys)

	# Dry untouched ground rejected
	assert_false(bool(pond_sys.register_dug_pond("dry", Vector3.ZERO, 5.0, terrain)["ok"]))

	# Excavate a deep fish pond below groundwater table
	terrain.excavate(Vector3(0.0, 2.0, 0.0), 14.0, 2.6)
	var reg := pond_sys.register_dug_pond("kolam_1", Vector3.ZERO, 10.0, terrain, null, 4.2)
	assert_true(bool(reg["ok"]))
	assert_gt(float(reg["volume_m3"]), 20.0)

	# Acidic raw peat water (pH 4.2) rejects Nila (tol 5.5-8.5)
	var nila := db.get_fish("ikan_nila")
	assert_false(bool(pond_sys.stock_fish("kolam_1", nila, 50)["ok"]))

	# Dolomite liming brings pH into optimal band
	var limed := pond_sys.lime_pond_water("kolam_1", float(reg["volume_m3"]) * 0.20)
	assert_gt(float(limed["ph"]), 5.5)
	var stock := pond_sys.stock_fish("kolam_1", nila, 50)
	assert_true(bool(stock["ok"]))

	var f := pond_sys.feed_pond("kolam_1", 13.0)
	assert_almost_eq(float(f["biomass_gain_kg"]), 10.0, 0.1, "13 kg pellets / FCR 1.30 = 10.0 kg fish gain")
	var harv := pond_sys.harvest_pond("kolam_1")
	assert_eq(int(harv["fish_count"]), 50)
	assert_gt(float(harv["biomass_kg"]), 10.5)

func test_fishing_ballistic_cast_archimedes_bobber_catenary_and_line_tension() -> void:
	var db := AlterraLivestockDatabase.new()
	db.load_catalog()
	var fish_sys := AlterraFishingSystem.new()
	add_child_autofree(fish_sys)
	fish_sys.configure_gear(db.get_fishing_gear("joran_pancing_kalbar"))

	var terrain := AlterraDiggableTerrain.new()
	add_child_autofree(terrain)
	assert_true(terrain.load_terrain("res://../world/terrain/parcel_1km_dtm_metadata.json", "res://../world/terrain/parcel_1km_dtm_heightmap_16bit.png", 129))
	# Dig parit 11 m ahead of angler (14 m wide so 129x129 LOD grid captures deep water)
	terrain.excavate(Vector3(0.0, 2.0, -11.0), 14.0, 3.0)
	var cast := fish_sys.simulate_ballistic_cast(Vector3(0.0, 2.8, 0.0), Vector3(0.0, 6.2, -9.2), terrain)
	assert_true(bool(cast["in_water"]), "Ballistic cast must land inside dug parit water")
	assert_gt(float(cast["horizontal_range_m"]), 6.0)

	# Archimedes bobber floats at rest and submerges on Patin bite
	var rest_b := fish_sys.compute_bobber_buoyancy(0.0)
	assert_false(bool(rest_b["is_submerged"]), "Bobber + sinker must float at rest")
	var bite_b := fish_sys.compute_bobber_buoyancy(1.2)
	assert_true(bool(bite_b["is_submerged"]), "Fish strike must submerge pelampung bobber")

	# Catenary slack sag vs taut line
	var slack_pts := fish_sys.compute_catenary_points(Vector3(0, 2.5, 0), Vector3(0, 1.1, -8), 10.5, 10)
	assert_lt(slack_pts[5].y, 1.78, "Slack fishing line must sag downward below chord midpoint")
	var taut_pts := fish_sys.compute_catenary_points(Vector3(0, 2.5, 0), Vector3(0, 1.1, -8), 8.0, 10)
	assert_almost_eq(taut_pts[5].y, 1.80, 0.01, "Taut line midpoint lies on straight chord")

	# Line drag vs break tension (48 N line)
	var patin := db.get_fish("ikan_patin")
	var safe := fish_sys.evaluate_fish_fight(patin, 24.0, 10.0)
	assert_true(bool(safe["landed"]))
	assert_false(bool(safe["line_snapped"]))
	var snap := fish_sys.evaluate_fish_fight(patin, 65.0, 35.0)
	assert_true(bool(snap["line_snapped"]), "Over-tight drag > 48 N must snap monofilament line")
