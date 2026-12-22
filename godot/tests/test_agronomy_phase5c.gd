extends GutTest

func test_seed_bank_catalog_loads_32_kalbar_species_and_amendments() -> void:
	var db := AlterraSeedBankDatabase.new()
	assert_true(db.load_catalog(), "Seed bank catalog JSON must load")
	assert_eq(db.count_species(), 32, "Catalog must contain 32 Kalbar species")
	assert_eq(db.count_amendments(), 5, "Catalog must contain 5 soil amendments")
	assert_eq(db.list_by_category("fruit_tree").size(), 10)
	assert_eq(db.list_by_category("vegetable").size(), 10)
	assert_eq(db.list_by_category("staple_crop").size(), 4)
	assert_eq(db.list_by_category("spice_herb").size(), 4)
	assert_eq(db.list_by_category("timber_tree").size(), 4)
	assert_true(db.has_species("nanas_kuburaya"))
	assert_true(db.has_species("cabai_rawit"))
	assert_true(db.has_species("kacang_panjang"))
	assert_true(db.has_species("ulin_bibit"))
	assert_gt(db.list_acid_tolerant_species(4.8).size(), 4, "Must include multiple acid-peat tolerant crops")

	var reg := AlterraActivityRegistry.new()
	assert_true(reg.has_activity("tropical_agronomy"))

func test_kalbar_peat_acid_ph_requires_dolomite_for_chili_but_not_pineapple() -> void:
	var db := AlterraSeedBankDatabase.new()
	db.load_catalog()
	var soil := AlterraSoilChemistry.new()
	add_child_autofree(soil)
	soil.create_plot("raw_peat", Vector3.ZERO, 4.0, 0.35)

	var chili := db.get_species("cabai_rawit")
	var pine := db.get_species("nanas_kuburaya")
	var chili_raw := soil.evaluate_crop_suitability("raw_peat", chili)
	var pine_raw := soil.evaluate_crop_suitability("raw_peat", pine)
	assert_lt(float(chili_raw["ph_factor"]), 0.25, "Raw peat pH 3.8 must severely stress chili")
	assert_gt(float(pine_raw["ph_factor"]), 0.50, "Acid-loving Kubu Raya pineapple must tolerate raw peat")

	# Apply 0.45 kg/m² dolomite (1.8 kg on 4 m² plot) -> raises pH from 3.8 into ~5.8-6.4 optimal band
	var lime := soil.apply_dolomite("raw_peat", 1.8)
	assert_true(bool(lime["ok"]))
	var new_ph := float(lime["ph"])
	assert_between(new_ph, 5.7, 6.5, "Dolomite liming must raise peat pH to optimal vegetable band")
	var chili_limed := soil.evaluate_crop_suitability("raw_peat", chili)
	assert_gt(float(chili_limed["ph_factor"]), 0.90, "Limed peat must satisfy chili optimal pH")

func test_raised_bedengan_prevents_waterlogging_above_kalbar_water_table() -> void:
	var terrain := AlterraDiggableTerrain.new()
	add_child_autofree(terrain)
	assert_true(terrain.load_terrain("res://../world/terrain/parcel_1km_dtm_metadata.json", "res://../world/terrain/parcel_1km_dtm_heightmap_16bit.png", 129))

	var wt := terrain.water_table_m
	var orig := terrain.sample_height(0.0, 0.0)
	# Lower patch near groundwater table (only ~0.10 m above water table)
	terrain.excavate(Vector3(0.0, orig, 0.0), 10.0, maxf(0.1, orig - (wt + 0.10)))

	var db := AlterraSeedBankDatabase.new()
	db.load_catalog()
	var soil := AlterraSoilChemistry.new()
	add_child_autofree(soil)
	soil.create_plot("flat", Vector3(0.0, wt + 0.10, 0.0), 4.0, 0.0)
	soil.create_plot("bedengan", Vector3(0.0, wt + 0.10, 0.0), 4.0, 0.35)
	soil.step_environment(2.0, terrain, null, null)

	var chili := db.get_species("cabai_rawit")
	var flat_suit := soil.evaluate_crop_suitability("flat", chili)
	var bed_suit := soil.evaluate_crop_suitability("bedengan", chili)
	assert_gt(float(soil.get_plot("flat")["waterlog_index"]), 0.25, "Flat low peat plot must waterlog near water table")
	assert_almost_eq(float(soil.get_plot("bedengan")["waterlog_index"]), 0.0, 0.01, "0.35 m raised bedengan must clear water table")
	assert_gt(float(bed_suit["waterlog_factor"]), float(flat_suit["waterlog_factor"]) + 0.20)

	# Waterlog-tolerant Kalbar taro (talas) thrives far better than chili on flat wet ground
	var talas_suit := soil.evaluate_crop_suitability("flat", db.get_species("talas_kalbar"))
	assert_gt(float(talas_suit["waterlog_factor"]), float(flat_suit["waterlog_factor"]) + 0.25)

func test_crop_growth_phenology_harvest_yield_and_perennial_regrowth() -> void:
	var db := AlterraSeedBankDatabase.new()
	db.load_catalog()
	var soil := AlterraSoilChemistry.new()
	add_child_autofree(soil)
	var agro := AlterraCropAgronomySystem.new()
	add_child_autofree(agro)
	agro.initialize(db, soil)

	soil.create_plot("garden", Vector3(10.0, 2.0, 10.0), 16.0, 0.35)
	soil.apply_dolomite("garden", 7.2)
	soil.apply_compost("garden", 80.0)
	soil.water_plot("garden", 80.0)

	# Annual kangkung (25 d)
	var pk := agro.plant_seed("garden", "kangkung_darat", Vector3(10.0, 2.0, 10.0))
	assert_true(bool(pk["ok"]))
	var k_id := String(pk["plant_id"])
	# Spacing violation must reject duplicate too close (< 0.20 m)
	assert_false(bool(agro.plant_seed("garden", "kangkung_darat", Vector3(10.05, 2.0, 10.0))["ok"]))
	# Immature harvest rejected
	assert_false(bool(agro.harvest_crop(k_id)["ok"]))

	# Grow kangkung to harvest (refresh moisture moderately)
	for _i in range(9):
		agro.step_growth(5.0)
		soil.water_plot("garden", 25.0)
	assert_eq(String(agro.get_plant(k_id)["stage"]), "harvestable")
	var hk := agro.harvest_crop(k_id)
	assert_true(bool(hk["ok"]))
	assert_false(bool(hk["perennial_regrowth"]))
	assert_gt(float(hk["yield_kg"]), 0.30)
	assert_gt(int(hk["seeds_recovered"]), 6)

	# Perennial Pisang Kepok resets to flowering (0.65) on harvest (keep optimal moisture, no overwatering)
	var pb := agro.plant_seed("garden", "pisang_kepok", Vector3(14.0, 2.0, 12.0))
	var b_id := String(pb["plant_id"])
	soil.apply_compost("garden", 40.0)
	for _i in range(42):
		soil.modify_nutrients("garden", 0.02, 0.01, 0.01)
		soil.water_plot("garden", 0.0)
		agro.step_growth(10.0)
		if float(soil.get_plot("garden")["moisture"]) > 0.80:
			soil.build_raised_bed("garden", 0.35)
	assert_eq(String(agro.get_plant(b_id)["stage"]), "harvestable")
	var hb := agro.harvest_crop(b_id)
	assert_true(bool(hb["ok"]))
	assert_true(bool(hb["perennial_regrowth"]))
	assert_almost_eq(float(agro.get_plant(b_id)["progress"]), 0.65, 0.01)
	assert_eq(String(agro.get_plant(b_id)["stage"]), "flowering")

func test_legume_nitrogen_fixation_and_watering_can_mm_physics() -> void:
	var db := AlterraSeedBankDatabase.new()
	db.load_catalog()
	var soil := AlterraSoilChemistry.new()
	add_child_autofree(soil)
	var agro := AlterraCropAgronomySystem.new()
	add_child_autofree(agro)
	agro.initialize(db, soil)

	soil.create_plot("legume_plot", Vector3(0.0, 2.0, 0.0), 4.0, 0.35)
	var w := soil.water_plot("legume_plot", 10.0)
	assert_almost_eq(float(w["mm_added"]), 2.5, 0.01, "10 L gembor over 4 m² bed must equal exactly 2.5 mm rainfall")

	soil.apply_dolomite("legume_plot", 1.8)
	var n0 := float(soil.get_plot("legume_plot")["n"])
	var p_leg := agro.plant_seed("legume_plot", "kacang_panjang", Vector3(0.0, 2.0, 0.0))
	assert_true(bool(p_leg["ok"]))
	agro.step_growth(15.0)
	var n1 := float(soil.get_plot("legume_plot")["n"])
	assert_gt(n1, n0 + 0.03, "Nitrogen-fixing kacang panjang must enrich soil N")
