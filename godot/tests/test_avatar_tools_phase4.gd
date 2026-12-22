extends GutTest

func test_parang_clears_kalbar_semak_and_yields_biomass() -> void:
	var world_root := Node3D.new()
	add_child_autofree(world_root)
	var flora := AlterraWildernessFloraManager.new()
	add_child_autofree(flora)
	assert_true(flora.load_manifest("res://../world/biome/kalbar_parcel_flora.json"))
	var tools := AlterraToolSystem.new()
	add_child_autofree(tools)
	tools.equip(AlterraToolSystem.ToolType.PARANG)

	var target := flora.find_nearest_entity(Vector3.ZERO, 300.0, "karamunting_semak")
	assert_false(target.is_empty())
	var tp: Array = target["pos_godot_m"]
	var origin := Vector3(float(tp[0]), float(tp[1]), float(tp[2])) + Vector3(0.0, 0.0, 1.4)
	var res := tools.use_primary(origin, Vector3(0.0, 0.0, -1.0), null, flora, null, world_root)
	assert_true(bool(res["ok"]), "Parang must clear nearby Karamunting bush")
	assert_gt(float(res["mass_kg"]), 0.5, "Cleared bush must yield real biomass mass")

func test_kapak_fells_tree_under_gravity_and_bucks_mass_conserved() -> void:
	var world_root := Node3D.new()
	add_child_autofree(world_root)
	var terrain := AlterraDiggableTerrain.new()
	add_child_autofree(terrain)
	assert_true(terrain.load_terrain("res://../world/terrain/parcel_1km_dtm_metadata.json", "res://../world/terrain/parcel_1km_dtm_heightmap_16bit.png", 129))
	var flora := AlterraWildernessFloraManager.new()
	add_child_autofree(flora)
	assert_true(flora.load_manifest("res://../world/biome/kalbar_parcel_flora.json"))
	var tools := AlterraToolSystem.new()
	add_child_autofree(tools)
	tools.equip(AlterraToolSystem.ToolType.KAPAK)

	var tree_ent := flora.find_nearest_entity(Vector3.ZERO, 300.0, "mahang_pioneer")
	assert_false(tree_ent.is_empty())
	var tp: Array = tree_ent["pos_godot_m"]
	var origin := Vector3(float(tp[0]), float(tp[1]), float(tp[2])) + Vector3(0.0, 0.0, 1.6)
	var felled_res: Dictionary = {}
	for _chop in range(25):
		felled_res = tools.use_primary(origin, Vector3(0.0, 0.0, -1.0), terrain, flora, null, world_root)
		if bool(felled_res.get("felled", false)):
			break
	assert_true(bool(felled_res.get("felled", false)), "Repeated Kapak chops must fell Mahang tree")
	var felled: AlterraFelledTree = felled_res["felled_tree"]
	assert_not_null(felled)
	var start_mass := felled.mass

	# Step Jolt Physics for ~1.0 s (120 ticks) so tree actually tips over under gravity!
	for _f in range(120):
		await get_tree().physics_frame
	var tilt := felled.get_tilt_from_vertical_deg()
	assert_gt(tilt, 20.0, "Felled tree must topple under real gravity (got %.1f deg)" % tilt)

	# Buck felled trunk into physical timber logs -> exact mass conservation!
	var logs := felled.buck_into_logs(1.6)
	assert_gt(logs.size(), 1)
	var sum_mass := 0.0
	for lg in logs:
		sum_mass += lg.mass
		lg.queue_free()
	assert_almost_eq(sum_mass, start_mass, start_mass * 0.02, "Bucking must conserve total timber mass within 2%")

func test_bucked_timber_log_floats_in_dug_parit() -> void:
	var world_root := Node3D.new()
	add_child_autofree(world_root)
	var terrain := AlterraDiggableTerrain.new()
	add_child_autofree(terrain)
	assert_true(terrain.load_terrain("res://../world/terrain/parcel_1km_dtm_metadata.json", "res://../world/terrain/parcel_1km_dtm_heightmap_16bit.png", 129))
	var hydro := AlterraHydrologySystem.new()
	add_child_autofree(hydro)
	hydro.initialize(terrain, null)

	var tools := AlterraToolSystem.new()
	add_child_autofree(tools)
	tools.equip(AlterraToolSystem.ToolType.CANGKUL)
	for _dig in range(6):
		tools.use_primary(Vector3(0.0, 2.0, 1.8), Vector3(0.0, 0.0, -1.0), terrain, null, hydro, world_root)
	for _s in range(40):
		hydro.step_hydrology(0.15, 0.0)
	var w := hydro.sample_water(0.0, 0.0)
	assert_true(bool(w["is_submerged"]), "Cangkul-dug parit must fill with groundwater")
	var surf_y := float(w["water_surface_m"])

	# Drop a light Mahang timber log (rho = 430 kg/m³ < 998.2 kg/m³ water!)
	var log_body := AlterraTimberLog.new()
	add_child_autofree(log_body)
	log_body.configure("mahang_pioneer", 1.8, 0.14, 430.0, hydro)
	log_body.global_position = Vector3(0.0, surf_y + 0.35, 0.0)
	for _f in range(140):
		await get_tree().physics_frame
	assert_gt(log_body.global_position.y, float(terrain.sample_height(0.0, 0.0)) + 0.05, "Low-density Mahang log must float, not sink to bottom")

func test_human_load_encumbrance_and_solo_carry_limit() -> void:
	var avatar := AlterraExplorerAvatar.new()
	add_child_autofree(avatar)
	assert_almost_eq(avatar.get_carry_speed_multiplier(), 1.0, 0.001)

	var light_log := AlterraTimberLog.new()
	add_child_autofree(light_log)
	light_log.configure("mahang_pioneer", 1.2, 0.12, 430.0, null, 25.0)
	var pick := avatar.pickup_log(light_log)
	assert_true(bool(pick["ok"]), "25 kg log must be liftable")
	assert_lt(avatar.get_carry_speed_multiplier(), 0.85, "25 kg load must slow human movement speed")
	assert_true(avatar.drop_carried_log())
	assert_almost_eq(avatar.get_carry_speed_multiplier(), 1.0, 0.001)

	var heavy_log := AlterraTimberLog.new()
	add_child_autofree(heavy_log)
	heavy_log.configure("meranti_shorea", 3.5, 0.25, 680.0, null, 120.0)
	var deny := avatar.pickup_log(heavy_log)
	assert_false(bool(deny["ok"]), "120 kg Meranti log must exceed 65 kg solo carry limit")
	assert_eq(String(deny["reason"]), "too_heavy")

func test_foot_ik_adapts_to_dug_bank_slope() -> void:
	var terrain := AlterraDiggableTerrain.new()
	add_child_autofree(terrain)
	assert_true(terrain.load_terrain("res://../world/terrain/parcel_1km_dtm_metadata.json", "res://../world/terrain/parcel_1km_dtm_heightmap_16bit.png", 257))
	terrain.excavate(Vector3(4.0, 2.0, 0.0), 6.0, 2.4)

	var avatar := AlterraExplorerAvatar.new()
	add_child_autofree(avatar)
	avatar.bind_world(null, null, null, terrain, null, null)
	avatar.global_position = Vector3(2.0, terrain.sample_height(2.0, 0.0), 0.0)
	var ik := avatar.compute_foot_ik_offsets()
	assert_ne(float(ik["left_foot_offset_y"]), float(ik["right_foot_offset_y"]), "Left & right foot IK offsets must differ on sloped dug bank")
	assert_gt(float(ik["slope_deg"]), 5.0, "Slope under avatar on dug parit edge must exceed 5 deg")

func test_fluid_mocap_motion_blending_and_stride_sync() -> void:
	var mc := AlterraAvatarMotionController.new()
	add_child_autofree(mc)
	assert_eq(mc.current_state, AlterraAvatarMotionController.ANIM_IDLE)

	# Transition from Idle -> Walk smoothly (not an instant snap!)
	mc.update_motion(Vector3(0.0, 0.0, -1.8), Vector3(0.0, 0.0, -1.0), 0.0, 65.0, 0.05)
	assert_eq(mc.current_state, AlterraAvatarMotionController.ANIM_WALK)
	assert_gt(mc.blend_weight, 0.0, "Blend weight must advance smoothly on transition")
	assert_lt(mc.blend_weight, 1.0, "Blend weight must crossfade over 0.22s, never instant snap")
	assert_gt(mc.playback_speed, 1.15, "Walk playback rate must sync faster than ref 1.45 m/s at 1.8 m/s")

	# Transition to Jog & verify turn lean + respiratory breathing advance
	var breath0 := mc.breath_phase
	mc.update_motion(Vector3(1.2, 0.0, -3.6), Vector3(0.32, 0.0, -0.95).normalized(), 20.0, 65.0, 0.12)
	assert_eq(mc.current_state, AlterraAvatarMotionController.ANIM_JOG)
	assert_ne(mc.breath_phase, breath0, "Breathing phase must advance dynamically")
	assert_gt(absf(mc.lean_roll_deg), 0.1, "Turning while jogging must produce damped roll banking")
	assert_gt(mc.lean_pitch_deg, 1.0, "Carrying load while moving must lean torso forward")

	# Trigger Parang swing action clip cleanly
	mc.trigger_action(AlterraAvatarMotionController.ANIM_SWING_PARANG, 0.90)
	assert_eq(mc.current_state, AlterraAvatarMotionController.ANIM_SWING_PARANG)
	assert_almost_eq(mc.blend_weight, 0.0, 0.001, "New tool action must start crossfade from 0")

	# Confirm GLB asset exists on disk
	assert_true(FileAccess.file_exists("res://../assets/exports/glb/avatar/alterra_avatar_175cm.glb"), "Animated avatar GLB must exist")

