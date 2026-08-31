"""Iteration 26: reduce victim covers to a measurable partial occlusion."""

from pathlib import Path
import math
import sys

import bpy
from mathutils import Euler, Vector

PROJECT = Path('/root/autodl-tmp/thermal_sim')
sys.path.insert(0, str(PROJECT))
import iteration_15_llvip_composition as base
from scene_lineage_guard_strict import validate_current_scene

INPUT = PROJECT / 'output_iteration_25_makehuman_victims' / 'earthquake_rgb_iteration_25_makehuman_victims.blend'
OUTDIR = PROJECT / 'output_iteration_26_controlled_occlusion'
OUTPUT = OUTDIR / 'earthquake_rgb_iteration_26_controlled_occlusion.png'
BLEND = OUTDIR / 'earthquake_rgb_iteration_26_controlled_occlusion.blend'


def collection(name):
    value = bpy.data.collections.get(name)
    if value is None:
        value = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(value)
    return value


def configure(scene):
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'GPU'
    scene.cycles.samples = 96
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.015
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    addon = bpy.context.preferences.addons.get('cycles')
    if addon:
        addon.preferences.compute_device_type = 'OPTIX'
        addon.preferences.get_devices()
        for device in addon.preferences.devices:
            device.use = device.type != 'CPU'
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 800
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.color_depth = '8'
    scene.render.filepath = str(OUTPUT)
    try:
        scene.view_settings.look = 'AgX - Medium High Contrast'
    except Exception:
        pass


def main():
    bpy.ops.wm.open_mainfile(filepath=str(INPUT))
    print('LINEAGE_GUARD', validate_current_scene('iteration_26_controlled_occlusion'))
    target = collection('ITER26_CONTROLLED_OCCLUSION')
    raw = base.material('m_concrete_broken', 'fresh_broken_concrete', 'raw')
    concrete = base.material('m_concrete_worn', 'worn_structural_concrete', 'concrete')
    raw = raw or concrete
    brick = base.material('m_dusty_brick', 'dusty_red_brick', 'brick') or raw
    # Reject the iteration-25 covers: their projected depth hid every victim.
    for obj in bpy.data.objects:
        if obj.name.startswith('iter25_victim_'):
            obj.hide_render = True
            obj.hide_viewport = True
    victims = (
        ((-6.0, 2.2, 0.66), math.radians(-16.0)),
        ((4.4, 1.4, 0.68), math.radians(18.0)),
        ((-1.6, 6.3, 0.70), math.radians(-30.0)),
        ((10.8, 4.0, 0.72), math.radians(26.0)),
    )
    for index, (head_target, yaw) in enumerate(victims):
        head = Vector(head_target)
        backward = Vector((math.sin(yaw), math.cos(yaw), 0.0))
        # Cover starts roughly 0.72 m behind the head and spans the lower 1.0 m
        # of a 1.78 m body. This leaves head, shoulders, and part of one arm.
        center = head + backward * 1.15 + Vector((0.0, 0.0, 0.42))
        slab = base.irregular_slab(
            'iter26_victim_{:02d}_lower_body_cover'.format(index),
            center, 1.28, 0.92, 0.32,
            (math.radians(4.0), math.radians(-7.0), yaw + 0.05),
            raw, brick, target,
        )
        slab['victim_id'] = index
        slab['occlusion_target'] = '0.50-0.70'
        # One foot-side chunk prevents a fully exposed lower silhouette.
        foot = head + backward * 1.65 + Vector((0.0, 0.0, 0.38))
        chunk = base.add_box(
            'iter26_victim_{:02d}_foot_chunk'.format(index), foot,
            (0.72, 0.56, 0.44), (0.12, -0.16, yaw - 0.18),
            brick, target, 0.06,
        )
        chunk['victim_id'] = index
        chunk['occlusion_target'] = '0.50-0.70'
    scene = bpy.context.scene
    configure(scene)
    scene['iteration'] = 'v2.6.0-iteration-26-controlled-occlusion'
    scene['victim_visibility_change'] = 'iteration-25 covers hidden; shorter covers shifted behind head'
    scene['victim_occlusion_target'] = '50-70 percent; real MakeHuman head, shoulder and arm visible'
    scene['rescue_personnel_preserved'] = True
    OUTDIR.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))
    bpy.ops.render.render(write_still=True)
    print('ITER26_RENDER', OUTPUT)
    print('ITER26_BLEND', BLEND)
    print('ITER26_OBJECTS', len(bpy.data.objects))


if __name__ == '__main__':
    main()
