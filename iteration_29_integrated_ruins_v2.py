"""Verified entry for iteration 29.

The v1 script remains a provenance record. This entry corrects victim-cover
direction, builds individual rubble cavities, checks every real MakeHuman head
inside the camera frustum, and substitutes neutral generated images for broken
file-texture paths before the formal Cycles render.
"""

from pathlib import Path
import math
import random
import sys

import bpy
from mathutils import Euler, Vector
from bpy_extras.object_utils import world_to_camera_view

PROJECT = Path('/root/autodl-tmp/thermal_sim')
sys.path.insert(0, str(PROJECT))
import iteration_29_integrated_ruins as v1
from scene_lineage_guard_strict import validate_current_scene

INPUT = PROJECT / 'output_iteration_28_victim_partial' / 'earthquake_rgb_iteration_28_victim_partial.blend'
OUTDIR = PROJECT / 'output_iteration_29_integrated_ruins_v2'
OUTPUT = OUTDIR / 'earthquake_rgb_iteration_29_integrated_ruins_v2.png'
BLEND = OUTDIR / 'earthquake_rgb_iteration_29_integrated_ruins_v2.blend'
random.seed(29292)

VICTIM_PLACEMENTS = (
    ((-8.0, 2.2, 0.70), math.radians(-12.0)),
    ((-3.8, 2.2, 0.72), math.radians(20.0)),
    ((4.0, 2.4, 0.74), math.radians(-26.0)),
    ((9.5, 2.8, 0.84), math.radians(24.0)),
)


def replace_missing_images():
    replacements = {}
    for image in list(bpy.data.images):
        if image.source != 'FILE' or not image.filepath:
            continue
        path = Path(bpy.path.abspath(image.filepath))
        if path.exists():
            continue
        fallback = bpy.data.images.new(
            'iter29_fallback_' + (path.stem or image.name),
            width=4,
            height=4,
            alpha=False,
            float_buffer=False,
        )
        fallback.generated_color = (0.52, 0.52, 0.52, 1.0)
        replacements[image] = fallback
    for material in bpy.data.materials:
        if not material.use_nodes or material.node_tree is None:
            continue
        for node in material.node_tree.nodes:
            if node.type == 'TEX_IMAGE' and node.image in replacements:
                node.image = replacements[node.image]
    return len(replacements)


def inherited_chunk_templates():
    return [
        obj for obj in bpy.data.objects
        if obj.type == 'MESH'
        and obj.name.startswith(('scanned_debris_', 'scanned_structural_chunk_'))
        and not obj.name.startswith('iter29_')
    ]


def open_right_victim_cavity():
    hidden = 0
    for obj in bpy.data.objects:
        if not obj.name.startswith('iter29_right_berm_chunk_'):
            continue
        if (obj.location.x - 9.5) ** 2 + (obj.location.y - 2.8) ** 2 < 2.25 ** 2:
            obj.hide_render = True
            obj.hide_viewport = True
            hidden += 1
    return hidden


def add_victim_cavity(index, location, yaw, target, templates):
    rotation = Euler((math.pi / 2.0, 0.0, yaw), 'XYZ')
    body_axis = rotation.to_matrix() @ Vector((0.0, 0.0, 1.0))
    side_axis = Vector((-body_axis.y, body_axis.x, 0.0))
    origin = Vector(location)
    for part in range(20):
        template = templates[(index * 31 + part * 7) % len(templates)]
        along = random.uniform(-0.18, 1.38)
        lateral = random.choice((-1.0, 1.0)) * random.uniform(0.48, 0.86)
        center = origin + body_axis * along + side_axis * lateral
        center.z += random.uniform(0.10, 0.38)
        size = random.uniform(0.72, 1.38)
        v1.duplicate(
            template,
            'iter29_victim_{:02d}_cavity_chunk_{:02d}'.format(index, part),
            center,
            (size * random.uniform(0.78, 1.30),
             size * random.uniform(0.72, 1.25),
             size * random.uniform(0.66, 1.12)),
            (random.uniform(-0.55, 0.55),
             random.uniform(-0.55, 0.55),
             random.uniform(-math.pi, math.pi)),
            target,
        )
    # Close only the foot side. The head side near t=1.62 stays open.
    template = templates[(index * 37 + 3) % len(templates)]
    center = origin - body_axis * 0.22
    center.z += 0.28
    v1.duplicate(
        template,
        'iter29_victim_{:02d}_foot_rubble'.format(index),
        center,
        (1.30, 1.08, 1.10),
        (0.20, -0.30, yaw + 0.40),
        target,
    )


def place_victims(target, raw, brick):
    for obj in bpy.data.objects:
        if obj.name.startswith(('iter25_victim_', 'iter26_victim_',
                                'iter27_victim_', 'iter28_victim_')):
            obj.hide_render = True
            obj.hide_viewport = True
    templates = inherited_chunk_templates()
    if not templates:
        raise RuntimeError('victim cavity templates missing')
    for index, (location, yaw) in enumerate(VICTIM_PLACEMENTS):
        rotation = Euler((math.pi / 2.0, 0.0, yaw), 'XYZ')
        body_axis = rotation.to_matrix() @ Vector((0.0, 0.0, 1.0))
        origin = Vector(location)
        for part in ('body', 'clothing'):
            obj = bpy.data.objects.get('victim_{:02d}_{}'.format(index, part))
            if obj is None:
                raise RuntimeError('missing MakeHuman victim {}'.format(index))
            obj.location = origin
            obj.rotation_euler = rotation
            obj.hide_render = False
            obj.hide_viewport = False
            obj['victim_id'] = index
            obj['occlusion_target'] = '0.50-0.70'
        add_victim_cavity(index, location, yaw, target, templates)
        # The mesh origin is at the feet and body_axis points toward the head.
        # Cover t=0.12..1.08 m and leave the real head/shoulder end open.
        cover_center = origin + body_axis * 0.60 + Vector((0.0, 0.0, 0.40))
        cover = v1.base.irregular_slab(
            'iter29_victim_{:02d}_axis_cover'.format(index),
            cover_center,
            1.02,
            0.94,
            0.30,
            (math.radians(5.0), math.radians(-8.0), yaw + 0.04),
            raw,
            brick,
            target,
        )
        cover['victim_id'] = index
        cover['occlusion_target'] = '0.50-0.70'


def validate_victim_projection(scene):
    result = []
    for index, (location, yaw) in enumerate(VICTIM_PLACEMENTS):
        rotation = Euler((math.pi / 2.0, 0.0, yaw), 'XYZ')
        body_axis = rotation.to_matrix() @ Vector((0.0, 0.0, 1.0))
        head = Vector(location) + body_axis * 1.62
        ndc = world_to_camera_view(scene, scene.camera, head)
        inside = 0.04 < ndc.x < 0.96 and 0.08 < ndc.y < 0.92 and ndc.z > 0.0
        row = (index, round(ndc.x, 4), round(ndc.y, 4), round(ndc.z, 3), inside)
        result.append(row)
        if not inside:
            raise RuntimeError('victim head outside camera: {}'.format(row))
    print('ITER29_VICTIM_PROJECTION', result)
    scene['victim_projection_gate'] = str(result)
    return result


def configure(scene):
    v1.configure(scene)
    scene.cycles.samples = 160
    scene.cycles.adaptive_threshold = 0.010
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1200
    scene.render.filepath = str(OUTPUT)


def main():
    bpy.ops.wm.open_mainfile(filepath=str(INPUT))
    print('LINEAGE_GUARD', validate_current_scene('iteration_29_integrated_ruins_v2'))
    target = v1.collection('ITER29_INTEGRATED_RUINS_V2')
    concrete = v1.base.material('m_concrete_worn', 'worn_structural_concrete', 'concrete')
    raw = v1.base.material('m_concrete_broken', 'fresh_broken_concrete', 'raw') or concrete
    brick = v1.base.material('m_dusty_brick', 'dusty_red_brick', 'brick') or raw
    metal = v1.base.material('m_rusted_steel', 'rusted_rebar', 'metal') or concrete
    wood = v1.base.material('m_broken_wood', 'splintered_dirty_wood', 'wood') or raw
    missing_images = replace_missing_images()
    v1.add_right_rubble_berm(target)
    opened_right_cavity = open_right_victim_cavity()
    v1.add_collapsed_bay(target, concrete, raw, brick, metal, wood)
    place_victims(target, raw, brick)
    scene = bpy.context.scene
    validate_victim_projection(scene)
    configure(scene)
    scene['iteration'] = 'v2.9.1-iteration-29-integrated-ruins-v2'
    scene['right_context_change'] = 'continuous scanned rubble berm and collapsed structural bay'
    scene['victim_visibility_change'] = 'four real MakeHuman victims in individual debris cavities with axis-aligned covers'
    scene['victim_occlusion_target'] = '50-70 percent; verify by instance masks before dataset acceptance'
    scene['rescue_personnel_preserved'] = True
    scene['missing_image_fallbacks'] = missing_images
    scene['opened_right_cavity_chunks'] = opened_right_cavity
    OUTDIR.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))
    bpy.ops.render.render(write_still=True)
    print('ITER29_V2_RENDER', OUTPUT)
    print('ITER29_V2_BLEND', BLEND)
    print('ITER29_V2_OBJECTS', len(bpy.data.objects))


if __name__ == '__main__':
    main()
