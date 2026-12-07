
// Rotates the object while the left mouse button is held down.

// @prop vec4 axis = 0,0,1

void ArcBall_update() {
	if (!mouse_down("left")) {
		return;
	}
	object_t *o    = trait_object();
	vec4_t    axis = trait_prop_vec4("axis", vec4(0, 0, 1, 1));
	transform_rotate(o->transform, vec4_norm(axis), -mouse_movement_x / 100.0);
	transform_rotate(o->transform, transform_right(o->transform), -mouse_movement_y / 100.0);
	camera_object_t *cam = armory_object_find_camera(o);
	if (cam != NULL) {
		camera_object_build_mat(cam);
	}
}

void ArcBall_init() {
	trait_notify_on_update(ArcBall_update);
}
