// Armory runtime
// https://github.com/armory3d/armorblend
//
// Scenes exported from Blender are built into an Armory project (.arm), which
// `Armory --player` runs. The project's first script ("main.c", generated on
// export) includes this file and the trait scripts, adds the traits and calls
// armory_start().
//
// Traits are MiniC scripts. Since scripts are pasted into a single unit, functions
// of a trait are prefixed with its name:
//
//     void MyTrait_update() {
//         object_t *o = trait_object();
//         transform_rotate(o->transform, vec4_z_axis(), trait_prop_float("speed", 0.01));
//     }
//
//     void MyTrait_init() {
//         trait_notify_on_update(MyTrait_update);
//     }
//
// Callbacks take no arguments, trait_object(), trait_data() and trait_prop_*()
// refer to the trait whose callback is running. Engine and ui calls come from the
// Armory script api (`Armory --api`).

// MiniC supports at most 8 user-defined structs across all included scripts;
// keep only public handle structs here and store internal tables as parallel arrays.

typedef struct trait {
	char      *name;        // Trait class name, such as "SimpleRotateObject"
	char      *object_name; // Object the trait is attached to, NULL for scene traits
	object_t  *object;
	void      *init;
	void      *pre_update;
	void      *update;
	void      *late_update;
	void      *remove;
	void      *data;  // Per-instance state allocated by the trait
	any_map_t *props; // Property values set in Blender, as strings
	int        is_scene;
	int        removed;
} trait_t;

typedef struct armory_event {
	char *name;
	void *fn;
	int   mask;
	int   removed;
} armory_event_t;

typedef struct armory_light {
	char     *object_name;
	object_t *object;
	int       type;       // 0=point, 1=sun, 2=spot, 3=area
	float     r;
	float     g;
	float     b;
	float     energy;
	float     radius;
	float     spot_size;
	float     spot_blend;
	float     cutoff;
	float     size_x;
	float     size_y;
	int       use_shadow;
	int       visible;
} armory_light_t;

any_array_t *armory_traits          = NULL;
any_array_t *armory_anim_obj_name   = NULL;
any_array_t *armory_anim_obj        = NULL;
f32_array_t *armory_anim_fps        = NULL;
f32_array_t *armory_anim_start      = NULL;
f32_array_t *armory_anim_end        = NULL;
f32_array_t *armory_anim_frame      = NULL;
any_array_t *armory_anim_keys       = NULL; // each entry: f32_array_t of 10 floats per key
any_array_t *armory_clip_obj_name   = NULL;
any_array_t *armory_clip_obj        = NULL;
f32_array_t *armory_clip_fps        = NULL;
f32_array_t *armory_clip_speed      = NULL;
f32_array_t *armory_clip_frame      = NULL;
i32_array_t *armory_clip_start      = NULL;
i32_array_t *armory_clip_end        = NULL;
i32_array_t *armory_clip_last_frame = NULL;
i32_array_t *armory_clip_count      = NULL;
i32_array_t *armory_clip_dirty      = NULL;
any_array_t *armory_clip_act_obj    = NULL;
any_array_t *armory_clip_act_name   = NULL;
i32_array_t *armory_clip_act_start  = NULL;
i32_array_t *armory_clip_act_end    = NULL;
any_array_t *armory_submesh_owner   = NULL;
any_array_t *armory_submesh_sub     = NULL;
any_array_t *armory_attach_obj      = NULL;
any_array_t *armory_attach_skin     = NULL;
i32_array_t *armory_attach_bone     = NULL;
any_array_t *armory_attach_rest     = NULL;
any_array_t *armory_lights          = NULL;
any_map_t   *armory_shadow_scons    = NULL;
any_array_t *armory_sh_name         = NULL;
any_array_t *armory_sh_script_key   = NULL;
any_array_t *armory_sh_kong         = NULL;
any_array_t *armory_sh_const_names  = NULL;
any_array_t *armory_sh_const_types  = NULL;
any_array_t *armory_sh_const_links  = NULL;
any_array_t *armory_sh_tex_uniforms = NULL;
any_array_t *armory_sh_tex_files    = NULL;
any_array_t *armory_sh_req_elems    = NULL;
any_array_t *armory_sh_scons        = NULL;
any_array_t *armory_sh_bind_params  = NULL;
i32_array_t *armory_sh_tex_ready    = NULL; // 0=uninit, 1=ready, -1=failed
any_array_t *armory_ma_obj_name     = NULL;
any_array_t *armory_ma_obj          = NULL;
i32_array_t *armory_ma_shader       = NULL;
any_map_t   *armory_tex_rts         = NULL;
int          armory_tex_rt_count    = 0;
string_array_t *armory_gbuffer_extra = NULL;
any_map_t   *armory_events          = NULL;
trait_t     *trait_current         = NULL;
char        *armory_camera_name     = "";
f32_array_t *armory_camera_ortho    = NULL;
int          armory_camera_parented = 0;
int          armory_world_pending  = 0;
float        armory_world_strength = 1.0;
float        armory_world_angle    = 0.0;
int          armory_world_color    = 0;
int          armory_started        = 0;
int          armory_frame          = 0;
int          armory_input_occupied = 0;
int          armory_light_ready    = 0;
int          armory_shadow_ready   = 0;
int              armory_renderer          = 0; // 0=Rasterized, 1=Path-Traced
int              armory_pt_cam_init       = 0;
float            armory_pt_cam_px         = 0.0;
float            armory_pt_cam_py         = 0.0;
float            armory_pt_cam_pz         = 0.0;
float            armory_pt_cam_lx         = 0.0;
float            armory_pt_cam_ly         = 0.0;
float            armory_pt_cam_lz         = 0.0;
int              armory_shadow_size       = 2048;
int              armory_aa_mode           = 1; // 0=None, 1=SMAA, 2=TAA
float            armory_supersample       = 1.0;
int              armory_ssao              = 1;
float            armory_ssao_strength     = 1.0;
int              armory_bloom             = 0;
float            armory_bloom_strength    = 1.0;
float            armory_vignette          = 0.0;
float            armory_grain             = 0.0;
int              armory_filter_textures   = 1;
int              armory_frustum_culling   = 1;
int              armory_smaa_ready        = 0; // 0=uninit, 1=ready, -1=unavailable
render_target_t *armory_smaa_edges        = NULL;

// Objects

object_t *armory_get_object(char *name) {
	if (name == NULL || string_equals(name, "")) {
		return NULL;
	}
	if (string_equals(name, armory_camera_name)) {
		camera_object_t *cam = script_get_camera();
		return cam != NULL ? cam->base : NULL;
	}
	return script_get_object(name);
}

void armory_register_submesh_obj(object_t *owner, object_t *sub) {
	if (owner == NULL || sub == NULL || armory_submesh_owner == NULL) {
		return;
	}
	any_array_push(armory_submesh_owner, owner);
	any_array_push(armory_submesh_sub, sub);
}

void armory_register_submesh(char *owner_name, char *sub_name) {
	armory_register_submesh_obj(armory_get_object(owner_name), armory_get_object(sub_name));
}

object_t *armory_resolve_object(object_t *o) {
	if (o == NULL || armory_submesh_owner == NULL) {
		return o;
	}
	for (int i = 0; i < armory_submesh_owner->length; ++i) {
		if (armory_submesh_sub->buffer[i] == o) {
			return armory_submesh_owner->buffer[i];
		}
	}
	return o;
}

void armory_set_visible(object_t *o, int visible) {
	if (o == NULL) {
		return;
	}
	o->visible = visible;
	if (armory_submesh_owner != NULL) {
		for (int i = 0; i < armory_submesh_owner->length; ++i) {
			object_t *sub = armory_submesh_sub->buffer[i];
			if (armory_submesh_owner->buffer[i] == o && sub != NULL) {
				sub->visible = visible;
			}
		}
	}
}

void armory_clone_shader_assign(object_t *orig, object_t *copy) {
	if (orig == NULL || copy == NULL || armory_ma_obj_name == NULL) {
		return;
	}
	int  count   = armory_ma_obj_name->length;
	int *shaders = armory_ma_shader->buffer;
	for (int i = 0; i < count; ++i) {
		object_t *mo = armory_ma_obj->buffer[i];
		if (mo == NULL) {
			mo                      = armory_get_object(armory_ma_obj_name->buffer[i]);
			armory_ma_obj->buffer[i] = mo;
		}
		if (mo == orig) {
			any_array_push(armory_ma_obj_name, copy->name);
			any_array_push(armory_ma_obj, copy);
			i32_array_push(armory_ma_shader, shaders[i]);
			return;
		}
	}
}

void armory_remove_shader_assign(object_t *o) {
	if (o == NULL || armory_ma_obj == NULL) {
		return;
	}
	for (int i = armory_ma_obj->length - 1; i >= 0; --i) {
		if (armory_ma_obj->buffer[i] == o) {
			array_splice(armory_ma_obj_name, i, 1);
			array_splice(armory_ma_obj, i, 1);
			i32_array_splice(armory_ma_shader, i, 1);
		}
	}
}

object_t *armory_clone_object(char *name) {
	object_t *orig = armory_get_object(name);
	object_t *c    = script_object_clone(name);
	if (c == NULL || orig == NULL) {
		return c;
	}
	armory_clone_shader_assign(orig, c);
	if (armory_submesh_owner == NULL) {
		return c;
	}
	int count = armory_submesh_owner->length;
	for (int i = 0; i < count; ++i) {
		object_t *sub = armory_submesh_sub->buffer[i];
		if (armory_submesh_owner->buffer[i] == orig && sub != NULL) {
			object_t *sub_c = script_object_duplicate(sub);
			if (sub_c != NULL) {
				object_set_parent(sub_c, c);
				transform_t *t = sub_c->transform;
				t->loc.x       = 0.0;
				t->loc.y       = 0.0;
				t->loc.z       = 0.0;
				t->rot.x       = 0.0;
				t->rot.y       = 0.0;
				t->rot.z       = 0.0;
				t->rot.w       = 1.0;
				t->scale.x     = 1.0;
				t->scale.y     = 1.0;
				t->scale.z     = 1.0;
				transform_build_matrix(t);
				sub_c->visible = c->visible;
				armory_register_submesh_obj(c, sub_c);
				armory_clone_shader_assign(sub, sub_c);
			}
		}
	}
	return c;
}

void armory_remove_object(object_t *o) {
	if (o == NULL) {
		return;
	}
	armory_remove_shader_assign(o);
	if (armory_submesh_owner != NULL) {
		for (int i = armory_submesh_owner->length - 1; i >= 0; --i) {
			object_t *owner = armory_submesh_owner->buffer[i];
			object_t *sub   = armory_submesh_sub->buffer[i];
			if (owner == o) {
				if (sub != NULL) {
					armory_remove_shader_assign(sub);
					script_object_remove(sub);
				}
				array_splice(armory_submesh_owner, i, 1);
				array_splice(armory_submesh_sub, i, 1);
			}
			else if (sub == o) {
				array_splice(armory_submesh_owner, i, 1);
				array_splice(armory_submesh_sub, i, 1);
			}
		}
	}
	script_object_remove(o);
}

void armory_set_camera_name(char *name) {
	armory_camera_name = name;
}

void armory_set_parent(char *child_name, char *parent_name,
                       float lx, float ly, float lz,
                       float rx, float ry, float rz, float rw,
                       float sx, float sy, float sz) {
	object_t *child  = armory_get_object(child_name);
	object_t *parent = armory_get_object(parent_name);
	if (child == NULL || parent == NULL) {
		return;
	}
	object_set_parent(child, parent);
	transform_t *t = child->transform;
	t->loc.x       = lx;
	t->loc.y       = ly;
	t->loc.z       = lz;
	t->rot.x       = rx;
	t->rot.y       = ry;
	t->rot.z       = rz;
	t->rot.w       = rw;
	t->scale.x     = sx;
	t->scale.y     = sy;
	t->scale.z     = sz;
	transform_build_matrix(t);
	camera_object_t *cam = script_get_camera();
	if (cam != NULL && child == cam->base) {
		armory_camera_parented = 1;
		camera_object_build_mat(cam);
	}
}

void armory_set_camera_ortho(float left, float right, float bottom, float top) {
	armory_camera_ortho  = f32_array_create_xyzw(left, right, bottom, top);
	camera_object_t *cam = script_get_camera();
	if (cam != NULL) {
		cam->data->ortho = armory_camera_ortho;
		camera_object_build_proj(cam, -1.0);
		camera_object_build_mat(cam);
	}
}

void armory_apply_world() {
	world_data_t *w = script_get_world();
	if (w != NULL) {
		w->color    = armory_world_color;
		w->strength = armory_world_strength;
	}
	context_t *ctx = script_get_context();
	if (ctx != NULL) {
		ctx->envmap_angle = armory_world_angle;
		ctx->ddirty       = 2;
	}
}

void armory_set_world(float strength, float angle, int color) {
	armory_world_strength = strength;
	armory_world_angle    = angle;
	armory_world_color    = color;
	armory_world_pending  = 1;
	armory_apply_world();
}

camera_object_t *armory_get_camera() {
	return script_get_camera();
}

camera_object_t *armory_object_find_camera(object_t *o) {
	camera_object_t *cam = script_get_camera();
	if (cam == NULL || o == NULL) {
		return NULL;
	}
	if (o == cam->base) {
		return cam;
	}
	if (o->children != NULL) {
		for (int i = 0; i < o->children->length; ++i) {
			object_t *c = o->children->buffer[i];
			if (c == cam->base) {
				return cam;
			}
			camera_object_t *nested = armory_object_find_camera(c);
			if (nested != NULL) {
				return nested;
			}
		}
	}
	return NULL;
}

// Traits

int trait_is_active(trait_t *t) {
	return t != NULL && !t->removed && (t->is_scene || t->object != NULL);
}

trait_t *trait_add(char *object_name, char *name, void *init) {
	trait_t *t     = calloc(1, sizeof(trait_t));
	t->name        = name;
	t->object_name = object_name;
	t->is_scene    = object_name == NULL;
	t->object      = t->is_scene ? NULL : armory_get_object(object_name);
	t->init        = init;
	t->props       = any_map_create();
	any_array_push(armory_traits, t);
	if (!t->is_scene && t->object == NULL) {
		printf("Armory: trait '%s' - object '%s' not found", name, object_name);
	}
	if (armory_started && trait_is_active(t) && t->init != NULL) {
		trait_t *last = trait_current;
		trait_current = t;
		script_call(t->init);
		trait_current = last;
	}
	return t;
}

trait_t *trait_add_scene(char *name, void *init) {
	return trait_add(NULL, name, init);
}

void trait_remove(trait_t *t) {
	if (t == NULL || t->removed) {
		return;
	}
	t->removed = 1;
	if (t->remove != NULL) {
		trait_t *last = trait_current;
		trait_current = t;
		script_call(t->remove);
		trait_current = last;
	}
}

trait_t *trait_get(object_t *o, char *name) {
	for (int i = 0; i < armory_traits->length; ++i) {
		trait_t *t = armory_traits->buffer[i];
		if (t->object == o && !t->removed && string_equals(t->name, name)) {
			return t;
		}
	}
	return NULL;
}

trait_t *trait_self() {
	return trait_current;
}

object_t *trait_object() {
	return trait_current->object;
}

void *trait_data() {
	return trait_current->data;
}

void trait_set_data(void *data) {
	trait_current->data = data;
}

void trait_notify_on_pre_update(void *fn) {
	trait_current->pre_update = fn;
}

void trait_notify_on_update(void *fn) {
	trait_current->update = fn;
}

void trait_notify_on_late_update(void *fn) {
	trait_current->late_update = fn;
}

void trait_notify_on_remove(void *fn) {
	trait_current->remove = fn;
}

// Properties

void trait_set_prop(trait_t *t, char *name, char *value) {
	any_map_set(t->props, name, value);
}

char *trait_prop(char *name, char *default_value) {
	char *v = any_map_get(trait_current->props, name);
	return v != NULL ? v : default_value;
}

float trait_prop_float(char *name, float default_value) {
	char *v = any_map_get(trait_current->props, name);
	return v != NULL ? parse_float(v) : default_value;
}

int trait_prop_int(char *name, int default_value) {
	char *v = any_map_get(trait_current->props, name);
	return v != NULL ? parse_int(v) : default_value;
}

int trait_prop_bool(char *name, int default_value) {
	char *v = any_map_get(trait_current->props, name);
	if (v == NULL) {
		return default_value;
	}
	return string_equals(v, "true") || string_equals(v, "True") || string_equals(v, "1");
}

object_t *trait_prop_object(char *name) {
	char *v = any_map_get(trait_current->props, name);
	if (v == NULL || string_equals(v, "")) {
		return NULL;
	}
	return armory_get_object(v);
}

// Vectors are stored as "x,y,z,w", missing components are taken from the default
vec4_t trait_prop_vec4(char *name, vec4_t default_value) {
	char  *v = any_map_get(trait_current->props, name);
	vec4_t r = default_value;
	if (v == NULL) {
		return r;
	}
	any_array_t *parts = string_split(v, ",");
	if (parts->length > 0) {
		r.x = parse_float(parts->buffer[0]);
	}
	if (parts->length > 1) {
		r.y = parse_float(parts->buffer[1]);
	}
	if (parts->length > 2) {
		r.z = parse_float(parts->buffer[2]);
	}
	if (parts->length > 3) {
		r.w = parse_float(parts->buffer[3]);
	}
	return r;
}

// Math & transform helpers

vec4_t vec4(float x, float y, float z, float w) {
	vec4_t v;
	v.x = x;
	v.y = y;
	v.z = z;
	v.w = w;
	return v;
}

quat_t quat(float x, float y, float z, float w) {
	quat_t q;
	q.x = x;
	q.y = y;
	q.z = z;
	q.w = w;
	return q;
}

vec4_t vec4_lerp(vec4_t a, vec4_t b, float t) {
	return vec4(
		a.x + (b.x - a.x) * t,
		a.y + (b.y - a.y) * t,
		a.z + (b.z - a.z) * t,
		a.w + (b.w - a.w) * t
	);
}

float armory_clamp(float f, float min_val, float max_val) {
	return f < min_val ? min_val : (f > max_val ? max_val : f);
}

int armory_clamp_int(int f, int min_val, int max_val) {
	return f < min_val ? min_val : (f > max_val ? max_val : f);
}

float armory_rad_to_deg(float radians) {
	return radians * 57.2957795;
}

float armory_deg_to_rad(float degrees) {
	return degrees * 0.0174532925;
}

float armory_map(float value, float left_min, float left_max, float right_min, float right_max) {
	return right_min + (value - left_min) / (left_max - left_min) * (right_max - right_min);
}

float armory_map_clamped(float value, float left_min, float left_max, float right_min, float right_max) {
	if (value >= left_max) {
		return right_max;
	}
	if (value <= left_min) {
		return right_min;
	}
	return armory_map(value, left_min, left_max, right_min, right_max);
}

float armory_sign(float value) {
	if (value == 0.0) {
		return 0.0;
	}
	return value < 0.0 ? -1.0 : 1.0;
}

vec4_t armory_move_towards(vec4_t current, vec4_t target, float delta) {
	vec4_t diff = vec4_sub(target, current);
	float  len  = vec4_len(diff);
	if (len <= delta || len == 0.0) {
		return target;
	}
	return vec4_add(current, vec4_mult(diff, delta / len));
}

float armory_get_angle(vec4_t va, vec4_t vb) {
	float dot = vec4_dot(va, vb);
	float det = va.x * vb.y - va.y * vb.x;
	return atan2(det, dot);
}

void transform_translate(transform_t *t, float x, float y, float z) {
	t->loc.x += x;
	t->loc.y += y;
	t->loc.z += z;
	transform_build_matrix(t);
}

void transform_set_rotation(transform_t *t, float x, float y, float z) {
	t->rot = quat_from_euler(x, y, z);
	transform_build_matrix(t);
}

vec4_t transform_world_loc(transform_t *t) {
	return vec4(transform_world_x(t), transform_world_y(t), transform_world_z(t), 1.0);
}

// Events

armory_event_t *event_add(char *name, void *fn, int mask) {
	armory_event_t *e = calloc(1, sizeof(armory_event_t));
	e->name           = name;
	e->fn             = fn;
	e->mask           = mask;
	any_array_t *list = any_map_get(armory_events, name);
	if (list == NULL) {
		list = any_array_create(0);
		any_map_set(armory_events, name, list);
	}
	any_array_push(list, e);
	return e;
}

void event_send(char *name, int mask) {
	any_array_t *list = any_map_get(armory_events, name);
	if (list == NULL) {
		return;
	}
	for (int i = 0; i < list->length; ++i) {
		armory_event_t *e = list->buffer[i];
		if (!e->removed && e->fn != NULL && (mask == -1 || mask == e->mask)) {
			script_call(e->fn);
		}
	}
}

void event_remove(char *name) {
	map_delete(armory_events, name);
}

void event_remove_listener(armory_event_t *e) {
	if (e != NULL) {
		e->removed = 1;
	}
}

// Animations

int armory_anim_add(char *object_name, float fps, float frame_start, float frame_end) {
	int idx = armory_anim_obj_name->length;
	any_array_push(armory_anim_obj_name, object_name);
	any_array_push(armory_anim_obj, armory_get_object(object_name));
	f32_array_push(armory_anim_fps, fps > 0.0 ? fps : 24.0);
	f32_array_push(armory_anim_start, frame_start);
	f32_array_push(armory_anim_end, frame_end);
	f32_array_push(armory_anim_frame, frame_start);
	any_array_push(armory_anim_keys, f32_array_create(0));
	return idx;
}

void armory_anim_add_key(int a, float frame, float lx, float ly, float lz, float rx, float ry, float rz, float sx, float sy, float sz) {
	if (a < 0 || a >= armory_anim_keys->length) {
		return;
	}
	f32_array_t *keys = armory_anim_keys->buffer[a];
	f32_array_push(keys, frame);
	f32_array_push(keys, lx);
	f32_array_push(keys, ly);
	f32_array_push(keys, lz);
	f32_array_push(keys, rx);
	f32_array_push(keys, ry);
	f32_array_push(keys, rz);
	f32_array_push(keys, sx);
	f32_array_push(keys, sy);
	f32_array_push(keys, sz);
}

void armory_update_anims() {
	if (armory_anim_obj_name == NULL || armory_anim_obj_name->length == 0) {
		return;
	}
	float dt = sys_delta();
	if (dt > 0.05) {
		dt = 0.05;
	}
	float *fps_buf    = armory_anim_fps->buffer;
	float *start_buf  = armory_anim_start->buffer;
	float *end_buf    = armory_anim_end->buffer;
	float *frame_buf  = armory_anim_frame->buffer;
	for (int i = 0; i < armory_anim_obj_name->length; ++i) {
		object_t *obj = armory_anim_obj->buffer[i];
		if (obj == NULL) {
			obj                       = armory_get_object(armory_anim_obj_name->buffer[i]);
			armory_anim_obj->buffer[i] = obj;
		}
		f32_array_t *keys = armory_anim_keys->buffer[i];
		int          nkeys = keys != NULL ? keys->length / 10 : 0;
		if (obj == NULL || nkeys == 0) {
			continue;
		}
		float fstart = start_buf[i];
		float fend   = end_buf[i];
		float frame  = frame_buf[i];
		float span   = fend - fstart;
		if (span > 0.0) {
			frame += dt * fps_buf[i];
			while (frame > fend) {
				frame -= span;
			}
			while (frame < fstart) {
				frame += span;
			}
			frame_buf[i] = frame;
		}
		float *kb = keys->buffer;
		int    i0 = 0;
		int    i1 = 0;
		for (int j = 0; j < nkeys - 1; ++j) {
			float cf = kb[j * 10];
			float nf = kb[(j + 1) * 10];
			if (frame >= cf && frame <= nf) {
				i0 = j;
				i1 = j + 1;
				break;
			}
			i0 = j + 1;
			i1 = j + 1;
		}
		int   o0 = i0 * 10;
		int   o1 = i1 * 10;
		float f  = 0.0;
		if (kb[o1] > kb[o0]) {
			f = (frame - kb[o0]) / (kb[o1] - kb[o0]);
		}
		transform_t *t = obj->transform;
		t->loc.x       = kb[o0 + 1] + (kb[o1 + 1] - kb[o0 + 1]) * f;
		t->loc.y       = kb[o0 + 2] + (kb[o1 + 2] - kb[o0 + 2]) * f;
		t->loc.z       = kb[o0 + 3] + (kb[o1 + 3] - kb[o0 + 3]) * f;
		float rx       = kb[o0 + 4] + (kb[o1 + 4] - kb[o0 + 4]) * f;
		float ry       = kb[o0 + 5] + (kb[o1 + 5] - kb[o0 + 5]) * f;
		float rz       = kb[o0 + 6] + (kb[o1 + 6] - kb[o0 + 6]) * f;
		t->rot         = quat_from_euler(rx, ry, rz);
		t->scale.x     = kb[o0 + 7] + (kb[o1 + 7] - kb[o0 + 7]) * f;
		t->scale.y     = kb[o0 + 8] + (kb[o1 + 8] - kb[o0 + 8]) * f;
		t->scale.z     = kb[o0 + 9] + (kb[o1 + 9] - kb[o0 + 9]) * f;
		transform_build_matrix(t);
		if (script_physics_get_body(obj) != NULL) {
			script_physics_sync_transform(obj);
		}
		camera_object_t *cam = armory_object_find_camera(obj);
		if (cam != NULL) {
			camera_object_build_mat(cam);
		}
	}
}

// Skinned animation clips

int armory_clip_add(char *object_name, float fps) {
	int       idx = armory_clip_obj_name->length;
	object_t *o   = armory_get_object(object_name);
	int       fc  = o != NULL ? script_clip_frame_count(o) : 0;
	any_array_push(armory_clip_obj_name, object_name);
	any_array_push(armory_clip_obj, o);
	f32_array_push(armory_clip_fps, fps > 0.0 ? fps : 24.0);
	f32_array_push(armory_clip_speed, 1.0);
	f32_array_push(armory_clip_frame, 0.0);
	i32_array_push(armory_clip_start, 0);
	i32_array_push(armory_clip_end, fc > 0 ? fc - 1 : 0);
	i32_array_push(armory_clip_last_frame, -1);
	i32_array_push(armory_clip_count, fc);
	i32_array_push(armory_clip_dirty, 0);
	return idx;
}

void armory_clip_set_range_obj(object_t *o, int start, int end, float speed) {
	if (o == NULL || armory_clip_obj_name == NULL) {
		return;
	}
	int   *starts = armory_clip_start->buffer;
	int   *ends   = armory_clip_end->buffer;
	int   *lasts  = armory_clip_last_frame->buffer;
	int   *counts = armory_clip_count->buffer;
	float *frames = armory_clip_frame->buffer;
	float *speeds = armory_clip_speed->buffer;
	for (int i = 0; i < armory_clip_obj_name->length; ++i) {
		object_t *co = armory_clip_obj->buffer[i];
		if (co == NULL) {
			co                        = armory_get_object(armory_clip_obj_name->buffer[i]);
			armory_clip_obj->buffer[i] = co;
			if (co != NULL) {
				counts[i] = script_clip_frame_count(co);
			}
		}
		if (co == o) {
			int s = start < 0 ? 0 : start;
			int e = end;
			if (counts[i] > 0 && e >= counts[i]) {
				e = counts[i] - 1;
			}
			if (e < s) {
				e = s;
			}
			if (starts[i] != s || ends[i] != e) {
				starts[i] = s;
				ends[i]   = e;
				frames[i] = (float)s;
				lasts[i]  = -1;
			}
			speeds[i] = speed;
		}
	}
}

void armory_clip_play(object_t *o, int start, int end, float speed) {
	if (o == NULL) {
		return;
	}
	armory_clip_set_range_obj(o, start, end, speed);
	if (armory_submesh_owner != NULL) {
		for (int i = 0; i < armory_submesh_owner->length; ++i) {
			object_t *sub = armory_submesh_sub->buffer[i];
			if (armory_submesh_owner->buffer[i] == o && sub != NULL) {
				armory_clip_set_range_obj(sub, start, end, speed);
			}
		}
	}
}

void armory_clip_add_action(char *object_name, char *name, int start, int end) {
	object_t *o = armory_get_object(object_name);
	if (o == NULL || name == NULL) {
		return;
	}
	any_array_push(armory_clip_act_obj, o);
	any_array_push(armory_clip_act_name, name);
	i32_array_push(armory_clip_act_start, start);
	i32_array_push(armory_clip_act_end, end);
}

int armory_clip_play_name(object_t *o, char *name, float speed) {
	if (o == NULL || name == NULL || armory_clip_act_obj == NULL) {
		return 0;
	}
	int *starts = armory_clip_act_start->buffer;
	int *ends   = armory_clip_act_end->buffer;
	for (int i = 0; i < armory_clip_act_obj->length; ++i) {
		if (armory_clip_act_obj->buffer[i] == o && string_equals(armory_clip_act_name->buffer[i], name)) {
			armory_clip_play(o, starts[i], ends[i], speed);
			return 1;
		}
	}
	return 0;
}

int armory_clip_action_frames(object_t *o, char *name) {
	if (o == NULL || name == NULL || armory_clip_act_obj == NULL) {
		return 0;
	}
	int *starts = armory_clip_act_start->buffer;
	int *ends   = armory_clip_act_end->buffer;
	for (int i = 0; i < armory_clip_act_obj->length; ++i) {
		if (armory_clip_act_obj->buffer[i] == o && string_equals(armory_clip_act_name->buffer[i], name)) {
			return ends[i] - starts[i] + 1;
		}
	}
	return 0;
}

int armory_clip_find_bone(object_t *o, char *name) {
	if (o == NULL) {
		return -1;
	}
	return script_clip_find_bone(o, name);
}

void armory_clip_mark_dirty(object_t *o) {
	if (o == NULL || armory_clip_obj == NULL) {
		return;
	}
	int *dirties = armory_clip_dirty->buffer;
	for (int i = 0; i < armory_clip_obj->length; ++i) {
		if (armory_clip_obj->buffer[i] == o) {
			dirties[i] = 1;
		}
	}
}

void armory_clip_rotate_bone(object_t *o, int bone, vec4_t axis, float angle) {
	if (o == NULL) {
		return;
	}
	script_clip_rotate_bone(o, bone, axis, angle);
	armory_clip_mark_dirty(o);
	if (armory_submesh_owner != NULL) {
		for (int i = 0; i < armory_submesh_owner->length; ++i) {
			object_t *sub = armory_submesh_sub->buffer[i];
			if (armory_submesh_owner->buffer[i] == o && sub != NULL) {
				script_clip_rotate_bone(sub, bone, axis, angle);
				armory_clip_mark_dirty(sub);
			}
		}
	}
}

void armory_attach_bone(char *child_name, char *skin_name, char *bone_name,
                        float lx, float ly, float lz, float rx, float ry, float rz, float rw, float sx, float sy, float sz) {
	object_t *child = armory_get_object(child_name);
	object_t *skin  = armory_get_object(skin_name);
	if (child == NULL || skin == NULL) {
		return;
	}
	int bone = script_clip_find_bone(skin, bone_name);
	if (bone < 0) {
		printf("Armory: bone '%s' not found on '%s'\n", bone_name, skin_name);
		return;
	}
	mat4_t *rest = calloc(1, sizeof(mat4_t));
	*rest        = mat4_compose(vec4(lx, ly, lz, 1.0), quat(rx, ry, rz, rw), vec4(sx, sy, sz, 1.0));
	any_array_push(armory_attach_obj, child);
	any_array_push(armory_attach_skin, skin);
	i32_array_push(armory_attach_bone, bone);
	any_array_push(armory_attach_rest, rest);
}

void armory_update_attachments() {
	if (armory_attach_obj == NULL || armory_attach_obj->length == 0) {
		return;
	}
	int *bones = armory_attach_bone->buffer;
	for (int i = 0; i < armory_attach_obj->length; ++i) {
		object_t *child = armory_attach_obj->buffer[i];
		object_t *skin  = armory_attach_skin->buffer[i];
		mat4_t   *rest  = armory_attach_rest->buffer[i];
		mat4_t    bm    = script_clip_get_bone_mat(skin, bones[i]);
		transform_set_matrix(child->transform, mat4_mult_mat3x4(*rest, bm));
	}
}

void armory_update_clips() {
	if (armory_clip_obj_name == NULL || armory_clip_obj_name->length == 0) {
		return;
	}
	float dt = sys_delta();
	if (dt > 0.05) {
		dt = 0.05;
	}
	float *fps_buf = armory_clip_fps->buffer;
	float *speeds  = armory_clip_speed->buffer;
	float *frames  = armory_clip_frame->buffer;
	int   *starts  = armory_clip_start->buffer;
	int   *ends    = armory_clip_end->buffer;
	int   *lasts   = armory_clip_last_frame->buffer;
	int   *counts  = armory_clip_count->buffer;
	int   *dirties = armory_clip_dirty->buffer;
	for (int i = 0; i < armory_clip_obj_name->length; ++i) {
		object_t *co = armory_clip_obj->buffer[i];
		if (co == NULL) {
			co                        = armory_get_object(armory_clip_obj_name->buffer[i]);
			armory_clip_obj->buffer[i] = co;
			if (co != NULL) {
				counts[i] = script_clip_frame_count(co);
				if (ends[i] == 0 && counts[i] > 0) {
					ends[i] = counts[i] - 1;
				}
			}
		}
		if (co == NULL || counts[i] <= 1) {
			continue;
		}
		int s = starts[i];
		int e = ends[i];
		if (s < 0) {
			s = 0;
		}
		if (e >= counts[i]) {
			e = counts[i] - 1;
		}
		if (e < s) {
			e = s;
		}
		float span  = (float)(e - s + 1);
		float frame = frames[i];
		if (span > 1.0 && speeds[i] != 0.0) {
			frame += dt * fps_buf[i] * speeds[i];
			while (frame >= (float)(e + 1)) {
				frame -= span;
			}
			while (frame < (float)s) {
				frame += span;
			}
			frames[i] = frame;
		}
		int fi = (int)floor(frame);
		if (fi < s) {
			fi = s;
		}
		if (fi > e) {
			fi = e;
		}
		if (fi != lasts[i] || dirties[i]) {
			lasts[i]   = fi;
			dirties[i] = 0;
			script_clip_set_frame(co, fi);
		}
	}
}

// Lights, shadowmaps & custom deferred render path

mat4_t armory_mat4_ortho_z01(float left, float right, float bottom, float top, float zn, float zf) {
	mat4_t m = mat4_identity();
	float  rl = right - left;
	float  tb = top - bottom;
	float  fn = zf - zn;
	m.m00     = 2.0 / rl;
	m.m11     = 2.0 / tb;
	m.m22     = -1.0 / fn;
	m.m30     = -(right + left) / rl;
	m.m31     = -(top + bottom) / tb;
	m.m32     = -zn / fn;
	m.m33     = 1.0;
	return m;
}

mat4_t armory_mat4_persp_z01(float fov_y, float aspect, float zn, float zf) {
	mat4_t m  = mat4_identity();
	float  uh = cos(fov_y * 0.5) / sin(fov_y * 0.5);
	float  uw = uh / aspect;
	m.m00     = uw;
	m.m11     = uh;
	m.m22     = zf / (zn - zf);
	m.m23     = -1.0;
	m.m32     = (zf * zn) / (zn - zf);
	m.m33     = 0.0;
	return m;
}

mat4_t armory_mat4_view_basis(vec4_t eye, vec4_t right, vec4_t up, vec4_t back) {
	mat4_t w = mat4_identity();
	w.m00    = right.x;
	w.m01    = right.y;
	w.m02    = right.z;
	w.m10    = up.x;
	w.m11    = up.y;
	w.m12    = up.z;
	w.m20    = back.x;
	w.m21    = back.y;
	w.m22    = back.z;
	w.m30    = eye.x;
	w.m31    = eye.y;
	w.m32    = eye.z;
	return mat4_inv(w);
}

void armory_shadow_init() {
	if (armory_shadow_ready) {
		return;
	}
	render_target_t *d = render_target_create();
	d->name            = "arm_shadowmap";
	d->width           = armory_shadow_size;
	d->height          = armory_shadow_size;
	d->format          = "D32";
	d->scale           = 1.0;
	render_path_create_render_target(d);

	render_target_t *c = render_target_create();
	c->name            = "arm_shadow_col";
	c->width           = armory_shadow_size;
	c->height          = armory_shadow_size;
	c->format          = "R8";
	c->scale           = 1.0;
	render_path_create_render_target(c);

	armory_shadow_ready = 1;
}

shader_context_t *armory_shadow_scon_for_mesh(mesh_data_t *md) {
	if (md == NULL) {
		return NULL;
	}
	any_array_t *vas = md->vertex_arrays;
	if (vas == NULL || vas->length == 0) {
		return NULL;
	}
	char *key = "arm_sh";
	for (int i = 0; i < vas->length; ++i) {
		vertex_array_t *va = vas->buffer[i];
		key                = string("%s_%s_%s", key, va->attrib, va->data);
	}
	shader_context_t *scon = any_map_get(armory_shadow_scons, key);
	if (scon != NULL) {
		return scon;
	}

	scon                   = render_path_create_shader_context();
	scon->name             = "armory_shadow";
	scon->depth_write      = 1;
	scon->compare_mode     = "less";
	scon->cull_mode        = "none";
	scon->depth_attachment = "D32";
	string_array_push(scon->color_attachments, "R8");
	for (int i = 0; i < vas->length; ++i) {
		vertex_array_t *va = vas->buffer[i];
		any_array_push(scon->vertex_elements, vertex_element_create(string_copy(va->attrib), string_copy(va->data)));
	}
	any_array_push(scon->constants, shader_const_create("W", "float4x4", "_world_matrix"));
	any_array_push(scon->constants, shader_const_create("LVP", "float4x4", "_arm_light_vp"));

	char *kong =
		"cbuffer constants {\n"
		"	float4x4 W;\n"
		"	float4x4 LVP;\n"
		"};\n"
		"struct vert_in { float4 pos; };\n"
		"struct vert_out { float4 pos; };\n"
		"vert_out vert(vert_in input) {\n"
		"	vert_out output;\n"
		"	float4 wp = constants.W * float4(input.pos.xyz, 1.0);\n"
		"	output.pos = constants.LVP * wp;\n"
		"	return output;\n"
		"}\n"
		"float4 frag(vert_out input) {\n"
		"	return float4(0.0, 0.0, 0.0, 0.0);\n"
		"}\n";

	render_path_compile_shader(key, kong, scon);
	any_map_set(armory_shadow_scons, string_copy(key), scon);
	return scon;
}

void armory_shadow_render_pass(mat4_t lvp) {
	armory_shadow_init();
	render_path_set_mat4("_arm_light_vp", &lvp);
	render_path_set_target("arm_shadow_col", NULL, "arm_shadowmap", 2, 0, 1.0); // GPU_CLEAR_DEPTH
	any_array_t *meshes = script_get_mesh_objects();
	if (meshes != NULL) {
		for (int i = 0; i < meshes->length; ++i) {
			mesh_object_t *mo = meshes->buffer[i];
			if (mo == NULL || mo->base == NULL || !mo->base->visible || mo->data == NULL) {
				continue;
			}
			if (mo->data->index_array == NULL || mo->data->index_array->length == 0) {
				continue;
			}
			shader_context_t *scon = armory_shadow_scon_for_mesh(mo->data);
			if (scon != NULL) {
				mesh_object_draw(mo, scon, NULL);
			}
		}
	}
	render_path_end();
}

float armory_sun_min_lx = 0.0;
float armory_sun_max_lx = 0.0;
float armory_sun_min_ly = 0.0;
float armory_sun_max_ly = 0.0;
float armory_sun_min_lz = 0.0;
float armory_sun_max_lz = 0.0;
int   armory_sun_any    = 0;

void armory_shadow_sun_bounds(vec4_t right, vec4_t fwd, vec4_t back) {
	armory_sun_min_lx   = 1e9;
	armory_sun_max_lx   = -1e9;
	armory_sun_min_ly   = 1e9;
	armory_sun_max_ly   = -1e9;
	armory_sun_min_lz   = 1e9;
	armory_sun_max_lz   = -1e9;
	armory_sun_any      = 0;
	any_array_t *meshes = script_get_mesh_objects();
	if (meshes != NULL) {
		for (int i = 0; i < meshes->length; ++i) {
			mesh_object_t *mo = meshes->buffer[i];
			if (mo == NULL || mo->base == NULL || !mo->base->visible || mo->base->transform == NULL) {
				continue;
			}
			transform_t *t = mo->base->transform;
			transform_update(t);
			vec4_t c       = transform_world_loc(t);
			int    use_ext = t->measured && (t->extent.x > 0.0 || t->extent.y > 0.0 || t->extent.z > 0.0);
			float  hx      = use_ext ? fabs(t->extent.x * t->scale.x) : fabs(t->dim.x * t->scale.x) * 0.5;
			float  hy      = use_ext ? fabs(t->extent.y * t->scale.y) : fabs(t->dim.y * t->scale.y) * 0.5;
			float  hz      = use_ext ? fabs(t->extent.z * t->scale.z) : fabs(t->dim.z * t->scale.z) * 0.5;
			if (hx <= 0.0 && hy <= 0.0 && hz <= 0.0) {
				hx = 1.0;
				hy = 1.0;
				hz = 1.0;
			}
			vec4_t ax = vec4_mult(vec4_norm(transform_right(t)), hx);
			vec4_t ay = vec4_mult(vec4_norm(transform_look(t)), hy);
			vec4_t az = vec4_mult(vec4_norm(transform_up(t)), hz);
			float  lx = vec4_dot(c, right);
			float  ly = vec4_dot(c, fwd);
			float  lz = vec4_dot(c, back);
			float  ex = fabs(vec4_dot(ax, right)) + fabs(vec4_dot(ay, right)) + fabs(vec4_dot(az, right));
			float  ey = fabs(vec4_dot(ax, fwd)) + fabs(vec4_dot(ay, fwd)) + fabs(vec4_dot(az, fwd));
			float  ez = fabs(vec4_dot(ax, back)) + fabs(vec4_dot(ay, back)) + fabs(vec4_dot(az, back));
			if (lx - ex < armory_sun_min_lx) armory_sun_min_lx = lx - ex;
			if (lx + ex > armory_sun_max_lx) armory_sun_max_lx = lx + ex;
			if (ly - ey < armory_sun_min_ly) armory_sun_min_ly = ly - ey;
			if (ly + ey > armory_sun_max_ly) armory_sun_max_ly = ly + ey;
			if (lz - ez < armory_sun_min_lz) armory_sun_min_lz = lz - ez;
			if (lz + ez > armory_sun_max_lz) armory_sun_max_lz = lz + ez;
			armory_sun_any = 1;
		}
	}
}

mat4_t armory_shadow_sun_ortho_vp(vec4_t right, vec4_t fwd, vec4_t back, float cx, float cy, float half, float zmin, float zmax) {
	// Snap center in light XY to shadow texels to prevent swimming
	float texel = (half * 2.0) / (float)armory_shadow_size;
	cx          = floor(cx / texel) * texel;
	cy          = floor(cy / texel) * texel;
	float pad   = half * 0.25 + 2.0;
	float eye_z = zmax + pad;
	float zf    = (eye_z - zmin) + pad;
	if (zf < 1.0) {
		zf = 1.0;
	}
	vec4_t eye = vec4(
		right.x * cx + fwd.x * cy + back.x * eye_z,
		right.y * cx + fwd.y * cy + back.y * eye_z,
		right.z * cx + fwd.z * cy + back.z * eye_z,
		1.0
	);
	mat4_t v = armory_mat4_view_basis(eye, right, fwd, back);
	mat4_t p = armory_mat4_ortho_z01(-half, half, -half, half, 0.1, zf);
	return mat4_mult_mat(v, p);
}

mat4_t armory_shadow_point_vp(vec4_t pos, int face, float zn, float zf) {
	vec4_t r = vec4(0.0, 0.0, 0.0, 0.0);
	vec4_t u = vec4(0.0, 0.0, 0.0, 0.0);
	vec4_t b = vec4(0.0, 0.0, 0.0, 0.0);
	// Face 0:+X, 1:-X, 2:+Y, 3:-Y, 4:+Z, 5:-Z (camera looks along -back)
	if (face == 0) {
		r = vec4(0.0, 1.0, 0.0, 0.0);
		u = vec4(0.0, 0.0, 1.0, 0.0);
		b = vec4(-1.0, 0.0, 0.0, 0.0);
	}
	else if (face == 1) {
		r = vec4(0.0, -1.0, 0.0, 0.0);
		u = vec4(0.0, 0.0, 1.0, 0.0);
		b = vec4(1.0, 0.0, 0.0, 0.0);
	}
	else if (face == 2) {
		r = vec4(-1.0, 0.0, 0.0, 0.0);
		u = vec4(0.0, 0.0, 1.0, 0.0);
		b = vec4(0.0, -1.0, 0.0, 0.0);
	}
	else if (face == 3) {
		r = vec4(1.0, 0.0, 0.0, 0.0);
		u = vec4(0.0, 0.0, 1.0, 0.0);
		b = vec4(0.0, 1.0, 0.0, 0.0);
	}
	else if (face == 4) {
		r = vec4(1.0, 0.0, 0.0, 0.0);
		u = vec4(0.0, -1.0, 0.0, 0.0);
		b = vec4(0.0, 0.0, -1.0, 0.0);
	}
	else {
		r = vec4(1.0, 0.0, 0.0, 0.0);
		u = vec4(0.0, 1.0, 0.0, 0.0);
		b = vec4(0.0, 0.0, 1.0, 0.0);
	}
	mat4_t v = armory_mat4_view_basis(pos, r, u, b);
	// Slight >90 deg FOV guard band keeps normal-biased and PCF samples inside the face near seams
	mat4_t p = armory_mat4_persp_z01(1.62, 1.0, zn, zf);
	return mat4_mult_mat(v, p);
}

void armory_light_init_shader() {
	if (armory_light_ready) {
		return;
	}
	shader_context_t *scon        = render_path_create_shader_context();
	scon->name                    = "armory_light";
	scon->depth_write             = 0;
	scon->compare_mode            = "always";
	scon->cull_mode               = "none";
	scon->blend_source            = "blend_one";
	scon->blend_destination       = "blend_one";
	scon->alpha_blend_source      = "blend_zero";
	scon->alpha_blend_destination = "blend_one";
	scon->depth_attachment        = "NONE";
	string_array_push(scon->color_attachments, "RGBA64");
	any_array_push(scon->vertex_elements, vertex_element_create("pos", "float2"));
	any_array_push(scon->constants, shader_const_create("invVP", "float4x4", "_inv_view_proj_matrix"));
	any_array_push(scon->constants, shader_const_create("LVP", "float4x4", "_arm_light_vp"));
	any_array_push(scon->constants, shader_const_create("eye", "float3", "_camera_pos"));
	any_array_push(scon->constants, shader_const_create("l_pos", "float4", "_arm_light_pos"));
	any_array_push(scon->constants, shader_const_create("l_col", "float4", "_arm_light_col"));
	any_array_push(scon->constants, shader_const_create("l_dir", "float4", "_arm_light_dir"));
	any_array_push(scon->constants, shader_const_create("l_par", "float4", "_arm_light_par"));
	any_array_push(scon->constants, shader_const_create("l_tan", "float4", "_arm_light_tan"));
	any_array_push(scon->constants, shader_const_create("l_bitan", "float4", "_arm_light_bitan"));
	any_array_push(scon->constants, shader_const_create("l_sh", "float4", "_arm_light_sh"));
	any_array_push(scon->constants, shader_const_create("l_sh2", "float4", "_arm_light_sh2"));
	any_array_push(scon->constants, shader_const_create("l_csm", "float4", "_arm_light_csm"));
	any_array_push(scon->constants, shader_const_create("cam_fwd", "float4", "_arm_cam_fwd"));
	any_array_push(scon->texture_units, tex_unit_create("gbuffer0", NULL));
	any_array_push(scon->texture_units, tex_unit_create("gbuffer1", NULL));
	any_array_push(scon->texture_units, tex_unit_create("gbufferD", NULL));
	any_array_push(scon->texture_units, tex_unit_create("shadowmap", NULL));

	char *kong =
		"cbuffer constants {\n"
		"	float4x4 invVP;\n"
		"	float4x4 LVP;\n"
		"	float3 eye;\n"
		"	float4 l_pos;\n"
		"	float4 l_col;\n"
		"	float4 l_dir;\n"
		"	float4 l_par;\n"
		"	float4 l_tan;\n"
		"	float4 l_bitan;\n"
		"	float4 l_sh;\n"
		"	float4 l_sh2;\n"
		"	float4 l_csm;\n"
		"	float4 cam_fwd;\n"
		"};\n"
		"sampler sampler_linear;\n"
		"tex2d gbuffer0;\n"
		"tex2d gbuffer1;\n"
		"tex2d gbufferD;\n"
		"tex2d shadowmap;\n"
		"const float PI = 3.14159265358979;\n"
		"struct vert_in { float2 pos; };\n"
		"struct vert_out { float4 pos; float2 tex; };\n"
		"vert_out vert(vert_in input) {\n"
		"	vert_out output;\n"
		"	output.tex = input.pos.xy * 0.5 + 0.5;\n"
		"	output.tex.y = 1.0 - output.tex.y;\n"
		"	output.pos = float4(input.pos.xy, 0.0, 1.0);\n"
		"	return output;\n"
		"}\n"
		"float2 octahedron_wrap(float2 v) {\n"
		"	float2 a;\n"
		"	if (v.x >= 0.0) { a.x = 1.0; } else { a.x = -1.0; }\n"
		"	if (v.y >= 0.0) { a.y = 1.0; } else { a.y = -1.0; }\n"
		"	float2 r;\n"
		"	r.x = 1.0 - abs(v.y);\n"
		"	r.y = 1.0 - abs(v.x);\n"
		"	return r * a;\n"
		"}\n"
		"float sample_shadow(float3 wpos, float3 n, float dotnl) {\n"
		"	float texel_w = constants.l_sh.y;\n"
		"	if (constants.l_sh2.y > 0.5) {\n"
		"		float3 d_sh = constants.l_pos.xyz - wpos;\n"
		"		float dist_sh = max(sqrt(dot(d_sh, d_sh)), 0.5);\n"
		"		texel_w = texel_w * dist_sh;\n"
		"	}\n"
		"	float sin_t = sqrt(max(0.0, 1.0 - dotnl * dotnl));\n"
		"	float nbias = texel_w * (0.4 + 2.2 * sin_t);\n"
		"	float4 sp = constants.LVP * float4(wpos + n * nbias, 1.0);\n"
		"	if (sp.w <= 0.0) {\n"
		"		return 1.0;\n"
		"	}\n"
		"	float3 ndc = sp.xyz / sp.w;\n"
		"	float2 uv = float2(ndc.x * 0.5 + 0.5, 0.5 - ndc.y * 0.5);\n"
		"	float t = constants.l_sh.z;\n"
		"	float pad = t * 3.0;\n"
		"	if (uv.x < pad || uv.x > 1.0 - pad || uv.y < pad || uv.y > 1.0 - pad || ndc.z < 0.0 || ndc.z > 1.0) {\n"
		"		return 1.0;\n"
		"	}\n"
		"	float ref_z = ndc.z - constants.l_sh2.x;\n"
		"	float sz = constants.l_csm.w;\n"
		"	float2 p = uv * sz;\n"
		"	float2 base_i = floor(p);\n"
		"	float2 f = (p - base_i) - 0.5;\n"
		"	float2 tc = (base_i + 0.5) * t;\n"
		"	float vis = 0.0;\n"
		"	float wsum = 0.0;\n"
		"	for (int iy = -2; iy <= 2; iy += 1) {\n"
		"		float dy = (float(iy) - f.y) * 0.4;\n"
		"		float wy = max(0.0, 1.0 - dy * dy);\n"
		"		wy = wy * wy;\n"
		"		float sy = tc.y + float(iy) * t;\n"
		"		float row = 0.0;\n"
		"		float row_w = 0.0;\n"
		"		for (int ix = -2; ix <= 2; ix += 1) {\n"
		"			float dx = (float(ix) - f.x) * 0.4;\n"
		"			float wx = max(0.0, 1.0 - dx * dx);\n"
		"			wx = wx * wx;\n"
		"			float sd = sample_lod(shadowmap, sampler_linear, float2(tc.x + float(ix) * t, sy), 0.0).r;\n"
		"			row = row + wx * step(ref_z, sd);\n"
		"			row_w = row_w + wx;\n"
		"		}\n"
		"		vis = vis + wy * row;\n"
		"		wsum = wsum + wy * row_w;\n"
		"	}\n"
		"	vis = vis / max(wsum, 0.0001);\n"
		"	if (constants.l_csm.y > 0.0 && constants.l_sh2.w > 0.5) {\n"
		"		float edge = max(abs(ndc.x), abs(ndc.y));\n"
		"		float fade = clamp((edge - 0.88) / 0.11, 0.0, 1.0);\n"
		"		vis = lerp(vis, 1.0, fade);\n"
		"	}\n"
		"	return vis;\n"
		"}\n"
		"float4 frag(vert_out input) {\n"
		"	float depth = sample_lod(gbufferD, sampler_linear, input.tex, 0.0).r;\n"
		"	if (depth >= 1.0) {\n"
		"		return float4(0.0, 0.0, 0.0, 0.0);\n"
		"	}\n"
		"	float4 g0 = sample_lod(gbuffer0, sampler_linear, input.tex, 0.0);\n"
		"	uint matid = uint((g0.a / 0.06250047610269868710814625956118106842041015625) + (1.0 / 65535.0));\n"
		"	if (matid == uint(1.0)) {\n"
		"		return float4(0.0, 0.0, 0.0, 0.0);\n"
		"	}\n"
		"	float metallic = clamp((-0.06250047610269868710814625956118106842041015625 * float(matid) + g0.a) / 0.062485207147583624058737396240234375, 0.0, 1.0);\n"
		"	float roughness = max(g0.b, 0.04);\n"
		"	float3 n;\n"
		"	n.z = 1.0 - abs(g0.x) - abs(g0.y);\n"
		"	if (n.z >= 0.0) {\n"
		"		n.x = g0.x;\n"
		"		n.y = g0.y;\n"
		"	}\n"
		"	else {\n"
		"		float2 f2 = octahedron_wrap(g0.xy);\n"
		"		n.x = f2.x;\n"
		"		n.y = f2.y;\n"
		"	}\n"
		"	n = normalize(n);\n"
		"	float2 ndc = float2(input.tex.x * 2.0 - 1.0, (1.0 - input.tex.y) * 2.0 - 1.0);\n"
		"	float4 wp = constants.invVP * float4(ndc.x, ndc.y, depth, 1.0);\n"
		"	float3 wpos = wp.xyz / wp.w;\n"
		"	float csm_w = 1.0;\n"
		"	if (constants.l_csm.y > 0.0) {\n"
		"		float vz = dot(wpos - constants.eye, constants.cam_fwd.xyz);\n"
		"		if (constants.l_csm.z > 0.0) {\n"
		"			csm_w = csm_w * clamp((vz - constants.l_csm.x) / constants.l_csm.z, 0.0, 1.0);\n"
		"		}\n"
		"		if (constants.l_sh2.w < 0.5) {\n"
		"			if (constants.l_sh2.z > 0.0) {\n"
		"				csm_w = csm_w * clamp((constants.l_csm.y - vz) / constants.l_sh2.z, 0.0, 1.0);\n"
		"			}\n"
		"			else if (vz > constants.l_csm.y) {\n"
		"				csm_w = 0.0;\n"
		"			}\n"
		"		}\n"
		"		if (csm_w <= 0.0001) {\n"
		"			return float4(0.0, 0.0, 0.0, 0.0);\n"
		"		}\n"
		"	}\n"
		"	if (constants.l_sh.w >= 0.0) {\n"
		"		float3 d = wpos - constants.l_pos.xyz;\n"
		"		float ax = abs(d.x);\n"
		"		float ay = abs(d.y);\n"
		"		float az = abs(d.z);\n"
		"		float face = 5.0;\n"
		"		if (ax >= ay && ax >= az) {\n"
		"			if (d.x >= 0.0) { face = 0.0; } else { face = 1.0; }\n"
		"		}\n"
		"		else if (ay >= az) {\n"
		"			if (d.y >= 0.0) { face = 2.0; } else { face = 3.0; }\n"
		"		}\n"
		"		else {\n"
		"			if (d.z >= 0.0) { face = 4.0; } else { face = 5.0; }\n"
		"		}\n"
		"		if (abs(face - constants.l_sh.w) > 0.25) {\n"
		"			return float4(0.0, 0.0, 0.0, 0.0);\n"
		"		}\n"
		"	}\n"
		"	float3 v = normalize(constants.eye - wpos);\n"
		"	float ltype = constants.l_pos.w;\n"
		"	float3 lvec = float3(0.0, 0.0, 1.0);\n"
		"	float atten = 1.0;\n"
		"	if (ltype > 0.5 && ltype < 1.5) {\n"
		"		lvec = normalize(-constants.l_dir.xyz);\n"
		"	}\n"
		"	else {\n"
		"		float3 target = constants.l_pos.xyz;\n"
		"		if (ltype > 2.5) {\n"
		"			float3 d0 = wpos - target;\n"
		"			float hx = constants.l_par.x * 0.5;\n"
		"			float hy = constants.l_par.z * 0.5;\n"
		"			float px = clamp(dot(d0, constants.l_tan.xyz), -hx, hx);\n"
		"			float py = clamp(dot(d0, constants.l_bitan.xyz), -hy, hy);\n"
		"			target = target + constants.l_tan.xyz * px + constants.l_bitan.xyz * py;\n"
		"		}\n"
		"		float3 to_l = target - wpos;\n"
		"		float dist2 = dot(to_l, to_l);\n"
		"		float dist = sqrt(max(dist2, 0.000001));\n"
		"		lvec = to_l / dist;\n"
		"		float rad = max(constants.l_col.w, 0.01);\n"
		"		if (ltype > 2.5) {\n"
		"			float face_a = max(dot(-lvec, constants.l_dir.xyz), 0.0);\n"
		"			float area_r2 = 0.25 * (constants.l_par.x * constants.l_par.x + constants.l_par.z * constants.l_par.z);\n"
		"			atten = face_a / (PI * max(dist2 + area_r2, 0.0001));\n"
		"		}\n"
		"		else {\n"
		"			atten = 1.0 / (4.0 * PI * max(dist2 + rad * rad, 0.0001));\n"
		"		}\n"
		"		if (constants.l_par.y > 0.0) {\n"
		"			float r = clamp(dist / constants.l_par.y, 0.0, 1.0);\n"
		"			float r2 = r * r;\n"
		"			float w = clamp(1.0 - r2 * r2, 0.0, 1.0);\n"
		"			atten = atten * w * w;\n"
		"		}\n"
		"		if (ltype > 1.5 && ltype < 2.5) {\n"
		"			float cos_a = dot(-lvec, constants.l_dir.xyz);\n"
		"			float cos_o = constants.l_dir.w;\n"
		"			float cos_i = constants.l_par.x;\n"
		"			float t = clamp((cos_a - cos_o) / max(cos_i - cos_o, 0.0001), 0.0, 1.0);\n"
		"			atten = atten * t * t * (3.0 - 2.0 * t);\n"
		"		}\n"
		"	}\n"
		"	float dotnl = dot(n, lvec);\n"
		"	if (dotnl <= 0.0 || atten <= 0.0) {\n"
		"		return float4(0.0, 0.0, 0.0, 0.0);\n"
		"	}\n"
		"	float vis = 1.0;\n"
		"	if (constants.l_sh.x > 0.5) {\n"
		"		vis = sample_shadow(wpos, n, dotnl);\n"
		"		if (vis <= 0.0) {\n"
		"			return float4(0.0, 0.0, 0.0, 0.0);\n"
		"		}\n"
		"	}\n"
		"	float4 g1 = sample_lod(gbuffer1, sampler_linear, input.tex, 0.0);\n"
		"	float3 albedo = lerp(g1.rgb, float3(0.0, 0.0, 0.0), metallic);\n"
		"	float3 f0 = lerp(float3(0.04, 0.04, 0.04), g1.rgb, metallic);\n"
		"	float3 h = normalize(v + lvec);\n"
		"	float dotnv = max(dot(n, v), 0.0001);\n"
		"	float dotnh = max(dot(n, h), 0.0);\n"
		"	float dotvh = max(dot(v, h), 0.0);\n"
		"	float a = roughness * roughness;\n"
		"	float a2 = a * a;\n"
		"	float d_den = dotnh * dotnh * (a2 - 1.0) + 1.0;\n"
		"	float D = a2 / max(PI * d_den * d_den, 0.00001);\n"
		"	float k = (roughness + 1.0) * (roughness + 1.0) * 0.125;\n"
		"	float gv = dotnv / (dotnv * (1.0 - k) + k);\n"
		"	float gl = dotnl / (dotnl * (1.0 - k) + k);\n"
		"	float G = gv * gl;\n"
		"	float om = 1.0 - dotvh;\n"
		"	float om2 = om * om;\n"
		"	float om5 = om2 * om2 * om;\n"
		"	float3 F = f0 + (float3(1.0, 1.0, 1.0) - f0) * om5;\n"
		"	float3 spec = (D * G * F) / max(4.0 * dotnv * dotnl, 0.0001);\n"
		"	float3 diff = (float3(1.0, 1.0, 1.0) - F) * albedo / PI;\n"
		"	float3 radiance = constants.l_col.rgb * atten * vis * csm_w;\n"
		"	float3 lo = (diff + spec) * radiance * dotnl;\n"
		"	return float4(max(lo, float3(0.0, 0.0, 0.0)), 0.0);\n"
		"}\n";

	render_path_compile_shader("armory_light", kong, scon);
	armory_light_ready = 1;
}

void armory_light_draw_pass(int use_shadow) {
	render_path_set_target("buf", NULL, NULL, 0, 0, 0.0);
	render_path_bind_target("gbuffer0", "gbuffer0");
	render_path_bind_target("gbuffer1", "gbuffer1");
	render_path_bind_target("main", "gbufferD");
	render_path_bind_target(use_shadow ? "arm_shadowmap" : "empty_white", "shadowmap");
	render_path_draw_shader("armory_light");
}

void armory_light_render_sun(vec4_t right, vec4_t fwd, vec4_t up) {
	float sz         = (float)armory_shadow_size;
	float texel      = 1.0 / sz;
	armory_shadow_sun_bounds(right, fwd, up);
	float scene_cx   = 0.0;
	float scene_cy   = 0.0;
	float zmin       = -12.0;
	float zmax       = 12.0;
	float scene_half = 12.0;
	if (armory_sun_any) {
		scene_cx   = (armory_sun_min_lx + armory_sun_max_lx) * 0.5;
		scene_cy   = (armory_sun_min_ly + armory_sun_max_ly) * 0.5;
		zmin       = armory_sun_min_lz;
		zmax       = armory_sun_max_lz;
		float hx   = (armory_sun_max_lx - armory_sun_min_lx) * 0.5;
		float hy   = (armory_sun_max_ly - armory_sun_min_ly) * 0.5;
		scene_half = (hx > hy ? hx : hy) * 1.04;
		if (scene_half < 2.0) {
			scene_half = 2.0;
		}
	}

	camera_object_t *cam      = script_get_camera();
	int              is_ortho = cam != NULL && cam->data != NULL && cam->data->ortho != NULL && cam->data->ortho->length >= 4;
	if (scene_half <= 8.0 || cam == NULL || cam->base == NULL || cam->base->transform == NULL || cam->data == NULL || is_ortho) {
		float cx   = scene_cx;
		float cy   = scene_cy;
		float half = scene_half;
		if (is_ortho && half > 25.0) {
			f32_array_t *o  = cam->data->ortho;
			float        ow = fabs(o->buffer[1] - o->buffer[0]) * 0.5;
			float        oh = fabs(o->buffer[3] - o->buffer[2]) * 0.5;
			float        or = (ow > oh ? ow : oh) * 1.5;
			if (or < 2.0) or = 2.0;
			if (or < half) {
				half      = or;
				vec4_t cp = transform_world_loc(cam->base->transform);
				cx        = vec4_dot(cp, right);
				cy        = vec4_dot(cp, fwd);
			}
		}
		else if (half > 35.0) {
			half = 35.0;
		}
		float  texel_w = (half * 2.0) / sz;
		float  pad     = half * 0.25 + 2.0;
		float  zf      = (zmax - zmin) + pad * 2.0;
		if (zf < 1.0) zf = 1.0;
		float  dbias   = armory_clamp(0.005 / zf, 0.00004, 0.0004);
		mat4_t lvp     = armory_shadow_sun_ortho_vp(right, fwd, up, cx, cy, half, zmin, zmax);
		armory_shadow_render_pass(lvp);
		render_path_set_vec4("_arm_light_sh", 1.0, texel_w, texel, -1.0);
		render_path_set_vec4("_arm_light_sh2", dbias, 0.0, 0.0, 1.0);
		render_path_set_vec4("_arm_light_csm", 0.0, 0.0, 0.0, sz);
		render_path_set_vec4("_arm_cam_fwd", 0.0, 0.0, 1.0, 0.0);
		armory_light_draw_pass(1);
		return;
	}

	// Cascaded shadow maps (2 or 3 cascades) sharing arm_shadowmap with smooth overlap blends
	vec4_t cp     = transform_world_loc(cam->base->transform);
	vec4_t cl     = vec4_norm(camera_object_look_world(cam));
	float  fov    = armory_clamp(cam->data->fov > 0.05 ? cam->data->fov : 0.85, 0.1, 2.5);
	float  aspect = cam->data->aspect > 0.0 ? cam->data->aspect : (sys_h() > 0 ? (float)sys_w() / (float)sys_h() : 16.0 / 9.0);
	float  tan_y  = sin(fov * 0.5) / cos(fov * 0.5);
	float  tan_x  = tan_y * aspect;
	float  k2     = tan_x * tan_x + tan_y * tan_y;
	float  cam_zn = cam->data->near_plane > 0.01 ? cam->data->near_plane : 0.1;
	float  cam_zf = cam->data->far_plane > 10.0 ? cam->data->far_plane : 100.0;
	float  max_d  = armory_clamp(scene_half * 2.5, 16.0, 120.0);
	if (max_d > cam_zf) {
		max_d = cam_zf;
	}

	int   nc = scene_half > 18.0 ? 3 : 2;
	float s1 = armory_clamp(max_d * 0.14, 7.0, 12.0);
	float s2 = armory_clamp(max_d * 0.38, 20.0, 36.0);
	float b1 = s1 * 0.15;
	float b2 = (s2 - s1) * 0.15;

	render_path_set_vec4("_arm_cam_fwd", cl.x, cl.y, cl.z, 0.0);

	for (int ci = 0; ci < nc; ++ci) {
		float d0        = cam_zn;
		float d1        = max_d;
		float csm_near  = -1000000.0;
		float csm_far   = max_d;
		float blend_in  = 0.0;
		float blend_out = 0.0;
		float is_last   = (ci == nc - 1) ? 1.0 : 0.0;

		if (ci == 0) {
			d0        = cam_zn;
			d1        = s1;
			csm_near  = -1000000.0;
			csm_far   = s1;
			blend_in  = 0.0;
			blend_out = b1;
		}
		else if (ci == 1 && nc == 3) {
			d0        = s1 - b1;
			d1        = s2;
			csm_near  = s1 - b1;
			csm_far   = s2;
			blend_in  = b1;
			blend_out = b2;
		}
		else {
			float prev_s = nc == 3 ? s2 : s1;
			float prev_b = nc == 3 ? b2 : b1;
			d0           = prev_s - prev_b;
			d1           = max_d;
			csm_near     = prev_s - prev_b;
			csm_far      = max_d;
			blend_in     = prev_b;
			blend_out    = 0.0;
		}

		// Minimal bounding sphere of frustum slice [d0, d1]: rotation-invariant radius prevents swimming
		float c_d = 0.5 * (d0 + d1) * (1.0 + k2);
		if (c_d > d1) {
			c_d = d1;
		}
		float r    = sqrt((d1 - c_d) * (d1 - c_d) + k2 * d1 * d1) * 1.04;
		float cx   = scene_cx;
		float cy   = scene_cy;
		float half = scene_half;
		if (r < scene_half) {
			vec4_t fc = vec4_add(cp, vec4_mult(cl, c_d));
			cx        = vec4_dot(fc, right);
			cy        = vec4_dot(fc, fwd);
			half      = r;
		}
		if (half < 2.0) {
			half = 2.0;
		}

		float  texel_w = (half * 2.0) / sz;
		float  pad     = half * 0.25 + 2.0;
		float  zf      = (zmax - zmin) + pad * 2.0;
		if (zf < 1.0) zf = 1.0;
		float  dbias   = armory_clamp(0.005 / zf, 0.00004, 0.0004);
		mat4_t lvp     = armory_shadow_sun_ortho_vp(right, fwd, up, cx, cy, half, zmin, zmax);
		armory_shadow_render_pass(lvp);
		render_path_set_vec4("_arm_light_sh", 1.0, texel_w, texel, -1.0);
		render_path_set_vec4("_arm_light_sh2", dbias, 0.0, blend_out, is_last);
		render_path_set_vec4("_arm_light_csm", csm_near, csm_far, blend_in, sz);
		armory_light_draw_pass(1);
	}
}

void armory_light_render(armory_light_t *l) {
	if (l->object == NULL) {
		l->object = armory_get_object(l->object_name);
	}
	vec4_t pos   = vec4(0.0, 0.0, 0.0, 1.0);
	vec4_t up    = vec4(0.0, 0.0, 1.0, 0.0);
	vec4_t right = vec4(1.0, 0.0, 0.0, 0.0);
	vec4_t fwd   = vec4(0.0, 1.0, 0.0, 0.0);
	if (l->object != NULL && l->object->transform != NULL) {
		transform_t *t = l->object->transform;
		transform_update(t);
		pos   = transform_world_loc(t);
		up    = vec4_norm(transform_up(t));
		right = vec4_norm(transform_right(t));
		fwd   = vec4_norm(transform_look(t));
	}
	float cos_outer = cos(l->spot_size * 0.5);
	float cos_inner = cos(l->spot_size * 0.5 * (1.0 - armory_clamp(l->spot_blend, 0.0, 1.0)));
	render_path_set_vec4("_arm_light_pos", pos.x, pos.y, pos.z, (float)l->type);
	render_path_set_vec4("_arm_light_col", l->r * l->energy, l->g * l->energy, l->b * l->energy, l->radius);
	render_path_set_vec4("_arm_light_dir", -up.x, -up.y, -up.z, cos_outer);
	render_path_set_vec4("_arm_light_par", l->type == 3 ? l->size_x : cos_inner, l->cutoff, l->size_y, 0.0);
	render_path_set_vec4("_arm_light_tan", right.x, right.y, right.z, 0.0);
	render_path_set_vec4("_arm_light_bitan", fwd.x, fwd.y, fwd.z, 0.0);

	float sz    = (float)armory_shadow_size;
	float texel = 1.0 / sz;
	if (!l->use_shadow) {
		mat4_t id = mat4_identity();
		render_path_set_mat4("_arm_light_vp", &id);
		render_path_set_vec4("_arm_light_sh", 0.0, 0.0, texel, -1.0);
		render_path_set_vec4("_arm_light_sh2", 0.0, 0.0, 0.0, 0.0);
		render_path_set_vec4("_arm_light_csm", 0.0, 0.0, 0.0, sz);
		render_path_set_vec4("_arm_cam_fwd", 0.0, 0.0, 1.0, 0.0);
		armory_light_draw_pass(0);
		return;
	}

	if (l->type == 1) { // Sun (orthographic / CSM)
		armory_light_render_sun(right, fwd, up);
	}
	else if (l->type == 2) { // Spot (perspective)
		float  zn          = l->radius > 0.1 ? l->radius * 0.5 : 0.05;
		float  zf          = l->cutoff > 0.0 ? l->cutoff : 60.0;
		float  fov         = armory_clamp(l->spot_size, 0.05, 3.0);
		float  texel_per_m = (2.0 * (sin(fov * 0.5) / cos(fov * 0.5))) / sz;
		mat4_t v           = armory_mat4_view_basis(pos, right, fwd, up);
		mat4_t p           = armory_mat4_persp_z01(fov, 1.0, zn, zf);
		mat4_t lvp         = mat4_mult_mat(v, p);
		armory_shadow_render_pass(lvp);
		render_path_set_vec4("_arm_light_sh", 1.0, texel_per_m, texel, -1.0);
		render_path_set_vec4("_arm_light_sh2", 0.00008, 1.0, 0.0, 0.0);
		render_path_set_vec4("_arm_light_csm", 0.0, 0.0, 0.0, sz);
		render_path_set_vec4("_arm_cam_fwd", 0.0, 0.0, 1.0, 0.0);
		armory_light_draw_pass(1);
	}
	else if (l->type == 3) { // Area (wide perspective)
		float  ext         = l->size_x > l->size_y ? l->size_x : l->size_y;
		vec4_t eye         = vec4_add(pos, vec4_mult(up, ext * 0.35 + 0.05));
		float  zf          = l->cutoff > 0.0 ? l->cutoff : 40.0;
		float  fov         = 2.35;
		float  texel_per_m = (2.0 * (sin(fov * 0.5) / cos(fov * 0.5))) / sz;
		mat4_t v           = armory_mat4_view_basis(eye, right, fwd, up);
		mat4_t p           = armory_mat4_persp_z01(fov, 1.0, 0.05, zf);
		mat4_t lvp         = mat4_mult_mat(v, p);
		armory_shadow_render_pass(lvp);
		render_path_set_vec4("_arm_light_sh", 1.0, texel_per_m, texel, -1.0);
		render_path_set_vec4("_arm_light_sh2", 0.00012, 1.0, 0.0, 0.0);
		render_path_set_vec4("_arm_light_csm", 0.0, 0.0, 0.0, sz);
		render_path_set_vec4("_arm_cam_fwd", 0.0, 0.0, 1.0, 0.0);
		armory_light_draw_pass(1);
	}
	else { // Point (6 cube faces sharing one 2D shadowmap)
		float zn          = l->radius > 0.1 ? l->radius * 0.5 : 0.05;
		float zf          = l->cutoff > 0.0 ? l->cutoff : 40.0;
		float fov         = 1.62;
		float texel_per_m = (2.0 * (sin(fov * 0.5) / cos(fov * 0.5))) / sz;
		for (int face = 0; face < 6; ++face) {
			mat4_t lvp = armory_shadow_point_vp(pos, face, zn, zf);
			armory_shadow_render_pass(lvp);
			render_path_set_vec4("_arm_light_sh", 1.0, texel_per_m, texel, (float)face);
			render_path_set_vec4("_arm_light_sh2", 0.00008, 1.0, 0.0, 0.0);
			render_path_set_vec4("_arm_light_csm", 0.0, 0.0, 0.0, sz);
			render_path_set_vec4("_arm_cam_fwd", 0.0, 0.0, 1.0, 0.0);
			armory_light_draw_pass(1);
		}
	}
}

// Anti-aliasing (None / SMAA / TAA) & Armory deferred render path

void armory_set_renderer(int mode) {
	armory_renderer = mode == 1 ? 1 : 0;
}

void armory_set_shadow_size(int size) {
	if (size >= 256 && size <= 8192) {
		armory_shadow_size = size;
	}
}

void armory_set_aa(int mode) {
	if (mode < 0 || mode > 2) {
		mode = 1;
	}
	armory_aa_mode = mode;
}

void armory_set_supersample(float ss) {
	if (ss > 0.0) {
		armory_supersample = ss;
	}
}

void armory_set_ssao(int enabled, float strength) {
	armory_ssao          = enabled != 0 ? 1 : 0;
	armory_ssao_strength = strength > 0.0 ? strength : 0.0;
}

void armory_set_bloom(int enabled, float strength) {
	armory_bloom          = enabled != 0 ? 1 : 0;
	armory_bloom_strength = strength > 0.0 ? strength : 0.0;
}

void armory_set_vignette(float strength) {
	armory_vignette = strength > 0.0 ? strength : 0.0;
}

void armory_set_grain(float strength) {
	armory_grain = strength > 0.0 ? strength : 0.0;
}

void armory_set_filter_textures(int enabled) {
	armory_filter_textures = enabled != 0 ? 1 : 0;
}

void armory_set_frustum_culling(int enabled) {
	armory_frustum_culling = enabled != 0 ? 1 : 0;
}

void armory_smaa_init() {
	if (armory_smaa_ready != 0) {
		return;
	}
	gpu_texture_t *tex_area   = script_get_texture("smaa_area.png");
	gpu_texture_t *tex_search = script_get_texture("smaa_search.png");
	if (tex_area == NULL || tex_search == NULL) {
		armory_smaa_ready = -1;
		return;
	}

	render_target_t *rt_area = render_target_create();
	rt_area->name            = "arm_smaa_area";
	rt_area->width           = tex_area->width;
	rt_area->height          = tex_area->height;
	rt_area->format          = "RGBA32";
	rt_area->scale           = 1.0;
	rt_area                  = render_path_create_render_target(rt_area);
	draw_begin(rt_area->_image, 1, 0);
	draw_set_color(ui_color(255, 255, 255, 255));
	draw_image(tex_area, 0.0, 0.0);
	draw_end();

	render_target_t *rt_search = render_target_create();
	rt_search->name            = "arm_smaa_search";
	rt_search->width           = tex_search->width;
	rt_search->height          = tex_search->height;
	rt_search->format          = "RGBA32";
	rt_search->scale           = 1.0;
	rt_search                  = render_path_create_render_target(rt_search);
	draw_begin(rt_search->_image, 1, 0);
	draw_set_color(ui_color(255, 255, 255, 255));
	draw_image(tex_search, 0.0, 0.0);
	draw_end();

	config_t        *cfg_smaa = script_get_config();
	float            ss_smaa  = (cfg_smaa != NULL && cfg_smaa->rp_supersample > 0.0) ? cfg_smaa->rp_supersample : 1.0;
	render_target_t *rt_edges = render_target_create();
	rt_edges->name            = "arm_smaa_edges";
	rt_edges->width           = 0;
	rt_edges->height          = 0;
	rt_edges->format          = "RGBA32";
	rt_edges->scale           = ss_smaa;
	armory_smaa_edges         = render_path_create_render_target(rt_edges);

	render_target_t *rt_blend = render_target_create();
	rt_blend->name            = "arm_smaa_blend";
	rt_blend->width           = 0;
	rt_blend->height          = 0;
	rt_blend->format          = "RGBA32";
	rt_blend->scale           = ss_smaa;
	render_path_create_render_target(rt_blend);

	// Pass 1: SMAA Color Edge Detection
	shader_context_t *s_edge = render_path_create_shader_context();
	s_edge->name             = "armory_smaa_edge";
	s_edge->depth_write      = 0;
	s_edge->compare_mode     = "always";
	s_edge->cull_mode        = "none";
	s_edge->depth_attachment = "NONE";
	string_array_push(s_edge->color_attachments, "RGBA32");
	any_array_push(s_edge->vertex_elements, vertex_element_create("pos", "float2"));
	any_array_push(s_edge->constants, shader_const_create("metrics", "float4", "_arm_smaa_metrics"));
	any_array_push(s_edge->texture_units, tex_unit_create("colorTex", NULL));

	char *kong_edge =
		"cbuffer constants {\n"
		"	float4 metrics;\n"
		"};\n"
		"sampler sampler_linear;\n"
		"tex2d colorTex;\n"
		"struct vert_in { float2 pos; };\n"
		"struct vert_out { float4 pos; float2 tex; };\n"
		"vert_out vert(vert_in input) {\n"
		"	vert_out output;\n"
		"	output.tex = input.pos.xy * 0.5 + 0.5;\n"
		"	output.tex.y = 1.0 - output.tex.y;\n"
		"	output.pos = float4(input.pos.xy, 0.0, 1.0);\n"
		"	return output;\n"
		"}\n"
		"float4 frag(vert_out input) {\n"
		"	float2 tex = input.tex;\n"
		"	float2 px = constants.metrics.xy;\n"
		"	float3 c = sample_lod(colorTex, sampler_linear, tex, 0.0).rgb;\n"
		"	float3 cl = sample_lod(colorTex, sampler_linear, tex + float2(-px.x, 0.0), 0.0).rgb;\n"
		"	float3 t = abs(c - cl);\n"
		"	float dx = max(max(t.r, t.g), t.b);\n"
		"	float3 ct = sample_lod(colorTex, sampler_linear, tex + float2(0.0, -px.y), 0.0).rgb;\n"
		"	t = abs(c - ct);\n"
		"	float dy = max(max(t.r, t.g), t.b);\n"
		"	float2 edges = step(float2(0.1, 0.1), float2(dx, dy));\n"
		"	if (edges.x + edges.y == 0.0) {\n"
		"		return float4(0.0, 0.0, 0.0, 0.0);\n"
		"	}\n"
		"	float3 cr = sample_lod(colorTex, sampler_linear, tex + float2(px.x, 0.0), 0.0).rgb;\n"
		"	t = abs(c - cr);\n"
		"	float dz = max(max(t.r, t.g), t.b);\n"
		"	float3 cb = sample_lod(colorTex, sampler_linear, tex + float2(0.0, px.y), 0.0).rgb;\n"
		"	t = abs(c - cb);\n"
		"	float dw = max(max(t.r, t.g), t.b);\n"
		"	float max_d = max(max(dx, dy), max(dz, dw));\n"
		"	float3 cll = sample_lod(colorTex, sampler_linear, tex + float2(-2.0 * px.x, 0.0), 0.0).rgb;\n"
		"	t = abs(cl - cll);\n"
		"	float dll = max(max(t.r, t.g), t.b);\n"
		"	float3 ctt = sample_lod(colorTex, sampler_linear, tex + float2(0.0, -2.0 * px.y), 0.0).rgb;\n"
		"	t = abs(ct - ctt);\n"
		"	float dtt = max(max(t.r, t.g), t.b);\n"
		"	max_d = max(max_d, max(dll, dtt));\n"
		"	edges = edges * step(float2(max_d, max_d), float2(dx, dy) * 2.0);\n"
		"	return float4(edges.x, edges.y, 0.0, 0.0);\n"
		"}\n";
	render_path_compile_shader("armory_smaa_edge", kong_edge, s_edge);

	// Pass 2: SMAA Blending Weight Calculation (1x High preset)
	shader_context_t *s_weight = render_path_create_shader_context();
	s_weight->name             = "armory_smaa_weight";
	s_weight->depth_write      = 0;
	s_weight->compare_mode     = "always";
	s_weight->cull_mode        = "none";
	s_weight->depth_attachment = "NONE";
	string_array_push(s_weight->color_attachments, "RGBA32");
	any_array_push(s_weight->vertex_elements, vertex_element_create("pos", "float2"));
	any_array_push(s_weight->constants, shader_const_create("metrics", "float4", "_arm_smaa_metrics"));
	any_array_push(s_weight->texture_units, tex_unit_create("edgesTex", NULL));
	any_array_push(s_weight->texture_units, tex_unit_create("areaTex", NULL));
	any_array_push(s_weight->texture_units, tex_unit_create("searchTex", NULL));

	char *kong_weight =
		"cbuffer constants {\n"
		"	float4 metrics;\n"
		"};\n"
		"sampler sampler_linear;\n"
		"tex2d edgesTex;\n"
		"tex2d areaTex;\n"
		"tex2d searchTex;\n"
		"struct vert_in { float2 pos; };\n"
		"struct vert_out { float4 pos; float2 tex; };\n"
		"vert_out vert(vert_in input) {\n"
		"	vert_out output;\n"
		"	output.tex = input.pos.xy * 0.5 + 0.5;\n"
		"	output.tex.y = 1.0 - output.tex.y;\n"
		"	output.pos = float4(input.pos.xy, 0.0, 1.0);\n"
		"	return output;\n"
		"}\n"
		"float smaa_search_length(float2 e, float offset) {\n"
		"	float2 scale = float2(32.0, -32.0) / float2(64.0, 16.0);\n"
		"	float2 bias = (float2(66.0 * offset + 0.5, 32.5)) / float2(64.0, 16.0);\n"
		"	return sample_lod(searchTex, sampler_linear, scale * e + bias, 0.0).r;\n"
		"}\n"
		"float smaa_search_x_left(float2 tc, float end) {\n"
		"	float2 e = float2(0.0, 1.0);\n"
		"	for (int i = 0; i < 16; i += 1) {\n"
		"		if (tc.x <= end || e.g <= 0.8281 || e.r != 0.0) {\n"
		"			break;\n"
		"		}\n"
		"		e = sample_lod(edgesTex, sampler_linear, tc, 0.0).rg;\n"
		"		tc = tc - float2(2.0 * constants.metrics.x, 0.0);\n"
		"	}\n"
		"	float off = -(255.0 / 127.0) * smaa_search_length(e, 0.0) + 3.25;\n"
		"	return tc.x + constants.metrics.x * off;\n"
		"}\n"
		"float smaa_search_x_right(float2 tc, float end) {\n"
		"	float2 e = float2(0.0, 1.0);\n"
		"	for (int i = 0; i < 16; i += 1) {\n"
		"		if (tc.x >= end || e.g <= 0.8281 || e.r != 0.0) {\n"
		"			break;\n"
		"		}\n"
		"		e = sample_lod(edgesTex, sampler_linear, tc, 0.0).rg;\n"
		"		tc = tc + float2(2.0 * constants.metrics.x, 0.0);\n"
		"	}\n"
		"	float off = -(255.0 / 127.0) * smaa_search_length(e, 0.5) + 3.25;\n"
		"	return tc.x - constants.metrics.x * off;\n"
		"}\n"
		"float smaa_search_y_up(float2 tc, float end) {\n"
		"	float2 e = float2(1.0, 0.0);\n"
		"	for (int i = 0; i < 16; i += 1) {\n"
		"		if (tc.y <= end || e.r <= 0.8281 || e.g != 0.0) {\n"
		"			break;\n"
		"		}\n"
		"		e = sample_lod(edgesTex, sampler_linear, tc, 0.0).rg;\n"
		"		tc = tc - float2(0.0, 2.0 * constants.metrics.y);\n"
		"	}\n"
		"	float off = -(255.0 / 127.0) * smaa_search_length(e.gr, 0.0) + 3.25;\n"
		"	return tc.y + constants.metrics.y * off;\n"
		"}\n"
		"float smaa_search_y_down(float2 tc, float end) {\n"
		"	float2 e = float2(1.0, 0.0);\n"
		"	for (int i = 0; i < 16; i += 1) {\n"
		"		if (tc.y >= end || e.r <= 0.8281 || e.g != 0.0) {\n"
		"			break;\n"
		"		}\n"
		"		e = sample_lod(edgesTex, sampler_linear, tc, 0.0).rg;\n"
		"		tc = tc + float2(0.0, 2.0 * constants.metrics.y);\n"
		"	}\n"
		"	float off = -(255.0 / 127.0) * smaa_search_length(e.gr, 0.5) + 3.25;\n"
		"	return tc.y - constants.metrics.y * off;\n"
		"}\n"
		"float2 smaa_area(float2 dist, float e1, float e2) {\n"
		"	float2 tc = float2(16.0, 16.0) * floor(4.0 * float2(e1, e2) + 0.5) + dist;\n"
		"	float2 px = float2(1.0 / 160.0, 1.0 / 560.0);\n"
		"	tc = px * tc + 0.5 * px;\n"
		"	return sample_lod(areaTex, sampler_linear, tc, 0.0).rg;\n"
		"}\n"
		"float2 smaa_decode_diag2(float2 e) {\n"
		"	e.r = e.r * abs(5.0 * e.r - 3.75);\n"
		"	return floor(e + 0.5);\n"
		"}\n"
		"float4 smaa_decode_diag4(float4 e) {\n"
		"	e.r = e.r * abs(5.0 * e.r - 3.75);\n"
		"	e.b = e.b * abs(5.0 * e.b - 3.75);\n"
		"	return floor(e + 0.5);\n"
		"}\n"
		"float4 smaa_search_diag1(float2 tc, float2 dir) {\n"
		"	float4 coord = float4(tc.x, tc.y, -1.0, 1.0);\n"
		"	float3 t = float3(constants.metrics.x, constants.metrics.y, 1.0);\n"
		"	float2 e = float2(0.0, 0.0);\n"
		"	for (int i = 0; i < 8; i += 1) {\n"
		"		if (coord.z >= 7.0 || coord.w <= 0.9) {\n"
		"			break;\n"
		"		}\n"
		"		coord.xyz = t * float3(dir.x, dir.y, 1.0) + coord.xyz;\n"
		"		e = sample_lod(edgesTex, sampler_linear, coord.xy, 0.0).rg;\n"
		"		coord.w = dot(e, float2(0.5, 0.5));\n"
		"	}\n"
		"	return float4(coord.z, coord.w, e.x, e.y);\n"
		"}\n"
		"float4 smaa_search_diag2(float2 tc, float2 dir) {\n"
		"	float4 coord = float4(tc.x + 0.25 * constants.metrics.x, tc.y, -1.0, 1.0);\n"
		"	float3 t = float3(constants.metrics.x, constants.metrics.y, 1.0);\n"
		"	float2 e = float2(0.0, 0.0);\n"
		"	for (int i = 0; i < 8; i += 1) {\n"
		"		if (coord.z >= 7.0 || coord.w <= 0.9) {\n"
		"			break;\n"
		"		}\n"
		"		coord.xyz = t * float3(dir.x, dir.y, 1.0) + coord.xyz;\n"
		"		e = sample_lod(edgesTex, sampler_linear, coord.xy, 0.0).rg;\n"
		"		e = smaa_decode_diag2(e);\n"
		"		coord.w = dot(e, float2(0.5, 0.5));\n"
		"	}\n"
		"	return float4(coord.z, coord.w, e.x, e.y);\n"
		"}\n"
		"float2 smaa_area_diag(float2 dist, float2 e) {\n"
		"	float2 tc = float2(20.0, 20.0) * e + dist;\n"
		"	float2 px = float2(1.0 / 160.0, 1.0 / 560.0);\n"
		"	tc = px * tc + 0.5 * px;\n"
		"	tc.x = tc.x + 0.5;\n"
		"	return sample_lod(areaTex, sampler_linear, tc, 0.0).rg;\n"
		"}\n"
		"float2 smaa_diag_weights(float2 tc, float2 e) {\n"
		"	float2 weights = float2(0.0, 0.0);\n"
		"	float4 d = float4(0.0, 0.0, 0.0, 0.0);\n"
		"	float2 end = float2(0.0, 0.0);\n"
		"	if (e.r > 0.0) {\n"
		"		float4 r1 = smaa_search_diag1(tc, float2(-1.0, 1.0));\n"
		"		d.x = r1.x;\n"
		"		d.z = r1.y;\n"
		"		end = r1.zw;\n"
		"		if (end.y > 0.9) {\n"
		"			d.x = d.x + 1.0;\n"
		"		}\n"
		"	}\n"
		"	float4 r2 = smaa_search_diag1(tc, float2(1.0, -1.0));\n"
		"	d.y = r2.x;\n"
		"	d.w = r2.y;\n"
		"	end = r2.zw;\n"
		"	if (d.x + d.y > 2.0) {\n"
		"		float4 coords = float4(-d.x + 0.25, d.x, d.y, -d.y - 0.25) * constants.metrics.xyxy + tc.xyxy;\n"
		"		float4 c;\n"
		"		c.xy = sample_lod(edgesTex, sampler_linear, coords.xy + float2(-constants.metrics.x, 0.0), 0.0).rg;\n"
		"		c.zw = sample_lod(edgesTex, sampler_linear, coords.zw + float2(constants.metrics.x, 0.0), 0.0).rg;\n"
		"		c = smaa_decode_diag4(c);\n"
		"		float2 cc = float2(2.0, 2.0) * float2(c.x, c.z) + float2(c.y, c.w);\n"
		"		if (d.z >= 0.9) { cc.x = 0.0; }\n"
		"		if (d.w >= 0.9) { cc.y = 0.0; }\n"
		"		weights = weights + smaa_area_diag(d.xy, cc);\n"
		"	}\n"
		"	float4 s1 = smaa_search_diag2(tc, float2(-1.0, -1.0));\n"
		"	d.x = s1.x;\n"
		"	d.z = s1.y;\n"
		"	end = s1.zw;\n"
		"	if (sample_lod(edgesTex, sampler_linear, tc + float2(constants.metrics.x, 0.0), 0.0).r > 0.0) {\n"
		"		float4 s2 = smaa_search_diag2(tc, float2(1.0, 1.0));\n"
		"		d.y = s2.x;\n"
		"		d.w = s2.y;\n"
		"		end = s2.zw;\n"
		"		if (end.y > 0.9) {\n"
		"			d.y = d.y + 1.0;\n"
		"		}\n"
		"	}\n"
		"	else {\n"
		"		d.y = 0.0;\n"
		"		d.w = 0.0;\n"
		"	}\n"
		"	if (d.x + d.y > 2.0) {\n"
		"		float4 coords = float4(-d.x, -d.x, d.y, d.y) * constants.metrics.xyxy + tc.xyxy;\n"
		"		float4 c;\n"
		"		c.x = sample_lod(edgesTex, sampler_linear, coords.xy + float2(-constants.metrics.x, 0.0), 0.0).g;\n"
		"		c.y = sample_lod(edgesTex, sampler_linear, coords.xy + float2(0.0, -constants.metrics.y), 0.0).r;\n"
		"		c.zw = sample_lod(edgesTex, sampler_linear, coords.zw + float2(constants.metrics.x, 0.0), 0.0).gr;\n"
		"		float2 cc = float2(2.0, 2.0) * c.xz + c.yw;\n"
		"		if (d.z >= 0.9) { cc.x = 0.0; }\n"
		"		if (d.w >= 0.9) { cc.y = 0.0; }\n"
		"		weights = weights + smaa_area_diag(d.xy, cc).gr;\n"
		"	}\n"
		"	return weights;\n"
		"}\n"
		"float2 smaa_h_corner(float2 w, float4 tc, float2 d) {\n"
		"	float2 ld = step(d, d.yx);\n"
		"	float2 rounding = (1.0 - 0.25) * ld / max(ld.x + ld.y, 0.0001);\n"
		"	float2 factor = float2(1.0, 1.0);\n"
		"	factor.x = factor.x - rounding.x * sample_lod(edgesTex, sampler_linear, tc.xy + float2(0.0, constants.metrics.y), 0.0).r;\n"
		"	factor.x = factor.x - rounding.y * sample_lod(edgesTex, sampler_linear, tc.zw + float2(constants.metrics.x, constants.metrics.y), 0.0).r;\n"
		"	factor.y = factor.y - rounding.x * sample_lod(edgesTex, sampler_linear, tc.xy + float2(0.0, -2.0 * constants.metrics.y), 0.0).r;\n"
		"	factor.y = factor.y - rounding.y * sample_lod(edgesTex, sampler_linear, tc.zw + float2(constants.metrics.x, -2.0 * constants.metrics.y), 0.0).r;\n"
		"	return w * clamp(factor, float2(0.0, 0.0), float2(1.0, 1.0));\n"
		"}\n"
		"float2 smaa_v_corner(float2 w, float4 tc, float2 d) {\n"
		"	float2 ld = step(d, d.yx);\n"
		"	float2 rounding = (1.0 - 0.25) * ld / max(ld.x + ld.y, 0.0001);\n"
		"	float2 factor = float2(1.0, 1.0);\n"
		"	factor.x = factor.x - rounding.x * sample_lod(edgesTex, sampler_linear, tc.xy + float2(constants.metrics.x, 0.0), 0.0).g;\n"
		"	factor.x = factor.x - rounding.y * sample_lod(edgesTex, sampler_linear, tc.zw + float2(constants.metrics.x, constants.metrics.y), 0.0).g;\n"
		"	factor.y = factor.y - rounding.x * sample_lod(edgesTex, sampler_linear, tc.xy + float2(-2.0 * constants.metrics.x, 0.0), 0.0).g;\n"
		"	factor.y = factor.y - rounding.y * sample_lod(edgesTex, sampler_linear, tc.zw + float2(-2.0 * constants.metrics.x, constants.metrics.y), 0.0).g;\n"
		"	return w * clamp(factor, float2(0.0, 0.0), float2(1.0, 1.0));\n"
		"}\n"
		"float4 frag(vert_out input) {\n"
		"	float2 tc = input.tex;\n"
		"	float2 px = constants.metrics.xy;\n"
		"	float2 pix = tc * constants.metrics.zw;\n"
		"	float4 weights = float4(0.0, 0.0, 0.0, 0.0);\n"
		"	float2 e = sample_lod(edgesTex, sampler_linear, tc, 0.0).rg;\n"
		"	float4 off0 = tc.xyxy + px.xyxy * float4(-0.25, -0.125, 1.25, -0.125);\n"
		"	float4 off1 = tc.xyxy + px.xyxy * float4(-0.125, -0.25, -0.125, 1.25);\n"
		"	float4 off2 = float4(off0.x, off0.z, off1.y, off1.w) + float4(-32.0 * px.x, 32.0 * px.x, -32.0 * px.y, 32.0 * px.y);\n"
		"	if (e.g > 0.0) {\n"
		"		weights.rg = smaa_diag_weights(tc, e);\n"
		"		if (weights.r + weights.g == 0.0) {\n"
		"			float3 coords;\n"
		"			coords.x = smaa_search_x_left(off0.xy, off2.x);\n"
		"			coords.y = off1.y;\n"
		"			coords.z = smaa_search_x_right(off0.zw, off2.y);\n"
		"			float2 d = abs(floor(constants.metrics.z * float2(coords.x, coords.z) - pix.xx + 0.5));\n"
		"			float e1 = sample_lod(edgesTex, sampler_linear, coords.xy, 0.0).r;\n"
		"			float e2 = sample_lod(edgesTex, sampler_linear, coords.zy + float2(px.x, 0.0), 0.0).r;\n"
		"			weights.rg = smaa_area(sqrt(d), e1, e2);\n"
		"			weights.rg = smaa_h_corner(weights.rg, float4(coords.x, tc.y, coords.z, tc.y), d);\n"
		"		}\n"
		"		else {\n"
		"			e.r = 0.0;\n"
		"		}\n"
		"	}\n"
		"	if (e.r > 0.0) {\n"
		"		float3 coords;\n"
		"		coords.y = smaa_search_y_up(off1.xy, off2.z);\n"
		"		coords.x = off0.x;\n"
		"		coords.z = smaa_search_y_down(off1.zw, off2.w);\n"
		"		float2 d = abs(floor(constants.metrics.w * float2(coords.y, coords.z) - pix.yy + 0.5));\n"
		"		float e1 = sample_lod(edgesTex, sampler_linear, coords.xy, 0.0).g;\n"
		"		float e2 = sample_lod(edgesTex, sampler_linear, coords.xz + float2(0.0, px.y), 0.0).g;\n"
		"		weights.ba = smaa_area(sqrt(d), e1, e2);\n"
		"		weights.ba = smaa_v_corner(weights.ba, float4(tc.x, coords.y, tc.x, coords.z), d);\n"
		"	}\n"
		"	return weights;\n"
		"}\n";
	render_path_compile_shader("armory_smaa_weight", kong_weight, s_weight);

	// Pass 3: SMAA Neighborhood Blending
	shader_context_t *s_blend = render_path_create_shader_context();
	s_blend->name             = "armory_smaa_blend";
	s_blend->depth_write      = 0;
	s_blend->compare_mode     = "always";
	s_blend->cull_mode        = "none";
	s_blend->depth_attachment = "NONE";
	string_array_push(s_blend->color_attachments, "RGBA32");
	any_array_push(s_blend->vertex_elements, vertex_element_create("pos", "float2"));
	any_array_push(s_blend->constants, shader_const_create("metrics", "float4", "_arm_smaa_metrics"));
	any_array_push(s_blend->texture_units, tex_unit_create("colorTex", NULL));
	any_array_push(s_blend->texture_units, tex_unit_create("blendTex", NULL));

	char *kong_blend =
		"cbuffer constants {\n"
		"	float4 metrics;\n"
		"};\n"
		"sampler sampler_linear;\n"
		"tex2d colorTex;\n"
		"tex2d blendTex;\n"
		"struct vert_in { float2 pos; };\n"
		"struct vert_out { float4 pos; float2 tex; };\n"
		"vert_out vert(vert_in input) {\n"
		"	vert_out output;\n"
		"	output.tex = input.pos.xy * 0.5 + 0.5;\n"
		"	output.tex.y = 1.0 - output.tex.y;\n"
		"	output.pos = float4(input.pos.xy, 0.0, 1.0);\n"
		"	return output;\n"
		"}\n"
		"float4 frag(vert_out input) {\n"
		"	float2 tc = input.tex;\n"
		"	float2 px = constants.metrics.xy;\n"
		"	float4 a;\n"
		"	a.x = sample_lod(blendTex, sampler_linear, tc + float2(px.x, 0.0), 0.0).a;\n"
		"	a.y = sample_lod(blendTex, sampler_linear, tc + float2(0.0, px.y), 0.0).g;\n"
		"	float4 cw = sample_lod(blendTex, sampler_linear, tc, 0.0);\n"
		"	a.w = cw.r;\n"
		"	a.z = cw.b;\n"
		"	if (a.x + a.y + a.z + a.w < 0.00001) {\n"
		"		return sample_lod(colorTex, sampler_linear, tc, 0.0);\n"
		"	}\n"
		"	float4 bo;\n"
		"	float2 bw;\n"
		"	if (max(a.x, a.z) > max(a.y, a.w)) {\n"
		"		bo = float4(a.x, 0.0, a.z, 0.0);\n"
		"		bw = float2(a.x, a.z);\n"
		"	}\n"
		"	else {\n"
		"		bo = float4(0.0, a.y, 0.0, a.w);\n"
		"		bw = float2(a.y, a.w);\n"
		"	}\n"
		"	bw = bw / max(bw.x + bw.y, 0.00001);\n"
		"	float4 c1 = sample_lod(colorTex, sampler_linear, tc + bo.xy * px, 0.0);\n"
		"	float4 c2 = sample_lod(colorTex, sampler_linear, tc - bo.zw * px, 0.0);\n"
		"	return bw.x * c1 + bw.y * c2;\n"
		"}\n";
	render_path_compile_shader("armory_smaa_blend", kong_blend, s_blend);

	armory_smaa_ready = 1;
}

void armory_present_target(char *source, config_t *cfg) {
	int ss = cfg != NULL && cfg->rp_supersample > 1.0;
	render_path_set_target("", NULL, NULL, 0, 0, 0.0);
	render_path_bind_target(source, "tex");
	render_path_draw_shader(ss ? "Scene/supersample_resolve/supersample_resolveFB" : "Scene/copy_pass/copyFB_pass");
}

// Material Kong shaders packed in game.arm

int armory_shader_add(char *name, char *script_key) {
	int idx = armory_sh_name->length;
	any_array_push(armory_sh_name, name);
	any_array_push(armory_sh_script_key, script_key);
	any_array_push(armory_sh_kong, NULL);
	any_array_push(armory_sh_const_names, string_array_create(0));
	any_array_push(armory_sh_const_types, string_array_create(0));
	any_array_push(armory_sh_const_links, string_array_create(0));
	any_array_push(armory_sh_tex_uniforms, string_array_create(0));
	any_array_push(armory_sh_tex_files, string_array_create(0));
	any_array_push(armory_sh_req_elems, string_array_create(0));
	any_array_push(armory_sh_scons, any_map_create());
	any_array_push(armory_sh_bind_params, NULL);
	i32_array_push(armory_sh_tex_ready, 0);
	return idx;
}

int armory_shader_find(char *name) {
	if (name == NULL || armory_sh_name == NULL) {
		return -1;
	}
	for (int i = 0; i < armory_sh_name->length; ++i) {
		if (string_equals(armory_sh_name->buffer[i], name)) {
			return i;
		}
	}
	return -1;
}

void armory_shader_add_const(int ms, char *name, char *type, char *link) {
	if (ms < 0 || ms >= armory_sh_name->length) {
		return;
	}
	string_array_push(armory_sh_const_names->buffer[ms], name);
	string_array_push(armory_sh_const_types->buffer[ms], type);
	string_array_push(armory_sh_const_links->buffer[ms], link);
}

void armory_shader_add_tex(int ms, char *uniform_name, char *asset_name) {
	if (ms < 0 || ms >= armory_sh_name->length) {
		return;
	}
	string_array_push(armory_sh_tex_uniforms->buffer[ms], uniform_name);
	string_array_push(armory_sh_tex_files->buffer[ms], asset_name);
}

void armory_shader_add_elem(int ms, char *elem_name) {
	if (ms < 0 || ms >= armory_sh_name->length) {
		return;
	}
	string_array_push(armory_sh_req_elems->buffer[ms], elem_name);
}

void armory_shader_assign(char *object_name, char *shader_name) {
	int ms = armory_shader_find(shader_name);
	if (ms < 0) {
		return;
	}
	any_array_push(armory_ma_obj_name, object_name);
	any_array_push(armory_ma_obj, armory_get_object(object_name));
	i32_array_push(armory_ma_shader, ms);
}

char *armory_get_script_data(char *name) {
	project_t *p = script_get_project();
	if (p == NULL || p->script_names == NULL || p->script_datas == NULL) {
		return NULL;
	}
	for (int i = 0; i < p->script_names->length; ++i) {
		if (string_equals(p->script_names->buffer[i], name)) {
			return p->script_datas->buffer[i];
		}
	}
	return NULL;
}

mesh_object_t *armory_find_mesh_object(object_t *o) {
	if (o == NULL) {
		return NULL;
	}
	any_array_t *meshes = script_get_mesh_objects();
	if (meshes == NULL) {
		return NULL;
	}
	for (int i = 0; i < meshes->length; ++i) {
		mesh_object_t *mo = meshes->buffer[i];
		if (mo != NULL && mo->base == o) {
			return mo;
		}
	}
	return NULL;
}

int armory_mesh_has_elems(mesh_data_t *md, string_array_t *req_elems) {
	if (md == NULL || md->vertex_arrays == NULL) {
		return 0;
	}
	for (int i = 0; i < req_elems->length; ++i) {
		if (mesh_data_get_vertex_array(md, req_elems->buffer[i]) == NULL) {
			return 0;
		}
	}
	return 1;
}

int armory_shader_prepare_textures(int ms) {
	int *ready = armory_sh_tex_ready->buffer;
	if (ready[ms] != 0) {
		return ready[ms] == 1;
	}
	string_array_t *tex_uniforms = armory_sh_tex_uniforms->buffer[ms];
	string_array_t *tex_files    = armory_sh_tex_files->buffer[ms];
	string_array_t *bp           = string_array_create(0);
	armory_sh_bind_params->buffer[ms] = bp;
	for (int i = 0; i < tex_uniforms->length; ++i) {
		char *uname = tex_uniforms->buffer[i];
		char *fname = tex_files->buffer[i];
		if (fname == NULL || string_equals(fname, "")) {
			string_array_push(bp, "empty_white");
			string_array_push(bp, uname);
			continue;
		}
		char *rt_name = any_map_get(armory_tex_rts, fname);
		if (rt_name == NULL) {
			gpu_texture_t *tex = script_get_texture(fname);
			if (tex == NULL) {
				ready[ms] = -1;
				return 0;
			}
			rt_name             = string("arm_tex_%d", armory_tex_rt_count++);
			render_target_t *rt = render_target_create();
			rt->name            = rt_name;
			rt->width           = tex->width;
			rt->height          = tex->height;
			rt->format          = "RGBA32";
			rt->scale           = 1.0;
			rt                  = render_path_create_render_target(rt);
			draw_begin(rt->_image, 1, 0);
			draw_set_color(ui_color(255, 255, 255, 255));
			draw_image(tex, 0.0, 0.0);
			draw_end();
			any_map_set(armory_tex_rts, string_copy(fname), rt_name);
		}
		string_array_push(bp, rt_name);
		string_array_push(bp, uname);
	}
	ready[ms] = 1;
	return 1;
}

shader_context_t *armory_shader_scon_for_mesh(int ms, mesh_data_t *md) {
	int *ready = armory_sh_tex_ready->buffer;
	if (ms < 0 || ms >= armory_sh_name->length || md == NULL || ready[ms] < 0) {
		return NULL;
	}
	any_array_t *vas = md->vertex_arrays;
	if (vas == NULL || vas->length == 0 || !armory_mesh_has_elems(md, armory_sh_req_elems->buffer[ms])) {
		return NULL;
	}
	char *kong = armory_sh_kong->buffer[ms];
	if (kong == NULL) {
		kong = armory_get_script_data(armory_sh_script_key->buffer[ms]);
		if (kong == NULL) {
			ready[ms] = -1;
			return NULL;
		}
		armory_sh_kong->buffer[ms] = kong;
	}
	char *sh_name = armory_sh_name->buffer[ms];
	char *key     = string("arm_mat_%s", sh_name);
	for (int i = 0; i < vas->length; ++i) {
		vertex_array_t *va = vas->buffer[i];
		key                = string("%s_%s_%s", key, va->attrib, va->data);
	}
	any_map_t        *scons = armory_sh_scons->buffer[ms];
	shader_context_t *scon  = any_map_get(scons, key);
	if (scon != NULL) {
		return scon;
	}

	scon                   = render_path_create_shader_context();
	scon->name             = sh_name;
	scon->depth_write      = 1;
	scon->compare_mode     = "less";
	scon->cull_mode        = "clockwise";
	scon->depth_attachment = "D32";
	string_array_push(scon->color_attachments, "RGBA64");
	string_array_push(scon->color_attachments, "RGBA64");
	string_array_push(scon->color_attachments, "RGBA64");
	for (int i = 0; i < vas->length; ++i) {
		vertex_array_t *va = vas->buffer[i];
		any_array_push(scon->vertex_elements, vertex_element_create(string_copy(va->attrib), string_copy(va->data)));
	}
	string_array_t *const_names  = armory_sh_const_names->buffer[ms];
	string_array_t *const_types  = armory_sh_const_types->buffer[ms];
	string_array_t *const_links  = armory_sh_const_links->buffer[ms];
	string_array_t *tex_uniforms = armory_sh_tex_uniforms->buffer[ms];
	for (int i = 0; i < const_names->length; ++i) {
		any_array_push(scon->constants, shader_const_create(const_names->buffer[i], const_types->buffer[i], const_links->buffer[i]));
	}
	for (int i = 0; i < tex_uniforms->length; ++i) {
		any_array_push(scon->texture_units, tex_unit_create(tex_uniforms->buffer[i], NULL));
	}

	render_path_compile_shader(key, kong, scon);
	any_map_set(scons, string_copy(key), scon);
	return scon;
}

void armory_render_path() {
	render_path_base_begin();
	if (armory_aa_mode != 2) {
		// Disable ArmorPaint's built-in TAA sub-pixel projection jitter
		camera_object_t *cam = script_get_camera();
		if (cam != NULL) {
			camera_object_build_proj(cam, -1.0);
			camera_object_build_mat(cam);
		}
	}

	// Render meshes with packed Kong material shaders into the G-buffer after the base pass
	any_array_t *custom_objs  = NULL;
	i32_array_t *custom_mats  = NULL;
	any_array_t *custom_scons = NULL;
	if (armory_ma_obj_name != NULL && armory_ma_obj_name->length > 0) {
		custom_objs  = any_array_create(0);
		custom_mats  = i32_array_create(0);
		custom_scons = any_array_create(0);
		int *ma_sh   = armory_ma_shader->buffer;
		for (int i = 0; i < armory_ma_obj_name->length; ++i) {
			object_t *obj = armory_ma_obj->buffer[i];
			if (obj == NULL) {
				obj                      = armory_get_object(armory_ma_obj_name->buffer[i]);
				armory_ma_obj->buffer[i] = obj;
			}
			int ms = ma_sh[i];
			if (obj == NULL || !obj->visible || ms < 0) {
				continue;
			}
			mesh_object_t *mo = armory_find_mesh_object(obj);
			if (mo == NULL || mo->data == NULL || mo->data->index_array == NULL || mo->data->index_array->length == 0) {
				continue;
			}
			if (!armory_shader_prepare_textures(ms)) {
				continue;
			}
			shader_context_t *scon = armory_shader_scon_for_mesh(ms, mo->data);
			if (scon == NULL) {
				continue;
			}
			obj->visible = 0;
			any_array_push(custom_objs, mo);
			i32_array_push(custom_mats, ms);
			any_array_push(custom_scons, scon);
		}
	}

	render_path_base_draw_gbuffer();

	if (custom_objs != NULL && custom_objs->length > 0) {
		if (armory_gbuffer_extra == NULL) {
			armory_gbuffer_extra = string_array_create(0);
			string_array_push(armory_gbuffer_extra, "gbuffer1");
			string_array_push(armory_gbuffer_extra, "gbuffer2");
		}
		render_path_set_target("gbuffer0", armory_gbuffer_extra, "main", 0, 0, 0.0);
		int *cm = custom_mats->buffer;
		for (int i = 0; i < custom_objs->length; ++i) {
			mesh_object_t    *mo   = custom_objs->buffer[i];
			int               ms   = cm[i];
			shader_context_t *scon = custom_scons->buffer[i];
			mo->base->visible      = 1;
			string_array_t *bp     = armory_sh_bind_params->buffer[ms];
			if (bp != NULL && bp->length == 0) {
				bp = NULL;
			}
			mesh_object_draw(mo, scon, bp);
		}
		render_path_end();
	}
	if (armory_ssao && armory_ssao_strength > 0.0) {
		render_path_base_draw_ssao();
	}

	// 1. Envmap IBL
	config_t *cfg      = script_get_config();
	int       use_ssao = armory_ssao && cfg != NULL && cfg->rp_ssao > 0.0 && armory_camera_ortho == NULL && armory_frame > 1;
	render_path_set_target("buf", NULL, "main", 4, 0, 0.0); // GPU_CLEAR_DONT_LOAD_COLOR
	render_path_bind_target("gbuffer0", "gbuffer0");
	render_path_bind_target("gbuffer1", "gbuffer1");
	render_path_bind_target(use_ssao ? render_path_base_ssao_target() : "empty_white", "ssaotex");
	render_path_draw_shader("Scene/deferred_light/deferred_light");

	// 2. Direct lights (Sun, Point, Spot, Area) with shadowmaps accumulated additively onto HDR "buf"
	if (armory_lights != NULL && armory_lights->length > 0) {
		if (!armory_light_ready) {
			armory_light_init_shader();
		}
		for (int i = 0; i < armory_lights->length; ++i) {
			armory_light_t *l = armory_lights->buffer[i];
			if (!l->visible || l->energy <= 0.0) {
				continue;
			}
			if (l->object == NULL) {
				l->object = armory_get_object(l->object_name);
			}
			if (l->object != NULL && !l->object->visible) {
				continue;
			}
			armory_light_render(l);
		}
	}

	// 3. Skydome
	render_path_set_target("buf", NULL, "main", 0, 0, 0.0);
	render_path_draw_skydome("Scene/world_pass/world_pass");

	// 4. Bloom, tonemapping compositor, and Anti-Aliasing (None / SMAA / TAA)
	render_path_base_draw_bloom("buf", "buf");
	render_path_set_target("gbuffer1", NULL, NULL, 4, 0, 0.0);
	render_path_bind_target("buf", "tex");
	render_path_draw_shader("Scene/compositor_pass/compositor_pass");

	if (armory_aa_mode == 2) {
		render_path_base_draw_taa("gbuffer1", "buf");
		return;
	}
	if (armory_aa_mode == 1) {
		if (armory_smaa_ready == 0) {
			armory_smaa_init();
		}
		if (armory_smaa_ready == 1 && armory_smaa_edges != NULL) {
			gpu_texture_t *eimg = armory_smaa_edges->_image;
			float          w    = eimg != NULL && eimg->width > 0 ? (float)eimg->width : (float)sys_w();
			float          h    = eimg != NULL && eimg->height > 0 ? (float)eimg->height : (float)sys_h();
			if (w < 1.0) w = 1.0;
			if (h < 1.0) h = 1.0;
			render_path_set_vec4("_arm_smaa_metrics", 1.0 / w, 1.0 / h, w, h);

			render_path_set_target("arm_smaa_edges", NULL, NULL, 4, 0, 0.0);
			render_path_bind_target("gbuffer1", "colorTex");
			render_path_draw_shader("armory_smaa_edge");

			render_path_set_target("arm_smaa_blend", NULL, NULL, 4, 0, 0.0);
			render_path_bind_target("arm_smaa_edges", "edgesTex");
			render_path_bind_target("arm_smaa_area", "areaTex");
			render_path_bind_target("arm_smaa_search", "searchTex");
			render_path_draw_shader("armory_smaa_weight");

			// Reuse arm_smaa_edges as RGBA32 output, then present via copyFB_pass / supersample_resolveFB
			render_path_set_target("arm_smaa_edges", NULL, NULL, 4, 0, 0.0);
			render_path_bind_target("gbuffer1", "colorTex");
			render_path_bind_target("arm_smaa_blend", "blendTex");
			render_path_draw_shader("armory_smaa_blend");

			armory_present_target("arm_smaa_edges", cfg);
			return;
		}
	}
	armory_present_target("gbuffer1", cfg);
}

armory_light_t *armory_light_add(char *object_name, int type, float r, float g, float b, float energy, float radius,
                                 float spot_size, float spot_blend, float cutoff, float size_x, float size_y, int use_shadow) {
	armory_light_t *l = calloc(1, sizeof(armory_light_t));
	l->object_name    = object_name;
	l->object         = armory_get_object(object_name);
	l->type           = type;
	l->r              = r;
	l->g              = g;
	l->b              = b;
	l->energy         = energy;
	l->radius         = radius;
	l->spot_size      = spot_size;
	l->spot_blend     = spot_blend;
	l->cutoff         = cutoff;
	l->size_x         = size_x;
	l->size_y         = size_y;
	l->use_shadow     = use_shadow;
	l->visible        = 1;
	any_array_push(armory_lights, l);
	return l;
}

armory_light_t *armory_get_light(char *name) {
	if (name == NULL || armory_lights == NULL) {
		return NULL;
	}
	for (int i = 0; i < armory_lights->length; ++i) {
		armory_light_t *l = armory_lights->buffer[i];
		if (string_equals(l->object_name, name)) {
			return l;
		}
	}
	return NULL;
}

// Main loop

void armory_update() {
	armory_frame++;
	if (armory_world_pending) {
		armory_world_pending = 0;
		armory_apply_world();
	}
	if (armory_camera_ortho != NULL) {
		camera_object_t *cam = script_get_camera();
		if (cam != NULL && cam->data->ortho != armory_camera_ortho) {
			cam->data->ortho = armory_camera_ortho;
			camera_object_build_proj(cam, -1.0);
			camera_object_build_mat(cam);
		}
	}
	armory_update_anims();
	for (int i = 0; i < armory_traits->length; ++i) {
		trait_t *t = armory_traits->buffer[i];
		if (t->pre_update != NULL && trait_is_active(t)) {
			trait_current = t;
			script_call(t->pre_update);
		}
	}
	for (int i = 0; i < armory_traits->length; ++i) {
		trait_t *t = armory_traits->buffer[i];
		if (t->update != NULL && trait_is_active(t)) {
			trait_current = t;
			script_call(t->update);
		}
	}
	armory_update_clips();
	armory_update_attachments();
	for (int i = 0; i < armory_traits->length; ++i) {
		trait_t *t = armory_traits->buffer[i];
		if (t->late_update != NULL && trait_is_active(t)) {
			trait_current = t;
			script_call(t->late_update);
		}
	}
	trait_current = NULL;
	camera_object_t *cam = script_get_camera();
	if (cam != NULL) {
		object_t *cam_parent = cam->base->parent;
		if (armory_camera_parented || (cam_parent != NULL && cam_parent->parent != NULL)) {
			camera_object_build_mat(cam);
		}
		if (armory_renderer == 1 && cam->base != NULL && cam->base->transform != NULL) {
			vec4_t cp = transform_world_loc(cam->base->transform);
			vec4_t cl = camera_object_look_world(cam);
			if (!armory_pt_cam_init ||
			    fabs(cp.x - armory_pt_cam_px) > 0.0001 || fabs(cp.y - armory_pt_cam_py) > 0.0001 || fabs(cp.z - armory_pt_cam_pz) > 0.0001 ||
			    fabs(cl.x - armory_pt_cam_lx) > 0.0001 || fabs(cl.y - armory_pt_cam_ly) > 0.0001 || fabs(cl.z - armory_pt_cam_lz) > 0.0001) {
				armory_pt_cam_init = 1;
				armory_pt_cam_px   = cp.x;
				armory_pt_cam_py   = cp.y;
				armory_pt_cam_pz   = cp.z;
				armory_pt_cam_lx   = cl.x;
				armory_pt_cam_ly   = cl.y;
				armory_pt_cam_lz   = cl.z;
				context_t *ctx     = script_get_context();
				if (ctx != NULL) {
					ctx->ddirty = 2;
				}
			}
		}
	}
}

void armory_init() {
	armory_traits          = any_array_create(0);
	armory_anim_obj_name   = any_array_create(0);
	armory_anim_obj        = any_array_create(0);
	armory_anim_fps        = f32_array_create(0);
	armory_anim_start      = f32_array_create(0);
	armory_anim_end        = f32_array_create(0);
	armory_anim_frame      = f32_array_create(0);
	armory_anim_keys       = any_array_create(0);
	armory_clip_obj_name   = any_array_create(0);
	armory_clip_obj        = any_array_create(0);
	armory_clip_fps        = f32_array_create(0);
	armory_clip_speed      = f32_array_create(0);
	armory_clip_frame      = f32_array_create(0);
	armory_clip_start      = i32_array_create(0);
	armory_clip_end        = i32_array_create(0);
	armory_clip_last_frame = i32_array_create(0);
	armory_clip_count      = i32_array_create(0);
	armory_clip_dirty      = i32_array_create(0);
	armory_clip_act_obj    = any_array_create(0);
	armory_clip_act_name   = any_array_create(0);
	armory_clip_act_start  = i32_array_create(0);
	armory_clip_act_end    = i32_array_create(0);
	armory_submesh_owner   = any_array_create(0);
	armory_submesh_sub     = any_array_create(0);
	armory_attach_obj      = any_array_create(0);
	armory_attach_skin     = any_array_create(0);
	armory_attach_bone     = i32_array_create(0);
	armory_attach_rest     = any_array_create(0);
	armory_lights          = any_array_create(0);
	armory_shadow_scons    = any_map_create();
	armory_sh_name         = any_array_create(0);
	armory_sh_script_key   = any_array_create(0);
	armory_sh_kong         = any_array_create(0);
	armory_sh_const_names  = any_array_create(0);
	armory_sh_const_types  = any_array_create(0);
	armory_sh_const_links  = any_array_create(0);
	armory_sh_tex_uniforms = any_array_create(0);
	armory_sh_tex_files    = any_array_create(0);
	armory_sh_req_elems    = any_array_create(0);
	armory_sh_scons        = any_array_create(0);
	armory_sh_bind_params  = any_array_create(0);
	armory_sh_tex_ready    = i32_array_create(0);
	armory_ma_obj_name     = any_array_create(0);
	armory_ma_obj          = any_array_create(0);
	armory_ma_shader       = i32_array_create(0);
	armory_tex_rts         = any_map_create();
	armory_events          = any_map_create();
	// The camera belongs to the game, not to the editor viewport
	context_set_camera_controls(-1);
}

void armory_start() {
	armory_started = 1;
	for (int i = 0; i < armory_traits->length; ++i) {
		trait_t *t = armory_traits->buffer[i];
		if (t->init != NULL && trait_is_active(t)) {
			trait_current = t;
			script_call(t->init);
		}
	}
	trait_current = NULL;
	armory_update_attachments();
	if (armory_camera_parented) {
		camera_object_t *cam = script_get_camera();
		if (cam != NULL) {
			camera_object_build_mat(cam);
		}
	}
	config_t *cfg = script_get_config();
	if (cfg != NULL) {
		cfg->rp_supersample = armory_supersample > 0.0 ? armory_supersample : 1.0;
		cfg->rp_ssao        = (armory_renderer == 0 && armory_ssao) ? armory_ssao_strength : 0.0;
		cfg->rp_bloom       = armory_bloom ? armory_bloom_strength : 0.0;
		cfg->rp_vignette    = armory_vignette;
		cfg->rp_grain       = armory_grain;
		cfg->texture_filter = armory_filter_textures;
		render_path_base_apply_config();
	}
	if (armory_renderer == 1) {
		context_set_viewport_mode(16); // VIEWPORT_MODE_PATH_TRACE
	}
	else {
		camera_object_t *cam_cull = script_get_camera();
		if (cam_cull != NULL && cam_cull->data != NULL && !armory_frustum_culling) {
			cam_cull->data->frustum_culling = 0;
		}
		script_set_render_path(armory_render_path);
	}
	script_notify_on_update(armory_update);
}
