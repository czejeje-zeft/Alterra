class_name AlterraMaterialDatabase
extends RefCounted

## Loads real-world SI raw building materials & crafting recipes databases
## (`world/data/raw_materials_catalog.json` and `world/data/crafting_recipes.json`).

const DEFAULT_MATERIALS_PATH := "res://../world/data/raw_materials_catalog.json"
const DEFAULT_RECIPES_PATH := "res://../world/data/crafting_recipes.json"

var _materials: Dictionary = {}
var _recipes: Dictionary = {}
var is_loaded: bool = false

func load_databases(p_mat_path: String = "", p_rec_path: String = "") -> bool:
	var m_path := ProjectSettings.globalize_path(DEFAULT_MATERIALS_PATH if p_mat_path.is_empty() else p_mat_path)
	var r_path := ProjectSettings.globalize_path(DEFAULT_RECIPES_PATH if p_rec_path.is_empty() else p_rec_path)
	if not FileAccess.file_exists(m_path) or not FileAccess.file_exists(r_path):
		push_error("AlterraMaterialDatabase missing JSON files: %s / %s" % [m_path, r_path])
		return false

	var m_parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(m_path))
	var r_parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(r_path))
	if typeof(m_parsed) != TYPE_DICTIONARY or typeof(r_parsed) != TYPE_DICTIONARY:
		return false

	_materials.clear()
	for entry in m_parsed.get("materials", []):
		if typeof(entry) == TYPE_DICTIONARY and entry.has("id"):
			_materials[String(entry["id"])] = entry.duplicate(true)

	_recipes.clear()
	for entry in r_parsed.get("recipes", []):
		if typeof(entry) == TYPE_DICTIONARY and entry.has("id"):
			_recipes[String(entry["id"])] = entry.duplicate(true)

	is_loaded = _materials.size() > 0 and _recipes.size() > 0
	return is_loaded

func count_materials() -> int:
	return _materials.size()

func count_recipes() -> int:
	return _recipes.size()

func has_material(id: String) -> bool:
	return _materials.has(id)

func get_material(id: String) -> Dictionary:
	return _materials.get(id, {}).duplicate(true)

func get_recipe(id: String) -> Dictionary:
	return _recipes.get(id, {}).duplicate(true)

func compute_mass_kg(id: String, qty: float) -> float:
	if not _materials.has(id):
		return 0.0
	return float(_materials[id].get("unit_mass_kg", 0.0)) * qty

func list_materials_by_category(category: String) -> Array[String]:
	var out: Array[String] = []
	for id in _materials.keys():
		if String(_materials[id].get("category", "")) == category:
			out.append(String(id))
	out.sort()
	return out
