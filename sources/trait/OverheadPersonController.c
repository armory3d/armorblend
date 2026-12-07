
// Top-down / isometric physics character controller that faces the mouse cursor
// and optionally tracks a camera with its initial offset.

// @prop camera cameraFollow
// @prop bool smoothTrack = false
// @prop float smoothSpeed = 5.0
// @prop bool enableJump = true
// @prop float jumpForce = 22.0
// @prop float moveSpeed = 500.0
// @prop string forwardKey = "w"
// @prop string backwardKey = "s"
// @prop string leftKey = "a"
// @prop string rightKey = "d"
// @prop string jumpKey = "space"
// @prop bool allowAirJump = false
// @prop bool canRun = true
// @prop string runKey = "shift"
// @prop float runSpeed = 1000.0
// @prop bool stamina = false
// @prop float staminaBase = 75.0
// @prop float staRecoverPerSec = 5.0
// @prop float staDecreasePerSec = 5.0
// @prop float staRecoverTime = 2.0
// @prop float staDecreasePerJump = 5.0
// @prop bool enableFatigue = false
// @prop float fatigueSpeed = 0.5
// @prop float fatigueThreshold = 30.0
// @prop float fatRecoveryThreshold = 7.5

typedef struct OverheadPersonController_data {
	object_t *camera_follow;
	vec4_t    initial_offset;
	vec4_t    current_pos;
	int       is_running;
	int       can_jump;
	float     stamina_value;
	float     time_since_stop;
	float     fatigue_timer;
	float     fatigue_cooldown;
	int       is_fatigue_active;
} OverheadPersonController_data_t;

void OverheadPersonController_pre_update() {
	if (armory_input_occupied) {
		return;
	}
	object_t *o = trait_object();
	if (script_physics_get_body(o) == NULL) {
		return;
	}

	OverheadPersonController_data_t *d  = trait_data();
	float                            dt = sys_delta();

	float mouse_x_rel = mouse_x - sys_w() * 0.5;
	float mouse_y_rel = mouse_y - sys_h() * 0.5;
	float angle_z     = -atan2(mouse_x_rel, -mouse_y_rel);
	transform_set_rotation(o->transform, 0.0, 0.0, angle_z);
	script_physics_sync_transform(o);

	if (d->camera_follow != NULL) {
		vec4_t target_pos = vec4_add(o->transform->loc, d->initial_offset);
		target_pos.w      = 1.0;
		if (trait_prop_bool("smoothTrack", 0)) {
			vec4_t delta     = vec4_sub(target_pos, d->current_pos);
			vec4_t move_step = vec4_mult(delta, trait_prop_float("smoothSpeed", 5.0) * dt);
			if (vec4_len(move_step) > vec4_len(delta)) {
				move_step = delta;
			}
			d->current_pos = vec4_add(d->current_pos, move_step);
		}
		else {
			d->current_pos = target_pos;
		}
		d->camera_follow->transform->loc = d->current_pos;
		transform_build_matrix(d->camera_follow->transform);
	}
}

void OverheadPersonController_update() {
	object_t *o = trait_object();
	if (script_physics_get_body(o) == NULL) {
		return;
	}

	OverheadPersonController_data_t *d  = trait_data();
	float                            dt = sys_delta();

	int move_forward  = keyboard_down(trait_prop("forwardKey", "w"));
	int move_backward = keyboard_down(trait_prop("backwardKey", "s"));
	int move_left     = keyboard_down(trait_prop("leftKey", "a"));
	int move_right    = keyboard_down(trait_prop("rightKey", "d"));
	int is_moving     = move_forward || move_backward || move_left || move_right;

	int   use_stamina = trait_prop_bool("stamina", 0);
	float sta_base    = trait_prop_float("staminaBase", 75.0);
	int   use_fatigue = trait_prop_bool("enableFatigue", 0);
	int   fatigued    = use_fatigue && d->is_fatigue_active;

	vec4_t vel         = script_physics_get_velocity(o);
	int    is_grounded = fabs(vel.z) < 0.1;

	if (is_grounded && !fatigued) {
		d->can_jump = 1;
	}

	if (trait_prop_bool("enableJump", 1) && keyboard_started(trait_prop("jumpKey", "space")) && d->can_jump) {
		float jump_power = trait_prop_float("jumpForce", 22.0);
		if (use_stamina) {
			if (d->stamina_value <= 0.0) {
				jump_power = 0.0;
			}
			else if (d->stamina_value <= sta_base * 0.2) {
				jump_power *= 0.5;
			}
			d->stamina_value -= trait_prop_float("staDecreasePerJump", 5.0);
			if (d->stamina_value < 0.0) {
				d->stamina_value = 0.0;
			}
			d->time_since_stop = 0.0;
		}
		if (jump_power > 0.0) {
			script_physics_apply_impulse(o, 0.0, 0.0, jump_power);
			if (!trait_prop_bool("allowAirJump", 0)) {
				d->can_jump = 0;
			}
		}
	}

	if (trait_prop_bool("canRun", 1) && keyboard_down(trait_prop("runKey", "shift")) && is_moving) {
		if (use_stamina) {
			if (d->stamina_value > 0.0) {
				d->is_running = 1;
				d->stamina_value -= trait_prop_float("staDecreasePerSec", 5.0) * dt;
				if (d->stamina_value < 0.0) {
					d->stamina_value = 0.0;
				}
			}
			else {
				d->is_running = 0;
			}
		}
		else {
			d->is_running = 1;
		}
	}
	else {
		d->is_running = 0;
	}

	if (d->is_running) {
		d->time_since_stop  = 0.0;
		d->fatigue_timer   += dt;
		d->fatigue_cooldown = 0.0;
	}
	else {
		d->time_since_stop  += dt;
		d->fatigue_cooldown += dt;
	}

	if (fatigued) {
		d->is_running = 0;
		d->can_jump   = 0;
	}

	if (use_fatigue && d->fatigue_timer >= trait_prop_float("fatigueThreshold", 30.0)) {
		d->is_fatigue_active = 1;
	}
	if (use_fatigue && d->is_fatigue_active && d->fatigue_cooldown >= trait_prop_float("fatRecoveryThreshold", 7.5)) {
		d->is_fatigue_active = 0;
		d->fatigue_timer     = 0.0;
	}

	if (use_stamina && !d->is_running && d->stamina_value < sta_base && !fatigued) {
		if (d->time_since_stop >= trait_prop_float("staRecoverTime", 2.0)) {
			d->stamina_value += trait_prop_float("staRecoverPerSec", 5.0) * dt;
			if (d->stamina_value > sta_base) {
				d->stamina_value = sta_base;
			}
		}
	}

	vec4_t dir = vec4(0, 0, 0, 0);
	if (move_forward) {
		dir.y += 1.0;
	}
	if (move_backward) {
		dir.y -= 1.0;
	}
	if (move_right) {
		dir.x += 1.0;
	}
	if (move_left) {
		dir.x -= 1.0;
	}

	if (vec4_len(dir) > 0.0) {
		vec4_t dir_n      = vec4_norm(dir);
		float  base_speed = d->is_running ? trait_prop_float("runSpeed", 1000.0) : trait_prop_float("moveSpeed", 500.0);
		float  cur_speed  = fatigued ? base_speed * trait_prop_float("fatigueSpeed", 0.5) : base_speed;
		dir_n             = vec4_mult(dir_n, cur_speed * dt);
		script_physics_set_velocity(o, dir_n.x, dir_n.y, vel.z - 1.0);
	}
	else {
		script_physics_set_velocity(o, 0.0, 0.0, vel.z - 1.0);
	}

	camera_object_t *cam = armory_get_camera();
	if (cam != NULL && d->camera_follow == cam->base) {
		camera_object_build_mat(cam);
	}
}

void OverheadPersonController_init() {
	OverheadPersonController_data_t *d = calloc(1, sizeof(OverheadPersonController_data_t));
	object_t                        *o = trait_object();
	d->camera_follow                   = trait_prop_object("cameraFollow");
	d->can_jump                        = 1;
	d->stamina_value                   = trait_prop_float("staminaBase", 75.0);

	if (d->camera_follow == NULL) {
		printf("OverheadPersonController: no camera assigned to 'cameraFollow'");
	}
	else {
		d->current_pos    = d->camera_follow->transform->loc;
		d->initial_offset = vec4_sub(d->current_pos, o->transform->loc);
	}

	trait_set_data(d);
	trait_notify_on_pre_update(OverheadPersonController_pre_update);
	trait_notify_on_update(OverheadPersonController_update);
}
