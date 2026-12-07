
// Free-fly camera navigation with WASD/arrows, Q/E vertical, Shift/Alt speed,
// mouse drag to look and scroll wheel to adjust speed.

// @prop float speed = 5.0

typedef struct WalkNavigation_data {
	float  speed;
	float  ease;
	vec4_t dir;
	int    azerty;
} WalkNavigation_data_t;

void WalkNavigation_update() {
	if (armory_input_occupied) {
		return;
	}

	WalkNavigation_data_t *d   = trait_data();
	object_t              *o   = trait_object();
	camera_object_t       *cam = armory_get_camera();
	int                    is_cam = cam != NULL && o == cam->base;
	float                  dt  = sys_delta();

	int   move_forward  = keyboard_down(d->azerty ? "z" : "w") || keyboard_down("up");
	int   move_backward = keyboard_down("s") || keyboard_down("down");
	int   strafe_left   = keyboard_down(d->azerty ? "q" : "a") || keyboard_down("left");
	int   strafe_right  = keyboard_down("d") || keyboard_down("right");
	int   strafe_up     = keyboard_down("e");
	int   strafe_down   = keyboard_down(d->azerty ? "a" : "q");
	float fast          = keyboard_down("shift") ? 2.0 : (keyboard_down("alt") ? 0.5 : 1.0);

	vec4_t look  = is_cam ? camera_object_look_world(cam) : transform_look(o->transform);
	vec4_t right = transform_right(o->transform);

	if (move_forward || move_backward || strafe_right || strafe_left || strafe_up || strafe_down) {
		d->ease += dt * 15.0;
		if (d->ease > 1.0) {
			d->ease = 1.0;
		}
		d->dir = vec4(0, 0, 0, 0);
		if (move_forward) {
			d->dir = vec4_add(d->dir, look);
		}
		if (move_backward) {
			d->dir = vec4_sub(d->dir, look);
		}
		if (strafe_right) {
			d->dir = vec4_add(d->dir, right);
		}
		if (strafe_left) {
			d->dir = vec4_sub(d->dir, right);
		}
		if (strafe_up) {
			d->dir.z += 1.0;
		}
		if (strafe_down) {
			d->dir.z -= 1.0;
		}
	}
	else {
		d->ease -= dt * 20.0 * d->ease;
		if (d->ease < 0.0) {
			d->ease = 0.0;
		}
	}

	if (mouse_wheel_delta < 0) {
		d->speed *= 1.1;
	}
	else if (mouse_wheel_delta > 0) {
		d->speed *= 0.9;
		if (d->speed < 0.5) {
			d->speed = 0.5;
		}
	}

	float dist = dt * d->speed * fast * d->ease;
	if (dist > 0.0) {
		transform_move(o->transform, d->dir, dist);
	}

	if (mouse_down("left")) {
		transform_rotate(o->transform, vec4_z_axis(), -mouse_movement_x / 200.0);
		transform_rotate(o->transform, transform_right(o->transform), -mouse_movement_y / 200.0);
	}

	if (is_cam) {
		camera_object_build_mat(cam);
	}
}

void WalkNavigation_init() {
	WalkNavigation_data_t *d = calloc(1, sizeof(WalkNavigation_data_t));
	d->speed                 = trait_prop_float("speed", 5.0);
	d->ease                  = 1.0;
	d->dir                   = vec4(0, 0, 0, 0);
	d->azerty                = trait_prop_bool("azerty", 0);
	trait_set_data(d);
	trait_notify_on_update(WalkNavigation_update);
}
