
// Scales the object around using the keyboard.
// All axes can be scaled at once using Z and X.
// Individual axes can be scaled using YU (x), HJ (y), NM (z).

// @prop float speed = 0.1

void SimpleScaleObject_update() {
	float  speed = trait_prop_float("speed", 0.1);
	vec4_t scale = vec4(0, 0, 0, 1);

	if (keyboard_down("y")) {
		scale.x += speed;
	}
	if (keyboard_down("u")) {
		scale.x -= speed;
	}
	if (keyboard_down("h")) {
		scale.y += speed;
	}
	if (keyboard_down("j")) {
		scale.y -= speed;
	}
	if (keyboard_down("n")) {
		scale.z += speed;
	}
	if (keyboard_down("m")) {
		scale.z -= speed;
	}
	if (keyboard_down("z")) {
		scale.x = speed;
		scale.y = speed;
		scale.z = speed;
	}
	if (keyboard_down("x")) {
		scale.x = -speed;
		scale.y = -speed;
		scale.z = -speed;
	}

	if (scale.x == 0 && scale.y == 0 && scale.z == 0) {
		return;
	}

	object_t *o         = trait_object();
	o->transform->scale = vec4_add(o->transform->scale, scale);
	transform_build_matrix(o->transform);
	if (script_physics_get_body(o) != NULL) {
		script_physics_sync_transform(o);
	}
}

void SimpleScaleObject_init() {
	trait_notify_on_update(SimpleScaleObject_update);
}
