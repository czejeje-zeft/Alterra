class_name AlterraHydrologySystem
extends Node3D

## Coupled groundwater seepage (Darcy), rain accumulation, and shallow-water / Manning
## channel flow system paired with AlterraDiggableTerrain + Borneo tannin peat water shader.

const WATER_DENSITY_KG_M3: float = 998.2
const GRAVITY: float = 9.80665
const MANNING_N: float = 0.035 # Natural earthen peat canal roughness
const SEEPAGE_RATE: float = 0.65 # s^-1 Darcy groundwater equilibration into dug trenches

var terrain: AlterraDiggableTerrain
var weather_engine: AlterraWeatherEngine
var is_initialized: bool = false

var _res: int = 129
var _spacing_m: float = 8.0
var _size_m: float = 1024.0
var _water_depth := PackedFloat32Array()
var _flow_vx := PackedFloat32Array()
var _flow_vz := PackedFloat32Array()
var _water_mesh_inst: MeshInstance3D
var _water_mat: ShaderMaterial

func initialize(p_terrain: AlterraDiggableTerrain, p_weather: AlterraWeatherEngine = null) -> void:
	terrain = p_terrain
	weather_engine = p_weather
	_size_m = terrain.size_m
	# Match terrain grid stride cleanly (129x129 or terrain res if <= 129)
	_res = mini(terrain.get_grid_res(), 129)
	_spacing_m = _size_m / float(_res - 1)
	_water_depth.resize(_res * _res)
	_flow_vx.resize(_res * _res)
	_flow_vz.resize(_res * _res)

	for gz in range(_res):
		for gx in range(_res):
			var wx := -_size_m * 0.5 + float(gx) * _spacing_m
			var wz := -_size_m * 0.5 + float(gz) * _spacing_m
			var h := terrain.sample_height(wx, wz)
			var idx := gz * _res + gx
			_water_depth[idx] = maxf(0.0, terrain.water_table_m - h)
			_flow_vx[idx] = 0.0
			_flow_vz[idx] = 0.0

	if DisplayServer.get_name() != "headless":
		_create_water_visual()
	is_initialized = true

func _load_tex(filename: String) -> ImageTexture:
	var path := ProjectSettings.globalize_path("res://../assets/textures/kalbar/" + filename)
	if not FileAccess.file_exists(path):
		return null
	var im := Image.load_from_file(path)
	if im == null or im.is_empty():
		return null
	im.generate_mipmaps()
	return ImageTexture.create_from_image(im)

func _create_water_visual() -> void:
	if _water_mesh_inst != null:
		return
	_water_mesh_inst = MeshInstance3D.new()
	_water_mesh_inst.name = "BorneoPeatWaterSurface"
	var pm := PlaneMesh.new()
	pm.size = Vector2(_size_m * 1.4, _size_m * 1.4)
	pm.subdivide_width = 64
	pm.subdivide_depth = 64
	_water_mesh_inst.mesh = pm
	_water_mesh_inst.position = Vector3(0.0, terrain.water_table_m, 0.0)

	var sh := load("res://shaders/kalbar_water.gdshader") as Shader
	_water_mat = ShaderMaterial.new()
	_water_mat.shader = sh
	var na := _load_tex("water_normal_a.png")
	var nb := _load_tex("water_normal_b.png")
	if na: _water_mat.set_shader_parameter("water_normal_a", na)
	if nb: _water_mat.set_shader_parameter("water_normal_b", nb)
	_water_mesh_inst.material_override = _water_mat
	add_child(_water_mesh_inst)

func _process(delta: float) -> void:
	if not is_initialized:
		return
	var rain := weather_engine.rain_intensity_mm_hr if weather_engine != null else 0.0
	if _water_mat != null:
		_water_mat.set_shader_parameter("rain_intensity", rain)
	step_hydrology(minf(delta, 0.05), rain)

## Advances groundwater seepage, rain addition, and Manning slope-driven water flow.
func step_hydrology(dt: float, rain_mm_hr: float = 0.0) -> void:
	if terrain == null or _water_depth.is_empty():
		return
	var wt := terrain.water_table_m
	var rain_m_s := maxf(0.0, rain_mm_hr) * 0.001 / 3600.0
	var next_depth := _water_depth.duplicate()

	for gz in range(_res):
		for gx in range(_res):
			var wx := -_size_m * 0.5 + float(gx) * _spacing_m
			var wz := -_size_m * 0.5 + float(gz) * _spacing_m
			var bed := terrain.sample_height(wx, wz)
			var idx := gz * _res + gx
			var d := _water_depth[idx]

			# 1. Darcy groundwater seepage into excavated trenches below water_table_m
			var eq_depth := maxf(0.0, wt - bed)
			if bed < wt:
				d = lerpf(d, eq_depth, clampf(SEEPAGE_RATE * dt, 0.0, 1.0))
			# 2. Direct rainfall addition & slow natural drainage above water table
			d += rain_m_s * dt
			if bed >= wt and d > 0.0:
				d = maxf(0.0, d - 0.00025 * dt)
			next_depth[idx] = d

	# 3. Compute hydraulic head gradient & Manning open-channel flow velocity (m/s)
	for gz in range(1, _res - 1):
		for gx in range(1, _res - 1):
			var idx := gz * _res + gx
			var d := next_depth[idx]
			if d <= 0.02:
				_flow_vx[idx] = 0.0
				_flow_vz[idx] = 0.0
				continue
			var wx := -_size_m * 0.5 + float(gx) * _spacing_m
			var wz := -_size_m * 0.5 + float(gz) * _spacing_m
			var h_c := terrain.sample_height(wx, wz) + d
			var h_e := terrain.sample_height(wx + _spacing_m, wz) + next_depth[idx + 1]
			var h_w := terrain.sample_height(wx - _spacing_m, wz) + next_depth[idx - 1]
			var h_s := terrain.sample_height(wx, wz + _spacing_m) + next_depth[idx + _res]
			var h_n := terrain.sample_height(wx, wz - _spacing_m) + next_depth[idx - _res]

			# Hydraulic gradient (negative slope = downhill direction)
			var sx := -(h_e - h_w) / (2.0 * _spacing_m)
			var sz := -(h_s - h_n) / (2.0 * _spacing_m)
			var slope_mag := sqrt(sx * sx + sz * sz)
			if slope_mag > 0.0001:
				# Manning's equation: v = (1/n) * R^(2/3) * S^(1/2)
				var v_mag := minf((1.0 / MANNING_N) * pow(maxf(d, 0.01), 0.6667) * sqrt(slope_mag), 4.5)
				_flow_vx[idx] = (sx / slope_mag) * v_mag
				_flow_vz[idx] = (sz / slope_mag) * v_mag
			else:
				_flow_vx[idx] = 0.0
				_flow_vz[idx] = 0.0

	_water_depth = next_depth

## Sample local water surface elevation, depth, and live flow velocity (m/s).
func sample_water(x: float, z: float) -> Dictionary:
	if not is_initialized or _water_depth.is_empty():
		return {"is_submerged": false, "depth_m": 0.0, "water_surface_m": -999.0, "flow_vel_m_s": Vector2.ZERO}
	var half := _size_m * 0.5
	var gx := clampi(int(round((x + half) / _spacing_m)), 0, _res - 1)
	var gz := clampi(int(round((z + half) / _spacing_m)), 0, _res - 1)
	var idx := gz * _res + gx
	var d := _water_depth[idx]
	var bed := terrain.sample_height(x, z)
	return {
		"is_submerged": d > 0.02,
		"depth_m": d,
		"water_surface_m": bed + d,
		"flow_vel_m_s": Vector2(_flow_vx[idx], _flow_vz[idx]),
	}

## Exact Archimedes buoyancy + quadratic hydrodynamic drag for a spherical body of radius_m.
func compute_buoyancy_and_drag(world_pos: Vector3, radius_m: float, body_vel: Vector3, cd: float = 0.8) -> Vector3:
	var w := sample_water(world_pos.x, world_pos.z)
	if not bool(w["is_submerged"]):
		return Vector3.ZERO
	var surf_y := float(w["water_surface_m"])
	var h := clampf(surf_y - (world_pos.y - radius_m), 0.0, 2.0 * radius_m)
	if h <= 0.0:
		return Vector3.ZERO
	# Spherical cap submerged volume: V = (pi * h^2 / 3) * (3R - h)
	var v_sub := (PI * h * h / 3.0) * (3.0 * radius_m - h)
	var f_buoy := Vector3(0.0, WATER_DENSITY_KG_M3 * v_sub * GRAVITY, 0.0)

	var fv: Vector2 = w["flow_vel_m_s"]
	var v_rel := Vector3(fv.x, 0.0, fv.y) - body_vel
	var spd := v_rel.length()
	var sub_frac := clampf(h / (2.0 * radius_m), 0.0, 1.0)
	var area := PI * radius_m * radius_m * sub_frac
	var f_drag := Vector3.ZERO
	if spd > 1e-6:
		f_drag = v_rel * (0.5 * WATER_DENSITY_KG_M3 * cd * area * spd)
	return f_buoy + f_drag
