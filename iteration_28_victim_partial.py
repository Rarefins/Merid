"""Iteration 28: correct cover direction for 50-70% trapped-victim occlusion."""

from pathlib import Path
import math
import sys

import bpy
from mathutils import Euler, Vector

PROJECT = Path('/root/autodl-tmp/thermal_sim')
sys.path.insert(0, str(PROJECT))
import iteration_15_llvip_composition as base
from scene_lineage_guard_strict import validate_current_scene

INPUT = PROJECT / 'output_iteration_27_victim_depth' / 'earthquake_rgb_iteration_27_victim_depth.blend'
OUTDIR = PROJECT / 'output_iteration_28_victim_partial'
OUTPUT = OUTDIR / 'earthquake_rgb_iteration_28_victim_partial.png'
BLEND = OUTDIR / 'earthquake_rgb_iteration_28_victim_partial.blend'


def collection(name):
    value = bpy.data.collections.get(name)
    if value is None:
        value = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(value)
    return value


def relink_rock_texture():
    root = PROJECT / 'assets' / 'cc0' / 'rock_09'
    for image in bpy.data.images:
        if image.filepath and Path(image.filepath).name == 'rock_09_rough.jpg':
            image.filepath = str(root / 'rock_09_rough.jpg')
            try:
                image.reload()
            except RuntimeError:
                pass


def configure(scene):
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'GPU'
    scene.cycles.samples = 128
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.012
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 9
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    addon = bpy.context.preferences.addons.get('cycles')
    if addon:
        addon.preferences.compute_device_type = 'OPTIX'
        addon.preferences.get_devices()
        for device in addon.preferences.devices:
            device.use = device.type != 'CPU'
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 1000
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
    print('LINEAGE_GUARD', validate_current_scene('iteration_28_victim_partial'))
    target = collection('ITER28_VICTIM_PARTIAL')
    raw = base.material('m_concrete_broken', 'fresh_broken_concrete', 'raw')
    concrete = base.material('m_concrete_worn', 'worn_structural_concrete', 'concrete')
    raw = raw or concrete
    brick = base.material('m_dusty_brick', 'dusty_red_brick', 'brick') or raw
    relink_rock_texture()
    for obj in bpy.data.objects:
        if obj.name.startswith(('iter25_victim_', 'iter26_victim_', 'iter27_victim_')):
            obj.hide_render = True
            obj.hide_viewport = True
    victims = (
        ((-5.5, -4.6, 1.10), math.radians(-12.0)),
        ((-1.0, -4.3, 1.18), math.radians(18.0)),
        ((4.2, -4.8, 1.18), math.radians(-28.0)),
        ((8.0, -2.8, 1.20), math.radians(24.0)),
    )
    for index, (location, yaw) in enumerate(victims):
        rotation = Euler((math.pi / 2.0, 0.0, yaw), 'XYZ')
        direction = rotation.to_matrix() @ Vector((0.0, 0.0, 1.0))
        base_location = Vector(location)
        for part in ('body', 'clothing'):
            obj = bpy.data.objects.get('victim_{:02d}_{}'.format(index, part))
            if obj is None:
                raise RuntimeError('missing victim mesh {}'.format(index))
            obj.location = base_location
            obj.rotation_euler = rotation
            obj.hide_render = False
            obj.hide_viewport = False
            obj['victim_id'] = index
            obj['occlusion_target'] = '0.50-0.70'
        # The mesh origin is at the feet; direction points toward the head.
        # Centering at 0.72 m covers the middle 0.94 m of a 1.78 m body,
        # leaving head/shoulders at one end and a small foot cue at the other.
        center = base_location + direction * 0.72 + Vector((0.0, 0.0, 0.27))
        slab = base.irregular_slab(
            'iter28_victim_{:02d}_mid_body_cover'.format(index),
            center, 1.25, 0.94, 0.30,
            (math.radians(4.0), math.radians(-6.0), yaw + 0.04),
            raw, brick, target,
        )
        slab['victim_id'] = index
        slab['occlusion_target'] = '0.50-0.70'
        foot_center = base_location - direction * 0.05 + Vector((0.0, 0.0, 0.24))
        foot_chunk = base.add_box(
            'iter28_victim_{:02d}_foot_chunk'.format(index), foot_center,
            (0.54, 0.42, 0.34), (0.10, -0.12, yaw - 0.18),
            brick, target, 0.05,
        )
        foot_chunk['victim_id'] = index
    scene = bpy.context.scene
    configure(scene)
    scene['iteration'] = 'v2.8.0-iteration-28-victim-partial'
    scene['victim_visibility_change'] = 'cover direction corrected from feet toward head; fourth victim moved into right rubble'
    scene['victim_occlusion_target'] = '50-70 percent mid/lower body covered; real MakeHuman head/shoulder visible'
    scene['rescue_personnel_preserved'] = True
    OUTDIR.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))
    bpy.ops.render.render(write_still=True)
    print('ITER28_RENDER', OUTPUT)
    print('ITER28_BLEND', BLEND)
    print('ITER28_OBJECTS', len(bpy.data.objects))


if __name__ == '__main__':
    main()
