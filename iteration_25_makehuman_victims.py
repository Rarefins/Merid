"""Iteration 25: expose the real MakeHuman victim mesh, not proxy spheres."""

from pathlib import Path
import math
import random
import sys

import bpy
from mathutils import Euler, Vector

PROJECT = Path("/root/autodl-tmp/thermal_sim")
sys.path.insert(0, str(PROJECT))
import iteration_15_llvip_composition as base
from scene_lineage_guard_strict import validate_current_scene

INPUT = PROJECT / "output_iteration_24_victim_reveal" / "earthquake_rgb_iteration_24_victim_reveal.blend"
OUTDIR = PROJECT / "output_iteration_25_makehuman_victims"
OUTPUT = OUTDIR / "earthquake_rgb_iteration_25_makehuman_victims.png"
BLEND = OUTDIR / "earthquake_rgb_iteration_25_makehuman_victims.blend"
random.seed(2525)


def collection(name):
    value = bpy.data.collections.get(name)
    if value is None:
        value = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(value)
    return value


def place_real_victim(index, head_target, yaw, target, raw, brick):
    rotation = Euler((math.pi / 2.0, 0.0, yaw), "XYZ")
    base_location = Vector(head_target) - rotation.to_matrix() @ Vector((0.0, 0.0, 1.62))
    body = bpy.data.objects.get("victim_{:02d}_body".format(index))
    clothing = bpy.data.objects.get("victim_{:02d}_clothing".format(index))
    if body is None or clothing is None:
        raise RuntimeError("MakeHuman victim body/clothing missing for {}".format(index))
    for obj in (body, clothing):
        obj.location = base_location
        obj.rotation_euler = rotation
        obj.hide_render = False
        obj.hide_viewport = False
        obj["victim_id"] = index
        obj["occlusion_target"] = "0.50-0.70"
    # The body mesh already contains its real head. Proxy head/neck primitives
    # are hidden to avoid floating spheres and duplicated anatomy.
    for suffix in ("head_fixed", "neck_fixed"):
        proxy = bpy.data.objects.get("victim_{:02d}_{}".format(index, suffix))
        if proxy:
            proxy.hide_render = True
            proxy.hide_viewport = True
    head = Vector(head_target)
    backward = Vector((math.sin(yaw), math.cos(yaw), 0.0))
    # One slab begins behind the shoulders and covers about two thirds of the
    # prone body length. The head and upper shoulder remain on the camera side.
    cover_center = head + backward * 0.88 + Vector((0.0, 0.0, 0.43))
    cover = base.irregular_slab(
        "iter25_victim_{:02d}_body_cover".format(index),
        cover_center,
        1.45, 1.25, 0.36,
        (math.radians(6.0), math.radians(-9.0), yaw + 0.08),
        raw, brick, target,
    )
    cover["victim_id"] = index
    cover["occlusion_target"] = "0.50-0.70"
    # Smaller chunks close gaps near the feet and slab edge without covering
    # the real MakeHuman head.
    for part, along in enumerate((0.48, 1.30, 1.55)):
        side = -0.52 if part % 2 == 0 else 0.50
        center = head + backward * along + Vector((math.cos(yaw) * side, -math.sin(yaw) * side, 0.45))
        base.add_box(
            "iter25_victim_{:02d}_edge_chunk_{:02d}".format(index, part),
            center,
            (0.62, 0.48, 0.42),
            (random.uniform(-0.25, 0.25), random.uniform(-0.25, 0.25), yaw + random.uniform(-0.5, 0.5)),
            brick if part == 1 else raw, target, 0.06,
        )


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
    print("LINEAGE_GUARD", validate_current_scene("iteration_25_makehuman_victims"))
    target = collection("ITER25_MAKEHUMAN_VICTIMS")
    raw = base.material("m_concrete_broken", "fresh_broken_concrete", "raw")
    concrete = base.material("m_concrete_worn", "worn_structural_concrete", "concrete")
    raw = raw or concrete
    brick = base.material("m_dusty_brick", "dusty_red_brick", "brick") or raw
    # Remove only the rejected rectangular clothing proxies from iteration 24.
    for obj in list(bpy.data.objects):
        if obj.name.startswith("iter24_victim_") and obj.name.endswith("_clothing_edge"):
            bpy.data.objects.remove(obj, do_unlink=True)
    victims = (
        ((-6.0, 2.2, 0.66), math.radians(-16.0)),
        ((4.4, 1.4, 0.68), math.radians(18.0)),
        ((-1.6, 6.3, 0.70), math.radians(-30.0)),
        ((10.8, 4.0, 0.72), math.radians(26.0)),
    )
    for index, (head_target, yaw) in enumerate(victims):
        place_real_victim(index, head_target, yaw, target, raw, brick)
    scene = bpy.context.scene
    configure(scene)
    scene["iteration"] = "v2.5.0-iteration-25-makehuman-victims"
    scene["victim_visibility_change"] = "real MakeHuman body/clothing mesh exposed at rubble lip; proxy spheres hidden"
    scene["victim_occlusion_target"] = "50-70 percent under slab and edge chunks"
    scene["rescue_personnel_preserved"] = True
    OUTDIR.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))
    bpy.ops.render.render(write_still=True)
    print("ITER25_RENDER", OUTPUT)
    print("ITER25_BLEND", BLEND)
    print("ITER25_OBJECTS", len(bpy.data.objects))


if __name__ == "__main__":
    main()
