class_name AlterraSeedBankDatabase
extends RefCounted

## Loads real-world SI Kalimantan Barat seed bank & soil amendments catalog
## (`world/data/seed_bank_catalog.json`).

const DEFAULT_CATALOG_PATH := "res://../world/data/seed_bank_catalog.json"

var _species: Dictionary = {}
var _amendments: Dictionary = {}
var is_loaded: bool = false

func load_catalog(p_path: String = "") -> bool:
	var path := ProjectSettings.globalize_path(DEFAULT_CATALOG_PATH if p_path.is_empty() else p_path)
	if not FileAccess.file_exists(path):
		push_error("AlterraSeedBankDatabase missing catalog: %s" % path)
		return false
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
	if typeof(parsed) != TYPE_DICTIONARY:
		return false

	_species.clear()
	for entry in parsed.get("species", []):
		if typeof(entry) == TYPE_DICTIONARY and entry.has("id"):
			_species[String(entry["id"])] = entry.duplicate(true)

	_amendments = {}
	var raw_am: Variant = parsed.get("amendments", {})
	if typeof(raw_am) == TYPE_DICTIONARY:
		for k in raw_am.keys():
			_amendments[String(k)] = raw_am[k].duplicate(true)

	is_loaded = _species.size() > 0 and _amendments.size() > 0
	return is_loaded

func count_species() -> int:
	return _species.size()

func count_amendments() -> int:
	return _amendments.size()

func has_species(id: String) -> bool:
	return _species.has(id)

func get_species(id: String) -> Dictionary:
	return _species.get(id, {}).duplicate(true)

func get_amendment(id: String) -> Dictionary:
	return _amendments.get(id, {}).duplicate(true)

func list_by_category(category: String) -> Array[String]:
	var out: Array[String] = []
	for id in _species.keys():
		if String(_species[id].get("category", "")) == category:
			out.append(String(id))
	out.sort()
	return out

func list_acid_tolerant_species(max_ph: float = 4.8) -> Array[String]:
	var out: Array[String] = []
	for id in _species.keys():
		var opt: Array = _species[id].get("ph_opt", [5.5, 6.5])
		if opt.size() >= 1 and float(opt[0]) <= max_ph:
			out.append(String(id))
	out.sort()
	return out
