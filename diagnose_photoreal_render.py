"""Render controlled variants of the full scene to isolate black output."""

from pathlib import Path
from types import SimpleNamespace
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_photoreal_scene as scene_builder


OUTPUT = Path("/root/autodl-tmp/thermal_sim/output_photoreal_diagnostics")
OUTPUT.mkdir(parents=True, exist_ok=True)

args = SimpleNamespace(
    output=str(OUTPUT / "normal.png"),
    resolution_x=256,
    resolution_y=154,
    samples=16,
    engine="CYCLES",
    save_blend=False,
)
scene = scene_builder.build_scene(args)
scene.cycles.use_adaptive_sampling = False
scene.cycles.use_denoising = False

camera = scene.camera
direction = (Vector((0.0, 1.5, 1.2)) - camera.location).normalized()
hit, location, normal, face_index, obj, matrix = scene.ray_cast(
    bpy.context.view_layer.depsgraph,
    camera.location,
    direction,
)
print(
    "CENTER_RAY hit={} object={} location={}".format(
        hit,
        obj.name if obj else None,
        tuple(round(value, 3) for value in location),
    )
)
print(
    "CAMERA location={} rotation={} clip=({}, {})".format(
        tuple(round(value, 3) for value in camera.location),
        tuple(round(value, 3) for value in camera.rotation_euler),
        camera.data.clip_start,
        camera.data.clip_end,
    )
)


def render(name):
    path = OUTPUT / "{}.png".format(name)
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    print("WROTE {}".format(path))


render("normal")

override = bpy.data.materials.new("diagnostic_white_emission")
override.use_nodes = True
nodes = override.node_tree.nodes
links = override.node_tree.links
nodes.clear()
emission = nodes.new("ShaderNodeEmission")
emission.inputs["Color"].default_value = (0.8, 0.8, 0.8, 1.0)
emission.inputs["Strength"].default_value = 1.0
output = nodes.new("ShaderNodeOutputMaterial")
links.new(emission.outputs["Emission"], output.inputs["Surface"])
bpy.context.view_layer.material_override = override
render("white_override")

bpy.context.view_layer.material_override = None
for obj in scene.objects:
    if obj.type not in {"CAMERA", "LIGHT"}:
        obj.hide_render = True
world_background = scene.world.node_tree.nodes.get("Background")
world_background.inputs["Color"].default_value = (0.8, 0.15, 0.05, 1.0)
world_background.inputs["Strength"].default_value = 1.0
render("world_only")
