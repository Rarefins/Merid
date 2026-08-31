"""Iteration 24: reveal small, physically placed victim cues at rubble lips."""

from pathlib import Path
import math
import sys

import bpy

PROJECT = Path("/root/autodl-tmp/thermal_sim")
sys.path.insert(0, str(PROJECT))
import iteration_15_llvip_composition as base
from scene_lineage_guard_strict import validate_current_scene

INPUT = PROJECT / "output_iteration_23_victim_cleanup" / "earthquake_rgb_iteration_23_victim_cleanup.blend"
OUTDIR = PROJECT / "output_iteration_24_victim_reveal"
OUTPUT = OUTDIR / "earthquake_rgb_iteration_24_victim_reveal.png"
BLEND = OUTDIR / "earthquake_rgb_iteration_24_victim_reveal.blend"


def collection(name):
    value = bpy.data.collections.get(name)
    if value is None:
        value = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(value)
    return value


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
    print("LINEAGE_GUARD", validate_current_scene("iteration_24_victim_reveal"))
    target = collection("ITER24_VICTIM_REVEAL")
    skin = base.material("iter08_skin_pbr", "skin")
    clothes = base.material("iter08_victim_dusty_clothes", "victim_dusty_clothes", "clothes")
    for index, (location, size, yaw) in enumerate((
        ((-5.0, -4.0, 1.82), 2.25, -0.15),
        ((5.15, -3.8, 2.12), 2.30, 0.28),
        ((-1.75, -4.2, 1.92), 2.15, -0.35),
        ((13.0, -2.05, 2.72), 2.35, 0.32),
    )):
        head = bpy.data.objects.get("victim_{:02d}_head_fixed".format(index))
        neck = bpy.data.objects.get("victim_{:02d}_neck_fixed".format(index))
        if head is None or neck is None:
            raise RuntimeError("victim head assets incomplete")
        head.location = location
        head.scale = (size, size, size)
        neck.location = (location[0] - 0.04, location[1] + 0.11, location[2] - 0.25)
        neck.scale = (size * 0.84, size * 0.84, size * 0.84)
        head["victim_id"] = index
        head["visible_fraction_target"] = "0.30-0.50"
        # A short clothing patch sits behind each head, connecting it to the
        # buried body without reintroducing the rejected full-body proxy.
        patch = base.add_box("iter24_victim_{:02d}_clothing_edge".format(index),
                             (location[0] - 0.32, location[1] + 0.22, location[2] - 0.42),
                             (0.62, 0.32, 0.22),
                             (0.16, -0.12, yaw), clothes, target, 0.04)
        patch["victim_id"] = index
        patch["visible_fraction_target"] = "0.30-0.50"
    scene = bpy.context.scene
    configure(scene)
    scene["iteration"] = "v2.4.0-iteration-24-victim-reveal"
    scene["victim_visibility_change"] = "heads moved to camera-side rubble lips; clothing edge only; no full-body proxy"
    scene["victim_occlusion_target"] = "torso/legs buried; head and small clothing edge visible"
    scene["rescue_personnel_preserved"] = True
    OUTDIR.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))
    bpy.ops.render.render(write_still=True)
    print("ITER24_RENDER", OUTPUT)
    print("ITER24_BLEND", BLEND)
    print("ITER24_OBJECTS", len(bpy.data.objects))


if __name__ == "__main__":
    main()
