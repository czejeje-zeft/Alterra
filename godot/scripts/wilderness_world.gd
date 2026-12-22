extends Node3D

@onready var weather: AlterraWeatherEngine = $WeatherEngine
@onready var wind: AlterraWindSystem = $WindSystem
@onready var terrain: AlterraDiggableTerrain = $DiggableTerrain
@onready var hydrology: AlterraHydrologySystem = $HydrologySystem
@onready var flora: AlterraWildernessFloraManager = $WildernessFlora
@onready var tools: AlterraToolSystem = $ToolSystem
@onready var avatar: AlterraExplorerAvatar = $ExplorerAvatar
@onready var sun_light: DirectionalLight3D = $SunLight
@onready var world_env: WorldEnvironment = $WorldEnvironment

func _ready() -> void:
	var anchor := AlterraGeoAnchor.new()
	anchor.load_from_json("res://../world/geo_anchor.json")
	terrain.load_terrain()
	flora.load_manifest()
	wind.bind_weather(weather)
	hydrology.initialize(terrain, weather)
	avatar.bind_world(flora, hydrology, weather, terrain, tools, self)
	avatar.global_position = Vector3(-42.0, terrain.sample_height(-42.0, 48.0) + 0.1, 48.0)

func _process(_delta: float) -> void:
	if weather == null or sun_light == null:
		return
	var alt := weather.sun_altitude_deg
	if alt > -1.0:
		sun_light.visible = true
		sun_light.look_at_from_position(weather.sun_direction * 120.0, Vector3.ZERO, Vector3.UP)
		sun_light.light_color = weather.sun_color
		sun_light.light_energy = clampf(weather.solar_irradiance_w_m2 / 380.0, 0.1, 3.0)
	else:
		sun_light.visible = false
	if world_env != null and world_env.environment != null:
		world_env.environment.volumetric_fog_density = weather.fog_density
