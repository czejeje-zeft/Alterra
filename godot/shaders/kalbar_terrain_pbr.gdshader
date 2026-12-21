shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, diffuse_burley, specular_schlick_ggx;

// 4-layer 2K Kalbar Soil Shader with triplanar cut-bank projection & live rain/groundwater wetness
uniform sampler2D peat_albedo : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D peat_normal : hint_normal, filter_linear_mipmap, repeat_enable;
uniform sampler2D peat_orm : filter_linear_mipmap, repeat_enable;

uniform sampler2D moss_albedo : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D moss_normal : hint_normal, filter_linear_mipmap, repeat_enable;
uniform sampler2D moss_orm : filter_linear_mipmap, repeat_enable;

uniform sampler2D subsoil_albedo : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D subsoil_normal : hint_normal, filter_linear_mipmap, repeat_enable;
uniform sampler2D subsoil_orm : filter_linear_mipmap, repeat_enable;

uniform sampler2D silt_albedo : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D silt_normal : hint_normal, filter_linear_mipmap, repeat_enable;
uniform sampler2D silt_orm : filter_linear_mipmap, repeat_enable;

uniform float tile_scale = 0.28; // ~3.5 m per 2K tile (crisp leaf & root detail)
uniform float normal_strength = 1.05;

global uniform float alterra_rain_wetness;

varying vec3 v_world_pos;
varying vec3 v_world_normal;
varying vec4 v_color;

vec3 sample_triplanar(sampler2D tex, vec3 wp, vec3 wn, float scale) {
	vec3 blend = abs(wn);
	blend = pow(blend, vec3(4.0));
	blend /= max(blend.x + blend.y + blend.z, 0.0001);
	vec3 cx = texture(tex, wp.zy * scale).rgb;
	vec3 cy = texture(tex, wp.xz * scale).rgb;
	vec3 cz = texture(tex, wp.xy * scale).rgb;
	return cx * blend.x + cy * blend.y + cz * blend.z;
}

void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	v_color = COLOR; // R=excavation_depth, G=ground_wetness, B=submerged_silt, A=bush_vs_forest
}

void fragment() {
	float excav = clamp(v_color.r, 0.0, 1.0);
	float gw_wet = clamp(v_color.g, 0.0, 1.0);
	float submerged = clamp(v_color.b, 0.0, 1.0);
	float bush_mix = clamp(v_color.a, 0.0, 1.0);

	// Steep cut trench walls auto-blend to stratified dug peat-clay subsoil (triplanar -> zero stretch!)
	float slope_cut = clamp((0.86 - v_world_normal.y) * 4.5, 0.0, 1.0);
	float subsoil_w = clamp(max(excav, slope_cut * 0.92), 0.0, 1.0);

	vec2 uv = v_world_pos.xz * tile_scale;
	vec3 a_peat = texture(peat_albedo, uv).rgb;
	vec3 a_moss = texture(moss_albedo, uv).rgb;
	vec3 a_sub = sample_triplanar(subsoil_albedo, v_world_pos, v_world_normal, tile_scale * 1.15);
	vec3 a_silt = texture(silt_albedo, uv).rgb;

	vec3 o_peat = texture(peat_orm, uv).rgb;
	vec3 o_moss = texture(moss_orm, uv).rgb;
	vec3 o_sub = sample_triplanar(subsoil_orm, v_world_pos, v_world_normal, tile_scale * 1.15);
	vec3 o_silt = texture(silt_orm, uv).rgb;

	vec3 n_peat = texture(peat_normal, uv).rgb;
	vec3 n_moss = texture(moss_normal, uv).rgb;
	vec3 n_sub = sample_triplanar(subsoil_normal, v_world_pos, v_world_normal, tile_scale * 1.15);
	vec3 n_silt = texture(silt_normal, uv).rgb;

	vec3 alb = mix(a_peat, a_moss, bush_mix);
	vec3 orm = mix(o_peat, o_moss, bush_mix);
	vec3 nrm = mix(n_peat, n_moss, bush_mix);

	alb = mix(alb, a_sub, subsoil_w);
	orm = mix(orm, o_sub, subsoil_w);
	nrm = mix(nrm, n_sub, subsoil_w);

	alb = mix(alb, a_silt, submerged);
	orm = mix(orm, o_silt, submerged);
	nrm = mix(nrm, n_silt, submerged);

	// Dynamic darkening & glossy wet roughness from groundwater capillary rise + live rainfall
	float wetness = clamp(max(gw_wet, alterra_rain_wetness * 0.85), 0.0, 1.0);
	alb *= mix(1.0, 0.48, wetness);
	float rough = mix(orm.g, 0.14, wetness * 0.88);

	ALBEDO = alb;
	AO = orm.r;
	ROUGHNESS = clamp(rough, 0.08, 0.96);
	METALLIC = 0.0;
	SPECULAR = mix(0.45, 0.72, wetness);
	NORMAL_MAP = nrm;
	NORMAL_MAP_DEPTH = normal_strength;
}
