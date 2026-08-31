"""Iteration 27: move real victims in front of the rear slabs, then cover them."""

from pathlib import Path
import math
import sys

import bpy
from mathutils import Euler

PROJECT = Path('/root/autodl-tmp/thermal_sim')
sys.path.insert(0, str(PROJECT))
import iteration_15_llvip_composition as base
from scene_lineage_guard_strict import validate_current_scene

INPUT = PROJECT / 'output_iteration_26_controlled_occlusion' / 'earthquake_rgb_iteration_26_controlled_occlusion.blend'
OUTDIR = PROJECT / 'output_iteration_27_victim_depth'
OUTPUT = OUTDIR / 'earthquake_rgb_iteration_27_victim_depth.png'
BLEND = OUTDIR / 'earthquake_rgb_iteration_27_victim_depth.blend'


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
    print('LINEAGE_GUARD', validate_current_scene('iteration_27_victim_depth'))
    target = collection('ITER27_VICTIM_DEPTH')
    raw = base.material('m_concrete_broken', 'fresh_broken_concrete', 'raw')
    concrete = base.material('m_concrete_worn', 'worn_structural_concrete', 'concrete')
    raw = raw or concrete
    brick = base.material('m_dusty_brick', 'dusty_red_brick', 'brick') or raw
    # Hide only prior generated victim covers; all inherited structural assets
    # and rescue personnel remain in the scene.
    for obj in bpy.data.objects:
        if obj.name.startswith(('iter25_victim_', 'iter26_victim_')):
            obj.hide_render = True
            obj.hide_viewport = True
    victims = (
        ((-5.5, -4.6, 1.10), math.radians(-12.0)),
        ((-1.0, -4.3, 1.18), math.radians(18.0)),
        ((4.2, -4.8, 1.18), math.radians(-28.0)),
        ((10.2, -3.8, 1.24), math.radians(24.0)),
    )
    for index, (location, yaw) in enumerate(victims):
        rotation = Euler((math.pi / 2.0, 0.0, yaw), 'XYZ')
        for part in ('body', 'clothing'):
            obj = bpy.data.objects.get('victim_{:02d}_{}'.format(index, part))
            if obj is None:
                raise RuntimeError('missing victim mesh {}'.format(index))
            obj.location = location
            obj.rotation_euler = rotation
            obj.hide_render = False
            obj.hide_viewport = False
            obj['victim_id'] = index
            obj['occlusion_target'] = '0.50-0.70'
        # Cover the rear half of each prone body. The cover is shifted away
        # from the camera (positive y), leaving head and near shoulder visible.
        center = (location[0], location[1] + 0.52, location[2] + 0.27)
        slab = base.irregular_slab(
            'iter27_victim_{:02d}_partial_cover'.format(index), center,
            1.18, 0.72, 0.28,
            (math.radians(3.0), math.radians(-6.0), yaw + 0.08),
            raw, brick, target,
        )
        slab['victim_id'] = index
        slab['occlusion_target'] = '0.50-0.70'
        # A small chunk sits at the feet, avoiding a fully exposed silhouette.
        chunk = base.add_box(
            'iter27_victim_{:02d}_near_chunk'.format(index),
            (location[0] + 0.25, location[1] + 0.92, location[2] + 0.18),
            (0.58, 0.46, 0.35), (0.10, -0.14, yaw - 0.2), brick, target, 0.05,
        )
        chunk['victim_id'] = index
    scene = bpy.context.scene
    configure(scene)
    scene['iteration'] = 'v2.7.0-iteration-27-victim-depth'
    scene['victim_visibility_change'] = 'real MakeHuman meshes moved in front of rear slab occluders'
    scene['victim_occlusion_target'] = '50-70 percent lower body covered; head and near shoulder visible'
    scene['rescue_personnel_preserved'] = True
    OUTDIR.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))
    bpy.ops.render.render(write_still=True)
    print('ITER27_RENDER', OUTPUT)
    print('ITER27_BLEND', BLEND)
    print('ITER27_OBJECTS', len(bpy.data.objects))


if __name__ == '__main__':
    main()
