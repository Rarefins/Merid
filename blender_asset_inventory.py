"""Report mesh counts, topology, and dimensions for downloaded FBX assets."""

from pathlib import Path
import sys

import bpy
from bpy_extras import node_shader_utils


def install_linear_colorspace_fallback():
    wrapper = node_shader_utils.ShaderImageTextureWrapper
    if getattr(wrapper, "_linear_fallback_installed", False):
        return
    original_init = wrapper.__init__

    def compatible_init(self, *args, **kwargs):
        args = list(args)
        if len(args) >= 6 and args[5] == "Non-Color":
            args[5] = "Linear"
        if kwargs.get("colorspace_name") == "Non-Color":
            kwargs["colorspace_name"] = "Linear"
        original_init(self, *args, **kwargs)

    wrapper.__init__ = compatible_init
    wrapper._linear_fallback_installed = True


def inspect(path):
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    bpy.ops.import_scene.fbx(filepath=str(path), use_custom_normals=True)
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    bpy.context.view_layer.update()
    print("ASSET {} meshes={}".format(path.name, len(meshes)))
    for index, obj in enumerate(meshes):
        print(
            "MESH {:02d} name={} vertices={} polygons={} dimensions={:.4f},{:.4f},{:.4f}".format(
                index,
                obj.name,
                len(obj.data.vertices),
                len(obj.data.polygons),
                obj.dimensions.x,
                obj.dimensions.y,
                obj.dimensions.z,
            )
        )


def main():
    install_linear_colorspace_fallback()
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    if not argv:
        raise SystemExit("provide one or more FBX paths after --")
    for value in argv:
        inspect(Path(value))


if __name__ == "__main__":
    main()
