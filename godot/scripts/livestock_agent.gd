class_name AlterraLivestockAgent
extends Node3D

## Autonomous Kalbar livestock agent powered by native LimboAI v1.9.0 BehaviorTree + BTPlayer!
## Handles rain-shelter seeking, drinking from dug parit, foraging feed, duck swimming,
## real daily feed/water/egg/milk metabolism, and manure -> compost closing the farm loop.

var species_id: String = ""
var spec: Dictionary = {}
var bt_player: BTPlayer

var hunger: float = 0.25 # 0 = full, 1 = starving
var thirst: float = 0.25 # 0 = hydrated, 1 = dehydrated
var current_behavior: String = "graze_idle"

var eggs_produced: float = 0.0
var milk_l_produced: float = 0.0
var manure_buffer_kg: float = 0.0

var _is_setup: bool = false

func setup(p_species_id: String, p_spec: Dictionary) -> void:
	species_id = p_species_id
	spec = p_spec.duplicate(true)
	if bt_player == null:
		bt_player = BTPlayer.new()
		bt_player.name = "LimboBTPlayer"
		bt_player.update_mode = BTPlayer.MANUAL
		bt_player.agent_node = NodePath("..")
		bt_player.set_scene_root_hint(self)
		bt_player.behavior_tree = _build_behavior_tree()
		add_child(bt_player)
		bt_player.owner = self
	_is_setup = true

func _make_flag_check(prop_name: StringName) -> BTCheckAgentProperty:
	var chk := BTCheckAgentProperty.new()
	chk.property = prop_name
	chk.check_type = LimboUtility.CHECK_EQUAL
	var bv := BBVariant.new()
	bv.set_value_source(BBParam.SAVED_VALUE)
	bv.set_saved_value(true)
	chk.value = bv
	return chk

func _make_call_action(method_name: StringName) -> BTCallMethod:
	var act := BTCallMethod.new()
	var bn := BBNode.new()
	bn.set_value_source(BBParam.SAVED_VALUE)
	bn.set_saved_value(NodePath("."))
	act.node = bn
	act.method = method_name
	return act

func _build_behavior_tree() -> BehaviorTree:
	var bt := BehaviorTree.new()
	var root := BTSelector.new()
	root.custom_name = "LivestockRoot"

	# Priority 1: Seek shelter when rain-averse and heavy tropical rain hits
	var seq_shelter := BTSequence.new()
	seq_shelter.add_child(_make_flag_check(&"wants_shelter"))
	seq_shelter.add_child(_make_call_action(&"_bt_do_shelter"))
	root.add_child(seq_shelter)

	# Priority 2: Drink from dug parit / trough when thirsty
	var seq_drink := BTSequence.new()
	seq_drink.add_child(_make_flag_check(&"wants_drink"))
	seq_drink.add_child(_make_call_action(&"_bt_do_drink"))
	root.add_child(seq_drink)

	# Priority 3: Forage feed trough when hungry
	var seq_forage := BTSequence.new()
	seq_forage.add_child(_make_flag_check(&"wants_forage"))
	seq_forage.add_child(_make_call_action(&"_bt_do_forage"))
	root.add_child(seq_forage)

	# Priority 4: Duck swimming in nearby parit
	var seq_swim := BTSequence.new()
	seq_swim.add_child(_make_flag_check(&"wants_swim"))
	seq_swim.add_child(_make_call_action(&"_bt_do_swim"))
	root.add_child(seq_swim)

	# Priority 5: Default calm grazing / idle
	root.add_child(_make_call_action(&"_bt_do_graze"))

	bt.root_task = root
	return bt

# Dynamic agent flags evaluated natively by LimboAI BTCheckAgentProperty
var wants_shelter: bool = false
var wants_drink: bool = false
var wants_forage: bool = false
var wants_swim: bool = false

func _bt_do_shelter() -> void:
	current_behavior = "seek_shelter"

func _bt_do_drink() -> void:
	current_behavior = "drink_parit"
	thirst = maxf(0.0, thirst - 0.35)

func _bt_do_forage() -> void:
	current_behavior = "forage_feed"
	hunger = maxf(0.0, hunger - 0.35)

func _bt_do_swim() -> void:
	current_behavior = "swim_parit"

func _bt_do_graze() -> void:
	current_behavior = "graze_idle"

func tick_ai(dt_s: float, weather: AlterraWeatherEngine = null, has_nearby_water: bool = true, has_feed: bool = true) -> String:
	if not _is_setup:
		return current_behavior
	var rain_mm := weather.rain_intensity_mm_hr if weather != null else 0.0
	wants_shelter = bool(spec.get("rain_averse", false)) and rain_mm >= 8.0
	wants_drink = has_nearby_water and thirst >= 0.55
	wants_forage = has_feed and hunger >= 0.50
	wants_swim = bool(spec.get("loves_water", false)) and has_nearby_water
	if bt_player != null:
		bt_player.update(maxf(dt_s, 0.016))
	return current_behavior

func step_metabolism(dt_hours: float, feed_available_kg: float, water_available_l: float) -> Dictionary:
	var days := maxf(0.0, dt_hours) / 24.0
	var need_feed := float(spec.get("feed_kg_day", 0.5)) * days
	var need_water := float(spec.get("water_l_day", 1.0)) * days
	var ate := minf(need_feed, maxf(0.0, feed_available_kg))
	var drank := minf(need_water, maxf(0.0, water_available_l))

	var feed_ratio := ate / maxf(need_feed, 1e-6)
	var water_ratio := drank / maxf(need_water, 1e-6)
	var wellness := minf(feed_ratio, water_ratio)

	hunger = clampf(hunger + (0.65 - feed_ratio * 0.65) * days * 2.0, 0.0, 1.0)
	thirst = clampf(thirst + (0.75 - water_ratio * 0.75) * days * 2.0, 0.0, 1.0)

	var eggs_gain := float(spec.get("eggs_per_day", 0.0)) * days * wellness
	var milk_gain := float(spec.get("milk_l_day", 0.0)) * days * wellness
	var manure_gain := float(spec.get("manure_kg_day", 0.0)) * days * maxf(0.25, feed_ratio)

	eggs_produced += eggs_gain
	milk_l_produced += milk_gain
	manure_buffer_kg += manure_gain

	return {
		"feed_eaten_kg": ate,
		"water_drank_l": drank,
		"eggs_gained": eggs_gain,
		"milk_gained_l": milk_gain,
		"manure_gained_kg": manure_gain,
	}

func collect_manure_to_compost(soil: AlterraSoilChemistry, plot_id: String) -> Dictionary:
	if soil == null or manure_buffer_kg <= 0.001:
		return {"ok": false, "compost_kg": 0.0}
	var ratio := float(spec.get("manure_compost_ratio", 0.50))
	var compost_kg := manure_buffer_kg * ratio
	var res := soil.apply_compost(plot_id, compost_kg)
	if not bool(res.get("ok", false)):
		return {"ok": false, "compost_kg": 0.0}
	manure_buffer_kg = 0.0
	return {"ok": true, "compost_kg": compost_kg, "plot_n": float(res["n"])}
