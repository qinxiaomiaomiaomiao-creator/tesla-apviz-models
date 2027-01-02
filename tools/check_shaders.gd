extends SceneTree
# Load the shipped materials, not just the shader source. A real draw is required
# because the GLES2 backend compiles variants lazily.
func _init():
    call_deferred("render")

func render():
    VisualServer.render_loop_enabled = false
    var camera = Camera.new()
    get_root().add_child(camera)
    camera.current = true
    var paths = File.new()
    if paths.open("res://materials.txt", File.READ) != OK:
        quit(1)
        return
    var subject = MeshInstance.new()
    subject.mesh = CubeMesh.new()
    subject.translation = Vector3(0,0,-3)
    get_root().add_child(subject)
    var count = 0
    while not paths.eof_reached():
        var path = paths.get_line().strip_edges()
        if path.empty():
            continue
        var material = load(path + ".tres")
        if not (material is ShaderMaterial) or not material.shader or material.shader.resource_path != path + ".shader":
            printerr("Missing shader binding: ", path)
            quit(1)
            return
        subject.material_override = material
        VisualServer.force_draw(false)
        VisualServer.force_draw(false)
        print("DRAW ", path)
        count += 1
    print("SHADERS_OK ", count)
    quit()
