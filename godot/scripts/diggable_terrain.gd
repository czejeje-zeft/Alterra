class_name AlterraDiggableTerrain
extends Node3D

## Diggable 1:1 metric bare-earth DTM with real groundwater table (1.10 m MSL)
## and Jolt Physics HeightMapShape3D updates so the player can excavate parit /
## drainage ditches and fill soil in-game with real SI volume & mass accounting.

@export var metadata_path: String = "res://../world/terrain/parcel_1km_dtm_metadata.json"
@export var heightmap_png_path: String = "res://../world/terrain/parcel_1km_dtm_heightmap_16bit.png"
@export var runtime_grid_res: int = 257

var size_m: float = 1024.0
var elev_min_m: float = 0.45
var elev_max_m: float = 2.99
var water_table_m: float = 1.10
var soil_density_kg_m3: float = 1600.0
var is_loaded: bool = false

var _heights := PackedFloat32Array()
var _cell_spacing_m: float = 4.0
var _terrain_body: StaticBody3D
var _terrain_col: CollisionShape3D
var _heightmap_shape: HeightMapShape3D
var _terrain_mesh_inst: MeshInstance3D
var _water_plane: MeshInstance3D

func load_terrain(p_meta_path: String = "", p_png_path: String = "", p_grid_res: int = 0) -> bool:
	if not p_meta_path.is_empty():
		metadata_path = p_meta_path
	if not p_png_path.is_empty():
		heightmap_png_path = p_png_path
	if p_grid_res > 1:
		runtime_grid_res = p_grid_res

	var abs_meta := ProjectSettings.globalize_path(metadata_path)
	var abs_png := ProjectSettings.globalize_path(heightmap_png_path)
	if not FileAccess.file_exists(abs_meta) or not FileAccess.file_exists(abs_png):
		push_error("AlterraDiggableTerrain missing DTM files: %s / %s" % [abs_meta, abs_png])
		return false

	var meta: Variant = JSON.parse_string(FileAccess.get_file_as_string(abs_meta))
	if typeof(meta) != TYPE_DICTIONARY:
		return false

	size_m = float(meta.get("size_m", 1024.0))
	elev_min_m = float(meta.get("elevation_min_m", 0.0))
	elev_max_m = float(meta.get("elevation_max_m", 3.0))
	water_table_m = float(meta.get("water_table_m", 1.10))
	soil_density_kg_m3 = float(meta.get("soil_density_kg_m3", 1600.0))
	_cell_spacing_m = size_m / float(runtime_grid_res - 1)

	var img := Image.load_from_file(abs_png)
	if img == null or img.is_empty():
		push_error("AlterraDiggableTerrain failed to decode 16-bit PNG: %s" % abs_png)
		return false
	var src_w := img.get_width()
	var src_h := img.get_height()
	var span := elev_max_m - elev_min_m

	_heights.resize(runtime_grid_res * runtime_grid_res)
	for rz in range(runtime_grid_res):
		var sy := int(clamp(round(float(rz) / float(runtime_grid_res - 1) * float(src_h - 1)), 0, src_h - 1))
		for rx in range(runtime_grid_res):
			var sx := int(clamp(round(float(rx) / float(runtime_grid_res - 1) * float(src_w - 1)), 0, src_w - 1))
			# In 16-bit grayscale PNGs, row 0 = North (-Z in Godot)
			var norm: float = img.get_pixel(sx, sy).r
			_heights[rz * runtime_grid_res + rx] = elev_min_m + norm * span

	_ensure_nodes()
	_rebuild_collision()
	is_loaded = true
	return true

func _ensure_nodes() -> void:
	if _terrain_body == null:
		_terrain_body = StaticBody3D.new()
		_terrain_body.name = "GroundCollision"
		_terrain_col = CollisionShape3D.new()
		_heightmap_shape = HeightMapShape3D.new()
		_terrain_col.shape = _heightmap_shape
		_terrain_body.add_child(_terrain_col)
		# HeightMapShape3D uses 1.0 m grid spacing; scale X/Z to match real cell spacing
		_terrain_body.scale = Vector3(_cell_spacing_m, 1.0, _cell_spacing_m)
		add_child(_terrain_body)
	if _water_plane == null:
		_water_plane = MeshInstance3D.new()
		_water_plane.name = "GroundwaterTable"
		var pm := PlaneMesh.new()
		pm.size = Vector2(size_m * 1.4, size_m * 1.4)
		_water_plane.mesh = pm
		_water_plane.position = Vector3(0.0, water_table_m, 0.0)
		var wmat := StandardMaterial3D.new()
		wmat.albedo_color = Color(0.11, 0.17, 0.11, 0.82)
		wmat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		wmat.roughness = 0.06
		_water_plane.material_override = wmat
		add_child(_water_plane)

func _rebuild_collision() -> void:
	if _heightmap_shape == null:
		return
	_heightmap_shape.map_width = runtime_grid_res
	_heightmap_shape.map_depth = runtime_grid_res
	_heightmap_shape.map_data = _heights

func _world_to_grid_f(x: float, z: float) -> Vector2:
	var half := size_m * 0.5
	var gx := (x + half) / _cell_spacing_m
	var gz := (z + half) / _cell_spacing_m
	return Vector2(gx, gz)

func sample_height(x: float, z: float) -> float:
	if _heights.is_empty():
		return 0.0
	var g := _world_to_grid_f(x, z)
	var x0 := int(clamp(floor(g.x), 0, runtime_grid_res - 2))
	var z0 := int(clamp(floor(g.y), 0, runtime_grid_res - 2))
	var fx := clampf(g.x - float(x0), 0.0, 1.0)
	var fz := clampf(g.y - float(z0), 0.0, 1.0)
	var h00 := _heights[z0 * runtime_grid_res + x0]
	var h10 := _heights[z0 * runtime_grid_res + x0 + 1]
	var h01 := _heights[(z0 + 1) * runtime_grid_res + x0]
	var h11 := _heights[(z0 + 1) * runtime_grid_res + x0 + 1]
	return lerpf(lerpf(h00, h10, fx), lerpf(h01, h11, fx), fz)

func is_underwater(x: float, z: float) -> bool:
	return sample_height(x, z) < water_table_m

## Excavate a circular parit / hole at world_pos and return exact SI volume & soil mass removed.
func excavate(world_pos: Vector3, radius_m: float, max_depth_m: float) -> Dictionary:
	var cell_area := _cell_spacing_m * _cell_spacing_m
	var center := _world_to_grid_f(world_pos.x, world_pos.z)
	var rad_cells := int(ceil(radius_m / _cell_spacing_m)) + 1
	var cx := int(round(center.x))
	var cz := int(round(center.y))

	var total_vol := 0.0
	var min_h := INF
	var exposed_water := false
	var modified := false

	for dz in range(-rad_cells, rad_cells + 1):
		var gz := cz + dz
		if gz < 0 or gz >= runtime_grid_res:
			continue
		for dx in range(-rad_cells, rad_cells + 1):
			var gx := cx + dx
			if gx < 0 or gx >= runtime_grid_res:
				continue
			var wx := -size_m * 0.5 + float(gx) * _cell_spacing_m
			var wz := -size_m * 0.5 + float(gz) * _cell_spacing_m
			var dist := Vector2(wx - world_pos.x, wz - world_pos.z).length()
			if dist > radius_m:
				continue
			var falloff := 1.0 - (dist / radius_m)
			var delta := max_depth_m * falloff * falloff
			var idx := gz * runtime_grid_res + gx
			var old_h := _heights[idx]
			var new_h := maxf(old_h - delta, -4.0)
			if new_h < old_h:
				_heights[idx] = new_h
				total_vol += (old_h - new_h) * cell_area
				modified = true
			min_h = minf(min_h, new_h)
			if new_h < water_table_m:
				exposed_water = true

	if modified:
		_rebuild_collision()

	return {
		"volume_m3": total_vol,
		"mass_kg": total_vol * soil_density_kg_m3,
		"min_height_m": min_h if min_h < INF else sample_height(world_pos.x, world_pos.z),
		"exposed_water": exposed_water,
		"modified": modified,
	}

## Fill / raise soil mound (e.g., compacted earth bank or foundation pad).
func fill_soil(world_pos: Vector3, radius_m: float, max_add_m: float) -> Dictionary:
	var cell_area := _cell_spacing_m * _cell_spacing_m
	var center := _world_to_grid_f(world_pos.x, world_pos.z)
	var rad_cells := int(ceil(radius_m / _cell_spacing_m)) + 1
	var cx := int(round(center.x))
	var cz := int(round(center.y))

	var total_vol := 0.0
	var max_h := -INF
	var modified := false

	for dz in range(-rad_cells, rad_cells + 1):
		var gz := cz + dz
		if gz < 0 or gz >= runtime_grid_res:
			continue
		for dx in range(-rad_cells, rad_cells + 1):
			var gx := cx + dx
			if gx < 0 or gx >= runtime_grid_res:
				continue
			var wx := -size_m * 0.5 + float(gx) * _cell_spacing_m
			var wz := -size_m * 0.5 + float(gz) * _cell_spacing_m
			var dist := Vector2(wx - world_pos.x, wz - world_pos.z).length()
			if dist > radius_m:
				continue
			var falloff := 1.0 - (dist / radius_m)
			var delta := max_add_m * falloff * falloff
			var idx := gz * runtime_grid_res + gx
			var old_h := _heights[idx]
			var new_h := old_h + delta
			_heights[idx] = new_h
			total_vol += delta * cell_area
			max_h = maxf(max_h, new_h)
			modified = true

	if modified:
		_rebuild_collision()

	return {
		"volume_m3": total_vol,
		"mass_kg": total_vol * soil_density_kg_m3,
		"max_height_m": max_h if max_h > -INF else sample_height(world_pos.x, world_pos.z),
		"modified": modified,
	}
