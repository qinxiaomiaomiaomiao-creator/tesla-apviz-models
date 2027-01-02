extends SceneTree
# Run with a Godot 3.x editor supporting S3TC compression in a scratch project.
func _init():
    var names = ["Studio", "Studio1", "Studio2", "Studio3", "Studio4", "Contact", "Twill"]
    if File.new().file_exists("res://AOMetalRough.png"):
        names.append("AOMetalRough")
    for name in names:
        var im = Image.new()
        if im.load("res://" + name + ".png") != OK or im.generate_mipmaps() != OK:
            printerr("Input failed: ", name)
            quit(1)
            return
        if im.compress(Image.COMPRESS_S3TC, Image.COMPRESS_SOURCE_GENERIC, 1.0) != OK:
            printerr("Missing S3TC encoder")
            quit(1)
            return
        var expected = Image.FORMAT_DXT5 if name in ["Contact","AOMetalRough"] else Image.FORMAT_DXT1
        if im.get_format() != expected or not im.has_mipmaps():
            printerr("Unexpected compressed format: ", name, " ", im.get_format())
            quit(1)
            return
        var file = File.new()
        if file.open("res://" + name + ".stex", File.WRITE) != OK:
            quit(1)
            return
        file.store_buffer("GDST".to_ascii())
        file.store_32(im.get_width())
        file.store_32(im.get_height())
        file.store_32(7 if name == "Twill" else 5) # mip + filter, repeat only for carbon
        file.store_32((1 << 23) | expected)
        file.store_buffer(im.get_data())
        file.close()
        print(name, " ", im.get_width(), "x", im.get_height(), " ", im.get_data().size())
    print("ENCODE_OK")
    quit()
