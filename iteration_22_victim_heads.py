"""Iteration 22: make the four buried victims visibly detectable.

Only the fixed MakeHuman head/neck transforms and a small shoulder reveal are
adjusted. Bodies and clothing stay prone under slabs; rescue personnel and
previous rubble remain unchanged.
"""

from pathlib import Path
import math
import sys

import bpy

PROJECT = Path("/root/autodl-tmp/thermal_sim")
sys.path.insert(0, str(PROJECT))
import iteration_15_llvip_composition as base
from scene_lineage_guard_strict import validate_current_scene

INPUT = PROJECT / "output_iteration_21_victim_visibility" / "earthquake_rgb_iteration_21_victim_visibility.blend"
OUTDIR = PROJECT / "output_iteration_22_victim_heads"
OUTPUT = OUTDIR / "earthquake_rgb_iteration_22_victim_heads.png"
BLEND = OUTDIR / "earthquake_rgb_iteration_22_victim_heads.blend"


def collection(name):
    value = bpy.data.collections.get(name)
    if value is None:
        value = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(value)
    return value


def put(name, location, scale):
    obj = bpy.data.objects.get(name)
    if obj is None:
        raise RuntimeError("missing victim object " + name)
    obj.location = location
    obj.scale = scale
    obj.hide_render = False
    obj.hide_viewport = False
    return obj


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
    print("LINEAGE_GUARD", validate_current_scene("iteration_22_victim_heads"))
    target = collection("ITER22_VICTIM_HEADS")
    skin = base.material("iter08_skin_pbr", "skin")
    cloth = base.material("iter08_victim_dusty_clothes", "victim_dusty_clothes", "clothes")
    # Camera-visible positions, ordered left-to-right. Negative y is toward the
    # camera, so each head is in front of the cover lip but still beside debris.
    heads = (
        ((-6.55, -3.15, 1.48), 1.95),
        ((5.85, -3.05, 1.62), 2.05),
        ((-2.20, -3.55, 1.58), 1.90),
        ((13.55, -1.95, 1.92), 2.10),
    )
    for index, (location, size) in enumerate(heads):
        head = put("victim_{:02d}_head_fixed".format(index), location, (size, size, size))
        head["visible_fraction_target"] = "0.30-0.50"
        head["victim_id"] = index
        neck = put("victim_{:02d}_neck_fixed".format(index),
                   (location[0] - 0.05, location[1] + 0.10, location[2] - 0.22),
                   (size * 0.86, size * 0.86, size * 0.86))
        neck["victim_id"] = index
        # A shoulder strip remains below the head and behind the cover slab;
        # it gives RGB detectors a second body cue without exposing the torso.
        body = bpy.data.objects.get("victim_{:02d}_body".format(index))
        if body is not None:
            shoulder = body.copy()
            shoulder.data = body.data
            shoulder.name = "iter22_victim_{:02d}_exposed_shoulder".format(index)
            shoulder.location = (location[0] - 0.32, location[1] + 0.22, location[2] - 0.40)
            shoulder.scale = (0.20, 0.20, 0.20)
            shoulder.rotation_euler = (math.radians(78.0), 0.0, body.rotation_euler[2])
            shoulder.hide_render = False
            shoulder.hide_viewport = False
            target.objects.link(shoulder)
            shoulder["victim_id"] = index
            shoulder["visible_fraction_target"] = "0.30-0.50"
    scene = bpy.context.scene
    configure(scene)
    scene["iteration"] = "v2.2.0-iteration-22-victim-heads"
    scene["victim_visibility_change"] = "four fixed MakeHuman heads moved inside camera frustum and scaled for UAV detectability"
    scene["victim_occlusion_target"] = "torso and legs remain covered; 30-50 percent head/shoulder visible"
    scene["rescue_personnel_preserved"] = True
    OUTDIR.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))
    bpy.ops.render.render(write_still=True)
    print("ITER22_RENDER", OUTPUT)
    print("ITER22_BLEND", BLEND)
    print("ITER22_OBJECTS", len(bpy.data.objects))


if __name__ == "__main__":
    main()
