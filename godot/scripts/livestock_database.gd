class_name AlterraLivestockDatabase
extends RefCounted

## Loads real-world SI Kalimantan Barat livestock, aquaculture fish & fishing gear catalog
## (`world/data/livestock_aquaculture_catalog.json`).

const DEFAULT_CATALOG_PATH := "res://../world/data/livestock_aquaculture_catalog.json"

var _livestock: Dictionary = {}
var _fish: Dictionary = {}
var _gear: Dictionary = {}
var is_loaded: bool = false

func load_catalog(p_path: String = "") -> bool:
	var path := ProjectSettings.globalize_path(DEFAULT_CATALOG_PATH if p_path.is_empty() else p_path)
	if not FileAccess.file_exists(path):
		push_error("AlterraLivestockDatabase missing catalog: %s" % path)
		return false
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
	if typeof(parsed) != TYPE_DICTIONARY:
		return false
	_livestock = parsed.get("livestock", {}).duplicate(true)
	_fish = parsed.get("aquaculture_fish", {}).duplicate(true)
	_gear = parsed.get("fishing_gear", {}).duplicate(true)
	is_loaded = _livestock.size() > 0 and _fish.size() > 0 and _gear.size() > 0
	return is_loaded

func count_livestock() -> int:
	return _livestock.size()

func count_fish() -> int:
	return _fish.size()

func get_livestock(id: String) -> Dictionary:
	return _livestock.get(id, {}).duplicate(true)

func get_fish(id: String) -> Dictionary:
	return _fish.get(id, {}).duplicate(true)

func get_fishing_gear(id: String) -> Dictionary:
	return _gear.get(id, {}).duplicate(true)
