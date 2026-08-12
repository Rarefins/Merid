"""Minimal Cycles CUDA probe for the remote Blender installation."""

import os
from pathlib import Path

import bpy
from mathutils import Vector


OUTPUT = Path("/root/autodl-tmp/thermal_sim/output/cycles_probe")
OUTPUT.mkdir(parents=True, exist_ok=True)

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)

bpy.ops.mesh.primitive_plane_add(size=20, location=(0.0, 0.0, 0.0))
ground = bpy.context.object
bpy.ops.mesh.primitive_cube_add(size=2, location=(0.0, 0.0, 1.0))
cube = bpy.context.object

material = bpy.data.materials.new("probe_gray")
material.diffuse_color = (0.35, 0.20, 0.08, 1.0)
material.use_nodes = True
material.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (
    0.35,
    0.20,
    0.08,
    1.0,
)
ground.data.materials.append(material)
cube.data.materials.append(material)

bpy.ops.object.light_add(type="AREA", location=(-3.0, -4.0, 7.0))
light = bpy.context.object
light.data.energy = 900.0
light.data.size = 5.0

bpy.ops.object.camera_add(location=(6.0, -8.0, 6.0))
camera = bpy.context.object
camera.rotation_euler = (Vector((0.0, 0.0, 1.0)) - camera.location).to_track_quat("-Z", "Y").to_euler()
bpy.context.scene.camera = camera

world = bpy.context.scene.world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.25, 0.32, 0.42, 1.0)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.5

scene = bpy.context.scene
scene.render.engine = "CYCLES"
preferences = bpy.context.preferences.addons["cycles"].preferences
preferences.compute_device_type = "CUDA"
preferences.get_devices()
for device in preferences.devices:
    device.use = device.type == "CUDA"
print("OCIO={}".format(os.environ.get("OCIO")))
print("DEVICES={}".format([(device.name, device.type, device.use) for device in preferences.devices]))
print("VIEW={}".format(scene.view_settings.view_transform))
scene.cycles.device = "GPU"
scene.cycles.samples = 16
scene.cycles.use_denoising = False
scene.render.resolution_x = 128
scene.render.resolution_y = 128
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGB"
scene.render.image_settings.color_depth = "8"
scene.render.filepath = str(OUTPUT / "probe.png")
bpy.ops.render.render(write_still=True)

scene.render.image_settings.file_format = "OPEN_EXR"
scene.render.image_settings.color_mode = "RGB"
scene.render.image_settings.color_depth = "32"
scene.render.filepath = str(OUTPUT / "probe.exr")
bpy.data.images["Render Result"].save_render(filepath=scene.render.filepath, scene=scene)
print("WROTE {}".format(OUTPUT))
