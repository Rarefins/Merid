"""Iteration 19: dense right-hand collapse context on the accepted v2 scene.

This is an additive pass. It keeps the verified people, tree, and architectural
assets from iteration 18, then uses the existing scanned debris meshes and CC0
facade collection as visible foreground structure.
"""

from pathlib import Path
import math
import random
import sys

import bpy
from mathutils import Vector

PROJECT = Path("/root/autodl-tmp/thermal_sim")
sys.path.insert(0, str(PROJECT))
import iteration_15_llvip_composition as base
from scene_lineage_guard_strict import validate_current_scene

INPUT = PROJECT / "output_iteration_18_reframe_preview" / "earthquake_rgb_iteration_18_reframe_preview_v2.blend"
OUTDIR = PROJECT / "output_iteration_19_right_density"
OUTPUT = OUTDIR / "earthquake_rgb_iteration_19_right_density.png"
BLEND = OUTDIR / "earthquake_rgb_iteration_19_right_density.blend"
random.seed(1919)


def get_collection(name):
    value = bpy.data.collections.get(name)
    if value is None:
        value = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(value)
    return value


def duplicate_mesh(template, name, location, scale, rotation, target):
    obj = template.copy()
    obj.data = template.data
    obj.name = name
    obj.location = location
    obj.scale = scale
    obj.rotation_euler = rotation
    obj.hide_render = False
    obj.hide_viewport = False
    target.objects.link(obj)
    return obj


def add_scanned_rubble(target):
    templates = [
        o for o in bpy.data.objects
        if o.type == "MESH" and o.name.startswith(("scanned_debris_", "scanned_structural_chunk_"))
        and not o.name.startswith("iter19_")
    ]
    if not templates:
        raise RuntimeError("No inherited scanned debris prototypes found")
    # A compact pile is visible in the lower-right camera footprint. Larger
    # structural chunks create a sloping edge; small pieces fill the gaps.
    for index in range(92):
        template = templates[(index * 13) % len(templates)]
        x = random.uniform(9.0, 16.9)
        y = random.uniform(-7.8, 1.8)
        mound = 0.25 + 1.25 * max(0.0, 1.0 - abs(x - 13.0) / 5.0) * max(0.0, 1.0 - abs(y + 3.0) / 6.5)
        z = random.uniform(0.25, 0.7) + mound
        s = random.uniform(1.0, 2.25) if "structural" in template.name else random.uniform(0.75, 1.65)
        duplicate_mesh(
            template,
            "iter19_right_scanned_rubble_{:03d}".format(index),
            (x, y, z),
            (s * random.uniform(0.8, 1.35), s * random.uniform(0.75, 1.25), s * random.uniform(0.7, 1.2)),
            (random.uniform(-0.6, 0.6), random.uniform(-0.6, 0.6), random.uniform(-math.pi, math.pi)),
            target,
        )


def add_foreground_structure(target, concrete, raw, brick, metal, wood):
    # These overlap the rubble mound and read as a collapsed corner rather than
    # isolated boxes. Their centers are deliberately inside the camera frame.
    slabs = (
        ((10.2, -4.1, 1.18), (6.2, 3.0, 0.42), (0.18, -0.34, -0.25), raw),
        ((13.6, -1.3, 2.2), (6.4, 3.5, 0.48), (-0.30, 0.20, 0.16), concrete),
        ((15.4, 1.0, 3.45), (5.7, 2.8, 0.46), (0.28, 0.12, -0.22), brick),
        ((8.8, 1.0, 2.35), (4.8, 2.5, 0.38), (-0.24, -0.28, 0.34), concrete),
    )
    for index, (center, dims, rotation, material) in enumerate(slabs):
        base.irregular_slab("iter19_right_visible_slab_{:02d}".format(index), center,
                            dims[0], dims[1], dims[2], rotation, material, raw, target)
    walls = (
        ((15.8, -2.1, 2.0), (0.42, 4.6, 3.9), (0.12, -0.18, 0.2), brick),
        ((11.6, 2.0, 2.4), (3.9, 0.38, 4.6), (-0.18, 0.08, -0.18), concrete),
        ((16.8, 2.4, 1.7), (3.8, 0.42, 3.2), (0.24, -0.12, -0.35), raw),
    )
    for index, (center, dims, rotation, material) in enumerate(walls):
        base.add_box("iter19_right_broken_wall_{:02d}".format(index), center, dims,
                     rotation, material, target, 0.10)
    for index in range(20):
        x = random.uniform(9.0, 16.8)
        y = random.uniform(-6.0, 2.0)
        start = (x, y, random.uniform(0.8, 3.8))
        end = (x + random.uniform(-1.4, 1.4), y + random.uniform(-1.0, 1.0),
               start[2] + random.uniform(-0.8, 1.0))
        base.cylinder_between("iter19_right_exposed_rebar_{:02d}".format(index), start, end,
                              random.uniform(0.022, 0.045), metal, target, 10)
    for index, center in enumerate(((9.4, -5.6, 0.65), (14.2, -5.0, 0.9), (16.0, -3.8, 1.1))):
        base.add_box("iter19_right_broken_timber_{:02d}".format(index), center,
                     (3.2, 0.46, 0.42), (0.1, -0.2, random.uniform(-0.8, 0.8)), wood, target, 0.05)


def add_facade_instance(target):
    source = bpy.data.collections.get("iter15_source_modular_urban_apartments_facade")
    if source is None:
        return
    obj = bpy.data.objects.new("iter19_right_collapsed_facade_module", None)
    obj.instance_type = "COLLECTION"
    obj.instance_collection = source
    obj.location = (14.6, 2.4, 0.0)
    obj.rotation_euler = (math.radians(0.26), math.radians(-0.34), math.radians(-0.28))
    obj.scale = (0.56, 0.56, 0.56)
    target.objects.link(obj)


def move_tree_to_edge():
    tree = bpy.data.objects.get("iter18_right_jacaranda_high_detail")
    if tree:
        tree.location = (20.5, 7.8, 0.0)
        tree.scale = (1.12, 1.12, 1.12)


def configure(scene):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "GPU"
    scene.cycles.samples = 80
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.018
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    addon = bpy.context.preferences.addons.get("cycles")
    if addon:
        addon.preferences.compute_device_type = "OPTIX"
        addon.preferences.get_devices()
        for device in addon.preferences.devices:
            device.use = device.type != "CPU"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 800
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.filepath = str(OUTPUT)
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass


def main():
    bpy.ops.wm.open_mainfile(filepath=str(INPUT))
    print("LINEAGE_GUARD", validate_current_scene("iteration_19_right_density"))
    target = get_collection("ITER19_RIGHT_DENSITY")
    concrete = base.material("m_concrete_worn", "worn_structural_concrete", "concrete")
    raw = base.material("m_concrete_broken", "fresh_broken_concrete", "raw") or concrete
    brick = base.material("m_dusty_brick", "dusty_red_brick", "brick") or raw
    metal = base.material("m_rusted_steel", "rusted_rebar", "metal") or concrete
    wood = base.material("m_broken_wood", "splintered_dirty_wood", "wood") or raw
    move_tree_to_edge()
    add_scanned_rubble(target)
    add_foreground_structure(target, concrete, raw, brick, metal, wood)
    add_facade_instance(target)
    configure(bpy.context.scene)
    scene = bpy.context.scene
    scene["iteration"] = "v1.9.0-iteration-19-right-density"
    scene["right_context_change"] = "scanned rubble + overlapping collapsed facade, walls, slabs, rebar and timber"
    scene["right_context_target"] = "lower-right occupied by structural debris; tree moved to edge"
    OUTDIR.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))
    bpy.ops.render.render(write_still=True)
    print("ITER19_RENDER", OUTPUT)
    print("ITER19_BLEND", BLEND)
    print("ITER19_OBJECTS", len(bpy.data.objects))


if __name__ == "__main__":
    main()
