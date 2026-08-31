"""Iteration 29: integrate victims into a continuous right-side ruin field.

The previous passes proved the MakeHuman meshes are present but placed them on
an open slab. This pass hides only prior generated victim covers, moves the real
body/clothing meshes into debris cavities, and adds a connected right collapse
berm built from inherited scanned chunks and structural facade fragments.
"""

from pathlib import Path
import math
import random
import sys

import bpy
from mathutils import Euler, Vector

PROJECT = Path('/root/autodl-tmp/thermal_sim')
sys.path.insert(0, str(PROJECT))
import iteration_15_llvip_composition as base
from scene_lineage_guard_strict import validate_current_scene

INPUT = PROJECT / 'output_iteration_28_victim_partial' / 'earthquake_rgb_iteration_28_victim_partial.blend'
OUTDIR = PROJECT / 'output_iteration_29_integrated_ruins'
OUTPUT = OUTDIR / 'earthquake_rgb_iteration_29_integrated_ruins.png'
BLEND = OUTDIR / 'earthquake_rgb_iteration_29_integrated_ruins.blend'
random.seed(2929)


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


def add_right_rubble_berm(target):
    templates = [
        obj for obj in bpy.data.objects
        if obj.type == 'MESH' and obj.name.startswith(('scanned_debris_', 'scanned_structural_chunk_'))
    ]
    if not templates:
        raise RuntimeError('inherited scanned debris templates missing')
    # The berm follows the camera-facing side of the right facade. It overlaps
    # existing chunks so the right half reads as one collapsed building bay.
    for index in range(180):
        template = templates[(index * 19 + 11) % len(templates)]
        x = random.uniform(6.0, 18.6)
        y = random.uniform(-0.9, 6.8)
        ridge = 0.35 + 2.0 * max(0.0, 1.0 - abs(x - 13.0) / 7.0) * max(0.0, 1.0 - abs(y - 2.2) / 5.8)
        z = random.uniform(0.35, 0.82) + ridge
        if 'structural' in template.name:
            size = random.uniform(1.15, 2.8)
        else:
            size = random.uniform(0.55, 1.55)
        duplicate(
            template,
            'iter29_right_berm_chunk_{:03d}'.format(index),
            (x, y, z),
            (size * random.uniform(0.75, 1.45), size * random.uniform(0.72, 1.3), size * random.uniform(0.65, 1.2)),
            (random.uniform(-0.65, 0.65), random.uniform(-0.65, 0.65), random.uniform(-math.pi, math.pi)),
            target,
        )


def add_collapsed_bay(target, concrete, raw, brick, metal, wood):
    slabs = (
        ((8.2, 3.7, 2.1), (8.0, 3.6, 0.45), (0.22, -0.25, -0.30), raw),
        ((11.6, 5.2, 3.4), (8.5, 3.2, 0.48), (-0.28, 0.18, 0.18), concrete),
        ((15.3, 4.1, 2.55), (6.2, 3.8, 0.44), (0.34, -0.12, -0.20), brick),
        ((17.0, 1.6, 1.55), (5.8, 3.0, 0.42), (-0.16, 0.30, 0.25), raw),
    )
    for index, (center, dims, rotation, mat) in enumerate(slabs):
        base.irregular_slab('iter29_right_bay_slab_{:02d}'.format(index), center,
                            dims[0], dims[1], dims[2], rotation, mat, raw, target)
    walls = (
        ((14.8, 5.7, 3.0), (0.52, 5.4, 5.6), (0.18, -0.22, 0.12), brick),
        ((9.1, 6.0, 2.8), (4.8, 0.48, 5.1), (-0.22, 0.10, -0.16), concrete),
        ((17.2, 4.8, 2.1), (4.3, 0.46, 4.0), (0.26, -0.16, -0.28), raw),
    )
    for index, (center, dims, rotation, mat) in enumerate(walls):
        base.add_box('iter29_right_bay_wall_{:02d}'.format(index), center, dims,
                     rotation, mat, target, 0.10)
    for index in range(28):
        x = random.uniform(7.3, 17.9)
        y = random.uniform(1.4, 6.2)
        start = (x, y, random.uniform(1.0, 5.2))
        end = (x + random.uniform(-1.5, 1.5), y + random.uniform(-0.9, 0.9),
               start[2] + random.uniform(-1.3, 1.1))
        base.cylinder_between('iter29_right_bay_rebar_{:02d}'.format(index), start, end,
                              random.uniform(0.022, 0.050), metal, target, 10)
    for index, (center, dims, rot) in enumerate((
        ((8.6, 0.2, 0.82), (4.2, 0.50, 0.44), (0.15, -0.12, 0.40)),
        ((13.8, 0.0, 0.98), (3.5, 0.52, 0.45), (-0.12, 0.24, -0.60)),
        ((17.0, 0.8, 1.18), (3.7, 0.54, 0.42), (0.18, -0.18, 0.18)),
    )):
        base.add_box('iter29_right_bay_timber_{:02d}'.format(index), center, dims, rot, wood, target, 0.04)


def place_victims(target, raw, brick):
    # Previous generated covers obscure the mesh history but must not remain in
    # the render. The actual MakeHuman body/clothing meshes are retained.
    for obj in bpy.data.objects:
        if obj.name.startswith(('iter25_victim_', 'iter26_victim_', 'iter27_victim_', 'iter28_victim_')):
            obj.hide_render = True
            obj.hide_viewport = True
    # All four positions are on the camera-facing edge of debris. The body
    # origin is at the feet; rotating 90 degrees makes the person prone.
    placements = (
        ((-8.0, -0.6, 0.42), math.radians(-12.0)),
        ((-2.9, -0.35, 0.48), math.radians(20.0)),
        ((2.5, -0.15, 0.52), math.radians(-26.0)),
        ((8.9, 0.20, 0.62), math.radians(24.0)),
    )
    for index, (location, yaw) in enumerate(placements):
        rotation = Euler((math.pi / 2.0, 0.0, yaw), 'XYZ')
        for part in ('body', 'clothing'):
            obj = bpy.data.objects.get('victim_{:02d}_{}'.format(index, part))
            if obj is None:
                raise RuntimeError('missing MakeHuman victim {}'.format(index))
            obj.location = location
            obj.rotation_euler = rotation
            obj.hide_render = False
            obj.hide_viewport = False
            obj['victim_id'] = index
            obj['occlusion_target'] = '0.50-0.70'
        # Cover the torso and legs from the camera side while leaving the head
        # and near shoulder exposed at the ridge edge.
        cover = base.irregular_slab(
            'iter29_victim_{:02d}_integrated_cover'.format(index),
            (location[0] + 0.12, location[1] + 0.54, location[2] + 0.42),
            1.08, 0.78, 0.30,
            (math.radians(5.0), math.radians(-8.0), yaw + 0.04),
            raw, brick, target,
        )
        cover['victim_id'] = index
        cover['occlusion_target'] = '0.50-0.70'
        # Surround the feet and far edge with two irregular chunks; this makes
        # the victim belong to the rubble field rather than float on the slab.
        for part, offset in enumerate(((-0.28, 0.78, 0.28), (0.34, 0.92, 0.32))):
            chunk = base.add_box(
                'iter29_victim_{:02d}_rubble_edge_{:02d}'.format(index, part),
                (location[0] + offset[0], location[1] + offset[1], location[2] + offset[2]),
                (0.58, 0.48, 0.38),
                (0.12, -0.16, yaw + (0.25 if part else -0.22)),
                brick if part else raw, target, 0.06,
            )
            chunk['victim_id'] = index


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
    print('LINEAGE_GUARD', validate_current_scene('iteration_29_integrated_ruins'))
    target = collection('ITER29_INTEGRATED_RUINS')
    concrete = base.material('m_concrete_worn', 'worn_structural_concrete', 'concrete')
    raw = base.material('m_concrete_broken', 'fresh_broken_concrete', 'raw') or concrete
    brick = base.material('m_dusty_brick', 'dusty_red_brick', 'brick') or raw
    metal = base.material('m_rusted_steel', 'rusted_rebar', 'metal') or concrete
    wood = base.material('m_broken_wood', 'splintered_dirty_wood', 'wood') or raw
    add_right_rubble_berm(target)
    add_collapsed_bay(target, concrete, raw, brick, metal, wood)
    place_victims(target, raw, brick)
    configure(bpy.context.scene)
    scene = bpy.context.scene
    scene['iteration'] = 'v2.9.0-iteration-29-integrated-ruins'
    scene['right_context_change'] = 'continuous scanned rubble berm plus overlapping collapsed bay, walls, slabs and rebar'
    scene['victim_visibility_change'] = 'real MakeHuman body/clothing moved into four camera-facing debris cavities'
    scene['victim_occlusion_target'] = '50-70 percent torso/legs covered; head/near shoulder exposed'
    scene['rescue_personnel_preserved'] = True
    OUTDIR.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))
    bpy.ops.render.render(write_still=True)
    print('ITER29_RENDER', OUTPUT)
    print('ITER29_BLEND', BLEND)
    print('ITER29_OBJECTS', len(bpy.data.objects))


if __name__ == '__main__':
    main()
