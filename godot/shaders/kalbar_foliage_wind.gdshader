shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled, diffuse_burley, specular_schlick_ggx;

// 3-tier wind-driven foliage shader (rooted sway + traveling gusts + flutter + avatar parting)
uniform sampler2D albedo_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap, repeat_disable;
uniform sampler2D orm_tex : filter_linear_mipmap, repeat_disable;
uniform float alpha_cutoff = 0.42;
uniform float sway_strength = 0.35;
uniform float flutter_strength = 0.09;
uniform bool is_low_brush = false;

global uniform vec2 alterra_wind_dir;
global uniform float alterra_wind_speed;
global uniform float alterra_wind_gust;
global uniform float alterra_time;
global uniform float alterra_rain_wetness;
global uniform vec3 alterra_avatar_pos;

void vertex() {
	float bend = COLOR.r;     // 0.0 strictly at roots -> 1.0 at canopy apex
	float flutter = COLOR.g;  // 0.0 on wood bark -> 1.0 at leaf/frond tip
	vec3 world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec2 wdir = length(alterra_wind_dir) > 0.001 ? normalize(alterra_wind_dir) : vec2(1.0, 0.0);

	// Coherent traveling world-space gust wave
	float gust_wave = sin(dot(world_pos.xz, wdir) * 0.16 - alterra_time * (1.2 + alterra_wind_speed * 0.14));
	float sway_mag = (0.35 + alterra_wind_speed * 0.18) * (1.0 + alterra_wind_gust * gust_wave) * sway_strength * bend;
	VERTEX.x += wdir.x * sway_mag;
	VERTEX.z += wdir.y * sway_mag;

	// High-frequency leaf/frond flutter
	float fl_phase = alterra_time * (3.2 + alterra_wind_speed * 0.45) + dot(world_pos, vec3(2.3, 1.7, 2.9));
	float fl = sin(fl_phase) * flutter_strength * flutter * (0.35 + alterra_wind_speed * 0.12);
	VERTEX.y += fl * 0.5;
	VERTEX.x += wdir.y * fl;
	VERTEX.z -= wdir.x * fl;

	// Physical avatar parting bend when walking through semak / pakis / rumput
	if (is_low_brush) {
		vec2 d_av = world_pos.xz - alterra_avatar_pos.xz;
		float dist = length(d_av);
		if (dist < 1.25 && dist > 0.01) {
			float push = (1.0 - dist / 1.25);
			push = push * push * 0.55 * bend;
			vec2 pdir = normalize(d_av);
			VERTEX.x += pdir.x * push;
			VERTEX.z += pdir.y * push;
			VERTEX.y -= push * 0.28;
		}
	}
}

void fragment() {
	vec4 tex = texture(albedo_tex, UV);
	vec3 orm = texture(orm_tex, UV).rgb;
	vec3 alb = tex.rgb * mix(1.0, 0.72, alterra_rain_wetness * 0.65);

	ALBEDO = alb;
	ALPHA = tex.a;
	ALPHA_SCISSOR_THRESHOLD = alpha_cutoff;
	AO = clamp(orm.r * mix(0.65, 1.0, COLOR.b), 0.25, 1.0);
	ROUGHNESS = clamp(mix(orm.g, 0.14, alterra_rain_wetness * 0.85), 0.08, 0.92);
	SPECULAR = mix(0.45, 0.72, alterra_rain_wetness);
	METALLIC = 0.0;
	BACKLIGHT = alb * 0.38; // Physical backlit equatorial leaf translucency
	NORMAL_MAP = texture(normal_tex, UV).rgb;
	NORMAL_MAP_DEPTH = 0.95;
}
