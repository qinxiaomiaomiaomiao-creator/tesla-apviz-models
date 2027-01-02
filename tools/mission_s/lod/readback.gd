extends SceneTree

func _init():
    call_deferred("render")

func render():
    VisualServer.render_loop_enabled = false
    var camera = Camera.new()
    get_root().add_child(camera)
    camera.current = true
    var data = File.new()
    if data.open("res://samples.json", File.READ) != OK:
        quit(2)
        return
    var probes = parse_json(data.get_as_text())
    data.close()
    var image = Image.new()
    if image.load("res://AOMetalRough.png") != OK:
        quit(3)
        return
    var texture = ImageTexture.new()
    texture.create_from_image(image, Texture.FLAG_FILTER)
    var shader = load("res://uv2_example.shader")
    var material = ShaderMaterial.new()
    material.shader = shader
    material.set_shader_param("ao_metal_rough", texture)
    material.set_shader_param("show_fields", true)
    material.set_shader_param("probe_clip_space", true)
    var pos = PoolVector3Array()
    var uv = PoolVector2Array()
    var uv2 = PoolVector2Array()
    var col = PoolColorArray()
    for i in range(probes.size()):
        var p = probes[i]
        for j in [0,1,2,0,2,3]:
            var x = (2.0 * (i + int(j == 1 or j == 2)) / probes.size()) - 1.0
            pos.append(Vector3(x, -1.0 if j < 2 else 1.0, 0))
            uv.append(Vector2(p[0], p[1]))
            uv2.append(Vector2(p[3], p[4]))
            col.append(Color(1,1,1,p[2]))
    var arrays = []
    arrays.resize(Mesh.ARRAY_MAX)
    arrays[Mesh.ARRAY_VERTEX] = pos
    arrays[Mesh.ARRAY_TEX_UV] = uv
    arrays[Mesh.ARRAY_TEX_UV2] = uv2
    arrays[Mesh.ARRAY_COLOR] = col
    var subject = MeshInstance.new()
    subject.mesh = ArrayMesh.new()
    subject.mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays, [], 0)
    subject.material_override = material
    subject.translation = Vector3(0,0,-3)
    get_root().add_child(subject)
    yield(self, "idle_frame")
    VisualServer.force_draw()
    VisualServer.force_draw()
    var pixels = get_root().get_texture().get_data()
    pixels.lock()
    for i in range(probes.size()):
        var c = pixels.get_pixel(int((i+0.5)*pixels.get_width()/probes.size()), int(pixels.get_height()/2))
        print("FIELD ", i, " ", round(255*c.r), " ", round(255*c.g), " ", round(255*c.b))
    pixels.unlock()
    quit()
