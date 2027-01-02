extends SceneTree
# Rebuild only single-surface meshes. Never alter the input catalog.
func _init():
    var f=File.new()
    if f.open("res://spec.json",File.READ)!=OK:
        quit(2)
        return
    var spec=parse_json(f.get_as_text())
    f.close()
    for name in spec:
        var mesh=ArrayMesh.new()
        if f.open("res://"+name+".bin",File.READ)!=OK:
            quit(3)
            return
        var buf=[]
        buf.resize(Mesh.ARRAY_MAX)
        for key in spec[name].keys:
            buf[int(key)]=f.get_var()
        f.close()
        var flags=Mesh.ARRAY_COMPRESS_NORMAL|Mesh.ARRAY_COMPRESS_COLOR|Mesh.ARRAY_COMPRESS_TEX_UV
        # UV2 uses full precision. Half floats could straddle atlas islands.
        mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES,buf,[],flags)
        var path="res://"+name+".mesh"
        if ResourceSaver.save(path,mesh,ResourceSaver.FLAG_COMPRESS)!=OK:
            quit(4)
            return
        var back=ResourceLoader.load(path,"",true)
        if !back or back.get_surface_count()!=1:
            quit(5)
            return
        var readback=back.surface_get_arrays(0)
        for key in spec[name].keys:
            if readback[int(key)].size()!=buf[int(key)].size():
                quit(6)
                return
    print("PACK_OK ",spec.size())
    quit()
