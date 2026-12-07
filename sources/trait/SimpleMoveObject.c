
// Moves the object around using the keyboard with WASD+QE.
// Can be used for testing and debugging.

// @prop float speed = 0.1

void SimpleMoveObject_update() {
	float  speed = trait_prop_float("speed", 0.1);
	vec4_t move  = vec4(0, 0, 0, 1);

	if (keyboard_down("d")) {
		move.x += speed;
	}
	if (keyboard_down("a")) {
		move.x -= speed;
	}
	if (keyboard_down("w")) {
		move.y += speed;
	}
	if (keyboard_down("s")) {
		move.y -= speed;
	}
	if (keyboard_down("q")) {
		move.z += speed;
	}
	if (keyboard_down("e")) {
		move.z -= speed;
	}

	if (move.x == 0 && move.y == 0 && move.z == 0) {
		return;
	}

	object_t *o = trait_object();
	transform_translate(o->transform, move.x, move.y, move.z);
	if (script_physics_get_body(o) != NULL) {
		script_physics_set_velocity(o, 0, 0, 0);
		script_physics_sync_transform(o);
	}
}

void SimpleMoveObject_init() {
	trait_notify_on_update(SimpleMoveObject_update);
}
