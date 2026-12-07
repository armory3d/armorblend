// Place the camera as a child of an Empty object (camera boom), attach this trait
// to the Empty, and set `target` to the name of the object to follow.

// @prop string target = ""
// @prop bool lerp = true
// @prop float lerpSpeed = 0.1

typedef struct FollowCamera_data {
	char     *target_name;
	object_t *target_obj;
	int       disabled;
} FollowCamera_data_t;

void FollowCamera_late_update() {
	FollowCamera_data_t *d = trait_data();
	if (d->disabled) {
		return;
	}
	if (d->target_obj == NULL) {
		d->target_obj = armory_get_object(d->target_name);
		if (d->target_obj == NULL) {
			return;
		}
	}

	object_t *o   = trait_object();
	vec4_t    dst = transform_world_loc(d->target_obj->transform);
	if (trait_prop_bool("lerp", 1)) {
		vec4_t cur        = transform_world_loc(o->transform);
		o->transform->loc = vec4_lerp(cur, dst, trait_prop_float("lerpSpeed", 0.1));
	}
	else {
		o->transform->loc = dst;
	}
	transform_build_matrix(o->transform);

	camera_object_t *cam = armory_object_find_camera(o);
	if (cam != NULL) {
		camera_object_build_mat(cam);
	}
}

void FollowCamera_init() {
	FollowCamera_data_t *d = calloc(1, sizeof(FollowCamera_data_t));
	d->target_name         = trait_prop("target", "");
	d->target_obj          = armory_get_object(d->target_name);

	camera_object_t *cam = armory_get_camera();
	if (cam != NULL && trait_object() == cam->base) {
		d->disabled = 1;
		printf("FollowCamera: attach to a parent Empty object rather than directly to the camera");
	}
	else if (d->target_obj == NULL) {
		printf("FollowCamera: target object '%s' not found", d->target_name);
	}

	trait_set_data(d);
	trait_notify_on_late_update(FollowCamera_late_update);
}
