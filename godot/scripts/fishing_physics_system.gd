class_name AlterraFishingSystem
extends Node

## Real-SI fishing physics:
##   - 120 Hz ballistic lure cast with quadratic aerodynamic drag (rho_air = 1.225 kg/m³)
##   - Archimedes bobber (pelampung) buoyancy vs sinker & fish strike force
##   - Sagging catenary fishing line geometry
##   - Reel drag vs monofilament breaking tension fight resolver

const GRAVITY: float = 9.80665
const RHO_AIR: float = 1.225
const RHO_WATER: float = 998.2

var rod_length_m: float = 2.40
var line_break_tension_n: float = 48.0
var default_drag_n: float = 24.0
var bobber_mass_kg: float = 0.018
var bobber_volume_m3: float = 0.000045
var sinker_mass_kg: float = 0.012
var lure_drag_coeff: float = 0.47
var lure_area_m2: float = 0.0012

func configure_gear(gear_spec: Dictionary) -> void:
	rod_length_m = float(gear_spec.get("rod_length_m", rod_length_m))
	line_break_tension_n = float(gear_spec.get("line_break_tension_n", line_break_tension_n))
	default_drag_n = float(gear_spec.get("default_drag_n", default_drag_n))
	bobber_mass_kg = float(gear_spec.get("bobber_mass_kg", bobber_mass_kg))
	bobber_volume_m3 = float(gear_spec.get("bobber_volume_m3", bobber_volume_m3))
	sinker_mass_kg = float(gear_spec.get("sinker_mass_kg", sinker_mass_kg))
	lure_drag_coeff = float(gear_spec.get("lure_drag_coeff", lure_drag_coeff))
	lure_area_m2 = float(gear_spec.get("lure_area_m2", lure_area_m2))

func simulate_ballistic_cast(
	origin: Vector3,
	launch_vel: Vector3,
	terrain: AlterraDiggableTerrain,
	dt: float = 1.0 / 120.0,
	max_time_s: float = 6.0
) -> Dictionary:
	var pos := origin
	var vel := launch_vel
	var mass := maxf(0.005, bobber_mass_kg + sinker_mass_kg)
	var t := 0.0
	var wt := terrain.water_table_m if terrain != null else 1.10

	while t < max_time_s:
		var spd := vel.length()
		var drag_force := Vector3.ZERO
		if spd > 1e-4:
			var fd_mag := 0.5 * RHO_AIR * lure_drag_coeff * lure_area_m2 * spd * spd
			drag_force = -vel.normalized() * fd_mag
		var acc := Vector3(0.0, -GRAVITY, 0.0) + drag_force / mass
		vel += acc * dt
		pos += vel * dt
		t += dt
		var bed := terrain.sample_height(pos.x, pos.z) if terrain != null else 1.5
		var surface_y := maxf(bed, wt) if bed < wt else bed
		if pos.y <= surface_y and t > 0.05:
			pos.y = surface_y
			var in_water := bed < wt
			var horiz := Vector2(pos.x - origin.x, pos.z - origin.z).length()
			return {
				"landing_pos": pos,
				"in_water": in_water,
				"flight_time_s": t,
				"horizontal_range_m": horiz,
			}
	return {
		"landing_pos": pos,
		"in_water": false,
		"flight_time_s": t,
		"horizontal_range_m": Vector2(pos.x - origin.x, pos.z - origin.z).length(),
	}

func compute_bobber_buoyancy(extra_downward_force_n: float = 0.0) -> Dictionary:
	var weight_n := (bobber_mass_kg + sinker_mass_kg) * GRAVITY
	var max_buoy_n := RHO_WATER * bobber_volume_m3 * GRAVITY
	var total_down := weight_n + maxf(0.0, extra_downward_force_n)
	var sub_frac := clampf(total_down / maxf(max_buoy_n, 1e-6), 0.0, 1.0)
	return {
		"weight_n": weight_n,
		"max_buoyancy_n": max_buoy_n,
		"submerged_fraction": sub_frac,
		"is_submerged": total_down >= max_buoy_n,
	}

func compute_catenary_points(p_rod_tip: Vector3, p_bobber: Vector3, line_length_m: float, segments: int = 12) -> PackedVector3Array:
	var pts := PackedVector3Array()
	var n := maxi(2, segments)
	var chord := p_rod_tip.distance_to(p_bobber)
	var slack := maxf(0.0, line_length_m - chord)
	var sag := sqrt(maxf(0.0, 0.375 * chord * slack))
	for i in range(n + 1):
		var t := float(i) / float(n)
		var pt := p_rod_tip.lerp(p_bobber, t)
		if slack > 0.0:
			pt.y -= 4.0 * sag * t * (1.0 - t)
		pts.append(pt)
	return pts

func evaluate_fish_fight(fish_spec: Dictionary, reel_drag_n: float, rod_pull_n: float) -> Dictionary:
	var fish_force := float(fish_spec.get("fight_force_n", 10.0))
	var shock := fish_force + maxf(0.0, rod_pull_n)
	var peak_tension := minf(maxf(0.0, reel_drag_n), fish_force + maxf(0.0, rod_pull_n) * 0.5)
	if reel_drag_n > line_break_tension_n and shock > line_break_tension_n:
		return {
			"landed": false,
			"line_snapped": true,
			"peak_tension_n": shock,
			"line_break_tension_n": line_break_tension_n,
		}
	var landed := reel_drag_n <= line_break_tension_n and reel_drag_n > fish_force * 0.65
	return {
		"landed": landed,
		"line_snapped": false,
		"peak_tension_n": peak_tension,
		"fish_mass_kg": float(fish_spec.get("harvest_mass_kg", 0.35)),
	}
