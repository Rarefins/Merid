"""Minimal Blender-only Eevee render probe.

Run this file with Blender, not the system Python test runner:

    blender -b --python blender_eevee_probe.py
"""

import bpy


bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)

bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 2))
material = bpy.data.materials.new(name="test")
material.use_nodes = True
nodes = material.node_tree.nodes
nodes.clear()
emission = nodes.new(type="ShaderNodeEmission")
emission.inputs["Strength"].default_value = 10.0
emission.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
output = nodes.new(type="ShaderNodeOutputMaterial")
material.node_tree.links.new(emission.outputs["Emission"], output.inputs["Surface"])
bpy.context.object.data.materials.append(material)

bpy.ops.object.camera_add(location=(0, -8, 5))
camera = bpy.context.object
camera.rotation_euler = (1.0, 0, 0)
bpy.context.scene.camera = camera

bpy.data.worlds["World"].use_nodes = True
bpy.data.worlds["World"].node_tree.nodes["Background"].inputs["Strength"].default_value = 0.0

scene = bpy.context.scene
scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x = 256
scene.render.resolution_y = 256
scene.render.filepath = "/root/autodl-tmp/thermal_sim/output/test_eevee.png"
scene.render.image_settings.color_mode = "BW"
bpy.ops.render.render(write_still=True)
print("DONE")
