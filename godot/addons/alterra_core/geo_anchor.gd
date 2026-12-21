class_name AlterraGeoAnchor
extends RefCounted

## WGS84 ellipsoid constants (exact meters)
const WGS84_A: float = 6378137.0
const WGS84_F: float = 1.0 / 298.257223563
const WGS84_E2: float = WGS84_F * (2.0 - WGS84_F)
const STANDARD_GRAVITY: float = 9.80665

var origin_lat_deg: float = -6.2088
var origin_lon_deg: float = 106.8456
var origin_elevation_m: float = 10.0
var chunk_size_m: float = 128.0
var target_area_m2: float = 6500.0
var configured: bool = false

func configure(lat_deg: float, lon_deg: float, elevation_m: float = 0.0, p_chunk_size_m: float = 128.0) -> void:
	origin_lat_deg = lat_deg
	origin_lon_deg = lon_deg
	origin_elevation_m = elevation_m
	chunk_size_m = p_chunk_size_m
	configured = true

func load_from_json(path: String = "res://../world/geo_anchor.json") -> bool:
	if not FileAccess.file_exists(path):
		return false
	var text := FileAccess.get_file_as_string(path)
	var data: Variant = JSON.parse_string(text)
	if typeof(data) != TYPE_DICTIONARY:
		return false
	var origin: Dictionary = data.get("origin", {})
	var parcel: Dictionary = data.get("initial_parcel", {})
	var streaming: Dictionary = data.get("world_streaming", {})
	origin_lat_deg = float(origin.get("latitude", origin_lat_deg))
	origin_lon_deg = float(origin.get("longitude", origin_lon_deg))
	origin_elevation_m = float(origin.get("elevation_m", origin_elevation_m))
	target_area_m2 = float(parcel.get("measured_area_m2", parcel.get("target_area_m2", target_area_m2)))
	chunk_size_m = float(streaming.get("chunk_size_m", chunk_size_m))
	configured = bool(data.get("configured", false))
	return true

## Meters per degree at origin latitude using WGS84 meridional & transverse radii of curvature
func _meters_per_degree() -> Vector2:
	var lat_rad := deg_to_rad(origin_lat_deg)
	var sin_lat := sin(lat_rad)
	var denom := sqrt(1.0 - WGS84_E2 * sin_lat * sin_lat)
	var n_radius := WGS84_A / denom
	var m_radius := WGS84_A * (1.0 - WGS84_E2) / (denom * denom * denom)
	var m_per_deg_lat := m_radius * PI / 180.0
	var m_per_deg_lon := n_radius * cos(lat_rad) * PI / 180.0
	return Vector2(m_per_deg_lon, m_per_deg_lat)

## Converts WGS84 (lat, lon, elevation_m) -> Godot local SI meters (+X East, +Y Up, -Z North)
func wgs84_to_local(lat_deg: float, lon_deg: float, elevation_m: float = 0.0) -> Vector3:
	var scale := _meters_per_degree()
	var east_m := (lon_deg - origin_lon_deg) * scale.x
	var north_m := (lat_deg - origin_lat_deg) * scale.y
	var up_m := elevation_m - origin_elevation_m
	return Vector3(east_m, up_m, -north_m)

## Converts Godot local SI meters (+X East, +Y Up, -Z North) -> PackedFloat64Array([lat_deg, lon_deg, elevation_m])
## Uses 64-bit float storage because Vector3 is float32 (~1.1 m quantization at 100+ deg longitude).
func local_to_wgs84(local_pos: Vector3) -> PackedFloat64Array:
	var scale := _meters_per_degree()
	var lon_deg: float = origin_lon_deg + float(local_pos.x) / scale.x
	var lat_deg: float = origin_lat_deg + float(-local_pos.z) / scale.y
	var elev_m: float = origin_elevation_m + float(local_pos.y)
	return PackedFloat64Array([lat_deg, lon_deg, elev_m])

## Maps a local position to its streaming chunk index (future expansion beyond 6,500 m²)
func local_to_chunk(local_pos: Vector3) -> Vector2i:
	return Vector2i(int(floor(local_pos.x / chunk_size_m)), int(floor(local_pos.z / chunk_size_m)))

## Side length of a square parcel covering target_area_m2 (6,500 m² -> ~80.6226 m)
func parcel_square_side_m() -> float:
	return sqrt(target_area_m2)

## Exact UTM EPSG code for current origin (326xx North / 327xx South)
func utm_epsg() -> int:
	var zone := int(floor((origin_lon_deg + 180.0) / 6.0)) + 1
	return (32700 + zone) if origin_lat_deg < 0.0 else (32600 + zone)
