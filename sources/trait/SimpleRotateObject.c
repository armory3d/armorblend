
// Rotates the object around using the keyboard with RT (x), FG (y), VB (z).
// Can be used for testing and debugging.

// @prop float speed = 0.01

void SimpleRotateObject_update() {
	vec4_t rotate = vec4(0, 0, 0, 1);
	if (keyboard_down("r")) {
		rotate.x += 1;
	}
	if (keyboard_down("t")) {
		rotate.x -= 1;
	}
	if (keyboard_down("f")) {
		rotate.y += 1;
	}
	if (keyboard_down("g")) {
		rotate.y -= 1;
	}
	if (keyboard_down("v")) {
		rotate.z += 1;
	}
	if (keyboard_down("b")) {
		rotate.z -= 1;
	}
	if (rotate.x == 0 && rotate.y == 0 && rotate.z == 0) {
		return;
	}

	object_t *o = trait_object();
	transform_rotate(o->transform, vec4_norm(rotate), trait_prop_float("speed", 0.01));
	if (script_physics_get_body(o) != NULL) {
		script_physics_set_velocity(o, 0, 0, 0);
		script_physics_sync_transform(o);
	}
}

void SimpleRotateObject_init() {
	trait_notify_on_update(SimpleRotateObject_update);
}
