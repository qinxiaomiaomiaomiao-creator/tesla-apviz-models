extends Spatial
# The four rims differ in width, diameter and handedness.
func _enter_tree():
    var mount=get_parent()
    var code=""
    while mount!=null and code=="":
        for label in ["LF","RF","LR","RR"]:
            if "_"+label+"_" in mount.name:
                code=label
                break
        mount=mount.get_parent()
    if code=="" or not has_node(NodePath(code)):
        code=get_child(0).name
    for child in get_children():
        child.visible=(child.name==code)
