class_name AlterraTimberLog
extends RigidBody3D

## Physical timber log segment obeying exact SI mass (m = rho * pi * r^2 * L),
## zero fake linear damping, and 3-point Archimedes buoyancy + hydrodynamic drag
## inside AlterraHydrologySystem water (Meranti 680 / Pulai 520 / Nibung 620 / Mahang 430 float!).

var species: String = "meranti_shorea"
var length_m: float = 1.8
var radius_m: float = 0.22
var wood_density_kg_m3: float = 680.0
var hydrology: AlterraHydrologySystem
var is_carried: bool = false

var _col: CollisionShape3D
var _mesh: MeshInstance3D

func configure(p_species: String, p_length_m: float, p_radius_m: float, p_density: float, p_hydro: AlterraHydrologySystem = null, exact_mass_override: float = -1.0) -> void:
	species = p_species
	length_m = maxf(p_length_m, 0.25)
	radius_m = maxf(p_radius_m, 0.04)
	wood_density_kg_m3 = p_density
	hydrology = p_hydro

	var vol := PI * radius_m * radius_m * length_m
	mass = exact_mass_override if exact_mass_override > 0.0 else maxf(vol * wood_density_kg_m3, 0.5)
	linear_damp_mode = RigidBody3D.DAMP_MODE_REPLACE
	linear_damp = 0.0
	angular_damp = 0.08
	collision_layer = 2
	collision_mask = 3

	var pmat := PhysicsMaterial.new()
	pmat.friction = 0.55
	pmat.bounce = 0.14
	physics_material_override = pmat

	if _col == null:
		_col = CollisionShape3D.new()
		var cyl := CylinderShape3D.new()
		cyl.radius = radius_m
		cyl.height = length_m
		_col.shape = cyl
		# Align log axis horizontally along local X
		_col.rotation = Vector3(0.0, 0.0, PI * 0.5)
		add_child(_col)

	if _mesh == null and DisplayServer.get_name() != "headless":
		_mesh = MeshInstance3D.new()
		var cm := CylinderMesh.new()
		cm.top_radius = radius_m * 0.96
		cm.bottom_radius = radius_m
		cm.height = length_m
		_mesh.mesh = cm
		_mesh.rotation = Vector3(0.0, 0.0, PI * 0.5)
		var mat := StandardMaterial3D.new()
		mat.albedo_color = Color(0.28, 0.20, 0.13)
		mat.roughness = 0.82
		_mesh.material_override = mat
		add_child(_mesh)

func _physics_process(_delta: float) -> void:
	if freeze or is_carried or hydrology == null:
		return
	# Sample Archimedes buoyancy + hydrodynamic drag at 3 stations along log axis
	var seg_vol := (PI * radius_m * radius_m * length_m) / 3.0
	var eq_r := pow((3.0 * seg_vol) / (4.0 * PI), 1.0 / 3.0)
	var half_span := length_m * 0.34
	for offset_x in [-half_span, 0.0, half_span]:
		var local_off := Vector3(offset_x, 0.0, 0.0)
		var world_off := global_transform.basis * local_off
		var pt := global_position + world_off
		var f := hydrology.compute_buoyancy_and_drag(pt, eq_r, linear_velocity, 0.85)
		if f.length_squared() > 0.0001:
			apply_force(f, world_off)
