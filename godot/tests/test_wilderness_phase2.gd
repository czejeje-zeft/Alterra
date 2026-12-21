extends GutTest

func test_bare_earth_dtm_and_parit_excavation() -> void:
	var terrain := AlterraDiggableTerrain.new()
	add_child_autofree(terrain)
	assert_true(terrain.load_terrain("res://../world/terrain/parcel_1km_dtm_metadata.json", "res://../world/terrain/parcel_1km_dtm_heightmap_16bit.png", 257), "DTM must load")

	var orig_h := terrain.sample_height(0.0, 0.0)
	assert_gt(orig_h, terrain.water_table_m, "Untouched plot ground must sit naturally above groundwater table")
	assert_false(terrain.is_underwater(0.0, 0.0), "Parcel origin must start dry until dug")

	# Player digs a parit / drainage channel 1.8 m deep inside plot land first
	var dig := terrain.excavate(Vector3(0.0, orig_h, 0.0), 6.0, 1.8)
	assert_true(bool(dig["modified"]), "Excavation must modify terrain")
	assert_gt(float(dig["volume_m3"]), 10.0, "Parit must excavate real positive soil volume")
	assert_almost_eq(float(dig["mass_kg"]), float(dig["volume_m3"]) * terrain.soil_density_kg_m3, 0.5, "Soil mass must equal volume * 1600 kg/m3")
	assert_true(bool(dig["exposed_water"]), "Digging 1.8 m deep must expose real groundwater table")
	assert_true(terrain.is_underwater(0.0, 0.0), "Dug parit center must sit below water table")

	# Fill soil back
	var fill := terrain.fill_soil(Vector3(0.0, 0.0, 0.0), 6.0, 1.8)
	assert_true(bool(fill["modified"]))
	assert_gt(terrain.sample_height(0.0, 0.0), terrain.water_table_m, "Filling soil must raise ground back above water table")

func test_wild_kalbar_flora_only_and_clearing() -> void:
	var mgr := AlterraWildernessFloraManager.new()
	add_child_autofree(mgr)
	assert_true(mgr.load_manifest("res://../world/biome/kalbar_parcel_flora.json"), "Flora manifest must load")
	assert_eq(mgr.pre_built_structures, 0, "Plot MUST contain zero pre-built structures")
	assert_gt(mgr.get_total_count(), 2500, "Plot must be richly populated with wild Kalbar flora")

	var counts := mgr.get_species_counts()
	for sp in ["meranti_shorea", "pulai_ramin", "nibung_palm", "mahang_pioneer", "karamunting_semak", "pakis_hutan", "rumput_rawa_semak", "fallen_meranti_log"]:
		assert_gt(int(counts.get(sp, 0)), 10, "Species %s must be present in Kalbar parcel" % sp)

	# Simulate chopping down a Meranti tree inside the plot
	var meranti := mgr.find_nearest_entity(Vector3.ZERO, 300.0, "meranti_shorea")
	assert_false(meranti.is_empty(), "Should locate a Meranti tree")
	var start_active := mgr.get_active_count()
	var res := mgr.clear_entity(String(meranti["id"]))
	assert_true(bool(res["ok"]), "Clearing Meranti must succeed")
	assert_eq(mgr.get_active_count(), start_active - 1, "Active flora count must decrement")
	assert_gt(float(res["mass_kg"]), 100.0, "Harvested Meranti tree must yield realistic timber mass (> 100 kg)")
