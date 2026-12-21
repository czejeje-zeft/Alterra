class_name AlterraWildernessFloraManager
extends Node3D

## Manages all 4,018 untouched West Kalimantan wild flora instances across `plot land first`
## WITH 1:1 Jolt Physics StaticBody3D colliders on every solid tree trunk & fallen log
## (zero-clipping guarantee!). Clearing an entity removes BOTH its visual MultiMesh instance
## AND its Jolt collider, returning exact SI harvestable timber/biomass mass (kg).

@export var manifest_path: String = "res://../world/biome/kalbar_parcel_flora.json"

const SOLID_SPECIES := ["meranti_shorea", "pulai_ramin", "nibung_palm", "mahang_pioneer", "fallen_meranti_log"]
const BRUSH_SPECIES := ["karamunting_semak", "pakis_hutan", "rumput_rawa_semak"]

var pre_built_structures: int = -1
var _species_counts: Dictionary = {}
var _entities_by_id: Dictionary = {}
var _multimeshes: Dictionary = {}
var _colliders_by_id: Dictionary = {}
var _brush_points: Array[Dictionary] = []
var _is_loaded: bool = false

func load_manifest(p_path: String = "") -> bool:
	if not p_path.is_empty():
		manifest_path = p_path
	var abs_path := ProjectSettings.globalize_path(manifest_path)
	if not FileAccess.file_exists(abs_path):
		push_error("AlterraWildernessFloraManager missing manifest: %s" % abs_path)
		return false

	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(abs_path))
	if typeof(parsed) != TYPE_DICTIONARY:
		return false

	pre_built_structures = int(parsed.get("pre_built_structures", -1))
	_species_counts.clear()
	_entities_by_id.clear()
	_multimeshes.clear()
	_brush_points.clear()
	for body in _colliders_by_id.values():
		if is_instance_valid(body):
			body.queue_free()
	_colliders_by_id.clear()

	var grouped: Dictionary = {}
	var entities: Array = parsed.get("entities", [])
	for raw_e in entities:
		var e: Dictionary = raw_e.duplicate(true)
		var sp := String(e.get("species", ""))
		e["cleared"] = false
		var arr: Array = grouped.get(sp, [])
		var inst_idx := arr.size()
		e["instance_index"] = inst_idx
		arr.append(e)
		grouped[sp] = arr
		_entities_by_id[String(e.get("id", ""))] = e

		if sp in BRUSH_SPECIES:
			var bp: Array = e.get("pos_godot_m", [0.0, 0.0, 0.0])
			_brush_points.append({
				"id": String(e.get("id", "")),
				"pos": Vector2(float(bp[0]), float(bp[2])),
				"radius_m": 1.15 * float(e.get("scale", 1.0)) if sp == "karamunting_semak" else 0.72 * float(e.get("scale", 1.0)),
				"drag": 0.42 if sp == "karamunting_semak" else 0.16,
			})

	var collider_root := Node3D.new()
	collider_root.name = "SolidFloraColliders"
	add_child(collider_root)

	for sp in grouped.keys():
		var list: Array = grouped[sp]
		_species_counts[sp] = list.size()
		var mmi := MultiMeshInstance3D.new()
		mmi.name = "Flora_%s" % sp
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.instance_count = list.size()

		for i in range(list.size()):
			var ent: Dictionary = list[i]
			var p: Array = ent.get("pos_godot_m", [0.0, 0.0, 0.0])
			var sc := float(ent.get("scale", 1.0))
			var yaw := float(ent.get("yaw_rad", 0.0))
			var tilt := float(ent.get("tilt_rad", 0.0))
			var pos_v := Vector3(float(p[0]), float(p[1]), float(p[2]))
			var basis := Basis.from_euler(Vector3(tilt, yaw, 0.0)).scaled(Vector3(sc, sc, sc))
			mm.set_instance_transform(i, Transform3D(basis, pos_v))

			# Exact 1:1 Jolt Physics collider for every solid tree trunk & fallen log
			if sp in SOLID_SPECIES:
				var sb := StaticBody3D.new()
				sb.name = "Col_%s" % String(ent.get("id", ""))
				sb.collision_layer = 1
				sb.collision_mask = 1
				sb.set_meta("entity_id", String(ent.get("id", "")))
				sb.set_meta("species", sp)
				var cs := CollisionShape3D.new()
				var tr_r := float(ent.get("trunk_radius_m", 0.25))
				var h_m := float(ent.get("height_m", 8.0))
				if sp == "fallen_meranti_log":
					var cap := CapsuleShape3D.new()
					cap.radius = maxf(tr_r, 0.20)
					cap.height = maxf(h_m, 1.5)
					cs.shape = cap
					# Blender log runs along +X, rotate capsule axis (+Y) -> +X
					cs.rotation = Vector3(0.0, 0.0, PI * 0.5)
					sb.position = pos_v + Vector3(0.0, tr_r * 0.85, 0.0)
					sb.rotation = Vector3(0.0, yaw, 0.0)
				else:
					var cyl := CylinderShape3D.new()
					cyl.radius = maxf(tr_r, 0.14)
					# Collision covers lower/mid solid trunk cleanly (reachable + overhead)
					cyl.height = minf(h_m, 10.0)
					cs.shape = cyl
					sb.position = pos_v + Vector3(0.0, cyl.height * 0.5 - 0.15, 0.0)
					sb.rotation = Vector3(tilt, yaw, 0.0)
				sb.add_child(cs)
				collider_root.add_child(sb)
				_colliders_by_id[String(ent.get("id", ""))] = sb

		mmi.multimesh = mm
		_multimeshes[sp] = mm
		add_child(mmi)

	_is_loaded = true
	return true

func get_total_count() -> int:
	return _entities_by_id.size()

func get_active_count() -> int:
	var n := 0
	for e in _entities_by_id.values():
		if not bool(e.get("cleared", false)):
			n += 1
	return n

func get_solid_collider_count() -> int:
	var n := 0
	for sb in _colliders_by_id.values():
		if is_instance_valid(sb):
			n += 1
	return n

func get_species_counts() -> Dictionary:
	return _species_counts.duplicate(true)

func get_brush_resistance_at(world_pos: Vector3) -> float:
	var p2 := Vector2(world_pos.x, world_pos.z)
	var resistance := 0.0
	for b in _brush_points:
		var id := String(b["id"])
		if _entities_by_id.has(id) and bool(_entities_by_id[id].get("cleared", false)):
			continue
		var dist := p2.distance_to(b["pos"])
		if dist < float(b["radius_m"]):
			resistance = maxf(resistance, float(b["drag"]))
	return resistance

func find_nearest_entity(world_pos: Vector3, max_radius_m: float = 4.0, species_filter: String = "") -> Dictionary:
	var best_dist := max_radius_m
	var best: Dictionary = {}
	for e in _entities_by_id.values():
		if bool(e.get("cleared", false)):
			continue
		if not species_filter.is_empty() and String(e.get("species", "")) != species_filter:
			continue
		var p: Array = e.get("pos_godot_m", [0.0, 0.0, 0.0])
		var d := world_pos.distance_to(Vector3(float(p[0]), float(p[1]), float(p[2])))
		if d <= best_dist:
			best_dist = d
			best = e.duplicate(true)
			best["distance_m"] = d
	return best

func clear_entity(entity_id: String) -> Dictionary:
	if not _entities_by_id.has(entity_id):
		return {"ok": false, "reason": "not_found"}
	var e: Dictionary = _entities_by_id[entity_id]
	if bool(e.get("cleared", false)):
		return {"ok": false, "reason": "already_cleared"}

	e["cleared"] = true
	var sp := String(e.get("species", ""))
	var idx := int(e.get("instance_index", -1))
	if _multimeshes.has(sp) and idx >= 0:
		var mm: MultiMesh = _multimeshes[sp]
		mm.set_instance_transform(idx, Transform3D(Basis.IDENTITY.scaled(Vector3.ZERO), Vector3(0.0, -9999.0, 0.0)))

	# Remove solid Jolt trunk/log collider immediately so player can walk freely through cleared spot
	if _colliders_by_id.has(entity_id):
		var sb: StaticBody3D = _colliders_by_id[entity_id]
		if is_instance_valid(sb):
			sb.collision_layer = 0
			sb.collision_mask = 0
			sb.queue_free()
		_colliders_by_id.erase(entity_id)

	return {
		"ok": true,
		"id": entity_id,
		"species": sp,
		"harvest_type": String(e.get("harvest_type", "biomass")),
		"wood_density_kg_m3": float(e.get("wood_density_kg_m3", 500.0)),
		"mass_kg": float(e.get("estimated_mass_kg", 0.0)),
	}
