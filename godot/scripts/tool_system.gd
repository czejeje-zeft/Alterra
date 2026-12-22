class_name AlterraToolSystem
extends Node

## Physical Kalimantan pioneer tool system:
##   HAND (bare hands), PARANG (0.82 kg bush clearing), KAPAK (2.35 kg tree felling),
##   CANGKUL (2.45 kg peat-digging & earthen bank building).

enum ToolType { HAND, PARANG, KAPAK, CANGKUL }

const TOOL_SPECS := {
	ToolType.HAND:    {"name": "Hand",    "mass_kg": 0.0,  "reach_m": 1.8, "stamina_j": 120.0, "wood_cut_j": 0.0},
	ToolType.PARANG:  {"name": "Parang",  "mass_kg": 0.82, "reach_m": 2.4, "stamina_j": 180.0, "wood_cut_j": 90.0},
	ToolType.KAPAK:   {"name": "Kapak",   "mass_kg": 2.35, "reach_m": 2.8, "stamina_j": 420.0, "wood_cut_j": 520.0},
	ToolType.CANGKUL: {"name": "Cangkul", "mass_kg": 2.45, "reach_m": 2.2, "stamina_j": 480.0, "wood_cut_j": 0.0},
}

const BRUSH_SPECIES := ["karamunting_semak", "pakis_hutan", "rumput_rawa_semak"]
const TREE_SPECIES := ["meranti_shorea", "pulai_ramin", "nibung_palm", "mahang_pioneer"]

var current_tool: ToolType = ToolType.HAND
var _tree_notches: Dictionary = {} # entity_id -> 0.0..1.0 structural notch progress

func equip(tool: ToolType) -> void:
	current_tool = tool

func get_equipped_spec() -> Dictionary:
	return TOOL_SPECS[current_tool].duplicate(true)

func get_tree_notch(entity_id: String) -> float:
	return float(_tree_notches.get(entity_id, 0.0))

func use_primary(
	origin: Vector3,
	forward_dir: Vector3,
	terrain: AlterraDiggableTerrain,
	flora: AlterraWildernessFloraManager,
	hydrology: AlterraHydrologySystem,
	world_parent: Node3D
) -> Dictionary:
	var fwd := Vector3(forward_dir.x, 0.0, forward_dir.z)
	fwd = fwd.normalized() if fwd.length_squared() > 0.001 else Vector3(0.0, 0.0, -1.0)
	var spec: Dictionary = TOOL_SPECS[current_tool]
	var reach := float(spec["reach_m"])
	var probe := origin + fwd * (reach * 0.65)

	match current_tool:
		ToolType.PARANG:
			if flora == null:
				return {"ok": false, "reason": "no_flora"}
			var best: Dictionary = {}
			var best_d := reach
			for sp in BRUSH_SPECIES:
				var e := flora.find_nearest_entity(probe, reach, sp)
				if not e.is_empty() and float(e["distance_m"]) < best_d:
					best_d = float(e["distance_m"])
					best = e
			if best.is_empty():
				return {"ok": false, "reason": "no_brush_in_reach"}
			var cleared := flora.clear_entity(String(best["id"]))
			cleared["tool"] = "parang"
			return cleared

		ToolType.KAPAK:
			if flora == null:
				return {"ok": false, "reason": "no_flora"}
			var best_t: Dictionary = {}
			var best_td := reach + 0.6
			for sp in TREE_SPECIES:
				var e := flora.find_nearest_entity(probe, reach + 0.6, sp)
				if not e.is_empty() and float(e["distance_m"]) < best_td:
					best_td = float(e["distance_m"])
					best_t = e
			if best_t.is_empty():
				return {"ok": false, "reason": "no_tree_in_reach"}

			var eid := String(best_t["id"])
			var tr_r := maxf(float(best_t["trunk_radius_m"]), 0.08)
			var rho := float(best_t["wood_density_kg_m3"])
			# Real cross-section wood energy needed to fell a trunk of radius tr_r
			var notch_required := maxf(1.2, (PI * tr_r * tr_r) * rho * 0.085)
			var chop_power := 1.0
			var progress := minf(1.0, float(_tree_notches.get(eid, 0.0)) + chop_power / notch_required)
			_tree_notches[eid] = progress

			if progress < 1.0:
				return {"ok": true, "felled": false, "id": eid, "notch": progress, "species": String(best_t["species"])}

			# Structural notch reached 100% -> remove standing MultiMesh + collider & spawn falling RigidBody3D!
			_tree_notches.erase(eid)
			var cleared := flora.clear_entity(eid)
			var p_arr: Array = best_t["pos_godot_m"]
			var spawn_pos := Vector3(float(p_arr[0]), float(p_arr[1]), float(p_arr[2]))
			var felled := AlterraFelledTree.new()
			felled.name = "Felled_%s" % eid
			felled.configure(
				String(best_t["species"]),
				float(best_t["height_m"]),
				tr_r,
				float(cleared["mass_kg"]),
				rho,
				hydrology
			)
			if world_parent != null:
				world_parent.add_child(felled)
			felled.global_position = spawn_pos
			felled.apply_felling_push(fwd)
			return {
				"ok": true,
				"felled": true,
				"id": eid,
				"species": String(best_t["species"]),
				"mass_kg": float(cleared["mass_kg"]),
				"felled_tree": felled,
			}

		ToolType.CANGKUL:
			if terrain == null:
				return {"ok": false, "reason": "no_terrain"}
			var dig_pos := origin + fwd * 1.8
			var dig := terrain.excavate(dig_pos, 1.35, 0.45)
			dig["ok"] = bool(dig["modified"])
			dig["tool"] = "cangkul"
			return dig

		_:
			return {"ok": false, "reason": "hand_mode"}

func use_secondary(origin: Vector3, forward_dir: Vector3, terrain: AlterraDiggableTerrain) -> Dictionary:
	if current_tool != ToolType.CANGKUL or terrain == null:
		return {"ok": false, "reason": "requires_cangkul"}
	var fwd := Vector3(forward_dir.x, 0.0, forward_dir.z)
	fwd = fwd.normalized() if fwd.length_squared() > 0.001 else Vector3(0.0, 0.0, -1.0)
	var fill_pos := origin + fwd * 1.8
	var fill := terrain.fill_soil(fill_pos, 1.35, 0.40)
	fill["ok"] = bool(fill["modified"])
	fill["tool"] = "cangkul_fill"
	return fill
