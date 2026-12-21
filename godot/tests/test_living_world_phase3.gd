extends GutTest

func test_zero_tree_clipping_and_open_world_traversal() -> void:
	var terrain := AlterraDiggableTerrain.new()
	add_child_autofree(terrain)
	assert_true(terrain.load_terrain("res://../world/terrain/parcel_1km_dtm_metadata.json", "res://../world/terrain/parcel_1km_dtm_heightmap_16bit.png", 257))

	var flora := AlterraWildernessFloraManager.new()
	add_child_autofree(flora)
	assert_true(flora.load_manifest("res://../world/biome/kalbar_parcel_flora.json"))
	assert_gt(flora.get_solid_collider_count(), 600, "All solid tree trunks & fallen logs must have Jolt StaticBody3D colliders")

	var avatar := AlterraExplorerAvatar.new()
	add_child_autofree(avatar)
	avatar.bind_world(flora, null, null)

	# Wait for Jolt Physics broadphase registration
	await get_tree().physics_frame
	await get_tree().physics_frame

	# Verify solid blocking on EVERY solid species (zero clipping through trees/logs!)
	for sp in ["meranti_shorea", "pulai_ramin", "nibung_palm", "mahang_pioneer"]:
		var ent := flora.find_nearest_entity(Vector3.ZERO, 300.0, sp)
		assert_false(ent.is_empty(), "Expected entity for species %s" % sp)
		var p_arr: Array = ent["pos_godot_m"]
		var tree_pos := Vector3(float(p_arr[0]), float(p_arr[1]), float(p_arr[2]))
		var trunk_r := maxf(float(ent["trunk_radius_m"]), 0.14)
		var start_pos := tree_pos + Vector3(trunk_r + 1.4, 0.25, 0.0)
		avatar.global_position = start_pos
		avatar.velocity = Vector3.ZERO
		await get_tree().physics_frame

		for _i in range(45):
			avatar.move_step(Vector3(-1.0, 0.0, 0.0), 3.5, 1.0 / 120.0)
			await get_tree().physics_frame

		var dist_xz := Vector2(avatar.global_position.x - tree_pos.x, avatar.global_position.z - tree_pos.z).length()
		var min_allowed := AlterraExplorerAvatar.HUMAN_RADIUS_M + trunk_r - 0.08
		assert_gte(dist_xz, min_allowed, "Avatar clipped into %s! dist=%.3f < min=%.3f" % [sp, dist_xz, min_allowed])

	# Chop down the test Meranti tree and verify avatar walks straight through cleared space
	var target_meranti := flora.find_nearest_entity(Vector3.ZERO, 300.0, "meranti_shorea")
	var mp_arr: Array = target_meranti["pos_godot_m"]
	var m_pos := Vector3(float(mp_arr[0]), float(mp_arr[1]), float(mp_arr[2]))
	var clear_res := flora.clear_entity(String(target_meranti["id"]))
	assert_true(bool(clear_res["ok"]))
	await get_tree().physics_frame
	await get_tree().physics_frame

	avatar.global_position = m_pos + Vector3(1.5, 0.25, 0.0)
	avatar.velocity = Vector3.ZERO
	for _i in range(90):
		avatar.move_step(Vector3(-1.0, 0.0, 0.0), 4.0, 1.0 / 120.0)
		await get_tree().physics_frame
	assert_lt(avatar.global_position.x, m_pos.x - 0.2, "Avatar must walk freely through spot after tree is chopped")

func test_hydrology_seepage_flow_and_buoyancy() -> void:
	var terrain := AlterraDiggableTerrain.new()
	add_child_autofree(terrain)
	assert_true(terrain.load_terrain("res://../world/terrain/parcel_1km_dtm_metadata.json", "res://../world/terrain/parcel_1km_dtm_heightmap_16bit.png", 129))

	var hydro := AlterraHydrologySystem.new()
	add_child_autofree(hydro)
	hydro.initialize(terrain, null)

	# Dig a deep basin at (0, 0) below water table and let heavy rain create a real hydraulic gradient
	terrain.excavate(Vector3(0.0, 2.0, 0.0), 10.0, 2.1)
	# Step Darcy seepage so deep basin fills with groundwater
	for _i in range(50):
		hydro.step_hydrology(0.15, 0.0)
	# Add heavy tropical downpour (25 mm/hr) so higher ground develops runoff gradient into the parit
	for _i in range(10):
		hydro.step_hydrology(0.5, 25.0)

	var deep_w := hydro.sample_water(0.0, 0.0)
	assert_true(bool(deep_w["is_submerged"]), "Dug parit below water table must fill with groundwater")
	assert_gt(float(deep_w["depth_m"]), 0.35, "Excavated trench should hold realistic water depth")

	# Verify exact Archimedes buoyancy for submerged 0.25 m radius sphere (V = 4/3*pi*r^3)
	var r := 0.25
	var v_sphere := (4.0 / 3.0) * PI * r * r * r
	var expected_buoy := AlterraHydrologySystem.WATER_DENSITY_KG_M3 * v_sphere * AlterraHydrologySystem.GRAVITY
	var surf_y := float(deep_w["water_surface_m"])
	var f := hydro.compute_buoyancy_and_drag(Vector3(0.0, surf_y - 0.6, 0.0), r, Vector3.ZERO)
	assert_almost_eq(f.y, expected_buoy, 0.5, "Buoyancy force must match rho_water * V * g")

	# Verify downhill Manning flow velocity generated on sloped bank draining into dug trench
	var edge_w := hydro.sample_water(8.0, 0.0)
	var max_flow := 0.0
	for sx in [0.0, 4.0, 8.0, 12.0, -4.0, -8.0]:
		var sw := hydro.sample_water(sx, 0.0)
		max_flow = maxf(max_flow, (sw["flow_vel_m_s"] as Vector2).length())
	assert_gt(max_flow, 0.001, "Hydraulic gradient draining into dug parit must produce real Manning flow velocity (edge=%s)" % str(edge_w["flow_vel_m_s"]))

func test_real_season_weather_engine_and_time_scale() -> void:
	var weather := AlterraWeatherEngine.new()
	weather.auto_advance = false
	add_child_autofree(weather)
	assert_true(weather.load_climate_profile(), "Must load 5-year Bintang Mas climate profile")

	# Default clock must be true 1:1 real time
	assert_almost_eq(weather.time_scale, 1.0, 0.0001)
	weather.set_datetime(2026, 3, 20, 11, 50, 0) # March equinox solar noon WIB
	var t0 := weather.world_unix_wib
	weather.advance_seconds(10.0)
	assert_almost_eq(weather.world_unix_wib - t0, 10.0, 0.01, "1:1 scale must advance exact 10 s")
	assert_gt(weather.sun_altitude_deg, 84.0, "Equinox noon in Bintang Mas (-0.27° S) must be nearly overhead")

	# Accelerated world clock test (1 hour / sec)
	weather.set_time_scale(3600.0)
	var t1 := weather.world_unix_wib
	weather.advance_seconds(12.0) # jump to ~midnight WIB
	assert_almost_eq(weather.world_unix_wib - t1, 43200.0, 0.1, "3600x scale must advance 12 h in 12 s")
	assert_lt(weather.sun_altitude_deg, -10.0, "Midnight sun must be below horizon")

	# Valid tropical climatology ranges
	assert_between(weather.temperature_c, 19.0, 38.0)
	assert_between(weather.humidity_pct, 50.0, 100.0)
	assert_between(weather.pressure_hpa, 995.0, 1020.0)

func test_wind_system_quadratic_aerodynamic_drag() -> void:
	var wind := AlterraWindSystem.new()
	add_child_autofree(wind)
	# Exact F_d = 0.5 * rho_air * C_d * A * v^2 at v=10 m/s, A=1.0 m^2, Cd=1.05 (cube)
	var f_drag := wind.compute_wind_drag_force(Vector3.ZERO, 1.0, 1.05, Vector3.ZERO, Vector3(10.0, 0.0, 0.0))
	var expected := 0.5 * 1.225 * 1.05 * 1.0 * 100.0
	assert_almost_eq(f_drag.x, expected, 0.01, "Wind drag must match exact SI quadratic equation")
	assert_almost_eq(f_drag.y, 0.0, 0.001)
