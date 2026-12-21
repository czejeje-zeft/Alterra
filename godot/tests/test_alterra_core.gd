extends GutTest

func test_geo_anchor_round_trip_precision() -> void:
	var anchor := AlterraGeoAnchor.new()
	anchor.configure(-6.2088, 106.8456, 12.0, 128.0)
	var sample_local := Vector3(250.0, 18.5, -420.0)
	var wgs: PackedFloat64Array = anchor.local_to_wgs84(sample_local)
	var back := anchor.wgs84_to_local(wgs[0], wgs[1], wgs[2])
	assert_lt(back.distance_to(sample_local), 0.001, "WGS84 round-trip error must be < 1 mm over 500 m")

func test_initial_parcel_and_chunk_streaming() -> void:
	var anchor := AlterraGeoAnchor.new()
	assert_true(anchor.load_from_json("res://../world/geo_anchor.json"), "Should load world/geo_anchor.json")
	assert_true(anchor.configured, "geo_anchor.json should be marked configured")
	assert_almost_eq(anchor.target_area_m2, 64630.31, 0.5)
	assert_almost_eq(anchor.parcel_square_side_m(), 254.2249, 0.01)
	assert_eq(anchor.local_to_chunk(Vector3(0.0, 0.0, 0.0)), Vector2i(0, 0))
	assert_eq(anchor.local_to_chunk(Vector3(130.0, 0.0, -10.0)), Vector2i(1, -1))
	assert_eq(anchor.utm_epsg(), 32749, "Bintang Mas (109.3027 E, -0.2721 S) should map to UTM 49S (EPSG:32749)")

func test_activity_registry_extensibility() -> void:
	var reg := AlterraActivityRegistry.new()
	assert_true(reg.has_activity("crafting"))
	assert_true(reg.has_activity("gardening"))
	assert_true(reg.has_activity("fishing"))
	reg.register_activity("cooking", {"display_name": "Cooking", "uses_thermodynamics": true})
	assert_true(reg.has_activity("cooking"), "Should support registering flexible future activities")

func test_jolt_earth_gravity_config() -> void:
	var g := float(ProjectSettings.get_setting("physics/3d/default_gravity"))
	assert_almost_eq(g, 9.80665, 0.00001, "Project gravity must equal standard Earth gravity")
	assert_eq(int(ProjectSettings.get_setting("physics/common/physics_ticks_per_second")), 120)
	assert_eq(String(ProjectSettings.get_setting("physics/3d/physics_engine")), "Jolt Physics")
