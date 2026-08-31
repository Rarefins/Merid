"""Iteration 21: place partially visible trapped victims inside the rubble.

Victim meshes are inherited MakeHuman assets. This pass moves the body,
clothing, neck, and fixed head as a unit into four camera-visible cavities and
adds cover slabs over the torso. Rescue personnel and all prior scene assets
remain untouched.
"""

from pathlib import Path
import math
import sys

import bpy

PROJECT = Path("/root/autodl-tmp/thermal_sim")
sys.path.insert(0, str(PROJECT))
import iteration_15_llvip_composition as base
from scene_lineage_guard_strict import validate_current_scene

INPUT = PROJECT / "output_iteration_20_foreground_fill" / "earthquake_rgb_iteration_20_foreground_fill.blend"
OUTDIR = PROJECT / "output_iteration_21_victim_visibility"
OUTPUT = OUTDIR / "earthquake_rgb_iteration_21_victim_visibility.png"
BLEND = OUTDIR / "earthquake_rgb_iteration_21_victim_visibility.blend"


def collection(name):
    value = bpy.data.collections.get(name)
    if value is None:
        value = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(value)
    return value


def set_transform(name, location, rotation, scale=None):
    obj = bpy.data.objects.get(name)
    if obj is None:
        raise RuntimeError("missing victim asset: " + name)
    obj.location = location
    obj.rotation_euler = rotation
    if scale is not None:
        obj.scale = scale
    obj.hide_render = False
    obj.hide_viewport = False
    return obj


def place_victim(index, base_location, yaw, target, raw, brick):
    x, y, z = base_location
    horizontal = (math.radians(78.0), math.radians(4.0), yaw)
    # The body is prone below the debris lip; clothing remains a separate mesh
    # so RGB/TIR instance masks can still identify the victim.
    set_transform("victim_{:02d}_body".format(index), (x, y, z), horizontal)
    set_transform("victim_{:02d}_clothing".format(index), (x, y, z + 0.02), horizontal)
    # Only the head and a short neck rise above the cover. Increase their scale
    # slightly because the UAV view sees these targets at small image size.
    head = set_transform("victim_{:02d}_head_fixed".format(index),
                         (x + 0.35, y - 0.42, z + 0.74),
                         (0.0, 0.0, yaw), (1.45, 1.45, 1.45))
    set_transform("victim_{:02d}_neck_fixed".format(index),
                  (x + 0.28, y - 0.30, z + 0.57),
                  (0.0, 0.0, yaw), (1.25, 1.25, 1.25))
    cover = base.irregular_slab("iter21_victim_{:02d}_torso_cover".format(index),
                                (x - 0.15, y + 0.10, z + 0.47),
                                1.65, 1.05, 0.40,
                                (math.radians(6.0), math.radians(-10.0), yaw + 0.12),
                                raw, brick, target)
    cover["target_victim_id"] = index
    cover["occlusion_target"] = "0.50-0.70"
    cover["visible_part"] = "head and neck only; torso/legs under slab"
    # A small foreground chunk breaks the silhouette and makes the head read as
    # trapped behind real debris rather than standing on top of the ground.
    chunk = base.add_box("iter21_victim_{:02d}_foreground_chunk".format(index),
                         (x - 0.55, y + 0.42, z + 0.60),
                         (0.65, 0.50, 0.46),
                         (0.15, -0.18, yaw - 0.2), brick, target, 0.07)
    chunk["occludes_victim"] = index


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
    print("LINEAGE_GUARD", validate_current_scene("iteration_21_victim_visibility"))
    target = collection("ITER21_VICTIM_VISIBILITY")
    concrete = base.material("m_concrete_worn", "worn_structural_concrete", "concrete")
    raw = base.material("m_concrete_broken", "fresh_broken_concrete", "raw") or concrete
    brick = base.material("m_dusty_brick", "dusty_red_brick", "brick") or raw
    # Four cavities span the rubble field and the new right-hand collapse. They
    # are all inside the camera frustum; each victim is deliberately prone.
    placements = (
        ((-7.0, -1.8, 0.28), math.radians(-15.0)),
        ((5.4, -1.6, 0.28), math.radians(22.0)),
        ((-2.7, -2.4, 0.30), math.radians(-35.0)),
        ((13.3, -2.6, 0.30), math.radians(32.0)),
    )
    for index, (location, yaw) in enumerate(placements):
        place_victim(index, location, yaw, target, raw, brick)
    configure(bpy.context.scene)
    scene = bpy.context.scene
    scene["iteration"] = "v2.1.0-iteration-21-victim-visibility"
    scene["victim_layout"] = "4 MakeHuman victims prone in camera-visible rubble cavities"
    scene["victim_occlusion_target"] = "50-70 percent torso/legs occluded; head/neck exposed"
    scene["rescue_personnel_preserved"] = True
    OUTDIR.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))
    bpy.ops.render.render(write_still=True)
    print("ITER21_RENDER", OUTPUT)
    print("ITER21_BLEND", BLEND)
    print("ITER21_OBJECTS", len(bpy.data.objects))


if __name__ == "__main__":
    main()
