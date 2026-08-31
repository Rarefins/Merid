"""Iteration 23: remove the rejected shoulder proxy and keep clean victim cues."""

from pathlib import Path
import sys

import bpy

PROJECT = Path("/root/autodl-tmp/thermal_sim")
sys.path.insert(0, str(PROJECT))
import iteration_15_llvip_composition as base
from scene_lineage_guard_strict import validate_current_scene

INPUT = PROJECT / "output_iteration_22_victim_heads" / "earthquake_rgb_iteration_22_victim_heads.blend"
OUTDIR = PROJECT / "output_iteration_23_victim_cleanup"
OUTPUT = OUTDIR / "earthquake_rgb_iteration_23_victim_cleanup.png"
BLEND = OUTDIR / "earthquake_rgb_iteration_23_victim_cleanup.blend"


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
    print("LINEAGE_GUARD", validate_current_scene("iteration_23_victim_cleanup"))
    target = bpy.data.collections.get("ITER23_VICTIM_CLEANUP")
    if target is None:
        target = bpy.data.collections.new("ITER23_VICTIM_CLEANUP")
        bpy.context.scene.collection.children.link(target)
    # The shoulder proxy duplicated a full body and produced the rejected nude
    # silhouette. Delete only those four generated objects.
    removed = 0
    for obj in list(bpy.data.objects):
        if obj.name.startswith("iter22_victim_") and obj.name.endswith("_exposed_shoulder"):
            bpy.data.objects.remove(obj, do_unlink=True)
            removed += 1
    # Keep the actual fixed MakeHuman head/neck meshes, with positions chosen to
    # sit just above a slab edge. The fourth head is raised from the old bottom
    # boundary into the right-hand facade opening.
    heads = (
        ((-6.55, -3.15, 1.48), 1.95),
        ((5.85, -3.05, 1.62), 2.05),
        ((-2.20, -3.55, 1.58), 1.90),
        ((13.55, -1.65, 2.28), 2.10),
    )
    for index, (location, scale) in enumerate(heads):
        head = bpy.data.objects.get("victim_{:02d}_head_fixed".format(index))
        neck = bpy.data.objects.get("victim_{:02d}_neck_fixed".format(index))
        if head is None or neck is None:
            raise RuntimeError("victim head/neck missing for {}".format(index))
        head.location = location
        head.scale = (scale, scale, scale)
        neck.location = (location[0] - 0.05, location[1] + 0.10, location[2] - 0.22)
        neck.scale = (scale * 0.86, scale * 0.86, scale * 0.86)
        head["victim_id"] = index
        head["visible_fraction_target"] = "0.30-0.50"
        neck["victim_id"] = index
    scene = bpy.context.scene
    configure(scene)
    scene["iteration"] = "v2.3.0-iteration-23-victim-cleanup"
    scene["removed_rejected_shoulder_proxies"] = removed
    scene["victim_visibility_change"] = "actual MakeHuman heads/neck only; no full-body proxy; fourth head moved inside facade opening"
    scene["victim_occlusion_target"] = "torso/legs covered, 30-50 percent head/neck cue visible"
    scene["rescue_personnel_preserved"] = True
    OUTDIR.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))
    bpy.ops.render.render(write_still=True)
    print("ITER23_RENDER", OUTPUT)
    print("ITER23_BLEND", BLEND)
    print("ITER23_REMOVED", removed)
    print("ITER23_OBJECTS", len(bpy.data.objects))


if __name__ == "__main__":
    main()
