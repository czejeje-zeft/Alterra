extends GutTest

func test_heavy_machinery_catalog_loads_exact_si_specs() -> void:
	var exc := AlterraMiniExcavator.new()
	add_child_autofree(exc)
	assert_true(exc.load_specs(), "Heavy machinery catalog JSON must load")
	assert_almost_eq(exc.mass_kg, 3550.0, 0.1)
	assert_almost_eq(exc.get_ground_pressure_kpa(), 33.73, 0.2, "3.55 t on 1.032 m² tracks must exert ~33.7 kPa")

	var reg := AlterraActivityRegistry.new()
	assert_true(reg.has_activity("heavy_earthworks"))
	assert_true(reg.has_activity("mechanized_concreting"))

func test_mini_excavator_kinematics_peat_pressure_and_trench_dig() -> void:
	var terrain := AlterraDiggableTerrain.new()
	add_child_autofree(terrain)
	assert_true(terrain.load_terrain("res://../world/terrain/parcel_1km_dtm_metadata.json", "res://../world/terrain/parcel_1km_dtm_heightmap_16bit.png", 129))
	terrain.excavate(Vector3(0.0, 2.0, 0.0), 5.0, 1.1)

	var exc := AlterraMiniExcavator.new()
	add_child_autofree(exc)
	exc.load_specs()
	exc.global_position = Vector3(0.0, terrain.sample_height(0.0, 0.0), 0.0)

	# Without timber corduroy mat on saturated Kalbar peat -> BOGGED DOWN!
	var wet_check := exc.evaluate_peat_ground_pressure(terrain, null, false)
	assert_true(bool(wet_check["bogged_down"]), "33.7 kPa excavator must bog down on 20 kPa saturated peat")
	assert_gt(float(wet_check["sinkage_m"]), 0.1)

	# With Ulin/Nibung timber mat -> SAFE, zero sinkage!
	var mat_check := exc.evaluate_peat_ground_pressure(terrain, null, true)
	assert_false(bool(mat_check["bogged_down"]), "Timber corduroy mat must prevent excavator sinking")
	assert_almost_eq(float(mat_check["sinkage_m"]), 0.0, 0.001)

	# 3D FK slew + dig scoop + diesel burn
	exc.set_arm_angles(0.0, 20.0, -70.0, -30.0)
	var tip0 := exc.get_bucket_tip_world()
	exc.set_arm_angles(90.0, 20.0, -70.0, -30.0)
	var tip90 := exc.get_bucket_tip_world()
	assert_gt(tip0.distance_to(tip90), 2.5, "90 deg slew must swing bucket tip laterally")

	var f0 := exc.fuel_level_l
	var scoop := exc.dig_scoop(terrain)
	assert_true(bool(scoop["ok"]))
	assert_gt(float(scoop["bucket_soil_mass_kg"]), 50.0)
	assert_lt(exc.fuel_level_l, f0, "Digging must burn real diesel")
	var dump := exc.dump_bucket(terrain)
	assert_true(bool(dump["ok"]))
	assert_almost_eq(exc.bucket_soil_m3, 0.0, 0.001)

func test_molen_cor_mixing_homogeneity_and_capacity_limit() -> void:
	var craft := AlterraCraftingSystem.new()
	add_child_autofree(craft)
	var mixer := AlterraConcreteMixer.new()
	add_child_autofree(mixer)

	# Oversized batch (>0.24 m³) must be rejected
	var big := mixer.load_batch(200.0, 400.0, 600.0, 100.0)
	assert_false(bool(big["ok"]))
	assert_eq(String(big["reason"]), "exceeds_drum_capacity")

	# Valid 1-sack batch poured early vs mixed full 90 s
	assert_true(bool(mixer.load_batch(50.0, 112.0, 160.0, 25.0)["ok"]))
	mixer.step_mixing(15.0)
	var early := mixer.discharge_batch(craft)
	assert_eq(String(early["quality"]), "under_mixed_weak")

	assert_true(bool(mixer.load_batch(50.0, 112.0, 160.0, 25.0)["ok"]))
	mixer.step_mixing(95.0)
	var full := mixer.discharge_batch(craft)
	assert_eq(String(full["quality"]), "homogeneous")
	assert_gt(float(full["effective_fc_28d_mpa"]), float(early["effective_fc_28d_mpa"]) + 5.0, "90 s mixing must yield stronger concrete than 15 s under-mix")
	assert_lt(mixer.fuel_level_l, 5.5, "Molen mixer must consume diesel")

func test_arco_wheelbarrow_lever_advantage_allows_150kg_solo_haul() -> void:
	var arco := AlterraSiteEquipment.WheelbarrowArco.new()
	var res := arco.load_cargo("cement_portland_50kg", 150.0)
	assert_true(bool(res["ok"]), "150 kg (3 sacks cement) fits inside 180 kg Arco tray")
	assert_lt(arco.get_handle_lift_force_kg(), 65.0, "2nd-class lever lets avatar solo-haul 150 kg (>65 kg raw limit!)")
	assert_true(arco.can_solo_push(65.0))
	assert_false(bool(arco.load_cargo("sand_kapuas_m3", 50.0)["ok"]), "200 kg exceeds 180 kg Arco limit")

func test_stamper_compaction_and_chainsaw_fuel_physics() -> void:
	var stamper := AlterraSiteEquipment.PlateCompactorStamper.new()
	var pos := Vector3(12.3, 2.0, -7.8)
	var p1 := stamper.compact_pass(pos)
	assert_almost_eq(float(p1["bearing_bonus_kpa"]), 4.5, 0.01)
	stamper.compact_pass(pos)
	stamper.compact_pass(pos)
	var p4 := stamper.compact_pass(pos)
	assert_true(bool(p4["fully_compacted"]))
	assert_almost_eq(float(p4["bearing_bonus_kpa"]), 18.0, 0.01)

	var saw := AlterraSiteEquipment.ChainsawTool.new()
	var f0 := saw.fuel_level_l
	var cut := saw.cut_step(30.0)
	assert_true(bool(cut["ok"]))
	assert_almost_eq(float(cut["speed_mult"]), 6.0, 0.01)
	assert_lt(saw.fuel_level_l, f0)
	saw.fuel_level_l = 0.0
	assert_false(bool(saw.cut_step(5.0)["ok"]), "Empty chainsaw tank must stall")
