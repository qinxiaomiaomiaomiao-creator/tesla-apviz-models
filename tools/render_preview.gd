extends SceneTree
# Renders the preview pictures of a model with the car's own engine; started by render_preview.sh.
#   --out DIR  --jobs "name:angle:acts,..."   angle = degrees around the car, acts = a+b+c
var out = ""
var jobs = []
var car
var cam

func _init():
	var a = OS.get_cmdline_args()
	for i in range(a.size() - 1):
		if a[i] == "--out": out = a[i + 1]
		if a[i] == "--jobs": jobs = a[i + 1].split(",")
	var skin = load("res://skins/m3_night_env.tres")
	var e = load("res://env/ap_scene_env.tres").duplicate()
	e.background_color = Color("#171a23")
	e.background_energy = skin.background_energy_park
	e.ambient_light_energy = skin.background_ambient_park * 1.35
	e.background_sky_rotation_degrees = skin.background_rotation_park
	var we = WorldEnvironment.new()
	we.environment = e
	get_root().add_child(we)
	car = load("res://Ego/3/Model_3.tscn").instance()
	get_root().add_child(car)
	car.set_skybox(skin.skybox)
	car.set_skybox_intensity(skin.skybox_intensity)
	cam = Camera.new()
	cam.current = true
	cam.far = 500
	cam.fov = 17.8
	get_root().add_child(cam)
	call_deferred("run")

func act(names, on):
	for n in names:
		if n == "lights":
			car.set_drl_on(on)
			car.set_headlights_on(on)
		if n == "brake": car.set_brake_lights_on(on)
		if n == "left": car.set_turn_signal_l_state(1 if on else 0)
		if n == "reverse": car.set_reverse_lights_on(on)
		if n == "hood": car.set_hood_open(on)
		if n == "trunk": car.set_trunk_open(on)
		if n == "doors":
			car.set_lf_door_open(on)
			car.set_rf_door_open(on)
			car.set_lr_door_open(on)
			car.set_rr_door_open(on)

func run():
	VisualServer.render_loop_enabled = false # only draw what is saved
	car.set_rhd(false)
	car.set_brakes(true)
	car.set_wheel_type(3)
	car.set_headlamp_type(2)
	car.set_rearlight_type(2)
	yield(create_timer(0.6), "timeout")
	for j in jobs:
		var p = j.split(":")
		var acts = p[2].split("+") if p.size() > 2 and p[2] != "" else []
		act(acts, true)
		var r = deg2rad(float(p[1]))
		var at = Vector3(0, 0.42, 0)
		cam.look_at_from_position(at + Vector3(-sin(r) * 11.6, 3.0, -cos(r) * 11.6), at, Vector3.UP)
		if acts.size() > 0:
			yield(create_timer(2.6), "timeout") # doors and flaps move
		for i in range(3):
			yield(self, "idle_frame")
		VisualServer.force_draw()
		VisualServer.force_draw()
		var im = get_root().get_texture().get_data()
		im.flip_y()
		im.save_png(out + "/" + p[0] + ".png")
		act(acts, false)
		if acts.size() > 0:
			yield(create_timer(2.6), "timeout")
	print("RENDERED ", jobs.size())
	quit()
