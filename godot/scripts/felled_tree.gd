class_name AlterraFelledTree
extends RigidBody3D

## Physical felled tree trunk spawned when a standing tree's chop notch hits 100%.
## Tips over realistically under Earth gravity (9.80665 m/s²) and bucks into
## AlterraTimberLog segments with exact mass conservation!

var species: String = "mahang_pioneer"
var trunk_height_m: float = 8.0
var trunk_radius_m: float = 0.16
var wood_density_kg_m3: float = 430.0
var hydrology: AlterraHydrologySystem

var _col: CollisionShape3D

func configure(p_species: String, p_height_m: float, p_radius_m: float, p_mass_kg: float, p_density: float, p_hydro: AlterraHydrologySystem = null) -> void:
	species = p_species
	trunk_height_m = maxf(p_height_m, 2.0)
	trunk_radius_m = maxf(p_radius_m, 0.08)
	wood_density_kg_m3 = p_density
	hydrology = p_hydro

	mass = maxf(p_mass_kg, 5.0)
	linear_damp_mode = RigidBody3D.DAMP_MODE_REPLACE
	linear_damp = 0.0
	angular_damp = 0.05
	collision_layer = 2
	collision_mask = 3

	var pmat := PhysicsMaterial.new()
	pmat.friction = 0.65
	pmat.bounce = 0.08
	physics_material_override = pmat

	if _col == null:
		_col = CollisionShape3D.new()
		var cyl := CylinderShape3D.new()
		cyl.radius = trunk_radius_m
		cyl.height = trunk_height_m
		_col.shape = cyl
		# Shift local cylinder up so base sits at pivot origin
		_col.position = Vector3(0.0, trunk_height_m * 0.5, 0.0)
		add_child(_col)

## Applies realistic directional felling push high on the trunk so it tips smoothly along fall_dir.
func apply_felling_push(fall_dir_xz: Vector3) -> void:
	var dir := Vector3(fall_dir_xz.x, 0.0, fall_dir_xz.z)
	if dir.length_squared() < 0.001:
		dir = Vector3(1.0, 0.0, 0.0)
	dir = dir.normalized()
	var leverage_offset := Vector3(0.0, trunk_height_m * 0.72, 0.0)
	# Impulse scaled cleanly to mass so light Mahang and heavy Meranti both tip authentically
	apply_impulse(dir * (mass * 1.45), leverage_offset)

func get_tilt_from_vertical_deg() -> float:
	var up_axis := (global_transform.basis * Vector3.UP).normalized()
	return rad_to_deg(acos(clampf(up_axis.dot(Vector3.UP), -1.0, 1.0)))

## Buck (saw) the felled trunk into physical timber logs preserving total mass exactly!
func buck_into_logs(segment_length_m: float = 1.8) -> Array[AlterraTimberLog]:
	var logs: Array[AlterraTimberLog] = []
	var n_segs := maxi(1, int(ceil(trunk_height_m / maxf(segment_length_m, 0.6))))
	var seg_len := trunk_height_m / float(n_segs)
	var per_log_mass := mass / float(n_segs)
	var parent := get_parent()

	for i in range(n_segs):
		var log_node := AlterraTimberLog.new()
		log_node.name = "Log_%s_%d" % [species, i]
		log_node.configure(species, seg_len, trunk_radius_m, wood_density_kg_m3, hydrology, per_log_mass)
		var local_center := Vector3(0.0, (float(i) + 0.5) * seg_len, 0.0)
		if parent != null:
			parent.add_child(log_node)
		log_node.global_position = global_position + (global_transform.basis * local_center)
		log_node.global_rotation = global_rotation
		logs.append(log_node)

	queue_free()
	return logs
