# Kong (.shader) helper functions for Blender material nodes and G-buffer packing

str_gbuffer = """
float2 octahedron_wrap(float2 v) {
	float2 a;
	if (v.x >= 0.0) { a.x = 1.0; } else { a.x = -1.0; }
	if (v.y >= 0.0) { a.y = 1.0; } else { a.y = -1.0; }
	float2 r;
	r.x = 1.0 - abs(v.y);
	r.y = 1.0 - abs(v.x);
	return r * a;
}

float pack_f32_i16(float f, uint i) {
	return 0.062485207147583624 * min(f, 0.9990234375) + 0.062500476102698687 * float(i);
}
"""

str_cotangent_frame = """
float3x3 cotangent_frame(float3 n, float3 p, float2 uv) {
	float3 dp1 = ddx(p);
	float3 dp2 = ddy(p);
	float2 duv1 = ddx(uv);
	float2 duv2 = ddy(uv);
	float3 dp2perp = cross(dp2, n);
	float3 dp1perp = cross(n, dp1);
	float3 t = dp2perp * duv1.x + dp1perp * duv2.x;
	float3 b = dp2perp * duv1.y + dp1perp * duv2.y;
	float invmax = rsqrt(max(dot(t, t), dot(b, b)));
	return float3x3(t * invmax, b * invmax, n);
}
"""

str_linearize = """
float linearize(float depth, float2 proj) {
	return proj.y / (depth - proj.x);
}
"""

str_fmod = """
float fmod_glsl(float a, float b) {
	return a - b * floor(a / b);
}

float3 fmod_glsl3(float3 a, float3 b) {
	return a - b * floor(a / b);
}
"""

str_tex_proc = """
// Hash functions by Dave Hoskins
// https://www.shadertoy.com/view/4djSRW
float hash_f1(float p) {
	p = frac(p * 0.1031);
	p *= p + 33.33;
	p *= p + p;
	return frac(p);
}

float hash_f3(float3 p3) {
	p3 = frac(p3 * 0.1031);
	p3 += dot(p3, float3(p3.z, p3.y, p3.x) + 31.32);
	return frac((p3.x + p3.y) * p3.z);
}

float noise(float3 x) {
	float3 stp = float3(110.0, 241.0, 171.0);
	float3 i = floor(x);
	float3 f = frac(x);
	float n = dot(i, stp);
	float3 u = f * f * (3.0 - 2.0 * f);
	return lerp(
		lerp(
			lerp(hash_f1(n + dot(stp, float3(0.0, 0.0, 0.0))), hash_f1(n + dot(stp, float3(1.0, 0.0, 0.0))), u.x),
			lerp(hash_f1(n + dot(stp, float3(0.0, 1.0, 0.0))), hash_f1(n + dot(stp, float3(1.0, 1.0, 0.0))), u.x),
			u.y
		),
		lerp(
			lerp(hash_f1(n + dot(stp, float3(0.0, 0.0, 1.0))), hash_f1(n + dot(stp, float3(1.0, 0.0, 1.0))), u.x),
			lerp(hash_f1(n + dot(stp, float3(0.0, 1.0, 1.0))), hash_f1(n + dot(stp, float3(1.0, 1.0, 1.0))), u.x),
			u.y
		),
		u.z
	);
}

float fractal_noise(float3 p, float o) {
	float fscale = 1.0;
	float amp = 1.0;
	float sum = 0.0;
	float octaves = clamp(o, 0.0, 16.0);
	int n = int(octaves);
	for (int i = 0; i <= n; i += 1) {
		float t = noise(fscale * p);
		sum += t * amp;
		amp *= 0.5;
		fscale *= 2.0;
	}
	float rmd = octaves - floor(octaves);
	if (rmd != 0.0) {
		float t = noise(fscale * p);
		float sum2 = sum + t * amp;
		sum *= pow(2.0, float(n)) / (pow(2.0, float(n + 1)) - 1.0);
		sum2 *= pow(2.0, float(n + 1)) / (pow(2.0, float(n + 2)) - 1.0);
		return (1.0 - rmd) * sum + rmd * sum2;
	}
	else {
		sum *= pow(2.0, float(n)) / (pow(2.0, float(n + 1)) - 1.0);
		return sum;
	}
}
"""

str_tex_checker = """
float3 tex_checker(float3 co, float3 col1, float3 col2, float scale) {
	float3 p = (co + 0.000001 * 0.999999) * scale;
	float s = abs(floor(p.x)) + abs(floor(p.y)) + abs(floor(p.z));
	float m = s - 2.0 * floor(s / 2.0);
	if (m > 0.5) { return col1; }
	return col2;
}

float tex_checker_f(float3 co, float scale) {
	float3 p = (co + 0.000001 * 0.999999) * scale;
	float s = abs(floor(p.x)) + abs(floor(p.y)) + abs(floor(p.z));
	float m = s - 2.0 * floor(s / 2.0);
	if (m > 0.5) { return 1.0; }
	return 0.0;
}
"""

str_tex_voronoi = """
float voronoi_distance(float3 a, float3 b, int metric, float exponent) {
	if (metric == 0) {
		return distance(a, b);
	}
	else if (metric == 1) {
		return abs(a.x - b.x) + abs(a.y - b.y) + abs(a.z - b.z);
	}
	else if (metric == 2) {
		return max(abs(a.x - b.x), max(abs(a.y - b.y), abs(a.z - b.z)));
	}
	else if (metric == 3) {
		return pow(pow(abs(a.x - b.x), exponent) + pow(abs(a.y - b.y), exponent) + pow(abs(a.z - b.z), exponent), 1.0 / exponent);
	}
	else {
		return 0.5;
	}
}

float3 tex_voronoi(float3 coord, float r, int metric, int outp, float scale, float exp_val) {
	float randomness = clamp(r, 0.0, 1.0);
	float3 scaledCoord = coord * scale;
	float3 cellPosition = floor(scaledCoord);
	float3 localPosition = scaledCoord - cellPosition;
	float minDistance = 8.0;
	float3 targetOffset = float3(0.0, 0.0, 0.0);
	float3 targetPosition = float3(0.0, 0.0, 0.0);
	for (int k = -1; k <= 1; k += 1) {
		for (int j = -1; j <= 1; j += 1) {
			for (int i = -1; i <= 1; i += 1) {
				float3 cellOffset = float3(float(i), float(j), float(k));
				float3 pointPosition = cellOffset;
				if (randomness != 0.0) {
					pointPosition += float3(
						hash_f3(cellPosition + cellOffset),
						hash_f3(cellPosition + cellOffset + 972.37),
						hash_f3(cellPosition + cellOffset + 342.48)
					) * randomness;
				}
				float distanceToPoint = voronoi_distance(pointPosition, localPosition, metric, exp_val);
				if (distanceToPoint < minDistance) {
					targetOffset = cellOffset;
					minDistance = distanceToPoint;
					targetPosition = pointPosition;
				}
			}
		}
	}
	if (outp == 0) {
		return float3(minDistance, minDistance, minDistance);
	}
	else if (outp == 1) {
		if (randomness == 0.0) {
			return float3(
				hash_f3(cellPosition + targetOffset),
				hash_f3(cellPosition + targetOffset + 972.37),
				hash_f3(cellPosition + targetOffset + 342.48)
			);
		}
		return (targetPosition - targetOffset) / randomness;
	}
	return (targetPosition + cellPosition) / scale;
}
"""

str_tex_noise = """
float tex_noise(float3 p, float detail, float distortion) {
	float3 pk = p;
	if (distortion != 0.0) {
		float d = noise(p) * distortion;
		pk += float3(d, d, d);
	}
	return fractal_noise(pk, detail);
}
"""

str_tex_musgrave = """
float3 random3(float3 c) {
	float j = 4096.0 * sin(dot(c, float3(17.0, 59.4, 15.0)));
	float3 r;
	r.z = frac(512.0 * j);
	j *= 0.125;
	r.x = frac(512.0 * j);
	j *= 0.125;
	r.y = frac(512.0 * j);
	return r - 0.5;
}

float noise_tex(float3 p) {
	float F3 = 0.3333333;
	float G3 = 0.1666667;
	float3 s = floor(p + dot(p, float3(F3, F3, F3)));
	float3 x = p - s + dot(s, float3(G3, G3, G3));
	float3 e = step(float3(0.0, 0.0, 0.0), x - x.yzx);
	float3 i1 = e * (1.0 - e.zxy);
	float3 i2 = 1.0 - e.zxy * (1.0 - e);
	float3 x1 = x - i1 + G3;
	float3 x2 = x - i2 + 2.0 * G3;
	float3 x3 = x - 1.0 + 3.0 * G3;
	float4 w;
	w.x = max(0.6 - dot(x, x), 0.0);
	w.y = max(0.6 - dot(x1, x1), 0.0);
	w.z = max(0.6 - dot(x2, x2), 0.0);
	w.w = max(0.6 - dot(x3, x3), 0.0);
	w = w * w;
	w = w * w;
	float4 d;
	d.x = dot(random3(s), x);
	d.y = dot(random3(s + i1), x1);
	d.z = dot(random3(s + i2), x2);
	d.w = dot(random3(s + 1.0), x3);
	d *= w;
	return clamp(dot(d, float4(52.0, 52.0, 52.0, 52.0)), 0.0, 1.0);
}

float tex_musgrave_f(float3 p, float detail, float distortion) {
	float3 distorted_p = p + distortion * float3(
		noise_tex(p + float3(5.2, 1.3, 7.1)),
		noise_tex(p + float3(1.7, 9.2, 3.8)),
		noise_tex(p + float3(8.3, 2.8, 4.5))
	);
	float value = 0.0;
	float amplitude = 1.0;
	float frequency = 1.0;
	int octaves = int(clamp(detail, 1.0, 8.0));
	for (int i = 0; i < octaves; i += 1) {
		value += amplitude * noise_tex(distorted_p * frequency);
		frequency *= 2.0;
		amplitude *= 0.5;
	}
	return clamp(value, 0.0, 1.0);
}
"""

str_hue_sat = """
float3 hsv_to_rgb(float3 c) {
	float4 K = float4(1.0, 2.0 / 3.0, 1.0 / 3.0, 3.0);
	float3 p = abs(frac(c.xxx + K.xyz) * 6.0 - K.www);
	return c.z * lerp(K.xxx, clamp(p - K.xxx, 0.0, 1.0), c.y);
}

float3 rgb_to_hsv(float3 c) {
	float4 K = float4(0.0, -1.0 / 3.0, 2.0 / 3.0, -1.0);
	float4 p = lerp(float4(c.bg, K.wz), float4(c.gb, K.xy), step(c.b, c.g));
	float4 q = lerp(float4(p.xyw, c.r), float4(c.r, p.yzx), step(p.x, c.r));
	float d = q.x - min(q.w, q.y);
	float e = 0.0000000001;
	return float3(abs(q.z + (q.w - q.y) / (6.0 * d + e)), d / (q.x + e), q.x);
}

float3 hue_sat(float3 col, float4 shift) {
	float3 hsv = rgb_to_hsv(col);
	hsv.x += shift.x;
	hsv.y *= shift.y;
	hsv.z *= shift.z;
	return lerp(hsv_to_rgb(hsv), col, shift.w);
}
"""

str_wavelength_to_rgb = """
float3 wavelength_to_rgb(float t) {
	float3 r = t * 2.1 - float3(1.8, 1.14, 0.3);
	return 1.0 - r * r;
}
"""

str_tex_magic = """
float3 tex_magic(float3 p) {
	float a = 1.0 - (sin(p.x) + sin(p.y));
	float b = 1.0 - sin(p.x - p.y);
	float c = 1.0 - sin(p.x + p.y);
	return float3(a, b, c);
}

float tex_magic_f(float3 p) {
	float3 c = tex_magic(p);
	return (c.x + c.y + c.z) / 3.0;
}
"""

str_tex_brick_blender = """
float integer_noise(int n) {
	uint nn = (uint(n) + uint(1013)) & uint(2147483647);
	nn = (nn >> uint(13)) ^ nn;
	nn = (nn * (nn * nn * uint(60493) + uint(19990303)) + uint(1376312589)) & uint(2147483647);
	return 0.5 * (float(nn) / 1073741824.0);
}

float2 calc_brick_texture(float3 p, float mortar_size, float mortar_smooth, float bias, float brick_width, float row_height, float offset_amount, int offset_frequency, float squash_amount, int squash_frequency) {
	int rownum = int(floor(p.y / row_height));
	float offset = 0.0;
	if (offset_frequency != 0 && squash_frequency != 0) {
		if (rownum % squash_frequency == 0) {
			brick_width *= squash_amount;
		}
		if (rownum % offset_frequency == 0) {
			offset = brick_width * offset_amount;
		}
	}
	int bricknum = int(floor((p.x + offset) / brick_width));
	float x = (p.x + offset) - brick_width * float(bricknum);
	float y = p.y - row_height * float(rownum);
	float tint = clamp(integer_noise(rownum * 65536 + (bricknum & 65535)) + bias, 0.0, 1.0);
	float min_dist = min(min(x, y), min(brick_width - x, row_height - y));
	if (min_dist >= mortar_size) {
		return float2(tint, 0.0);
	}
	else if (mortar_smooth == 0.0) {
		return float2(tint, 1.0);
	}
	else {
		min_dist = 1.0 - min_dist / mortar_size;
		return float2(tint, smoothstep(0.0, mortar_smooth, min_dist));
	}
}

float3 tex_brick_blender(float3 co, float3 color1, float3 color2, float3 mortar, float scale, float mortar_size, float mortar_smooth, float bias, float brick_width, float row_height, float offset_amount, float offset_frequency, float squash_amount, float squash_frequency) {
	float2 f2 = calc_brick_texture(co * scale, mortar_size, mortar_smooth, bias, brick_width, row_height, offset_amount, int(offset_frequency), squash_amount, int(squash_frequency));
	float tint = f2.x;
	float f = f2.y;
	if (f != 1.0) {
		float facm = 1.0 - tint;
		color1 = facm * color1 + tint * color2;
	}
	return lerp(color1, mortar, f);
}

float tex_brick_blender_f(float3 co, float3 color1, float3 color2, float3 mortar, float scale, float mortar_size, float mortar_smooth, float bias, float brick_width, float row_height, float offset_amount, float offset_frequency, float squash_amount, float squash_frequency) {
	float2 f2 = calc_brick_texture(co * scale, mortar_size, mortar_smooth, bias, brick_width, row_height, offset_amount, int(offset_frequency), squash_amount, int(squash_frequency));
	return f2.y;
}
"""

str_tex_wave = """
float tex_wave_f(float3 p, int wtype, int profile, float dist, float detail, float detail_scale, float phase_offset) {
	float n = 0.0;
	if (wtype == 0) {
		n = (p.x + p.y + p.z) * 9.5;
	}
	else {
		n = length(p) * 13.0;
	}
	if (dist != 0.0) {
		n += dist * fractal_noise(p * detail_scale, detail) * 2.0 - 1.0;
	}
	n += phase_offset;
	if (profile == 0) {
		return 0.5 + 0.5 * sin(n - PI);
	}
	else {
		n /= 2.0 * PI;
		return n - floor(n);
	}
}
"""

str_brightcontrast = """
float3 brightcontrast(float3 col, float bright, float contr) {
	float a = 1.0 + contr;
	float b = bright - contr * 0.5;
	return max(a * col + b, 0.0);
}
"""

str_fresnel = """
float fresnel(float eta, float c) {
	float g = eta * eta - 1.0 + c * c;
	if (g < 0.0) { return 1.0; }
	g = sqrt(g);
	float a = (g - c) / (g + c);
	float b = ((g + c) * c - 1.0) / ((g - c) * c + 1.0);
	return 0.5 * a * a * (1.0 + b * b);
}
"""

str_safe_divide = """
float3 safe_divide(float3 a, float3 b) {
	float3 r = float3(0.0, 0.0, 0.0);
	if (b.x != 0.0) { r.x = a.x / b.x; }
	if (b.y != 0.0) { r.y = a.y / b.y; }
	if (b.z != 0.0) { r.z = a.z / b.z; }
	return r;
}
"""

str_project = """
float3 project(float3 v, float3 v_proj) {
	float lenSquared = dot(v_proj, v_proj);
	if (lenSquared != 0.0) {
		return (dot(v, v_proj) / lenSquared) * v_proj;
	}
	return float3(0.0, 0.0, 0.0);
}
"""

str_wrap = """
float wrap_f(float value, float max_v, float min_v) {
	float range = max_v - min_v;
	if (range != 0.0) {
		return value - (range * floor((value - min_v) / range));
	}
	return min_v;
}

float3 wrap(float3 value, float3 max_v, float3 min_v) {
	return float3(
		wrap_f(value.x, max_v.x, min_v.x),
		wrap_f(value.y, max_v.y, min_v.y),
		wrap_f(value.z, max_v.z, min_v.z)
	);
}
"""

str_blackbody = """
float3 blackbody(float temperature) {
	float3 rgb = float3(0.0, 0.0, 0.0);
	float t_inv = 1.0 / temperature;
	if (temperature >= 12000.0) {
		rgb = float3(0.826270103, 0.994478524, 1.56626022);
	}
	else if (temperature < 965.0) {
		rgb = float3(4.70366907, 0.0, 0.0);
	}
	else {
		if (temperature >= 6365.0) {
			float3 r = float3(3787.65709, 0.00000936026, 0.398995841);
			float3 g = float3(-500.279505, -0.00000459745, 1.09090465);
			float4 b = float4(0.0, -0.00000002731, 0.00042406855, -0.752204323);
			rgb = float3(r.r * t_inv + r.g * temperature + r.b, g.r * t_inv + g.g * temperature + g.b, ((b.r * temperature + b.g) * temperature + b.b) * temperature + b.a);
		}
		else if (temperature >= 3315.0) {
			float3 r = float3(4601.24770, 0.00002897276, 0.148001316);
			float3 g = float3(-1181.34453, -0.00002189134, 1.30656109);
			float4 b = float4(0.0, -0.00000001551, 0.00038167516, -0.730646033);
			rgb = float3(r.r * t_inv + r.g * temperature + r.b, g.r * t_inv + g.g * temperature + g.b, ((b.r * temperature + b.g) * temperature + b.b) * temperature + b.a);
		}
		else if (temperature >= 1902.0) {
			float3 r = float3(4668.49800, 0.00002856550, 0.129075375);
			float3 g = float3(-1425.46105, -0.00004017309, 1.44002695);
			float4 b = float4(-0.00000000002, 0.00000017944, -0.00026056188, -0.0141761141);
			rgb = float3(r.r * t_inv + r.g * temperature + r.b, g.r * t_inv + g.g * temperature + g.b, ((b.r * temperature + b.g) * temperature + b.b) * temperature + b.a);
		}
		else if (temperature >= 1449.0) {
			float3 r = float3(4106.71449, -0.00008619499, 0.641423749);
			float3 g = float3(-1220.75471, 0.00002562454, 1.20753416);
			rgb = float3(r.r * t_inv + r.g * temperature + r.b, g.r * t_inv + g.g * temperature + g.b, 0.0);
		}
		else if (temperature >= 1167.0) {
			float3 r = float3(3377.63626, -0.00043458170, 1.64843306);
			float3 g = float3(-1004.02363, 0.00012918979, 0.908181524);
			rgb = float3(r.r * t_inv + r.g * temperature + r.b, g.r * t_inv + g.g * temperature + g.b, 0.0);
		}
		else {
			float3 r = float3(2524.32244, -0.00106185848, 3.11067539);
			float3 g = float3(-750.343014, 0.00031567961, 0.473464526);
			rgb = float3(r.r * t_inv + r.g * temperature + r.b, g.r * t_inv + g.g * temperature + g.b, 0.0);
		}
	}
	return rgb;
}
"""

str_map_range_linear = """
float map_range_linear(float value, float fromMin, float fromMax, float toMin, float toMax) {
	if (fromMax != fromMin) {
		return toMin + ((value - fromMin) / (fromMax - fromMin)) * (toMax - toMin);
	}
	else {
		return 0.0;
	}
}
"""

str_map_range_stepped = """
float map_range_stepped(float value, float fromMin, float fromMax, float toMin, float toMax, float steps) {
	if (fromMax != fromMin) {
		float factor = (value - fromMin) / (fromMax - fromMin);
		if (steps > 0.0) {
			factor = floor(factor * (steps + 1.0)) / steps;
		}
		else {
			factor = 0.0;
		}
		return toMin + factor * (toMax - toMin);
	}
	else {
		return 0.0;
	}
}
"""

str_map_range_smoothstep = """
float map_range_smoothstep(float value, float fromMin, float fromMax, float toMin, float toMax) {
	if (fromMax != fromMin) {
		float factor = 0.0;
		if (fromMin > fromMax) {
			factor = 1.0 - smoothstep(fromMax, fromMin, value);
		}
		else {
			factor = smoothstep(fromMin, fromMax, value);
		}
		return toMin + factor * (toMax - toMin);
	}
	else {
		return 0.0;
	}
}
"""

str_map_range_smootherstep = """
float safe_divide_f(float a, float b) {
	if (b != 0.0) { return a / b; }
	return 0.0;
}

float smootherstep(float edge0, float edge1, float x) {
	x = clamp(safe_divide_f((x - edge0), (edge1 - edge0)), 0.0, 1.0);
	return x * x * x * (x * (x * 6.0 - 15.0) + 10.0);
}

float map_range_smootherstep(float value, float fromMin, float fromMax, float toMin, float toMax) {
	if (fromMax != fromMin) {
		float factor = 0.0;
		if (fromMin > fromMax) {
			factor = 1.0 - smootherstep(fromMax, fromMin, value);
		}
		else {
			factor = smootherstep(fromMin, fromMax, value);
		}
		return toMin + factor * (toMax - toMin);
	}
	else {
		return 0.0;
	}
}
"""

str_rotate_around_axis = """
float3 rotate_around_axis(float3 p, float3 axis, float angle) {
	float costheta = cos(angle);
	float sintheta = sin(angle);
	float3 r;
	r.x = ((costheta + (1.0 - costheta) * axis.x * axis.x) * p.x) +
		(((1.0 - costheta) * axis.x * axis.y - axis.z * sintheta) * p.y) +
		(((1.0 - costheta) * axis.x * axis.z + axis.y * sintheta) * p.z);
	r.y = (((1.0 - costheta) * axis.x * axis.y + axis.z * sintheta) * p.x) +
		((costheta + (1.0 - costheta) * axis.y * axis.y) * p.y) +
		(((1.0 - costheta) * axis.y * axis.z - axis.x * sintheta) * p.z);
	r.z = (((1.0 - costheta) * axis.x * axis.z - axis.y * sintheta) * p.x) +
		(((1.0 - costheta) * axis.y * axis.z + axis.x * sintheta) * p.y) +
		((costheta + (1.0 - costheta) * axis.z * axis.z) * p.z);
	return r;
}
"""

str_euler_to_mat3 = """
float3x3 euler_to_mat3(float3 euler) {
	float cx = cos(euler.x);
	float cy = cos(euler.y);
	float cz = cos(euler.z);
	float sx = sin(euler.x);
	float sy = sin(euler.y);
	float sz = sin(euler.z);
	return float3x3(
		float3(cy * cz, cy * sz, -sy),
		float3(sy * sx * cz - cx * sz, sy * sx * sz + cx * cz, cy * sx),
		float3(sy * cx * cz + sx * sz, sy * cx * sz - sx * cz, cy * cx)
	);
}
"""
