extends SceneTree

# The input stream contains little-endian vertex/index counts, followed by
# interleaved vertex data and triangle indices, for each new surface.
func build(path):
    var source = load("res://source/" + path)
    if not source or source.get_surface_count() != 1:
        return false
    var mesh = ArrayMesh.new()
    mesh.resource_name = source.resource_name
    var f = File.new()
    if f.open("res://" + path + ".bin", File.READ) != OK:
        return false
    while f.get_position() < f.get_len():
        # Retain the original surface bounds. Setting the packed buffer avoids
        # quantizing signed-byte normals a second time via add_surface_from_arrays.
        var s = source.get("surfaces/0")
        s.vertex_count = f.get_32()
        s.index_count = f.get_32()
        s.array_data = f.get_buffer(32 * s.vertex_count)
        s.array_index_data = f.get_buffer(2 * s.index_count)
        s.format = (s.format | Mesh.ARRAY_FORMAT_TEX_UV2) & ~Mesh.ARRAY_COMPRESS_TEX_UV2
        mesh.set("surfaces/%d" % mesh.get_surface_count(), s)
    f.close()
    var target = "res://resources/" + path
    if ResourceSaver.save(target, mesh, ResourceSaver.FLAG_COMPRESS) != OK:
        return false
    var check = ResourceLoader.load(target, "", true)
    if not check or check.get_surface_count() != mesh.get_surface_count():
        return false
    for i in range(check.get_surface_count()):
        var arrays = check.surface_get_arrays(i)
        if arrays[Mesh.ARRAY_TEX_UV2].size() != arrays[Mesh.ARRAY_VERTEX].size():
            return false
    return true

func _init():
    var f = File.new()
    if f.open("res://meshes.json", File.READ) != OK:
        quit(2)
        return
    var paths = parse_json(f.get_as_text())
    f.close()
    for path in paths:
        if not build(path):
            printerr("Failed to assemble ", path)
            quit(3)
            return
    print("UV2_OK ", paths.size())
    quit()
