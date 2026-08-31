"""Reframe iteration 17 without discarding inherited assets.

The accepted iteration-10 mainline and iteration-17 additions are preserved.
Only the rejected procedural tree is hidden and replaced by a linked copy of
the existing high-detail Jacaranda asset.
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


INPUT = PROJECT / "output_iteration_17_llvip_preview" / "earthquake_rgb_iteration_17_cycles_preview.blend"
OUTDIR = PROJECT / "output_iteration_18_reframe_preview"
OUTPUT = OUTDIR / "earthquake_rgb_iteration_18_reframe_preview.png"
BLEND = OUTDIR / "earthquake_rgb_iteration_18_reframe_preview.blend"
random.seed(1818)


def collection(name):
    value = bpy.data.collections.get(name)
    if value is None:
        value = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(value)
    return value


def move_right_context_into_frame():
    moved = 0
    for obj in bpy.data.objects:
        name = obj.name.lower()
        if name.startswith(("iter17_right_", "iter17_tree_")):
            obj.location.x -= 3.8
            obj.location.y -= 4.8
            moved += 1
        # The local procedural tree is a rejected preview element. Preserve it
        # in the Blend for provenance but do not render it.
        if name.startswith("iter17_tree_"):
            obj.hide_render = True
            obj.hide_viewport = True
    return moved


def linked_high_detail_tree(target):
    source = bpy.data.objects.get("iter07_tree_09") or bpy.data.objects.get("iter07_tree_08")
    if source is None or source.type != "MESH":
        raise RuntimeError("High-detail inherited Jacaranda instance missing")
    tree = source.copy()
    tree.data = source.data
    tree.name = "iter18_right_jacaranda_high_detail"
    tree.location = (13.2, 5.0, 0.0)
    tree.rotation_euler[2] = math.radians(-22.0)
    tree.scale = tuple(value * 1.28 for value in source.scale)
    target.objects.link(tree)
    tree["source_asset"] = source.name
    tree["purpose"] = "right-frame scale and partial contextual occlusion"
    return tree


def add_connected_right_foreground(target, concrete, raw, brick, metal, wood):
    # Low damaged neighbouring bay spanning foreground to midground. Its pieces
    # overlap physically in projection and remove the empty lower-right plane.
    slabs = (
        ((8.8, -3.3, 0.72), 7.2, 3.4, 0.30, (0.12, -0.22, -0.32)),
        ((11.2, 0.0, 1.35), 8.4, 4.1, 0.34, (-0.18, 0.28, 0.18)),
        ((12.8, 3.5, 2.48), 6.7, 3.6, 0.32, (0.25, -0.16, -0.12)),
    )
    for index, (center, width, depth, thick, rotation) in enumerate(slabs):
        base.irregular_slab("iter18_right_connected_slab_{:02d}".format(index), center,
                            width, depth, thick, rotation,
                            concrete if index == 2 else raw, brick if index == 1 else raw, target)
    for index, (center, dims, rotation) in enumerate((
        ((14.8, 2.6, 2.3), (0.38, 0.44, 4.6), (0.08, 0.25, -0.05)),
        ((9.3, 3.3, 1.8), (0.36, 0.42, 3.6), (-0.12, -0.20, 0.08)),
        ((13.4, 5.2, 1.55), (5.4, 0.30, 2.9), (0.18, -0.08, 0.03)),
    )):
        base.add_box("iter18_right_structural_remnant_{:02d}".format(index), center, dims,
                     rotation, brick if index == 2 else concrete, target, 0.06)
    for index in range(112):
        x = random.uniform(5.6, 17.8)
        y = random.uniform(-7.8, 6.8)
        # Continuous mound height peaks below the overlapping slabs and falls
        # toward both frame edges.
        mound = max(0.0, 1.35 - abs(y + 0.5) * 0.10 - abs(x - 11.5) * 0.055)
        z = random.uniform(0.16, 0.58) + mound
        base.add_box(
            "iter18_right_foreground_debris_{:03d}".format(index),
            (x, y, z),
            (random.uniform(0.18, 1.36), random.uniform(0.14, 0.92), random.uniform(0.08, 0.44)),
            (random.uniform(-0.9, 0.9), random.uniform(-0.9, 0.9), random.uniform(-math.pi, math.pi)),
            brick if index % 9 == 0 else raw if index % 3 else concrete,
            target,
            0.025,
        )
    for index in range(16):
        x = random.uniform(7.0, 15.8)
        y = random.uniform(-3.5, 4.8)
        start = (x, y, random.uniform(0.65, 2.4))
        end = (x + random.uniform(-1.1, 1.2), y + random.uniform(-0.8, 0.8),
               start[2] + random.uniform(-0.5, 1.0))
        base.cylinder_between("iter18_right_rebar_{:02d}".format(index), start, end,
                              random.uniform(0.018, 0.032), metal, target, 9)
    for index, (center, dims, rotation) in enumerate((
        ((8.0, -5.5, 0.52), (3.4, 0.48, 0.40), (0.18, -0.08, 0.44)),
        ((13.3, -2.8, 0.82), (2.8, 0.52, 0.42), (-0.12, 0.18, -0.55)),
    )):
        base.add_box("iter18_broken_timber_{:02d}".format(index), center, dims,
                     rotation, wood, target, 0.035)


def reinforce_victim_occlusion(target, raw, brick):
    # Use the actual MakeHuman bases. Slabs cover torso/legs while the fixed
    # heads lie beyond one irregular edge. Pixel visibility is measured later.
    specs = (
        ((-8.70, -0.95, 0.66), (2.35, 1.18, 0.48), (0.10, -0.14, 0.18)),
        ((7.05, -0.08, 0.65), (2.45, 1.22, 0.50), (-0.10, 0.16, -0.32)),
        ((-13.80, -6.05, 0.62), (2.55, 1.30, 0.50), (0.14, -0.18, -0.36)),
        ((12.60, -7.15, 0.64), (2.55, 1.28, 0.52), (-0.13, 0.19, 0.52)),
    )
    for index, (center, dims, rotation) in enumerate(specs):
        obj = base.irregular_slab("iter18_victim_cover_{:02d}".format(index), center,
                                  dims[0], dims[1], dims[2], rotation, raw, brick, target)
        obj["target_victim_id"] = index
        obj["desired_occlusion_min"] = 0.50
        obj["desired_occlusion_max"] = 0.70


def reframe_camera_and_sun(scene):
    camera = scene.camera
    camera.location = (25.0, -29.0, 25.5)
    target = Vector((0.8, 4.8, 2.5))
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera.data.lens = 58.0
    camera.data.sensor_width = 36.0
    camera.data.dof.use_dof = False
    sun = bpy.data.objects.get("hazy_sun")
    if sun and sun.type == "LIGHT":
        sun.rotation_euler = tuple(math.radians(value) for value in (32.0, -24.0, -38.0))
        sun.data.energy = 2.8
        sun.data.angle = math.radians(4.0)
        sun.data.use_shadow = True
        scene["sun_direction"] = "upper-left/front; rotation_deg=(32,-24,-38)"
        scene["sun_energy"] = 2.8
        scene["sun_angle_deg"] = 4.0


def configure_preview(scene):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "GPU"
    scene.cycles.samples = 64
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    addon = bpy.context.preferences.addons.get("cycles")
    if addon:
        for backend in ("OPTIX", "CUDA"):
            try:
                addon.preferences.compute_device_type = backend
                addon.preferences.get_devices()
                for device in addon.preferences.devices:
                    device.use = device.type != "CPU"
                print("CYCLES_BACKEND", backend, [(d.name, d.type, d.use) for d in addon.preferences.devices])
                break
            except Exception as exc:
                print("CYCLES_BACKEND_SKIP", backend, exc)
    scene.render.resolution_x = 1152
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 7
    scene.render.filepath = str(OUTPUT)
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass


def main():
    bpy.ops.wm.open_mainfile(filepath=str(INPUT))
    print("LINEAGE_GUARD", validate_current_scene("iteration_18_reframe_mainline"))
    if len([obj for obj in bpy.data.objects if obj.name.startswith("iter15_")]) < 10:
        raise RuntimeError("Inherited architectural assets were lost")
    target = collection("ITER18_REFRAME_AND_OCCLUSION")
    concrete = base.material("m_concrete_worn", "worn_structural_concrete", "concrete")
    raw = base.material("m_concrete_broken", "fresh_broken_concrete", "raw") or concrete
    brick = base.material("m_dusty_brick", "dusty_red_brick", "brick") or raw
    metal = base.material("m_rusted_steel", "rusted_rebar", "metal") or concrete
    wood = base.material("m_broken_wood", "splintered_dirty_wood", "wood") or raw
    moved = move_right_context_into_frame()
    tree = linked_high_detail_tree(target)
    add_connected_right_foreground(target, concrete, raw, brick, metal, wood)
    reinforce_victim_occlusion(target, raw, brick)
    scene = bpy.context.scene
    reframe_camera_and_sun(scene)
    configure_preview(scene)
    scene["iteration"] = "v1.8.0-iteration-18-reframe-preview"
    scene["inherited_object_count_before_additions"] = 4132
    scene["moved_iteration17_objects"] = moved
    scene["replacement_tree"] = tree.name
    OUTDIR.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))
    bpy.ops.render.render(write_still=True)
    print("ITER18_RENDER", OUTPUT)
    print("ITER18_BLEND", BLEND)
    print("ITER18_OBJECTS", len(bpy.data.objects))


if __name__ == "__main__":
    main()
