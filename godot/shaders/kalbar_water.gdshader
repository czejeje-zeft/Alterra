shader_type spatial;
render_mode blend_mix, depth_draw_always, cull_back, specular_schlick_ggx;

// Physically inspired Borneo tannin peat water (Beer-Lambert absorption + Schlick Fresnel IOR 1.333)
uniform sampler2D water_normal_a : hint_normal, filter_linear_mipmap, repeat_enable;
uniform sampler2D water_normal_b : hint_normal, filter_linear_mipmap, repeat_enable;
uniform sampler2D screen_tex : hint_screen_texture, filter_linear_mipmap;
uniform sampler2D depth_tex : hint_depth_texture, filter_nearest;

uniform vec3 shallow_color : source_color = vec3(0.24, 0.19, 0.09); // Warm amber-tea shallow peat water
uniform vec3 deep_color : source_color = vec3(0.035, 0.055, 0.032); // Rich dark Borneo blackwater
uniform float absorption_rate = 1.65;
uniform float normal_scale = 0.22;
uniform vec2 flow_velocity = vec2(0.25, 0.05);
uniform float rain_intensity = 0.0; // mm/hr

global uniform vec2 alterra_wind_dir;
global uniform float alterra_wind_speed;
global uniform float alterra_time;

varying vec3 v_world_pos;

float hash21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

// Procedural expanding raindrop rings advected over world XZ
vec2 rain_ripples(vec2 wp, float t, float strength) {
	if (strength <= 0.01) return vec2(0.0);
	vec2 cell = floor(wp * 2.2);
	vec2 gv = fract(wp * 2.2) - 0.5;
	float h = hash21(cell);
	float phase = fract(t * (1.2 + h * 0.7) + h * 7.3);
	float dist = length(gv);
	float ring = sin((dist - phase * 0.55) * 42.0) * exp(-dist * 7.5) * (1.0 - phase);
	vec2 dir = dist > 0.001 ? normalize(gv) : vec2(0.0);
	return dir * ring * strength * 0.14;
}

void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	// Subtle live wind ripples on water surface
	float w = 0.012 + min(alterra_wind_speed, 12.0) * 0.003;
	float wave = sin(v_world_pos.x * 1.4 + alterra_time * 1.8) * cos(v_world_pos.z * 1.1 + alterra_time * 1.5);
	VERTEX.y += wave * w;
}

void fragment() {
	vec2 drift_a = (flow_velocity + alterra_wind_dir * (0.04 + alterra_wind_speed * 0.02)) * alterra_time;
	vec2 drift_b = (flow_velocity * 0.55 - alterra_wind_dir.yx * 0.03) * alterra_time;

	vec3 n_a = texture(water_normal_a, v_world_pos.xz * 0.22 - drift_a).rgb * 2.0 - 1.0;
	vec3 n_b = texture(water_normal_b, v_world_pos.xz * 0.37 - drift_b).rgb * 2.0 - 1.0;
	vec2 r_off = rain_ripples(v_world_pos.xz, alterra_time, clamp(rain_intensity / 12.0, 0.0, 1.0));
	vec3 n_mix = normalize(vec3((n_a.xy + n_b.xy) * normal_scale + r_off, 1.0));

	// Approximate Beer-Lambert optical water depth using scene depth buffer
	float depth_raw = texture(depth_tex, SCREEN_UV).r;
	vec3 ndc = vec3(SCREEN_UV * 2.0 - 1.0, depth_raw);
	vec4 view_pos = INV_PROJECTION_MATRIX * vec4(ndc, 1.0);
	view_pos.xyz /= view_pos.w;
	float water_depth = max(0.0, -view_pos.z + VERTEX.z);

	float absorb = 1.0 - exp(-water_depth * absorption_rate);
	vec3 water_tint = mix(shallow_color, deep_color, clamp(absorb, 0.0, 1.0));

	vec2 refract_uv = clamp(SCREEN_UV + n_mix.xy * 0.022 * clamp(water_depth, 0.0, 1.5), vec2(0.001), vec2(0.999));
	vec3 refracted = texture(screen_tex, refract_uv).rgb;

	// Exact Schlick Fresnel for air->water (IOR 1.333 => F0 = 0.02)
	float ndotv = max(dot(normalize(NORMAL), normalize(VIEW)), 0.0);
	float fresnel = 0.02 + 0.98 * pow(1.0 - ndotv, 5.0);

	vec3 col = mix(refracted * mix(vec3(1.0), water_tint * 2.2, clamp(absorb * 0.85, 0.0, 0.92)), water_tint, clamp(absorb * 0.65, 0.0, 0.88));
	ALBEDO = col;
	ALPHA = clamp(0.45 + absorb * 0.52 + fresnel * 0.35, 0.0, 0.98);
	ROUGHNESS = clamp(0.03 + clamp(alterra_wind_speed * 0.006, 0.0, 0.09) + clamp(rain_intensity * 0.004, 0.0, 0.06), 0.02, 0.18);
	METALLIC = 0.0;
	SPECULAR = 0.78;
	NORMAL_MAP = n_mix * 0.5 + 0.5;
	NORMAL_MAP_DEPTH = 0.85;
}
