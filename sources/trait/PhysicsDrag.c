
// Drag dynamic rigid body objects with the left mouse button.

// @prop float dragStrength = 15.0

typedef struct PhysicsDrag_data {
	int   dragging;
	float pick_dist;
} PhysicsDrag_data_t;

void PhysicsDrag_update() {
	PhysicsDrag_data_t *d   = trait_data();
	object_t           *o   = trait_object();
	camera_object_t    *cam = armory_get_camera();
	if (cam == NULL) {
		return;
	}

	if (mouse_started("left")) {
		object_t       *picked = armory_resolve_object(script_pick_object());
		physics_body_t *body   = picked != NULL ? script_physics_get_body(picked) : NULL;
		if (picked == o && body != NULL && body->mass > 0.0) {
			vec4_t cam_pos        = transform_world_loc(cam->base->transform);
			vec4_t obj_pos        = script_physics_get_pos(o);
			d->pick_dist          = vec4_dist(cam_pos, obj_pos);
			d->dragging           = 1;
			armory_input_occupied = 1;
		}
	}
	else if (mouse_released("left")) {
		if (d->dragging) {
			d->dragging           = 0;
			armory_input_occupied = 0;
		}
	}
	else if (mouse_down("left") && d->dragging) {
		int w = sys_w();
		int h = sys_h();
		if (w <= 0 || h <= 0) {
			return;
		}
		float nx     = (mouse_x / w) * 2.0 - 1.0;
		float ny     = 1.0 - (mouse_y / h) * 2.0;
		float half_f = cam->data->fov * 0.5;
		float half_h = sin(half_f) / cos(half_f);
		float half_w = half_h * ((float)w / (float)h);

		vec4_t look  = vec4_norm(camera_object_look_world(cam));
		vec4_t right = vec4_norm(vec4_cross(look, vec4_z_axis()));
		vec4_t up    = vec4_cross(right, look);

		vec4_t dir = vec4_add(look, vec4_mult(right, nx * half_w));
		dir        = vec4_norm(vec4_add(dir, vec4_mult(up, ny * half_h)));

		vec4_t cam_pos  = transform_world_loc(cam->base->transform);
		vec4_t target   = vec4_add(cam_pos, vec4_mult(dir, d->pick_dist));
		vec4_t cur_pos  = script_physics_get_pos(o);
		vec4_t vel      = vec4_mult(vec4_sub(target, cur_pos), trait_prop_float("dragStrength", 15.0));
		script_physics_set_velocity(o, vel.x, vel.y, vel.z);
	}
}

void PhysicsDrag_remove() {
	PhysicsDrag_data_t *d = trait_data();
	if (d != NULL && d->dragging) {
		d->dragging           = 0;
		armory_input_occupied = 0;
	}
}

void PhysicsDrag_init() {
	PhysicsDrag_data_t *d = calloc(1, sizeof(PhysicsDrag_data_t));
	trait_set_data(d);
	trait_notify_on_update(PhysicsDrag_update);
	trait_notify_on_remove(PhysicsDrag_remove);
}
