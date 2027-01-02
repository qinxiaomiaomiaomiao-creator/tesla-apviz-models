extends Node
# The vehicle script of firmware 2025.45 has no rear lamps of their own, it only
# switches the lamps they were part of. Newer ones switch them: nothing to do then.
const SAME = {
	"Trunk_Bracket_Main_Spatial/Trunk_Spatial/Headlights_Trunk": "Headlights_Rear",
	"Trunk_Bracket_Main_Spatial/Trunk_Spatial/Headlights_Trunk_GLOBAL": "Headlights_Rear_GLOBAL",
	"Left_Turn_Signal_GLOBAL": "Left_Turn_Signal_Rear_GLOBAL",
	"Right_Turn_Signal_GLOBAL": "Right_Turn_Signal_Rear_GLOBAL",
	"Trunk_Bracket_Main_Spatial/Trunk_Spatial/Reverse_Lights_Left": "Trunk_Bracket_Main_Spatial/Trunk_Spatial/Reverse_Lights_Right",
}

func _ready():
	var car = get_parent()
	_wire_moving_lights(car)
	if "rearlight_type" in car:
		return
	for path in SAME:
		var from = car.get_node_or_null(path)
		var to = car.get_node_or_null(SAME[path])
		if from == null or to == null:
			continue
		from.connect("visibility_changed", self, "_copy", [from, to])
		_copy(from, to)

func _copy(from, to):
	to.visible = from.visible

func _wire_moving_lights(car):
	var lights = {
		"Trunk_Bracket_Main_Spatial/Trunk_Spatial/Trunk/HighStop": ["Brake_Lights_Center", "Brake_Lights_GLOBAL"],
		"Door_LF_Spatial/Door_LF_Mirror_Spatial/Door_LF_Mirror/TurnMirrorL": ["Left_Turn_Signal", "Left_Turn_Signal_GLOBAL"],
		"Door_RF_Spatial/Door_RF_Mirror_Spatial/Door_RF_Mirror/TurnMirrorR": ["Right_Turn_Signal", "Right_Turn_Signal_GLOBAL"]
	}
	for path in lights:
		var target = car.get_node(path)
		var a = car.get_node(lights[path][0])
		var b = car.get_node(lights[path][1])
		for signal_node in [a, b]:
			signal_node.connect("visibility_changed", self, "_relay", [target, a, b])
		_relay(target, a, b)

func _relay(target, a, b):
	target.visible = a.visible or b.visible
