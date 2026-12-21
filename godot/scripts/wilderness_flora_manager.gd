class_name AlterraWildernessFloraManager
extends Node3D

## Manages all untouched West Kalimantan wild flora instances across `plot land first`
## (4,000+ clearable trees, palms, semak belukar, ferns, grass, fallen mossy logs).
## Zero human-built structures! Clearing an entity hides its MultiMesh instance and
## returns exact SI biomass/timber mass (kg) for in-game crafting & building.

@export var manifest_path: String = "res://../world/biome/kalbar_parcel_flora.json"

var pre_built_structures: int = -1
var _species_counts: Dictionary = {}
var _entities_by_id: Dictionary = {}
var _multimeshes: Dictionary = {}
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
			var basis := Basis.from_euler(Vector3(tilt, yaw, 0.0)).scaled(Vector3(sc, sc, sc))
			mm.set_instance_transform(i, Transform3D(basis, Vector3(float(p[0]), float(p[1]), float(p[2]))))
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

func get_species_counts() -> Dictionary:
	return _species_counts.duplicate(true)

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
		# Move & zero-scale cleared instance cleanly (keeps MultiMesh buffer dense & fast)
		mm.set_instance_transform(idx, Transform3D(Basis.IDENTITY.scaled(Vector3.ZERO), Vector3(0.0, -9999.0, 0.0)))

	return {
		"ok": true,
		"id": entity_id,
		"species": sp,
		"harvest_type": String(e.get("harvest_type", "biomass")),
		"wood_density_kg_m3": float(e.get("wood_density_kg_m3", 500.0)),
		"mass_kg": float(e.get("estimated_mass_kg", 0.0)),
	}
