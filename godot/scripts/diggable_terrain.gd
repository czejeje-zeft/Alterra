class_name AlterraDiggableTerrain
extends Node3D

## Upgraded Phase 3 diggable 1:1 bare-earth DTM with:
##   - 8x8 dirty-flagged chunk visual meshes bound to 2K 4-layer kalbar_terrain_pbr.gdshader
##   - Vertex color channels: R=excavation_depth, G=groundwater_wetness, B=submerged_silt, A=bush_vs_forest
##   - Live Jolt Physics HeightMapShape3D updates
##   - Exact SI volume & mass accounting (rho_soil = 1600 kg/m³)

@export var metadata_path: String = "res://../world/terrain/parcel_1km_dtm_metadata.json"
@export var heightmap_png_path: String = "res://../world/terrain/parcel_1km_dtm_heightmap_16bit.png"
@export var splatmap_png_path: String = "res://../world/terrain/parcel_1km_splatmap_rgba.png"
@export var runtime_grid_res: int = 257
@export var chunks_per_axis: int = 8

var size_m: float = 1024.0
var elev_min_m: float = 0.45
var elev_max_m: float = 2.99
var water_table_m: float = 1.10
var soil_density_kg_m3: float = 1600.0
var is_loaded: bool = false

var _heights := PackedFloat32Array()
var _orig_heights := PackedFloat32Array()
var _bush_weights := PackedFloat32Array()
var _cell_spacing_m: float = 4.0
var _terrain_body: StaticBody3D
var _terrain_col: CollisionShape3D
var _heightmap_shape: HeightMapShape3D
var _chunk_meshes: Array[MeshInstance3D] = []
var _terrain_mat: ShaderMaterial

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
		return false
	var src_w := img.get_width()
	var src_h := img.get_height()
	var span := elev_max_m - elev_min_m

	var abs_splat := ProjectSettings.globalize_path(splatmap_png_path)
	var splat_img: Image = Image.load_from_file(abs_splat) if FileAccess.file_exists(abs_splat) else null

	_heights.resize(runtime_grid_res * runtime_grid_res)
	_orig_heights.resize(runtime_grid_res * runtime_grid_res)
	_bush_weights.resize(runtime_grid_res * runtime_grid_res)
	for rz in range(runtime_grid_res):
		var sy := int(clamp(round(float(rz) / float(runtime_grid_res - 1) * float(src_h - 1)), 0, src_h - 1))
		for rx in range(runtime_grid_res):
			var sx := int(clamp(round(float(rx) / float(runtime_grid_res - 1) * float(src_w - 1)), 0, src_w - 1))
			var norm: float = img.get_pixel(sx, sy).r
			var h := elev_min_m + norm * span
			var idx := rz * runtime_grid_res + rx
			_heights[idx] = h
			_orig_heights[idx] = h
			_bush_weights[idx] = splat_img.get_pixel(sx, sy).g if splat_img != null else 0.5

	_ensure_nodes()
	_rebuild_collision()
	if DisplayServer.get_name() != "headless":
		_build_all_visual_chunks()
	is_loaded = true
	return true

func _load_tex(filename: String) -> ImageTexture:
	var path := ProjectSettings.globalize_path("res://../assets/textures/kalbar/" + filename)
	if not FileAccess.file_exists(path):
		return null
	var im := Image.load_from_file(path)
	if im == null or im.is_empty():
		return null
	im.generate_mipmaps()
	return ImageTexture.create_from_image(im)

func _create_terrain_material() -> ShaderMaterial:
	var sh := load("res://shaders/kalbar_terrain_pbr.gdshader") as Shader
	var mat := ShaderMaterial.new()
	mat.shader = sh
	for layer in ["peat", "moss", "subsoil", "silt"]:
		var prefix := "ground_peat_litter" if layer == "peat" else (
			"ground_moss_loam" if layer == "moss" else (
				"ground_dug_subsoil" if layer == "subsoil" else "ground_riverbed_silt"
			)
		)
		var ta := _load_tex(prefix + "_albedo.png")
		var tn := _load_tex(prefix + "_normal.png")
		var to := _load_tex(prefix + "_orm.png")
		if ta: mat.set_shader_parameter(layer + "_albedo", ta)
		if tn: mat.set_shader_parameter(layer + "_normal", tn)
		if to: mat.set_shader_parameter(layer + "_orm", to)
	return mat

func _ensure_nodes() -> void:
	if _terrain_body == null:
		_terrain_body = StaticBody3D.new()
		_terrain_body.name = "GroundCollision"
		_terrain_col = CollisionShape3D.new()
		_heightmap_shape = HeightMapShape3D.new()
		_terrain_col.shape = _heightmap_shape
		_terrain_body.add_child(_terrain_col)
		_terrain_body.scale = Vector3(_cell_spacing_m, 1.0, _cell_spacing_m)
		add_child(_terrain_body)
	if _terrain_mat == null and DisplayServer.get_name() != "headless":
		_terrain_mat = _create_terrain_material()

func _rebuild_collision() -> void:
	if _heightmap_shape == null:
		return
	_heightmap_shape.map_width = runtime_grid_res
	_heightmap_shape.map_depth = runtime_grid_res
	_heightmap_shape.map_data = _heights

func _cell_normal(gx: int, gz: int) -> Vector3:
	var x0 := maxi(gx - 1, 0)
	var x1 := mini(gx + 1, runtime_grid_res - 1)
	var z0 := maxi(gz - 1, 0)
	var z1 := mini(gz + 1, runtime_grid_res - 1)
	var dhdx := (_heights[gz * runtime_grid_res + x1] - _heights[gz * runtime_grid_res + x0]) / maxf(float(x1 - x0) * _cell_spacing_m, 0.001)
	var dhdz := (_heights[z1 * runtime_grid_res + gx] - _heights[z0 * runtime_grid_res + gx]) / maxf(float(z1 - z0) * _cell_spacing_m, 0.001)
	return Vector3(-dhdx, 1.0, -dhdz).normalized()

func _build_chunk_mesh(cx: int, cz: int) -> ArrayMesh:
	var cells_per_chunk := int((runtime_grid_res - 1) / chunks_per_axis)
	var gx0 := cx * cells_per_chunk
	var gz0 := cz * cells_per_chunk
	var half := size_m * 0.5

	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for dz in range(cells_per_chunk + 1):
		var gz := gz0 + dz
		for dx in range(cells_per_chunk + 1):
			var gx := gx0 + dx
			var idx := gz * runtime_grid_res + gx
			var h := _heights[idx]
			var wx := -half + float(gx) * _cell_spacing_m
			var wz := -half + float(gz) * _cell_spacing_m
			var excav := clampf((_orig_heights[idx] - h) / 0.45, 0.0, 1.0)
			var gw_wet := clampf((water_table_m + 0.35 - h) / 0.45, 0.0, 1.0)
			var sub := clampf((water_table_m + 0.05 - h) / 0.25, 0.0, 1.0)
			st.set_color(Color(excav, gw_wet, sub, _bush_weights[idx]))
			st.set_normal(_cell_normal(gx, gz))
			st.set_uv(Vector2(float(gx) / float(runtime_grid_res - 1), float(gz) / float(runtime_grid_res - 1)))
			st.add_vertex(Vector3(wx, h, wz))

	var stride := cells_per_chunk + 1
	for dz in range(cells_per_chunk):
		for dx in range(cells_per_chunk):
			var i0 := dz * stride + dx
			var i1 := i0 + 1
			var i2 := i0 + stride + 1
			var i3 := i0 + stride
			st.add_index(i0); st.add_index(i1); st.add_index(i2)
			st.add_index(i0); st.add_index(i2); st.add_index(i3)
	return st.commit()

func _build_all_visual_chunks() -> void:
	for m in _chunk_meshes:
		m.queue_free()
	_chunk_meshes.clear()
	_chunk_meshes.resize(chunks_per_axis * chunks_per_axis)
	for cz in range(chunks_per_axis):
		for cx in range(chunks_per_axis):
			var mi := MeshInstance3D.new()
			mi.name = "TerrainChunk_%d_%d" % [cx, cz]
			mi.mesh = _build_chunk_mesh(cx, cz)
			mi.material_override = _terrain_mat
			add_child(mi)
			_chunk_meshes[cz * chunks_per_axis + cx] = mi

func _rebuild_dirty_chunks(min_gx: int, min_gz: int, max_gx: int, max_gz: int) -> void:
	if _chunk_meshes.is_empty():
		return
	var cells_per_chunk := int((runtime_grid_res - 1) / chunks_per_axis)
	var c0x := clampi(int(floor(float(min_gx) / float(cells_per_chunk))), 0, chunks_per_axis - 1)
	var c1x := clampi(int(floor(float(max_gx) / float(cells_per_chunk))), 0, chunks_per_axis - 1)
	var c0z := clampi(int(floor(float(min_gz) / float(cells_per_chunk))), 0, chunks_per_axis - 1)
	var c1z := clampi(int(floor(float(max_gz) / float(cells_per_chunk))), 0, chunks_per_axis - 1)
	for cz in range(c0z, c1z + 1):
		for cx in range(c0x, c1x + 1):
			_chunk_meshes[cz * chunks_per_axis + cx].mesh = _build_chunk_mesh(cx, cz)

func get_grid_res() -> int:
	return runtime_grid_res

func get_cell_spacing_m() -> float:
	return _cell_spacing_m

func get_height_at_cell(gx: int, gz: int) -> float:
	return _heights[clampi(gz, 0, runtime_grid_res - 1) * runtime_grid_res + clampi(gx, 0, runtime_grid_res - 1)]

func _world_to_grid_f(x: float, z: float) -> Vector2:
	var half := size_m * 0.5
	return Vector2((x + half) / _cell_spacing_m, (z + half) / _cell_spacing_m)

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
	var min_gx := runtime_grid_res; var max_gx := 0
	var min_gz := runtime_grid_res; var max_gz := 0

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
				min_gx = mini(min_gx, gx); max_gx = maxi(max_gx, gx)
				min_gz = mini(min_gz, gz); max_gz = maxi(max_gz, gz)
			min_h = minf(min_h, new_h)
			if new_h < water_table_m:
				exposed_water = true

	if modified:
		_rebuild_collision()
		_rebuild_dirty_chunks(min_gx, min_gz, max_gx, max_gz)

	return {
		"volume_m3": total_vol,
		"mass_kg": total_vol * soil_density_kg_m3,
		"min_height_m": min_h if min_h < INF else sample_height(world_pos.x, world_pos.z),
		"exposed_water": exposed_water,
		"modified": modified,
	}

func fill_soil(world_pos: Vector3, radius_m: float, max_add_m: float) -> Dictionary:
	var cell_area := _cell_spacing_m * _cell_spacing_m
	var center := _world_to_grid_f(world_pos.x, world_pos.z)
	var rad_cells := int(ceil(radius_m / _cell_spacing_m)) + 1
	var cx := int(round(center.x))
	var cz := int(round(center.y))

	var total_vol := 0.0
	var max_h := -INF
	var modified := false
	var min_gx := runtime_grid_res; var max_gx := 0
	var min_gz := runtime_grid_res; var max_gz := 0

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
			var new_h := _heights[idx] + delta
			_heights[idx] = new_h
			total_vol += delta * cell_area
			max_h = maxf(max_h, new_h)
			modified = true
			min_gx = mini(min_gx, gx); max_gx = maxi(max_gx, gx)
			min_gz = mini(min_gz, gz); max_gz = maxi(max_gz, gz)

	if modified:
		_rebuild_collision()
		_rebuild_dirty_chunks(min_gx, min_gz, max_gx, max_gz)

	return {
		"volume_m3": total_vol,
		"mass_kg": total_vol * soil_density_kg_m3,
		"max_height_m": max_h if max_h > -INF else sample_height(world_pos.x, world_pos.z),
		"modified": modified,
	}
