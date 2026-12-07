
// Physics-based third-person controller with mouse orbit and WASD movement.
// Attach to a dynamic rigid body object with a Camera as its child.

// @prop float rotationSpeed = 1.0
// @prop float moveSpeed = 2.8
// @prop float jumpForce = 20.0
// @prop string forwardKey = "w"
// @prop string backwardKey = "s"
// @prop string leftKey = "a"
// @prop string rightKey = "d"
// @prop string jumpKey = "space"

typedef struct ThirdPersonController_data {
	camera_object_t *camera;
} ThirdPersonController_data_t;

void ThirdPersonController_pre_update() {
	if (armory_input_occupied) {
		return;
	}
	object_t *o = trait_object();
	if (script_physics_get_body(o) == NULL) {
		return;
	}

	ThirdPersonController_data_t *d = trait_data();
	if (mouse_down("left")) {
		float rot_speed = trait_prop_float("rotationSpeed", 1.0);
		if (d->camera != NULL) {
			transform_rotate(d->camera->base->transform, vec4_x_axis(), mouse_movement_y / 250.0 * rot_speed);
			camera_object_build_mat(d->camera);
		}
		transform_rotate(o->transform, vec4_z_axis(), -mouse_movement_x / 250.0 * rot_speed);
		script_physics_sync_transform(o);
	}
}

void ThirdPersonController_update() {
	object_t *o = trait_object();
	if (script_physics_get_body(o) == NULL) {
		return;
	}

	ThirdPersonController_data_t *d = trait_data();

	if (keyboard_started(trait_prop("jumpKey", "space"))) {
		script_physics_apply_impulse(o, 0.0, 0.0, trait_prop_float("jumpForce", 20.0));
	}

	int move_forward  = keyboard_down(trait_prop("forwardKey", "w"));
	int move_backward = keyboard_down(trait_prop("backwardKey", "s"));
	int move_left     = keyboard_down(trait_prop("leftKey", "a"));
	int move_right    = keyboard_down(trait_prop("rightKey", "d"));

	vec4_t dir   = vec4(0, 0, 0, 0);
	vec4_t look  = transform_look(o->transform);
	vec4_t right = transform_right(o->transform);
	if (move_forward) {
		dir = vec4_add(dir, look);
	}
	if (move_backward) {
		dir = vec4_sub(dir, look);
	}
	if (move_left) {
		dir = vec4_sub(dir, right);
	}
	if (move_right) {
		dir = vec4_add(dir, right);
	}

	vec4_t vel = script_physics_get_velocity(o);
	if ((move_forward || move_backward || move_left || move_right) && vec4_len(dir) > 0.0) {
		vec4_t dir_n = vec4_mult(vec4_norm(dir), -trait_prop_float("moveSpeed", 2.8));
		script_physics_set_velocity(o, dir_n.x, dir_n.y, vel.z - 1.0);
	}
	else {
		script_physics_set_velocity(o, 0.0, 0.0, vel.z - 1.0);
	}

	if (d->camera != NULL) {
		camera_object_build_mat(d->camera);
	}
}

void ThirdPersonController_init() {
	ThirdPersonController_data_t *d = calloc(1, sizeof(ThirdPersonController_data_t));
	d->camera                       = armory_object_find_camera(trait_object());
	trait_set_data(d);
	trait_notify_on_pre_update(ThirdPersonController_pre_update);
	trait_notify_on_update(ThirdPersonController_update);
}
