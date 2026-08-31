"""Iteration 20: close the remaining lower-right ground gap.

The pass is additive on iteration 19. Existing scanned chunks are instanced at
camera-visible foreground coordinates and connected with inclined slabs.
"""

from pathlib import Path
import math
import random
import sys

import bpy

PROJECT = Path("/root/autodl-tmp/thermal_sim")
sys.path.insert(0, str(PROJECT))
import iteration_15_llvip_composition as base
from scene_lineage_guard_strict import validate_current_scene

INPUT = PROJECT / "output_iteration_19_right_density" / "earthquake_rgb_iteration_19_right_density.blend"
OUTDIR = PROJECT / "output_iteration_20_foreground_fill"
OUTPUT = OUTDIR / "earthquake_rgb_iteration_20_foreground_fill.png"
BLEND = OUTDIR / "earthquake_rgb_iteration_20_foreground_fill.blend"
random.seed(2020)


def collection(name):
    value = bpy.data.collections.get(name)
    if value is None:
        value = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(value)
    return value


def duplicate(template, name, location, scale, rotation, target):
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


def fill_with_scanned_chunks(target):
    templates = [o for o in bpy.data.objects if o.type == "MESH" and
                 o.name.startswith(("scanned_debris_", "scanned_structural_chunk_"))]
    if not templates:
        raise RuntimeError("inherited scanned chunk templates missing")
    # Camera-visible foreground band: y=-4..0 maps to the lower-right image
    # region for the fixed aerial camera. The overlapping mound hides the bare
    # plane while preserving clear object boundaries for detection labels.
    for index in range(118):
        template = templates[(index * 17 + 5) % len(templates)]
        x = random.uniform(7.4, 16.2)
        y = random.uniform(-4.6, 0.5)
        z = random.uniform(0.30, 1.05) + max(0.0, 1.2 - abs(x - 12.0) * 0.12)
        s = random.uniform(0.9, 1.9) if "structural" in template.name else random.uniform(0.65, 1.45)
        duplicate(template, "iter20_foreground_scanned_chunk_{:03d}".format(index),
                  (x, y, z),
                  (s * random.uniform(0.8, 1.4), s * random.uniform(0.75, 1.3), s * random.uniform(0.7, 1.25)),
                  (random.uniform(-0.55, 0.55), random.uniform(-0.55, 0.55), random.uniform(-math.pi, math.pi)),
                  target)


def add_continuous_collapse(target, concrete, raw, brick, metal):
    slabs = (
        ((8.8, -3.6, 1.45), (7.6, 2.5, 0.40), (0.20, -0.38, -0.34), raw),
        ((12.0, -2.2, 1.15), (8.4, 2.8, 0.45), (-0.18, 0.25, 0.12), concrete),
        ((15.0, -2.9, 1.9), (6.8, 2.3, 0.38), (0.32, -0.18, -0.22), brick),
    )
    for index, (center, dims, rot, mat) in enumerate(slabs):
        base.irregular_slab("iter20_foreground_collapse_slab_{:02d}".format(index), center,
                            dims[0], dims[1], dims[2], rot, mat, raw, target)
    for index in range(14):
        x = random.uniform(8.0, 16.3)
        y = random.uniform(-4.5, 0.0)
        start = (x, y, random.uniform(0.8, 2.5))
        end = (x + random.uniform(-1.3, 1.3), y + random.uniform(-0.8, 0.8),
               start[2] + random.uniform(-0.6, 0.8))
        base.cylinder_between("iter20_foreground_rebar_{:02d}".format(index), start, end,
                              random.uniform(0.02, 0.04), metal, target, 10)


def configure(scene):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "GPU"
    scene.cycles.samples = 96
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.015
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
    print("LINEAGE_GUARD", validate_current_scene("iteration_20_foreground_fill"))
    target = collection("ITER20_FOREGROUND_FILL")
    concrete = base.material("m_concrete_worn", "worn_structural_concrete", "concrete")
    raw = base.material("m_concrete_broken", "fresh_broken_concrete", "raw") or concrete
    brick = base.material("m_dusty_brick", "dusty_red_brick", "brick") or raw
    metal = base.material("m_rusted_steel", "rusted_rebar", "metal") or concrete
    fill_with_scanned_chunks(target)
    add_continuous_collapse(target, concrete, raw, brick, metal)
    configure(bpy.context.scene)
    scene = bpy.context.scene
    scene["iteration"] = "v2.0.0-iteration-20-foreground-fill"
    scene["foreground_fill_change"] = "118 scanned structural chunks + 3 overlapping slabs + 14 exposed rebars"
    scene["foreground_fill_target"] = "continuous lower-right collapse band"
    OUTDIR.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))
    bpy.ops.render.render(write_still=True)
    print("ITER20_RENDER", OUTPUT)
    print("ITER20_BLEND", BLEND)
    print("ITER20_OBJECTS", len(bpy.data.objects))


if __name__ == "__main__":
    main()
