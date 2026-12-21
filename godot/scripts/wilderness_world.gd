extends Node3D

@onready var terrain: AlterraDiggableTerrain = $DiggableTerrain
@onready var flora: AlterraWildernessFloraManager = $WildernessFlora

func _ready() -> void:
	var anchor := AlterraGeoAnchor.new()
	anchor.load_from_json("res://../world/geo_anchor.json")
	terrain.load_terrain()
	flora.load_manifest()
