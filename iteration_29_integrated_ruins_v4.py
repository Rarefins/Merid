"""Iteration 29 v3: front rubble cavities and a continuous right collapse band.

The v1/v2 scripts remain immutable experiment records. This entry is the one
to run after the cloud GPU returns: it keeps the iteration-28 scene lineage,
places the real MakeHuman victims on the camera-facing rubble edge, and fills
the right foreground without covering the people or rescue team.
"""

from pathlib import Path
import math
import random
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Euler, Vector

PROJECT = Path('/root/autodl-tmp/thermal_sim')
sys.path.insert(0, str(PROJECT))
import iteration_29_integrated_ruins as base29
from scene_lineage_guard_strict import validate_current_scene

INPUT = PROJECT / 'output_iteration_28_victim_partial' / 'earthquake_rgb_iteration_28_victim_partial.blend'
OUTDIR = PROJECT / 'output_iteration_29_integrated_ruins_v4'
OUTPUT = OUTDIR / 'earthquake_rgb_iteration_29_integrated_ruins_v4.png'
BLEND = OUTDIR / 'earthquake_rgb_iteration_29_integrated_ruins_v4.blend'
random.seed(29293)

# Negative y is the camera-facing foreground in the inherited aerial camera.
# The heads sit toward negative y after the prone 90-degree rotation.
VICTIM_PLACEMENTS = (
    ((-3.3, -4.5, 0.90), math.radians(-10.0)),
    ((-0.7, -4.2, 0.95), math.radians(18.0)),
    ((3.1, -4.0, 1.00), math.radians(-24.0)),
    ((7.0, -2.6, 1.00), math.radians(26.0)),
)


def collection(name):
    value = bpy.data.collections.get(name)
    if value is None:
        value = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(value)
    return value


def replace_missing_images():
    replacements = {}
    for image in list(bpy.data.images):
        if image.source != 'FILE' or not image.filepath:
            continue
        path = Path(bpy.path.abspath(image.filepath))
        if path.exists():
            continue
        fallback = bpy.data.images.new(
            'iter29_v3_fallback_' + (path.stem or image.name),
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
    templates = [
        obj for obj in bpy.data.objects
        if obj.type == 'MESH'
        and obj.name.startswith(('scanned_debris_', 'scanned_structural_chunk_'))
        and not obj.name.startswith('iter29_v3_')
    ]
    if not templates:
        raise RuntimeError('No inherited scanned rubble templates found')
    return templates


def add_foreground_collapse_band(target, templates):
    """Occupy the empty lower-right plane with a graded rubble apron.

    A protected cavity is left around each victim. The apron has larger chunks
    at the right structural edge and smaller fragments toward the camera so it
    reads as a collapsed floor tapering into loose debris.
    """
    # Protect both each victim origin and the head end of the prone body.
    # The foreground apron may frame the cavity, but must not seal the camera
    # line of sight to the exposed head/shoulder opening.
    protected = []
    for (x, y, _z), yaw in VICTIM_PLACEMENTS:
        axis_x = math.sin(yaw)
        axis_y = -math.cos(yaw)
        protected.append((x, y, 2.1, 1.65))
        protected.append((x + axis_x * 1.62, y + axis_y * 1.62, 1.45, 1.25))
    for index in range(210):
        x = random.uniform(4.8, 19.2)
        y = random.uniform(-7.0, -0.55)
        if any((x - px) ** 2 / rx ** 2 + (y - py) ** 2 / ry ** 2 < 1.0 for px, py, rx, ry in protected):
            continue
        template = templates[(index * 23 + 17) % len(templates)]
        edge_weight = max(0.0, min(1.0, (x - 5.0) / 14.0))
        ridge = 0.22 + 1.20 * edge_weight * max(0.0, 1.0 - abs(y + 2.2) / 5.0)
        z = random.uniform(0.22, 0.70) + ridge
        size = random.uniform(0.70, 1.8) if 'structural' in template.name else random.uniform(0.42, 1.25)
        base29.duplicate(
            template,
            'iter29_v3_foreground_rubble_{:03d}'.format(index),
            (x, y, z),
            (size * random.uniform(0.76, 1.34),
             size * random.uniform(0.70, 1.28),
             size * random.uniform(0.65, 1.18)),
            (random.uniform(-0.62, 0.62),
             random.uniform(-0.62, 0.62),
             random.uniform(-math.pi, math.pi)),
            target,
        )


def add_victim_cavity(index, target, templates, raw, brick):
    location, yaw = VICTIM_PLACEMENTS[index]
    origin = Vector(location)
    rotation = Euler((math.pi / 2.0, 0.0, yaw), 'XYZ')
    body_axis = rotation.to_matrix() @ Vector((0.0, 0.0, 1.0))
    side_axis = Vector((-body_axis.y, body_axis.x, 0.0))
    body = bpy.data.objects.get('victim_{:02d}_body'.format(index))
    clothing = bpy.data.objects.get('victim_{:02d}_clothing'.format(index))
    if body is None or clothing is None:
        raise RuntimeError('MakeHuman victim body/clothing missing: {}'.format(index))
    for obj in (body, clothing):
        obj.location = origin
        obj.rotation_euler = rotation
        obj.hide_render = False
        obj.hide_viewport = False
        obj['victim_id'] = index
        obj['occlusion_target'] = '0.50-0.70'
    # Proxy repair spheres from earlier iterations must never be visible.
    for suffix in ('head', 'head_fixed', 'neck_fixed'):
        proxy = bpy.data.objects.get('victim_{:02d}_{}'.format(index, suffix))
        if proxy:
            proxy.hide_render = True
            proxy.hide_viewport = True
    # Rubble ring around the prone body. The head end (t=1.62) stays open.
    ring_count = 22 if index < 2 else 14
    ring_end = 1.35 if index < 2 else 1.12
    for part in range(ring_count):
        along = random.uniform(-0.08, ring_end)
        lateral = random.choice((-1.0, 1.0)) * random.uniform(0.46, 0.84)
        center = origin + body_axis * along + side_axis * lateral
        center.z += random.uniform(0.10, 0.36)
        template = templates[(index * 37 + part * 11) % len(templates)]
        size = random.uniform(0.55, 1.15)
        base29.duplicate(
            template,
            'iter29_v3_victim_{:02d}_cavity_{:02d}'.format(index, part),
            center,
            (size * random.uniform(0.78, 1.26),
             size * random.uniform(0.72, 1.22),
             size * random.uniform(0.64, 1.10)),
            (random.uniform(-0.5, 0.5),
             random.uniform(-0.5, 0.5),
             random.uniform(-math.pi, math.pi)),
            target,
        )
    # Axis-aligned cover over the middle and lower body, not over the head end.
    cover_distance = 0.63 if index < 2 else 0.56
    cover_height = 0.40 if index < 2 else 0.24
    cover_length = 1.12 if index < 2 else 0.92
    cover_width = 0.92 if index < 2 else 0.74
    cover_thickness = 0.30 if index < 2 else 0.22
    cover_center = origin + body_axis * cover_distance + Vector((0.0, 0.0, cover_height))
    cover = base29.base.irregular_slab(
        'iter29_v4_victim_{:02d}_mid_body_cover'.format(index),
        cover_center,
        cover_length,
        cover_width,
        cover_thickness,
        (math.radians(5.0), math.radians(-7.0), yaw + 0.05),
        raw,
        brick,
        target,
    )
    cover['victim_id'] = index
    cover['occlusion_target'] = '0.50-0.70'
    # Foot-side chunk closes the far silhouette while keeping the head-side
    # opening visibly connected to the cavity.
    foot = origin - body_axis * 0.17 + Vector((0.0, 0.0, 0.28))
    foot_obj = base29.base.add_box(
        'iter29_v4_victim_{:02d}_foot_chunk'.format(index),
        foot,
        (0.62, 0.48, 0.38),
        (0.12, -0.18, yaw - 0.2),
        brick,
        target,
        0.06,
    )
    foot_obj['victim_id'] = index


def validate_victim_projection(scene):
    rows = []
    for index, (location, yaw) in enumerate(VICTIM_PLACEMENTS):
        rotation = Euler((math.pi / 2.0, 0.0, yaw), 'XYZ')
        body_axis = rotation.to_matrix() @ Vector((0.0, 0.0, 1.0))
        head = Vector(location) + body_axis * 1.62
        ndc = world_to_camera_view(scene, scene.camera, head)
        row = {
            'id': index,
            'x': round(float(ndc.x), 4),
            'y': round(float(ndc.y), 4),
            'depth': round(float(ndc.z), 3),
            'inside': bool(0.03 < ndc.x < 0.97 and 0.05 < ndc.y < 0.95 and ndc.z > 0.0),
        }
        rows.append(row)
        if not row['inside']:
            raise RuntimeError('victim head outside camera frustum: {}'.format(row))
    print('ITER29_V3_VICTIM_PROJECTION', rows)
    scene['victim_projection_gate'] = str(rows)
    return rows


def configure(scene):
    # Use the tested Cycles settings from the accepted remote preview, with a
    # higher final preview resolution and enough samples for shadow detail.
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'GPU'
    scene.cycles.samples = 160
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.010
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
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1200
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
    print('LINEAGE_GUARD', validate_current_scene('iteration_29_integrated_ruins_v4'))
    target = collection('ITER29_INTEGRATED_RUINS_V3')
    concrete = base29.base.material('m_concrete_worn', 'worn_structural_concrete', 'concrete')
    raw = base29.base.material('m_concrete_broken', 'fresh_broken_concrete', 'raw') or concrete
    brick = base29.base.material('m_dusty_brick', 'dusty_red_brick', 'brick') or raw
    metal = base29.base.material('m_rusted_steel', 'rusted_rebar', 'metal') or concrete
    wood = base29.base.material('m_broken_wood', 'splintered_dirty_wood', 'wood') or raw
    missing_images = replace_missing_images()
    templates = inherited_chunk_templates()
    # Add the rear/side structural bay first, then the front band and protected
    # cavities. All operations are additive on the iteration-28 lineage.
    base29.add_collapsed_bay(target, concrete, raw, brick, metal, wood)
    add_foreground_collapse_band(target, templates)
    for index in range(4):
        add_victim_cavity(index, target, templates, raw, brick)
    scene = bpy.context.scene
    validate_victim_projection(scene)
    configure(scene)
    scene['iteration'] = 'v2.9.4-iteration-29-integrated-ruins-v4'
    scene['right_context_change'] = 'continuous rear collapsed bay plus protected front rubble band with head sightlines'
    scene['victim_visibility_change'] = 'real MakeHuman victims moved to camera-facing cavities; proxy heads hidden; head sightlines protected'
    scene['victim_occlusion_target'] = '50-70 percent torso/legs covered; head/near shoulder opening'
    scene['rescue_personnel_preserved'] = True
    scene['missing_image_fallbacks'] = missing_images
    scene['scene_lineage_input'] = str(INPUT)
    OUTDIR.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))
    bpy.ops.render.render(write_still=True)
    print('ITER29_V3_RENDER', OUTPUT)
    print('ITER29_V3_BLEND', BLEND)
    print('ITER29_V3_OBJECTS', len(bpy.data.objects))


if __name__ == '__main__':
    main()
