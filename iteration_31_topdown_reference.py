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
OUTDIR = PROJECT / 'output_iteration_31_topdown_reference'
OUTPUT = OUTDIR / 'earthquake_rgb_iteration_31_topdown_reference.png'
BLEND = OUTDIR / 'earthquake_rgb_iteration_31_topdown_reference.blend'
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


def ensure_flat_material(name, color, roughness=0.82):
    material = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    shader = nodes.get('Principled BSDF')
    if shader:
        shader.inputs['Base Color'].default_value = (*color, 1.0)
        shader.inputs['Roughness'].default_value = roughness
    return material


def add_reference_layout(target, concrete, raw, brick, metal, wood):
    """Build the four spatial zones visible in the supplied nadir reference."""
    road = ensure_flat_material('iter31_weathered_asphalt', (0.16, 0.17, 0.16), 0.94)
    curb = ensure_flat_material('iter31_road_curb', (0.34, 0.35, 0.33), 0.88)
    pad = ensure_flat_material('iter31_hardstand_concrete', (0.42, 0.43, 0.40), 0.91)
    soil = ensure_flat_material('iter31_exposed_soil', (0.20, 0.16, 0.11), 1.0)

    # Main foreground collapse footprint: perimeter frame remnants with a
    # central void, so the top view reads as a failed multi-room building.
    frame_specs = (
        ((-7.8, -6.2, 1.00), (8.2, 0.62, 0.46), (0.05, -0.08, -0.10), concrete),
        ((1.4, -6.0, 1.08), (9.2, 0.66, 0.48), (-0.08, 0.12, 0.16), raw),
        ((-10.5, -2.2, 1.18), (0.62, 7.2, 0.52), (0.10, -0.06, 0.04), concrete),
        ((7.0, -2.3, 1.22), (0.66, 7.0, 0.50), (-0.14, 0.10, -0.08), raw),
        ((-4.8, 0.25, 1.42), (7.0, 0.56, 0.44), (0.18, -0.16, 0.20), concrete),
        ((4.0, 0.05, 1.18), (5.4, 0.54, 0.40), (-0.15, 0.18, -0.24), brick),
    )
    for index, (center, dims, rotation, mat) in enumerate(frame_specs):
        base29.base.irregular_slab('iter31_main_frame_{:02d}'.format(index), center,
                                    dims[0], dims[1], dims[2], rotation, mat, raw, target)
    base29.base.add_box('iter31_main_void_00', (-2.8, -2.8, 0.20), (8.0, 4.2, 0.16),
                        (0.0, 0.0, 0.0), soil, target, 0.02)
    base29.base.add_box('iter31_main_void_01', (3.0, -1.4, 0.24), (3.0, 2.3, 0.18),
                        (0.0, 0.0, 0.0), soil, target, 0.02)

    # Dense structural debris inside the footprint. Protected ellipses keep
    # the four marked victims visible while retaining physically tight overlap.
    templates = inherited_chunk_templates()
    protected = []
    for (x, y, _z), yaw in VICTIM_PLACEMENTS:
        ax, ay = math.sin(yaw), -math.cos(yaw)
        protected.append((x, y, 1.55, 1.20))
        protected.append((x + ax * 1.62, y + ay * 1.62, 1.20, 1.00))
    for index in range(280):
        x = random.uniform(-10.0, 7.0)
        y = random.uniform(-5.8, 0.0)
        if any((x - px) ** 2 / rx ** 2 + (y - py) ** 2 / ry ** 2 < 1.0
               for px, py, rx, ry in protected):
            continue
        template = templates[(index * 17 + 5) % len(templates)]
        size = random.uniform(0.28, 1.30) if 'debris' in template.name else random.uniform(0.55, 1.65)
        z = random.uniform(0.22, 0.68) + random.uniform(0.0, 0.42)
        base29.duplicate(template, 'iter31_main_rubble_{:03d}'.format(index),
                           (x, y, z),
                           (size * random.uniform(0.72, 1.35), size * random.uniform(0.70, 1.26),
                            size * random.uniform(0.55, 1.18)),
                           (random.uniform(-0.75, 0.75), random.uniform(-0.75, 0.75),
                            random.uniform(-math.pi, math.pi)), target)

    # Twisted reinforcement and the faded green steel remnant in the main void.
    for index in range(34):
        x = random.uniform(-4.8, 3.8)
        y = random.uniform(-3.4, -0.7)
        start = (x, y, random.uniform(0.35, 0.95))
        end = (x + random.uniform(-0.7, 0.7), y + random.uniform(-0.4, 0.4),
               start[2] + random.uniform(0.12, 0.95))
        base29.base.cylinder_between('iter31_main_rebar_{:02d}'.format(index), start, end,
                                random.uniform(0.018, 0.045), metal, target, 10)

    # Left-upper secondary ruin cluster: leaning walls, empty window bays and
    # a few faded blue sheet fragments.
    for index, (center, dims, rotation, mat) in enumerate((
        ((-12.0, 8.6, 2.2), (0.45, 5.2, 4.6), (0.08, -0.12, -0.06), concrete),
        ((-8.3, 9.5, 1.8), (4.1, 0.42, 3.8), (-0.16, 0.08, 0.10), brick),
        ((-14.4, 6.1, 1.4), (3.0, 0.38, 2.4), (0.18, 0.16, -0.18), raw),
    )):
        base29.base.add_box('iter31_left_ruin_wall_{:02d}'.format(index), center, dims,
                            rotation, mat, target, 0.08)
    blue = ensure_flat_material('iter31_faded_blue_sheet', (0.06, 0.22, 0.28), 0.80)
    for index, (center, dims, rotation) in enumerate((
        ((-10.2, 11.5, 1.9), (3.4, 1.8, 0.08), (0.18, -0.22, 0.20)),
        ((-14.8, 9.8, 1.2), (2.1, 1.2, 0.07), (-0.12, 0.18, -0.25)),
    )):
        base29.base.add_box('iter31_left_blue_sheet_{:02d}'.format(index), center, dims,
                            rotation, blue, target, 0.015)
    for index in range(100):
        x = random.uniform(-16.0, -6.0)
        y = random.uniform(5.0, 12.0)
        z = random.uniform(0.25, 1.15)
        template = templates[(index * 13 + 7) % len(templates)]
        size = random.uniform(0.30, 1.25)
        base29.duplicate(template, 'iter31_left_rubble_{:03d}'.format(index), (x, y, z),
                           (size, size * random.uniform(0.7, 1.3), size * random.uniform(0.55, 1.1)),
                           (random.uniform(-0.8, 0.8), random.uniform(-0.8, 0.8),
                            random.uniform(-math.pi, math.pi)), target)

    # Middle L-shaped asphalt road, curbs, and a continuous plank walkway.
    base29.base.add_box('iter31_road_horizontal', (-1.0, 2.0, 0.08), (31.0, 2.25, 0.16),
                        (0.0, 0.0, 0.0), road, target, 0.025)
    base29.base.add_box('iter31_road_turn', (13.2, 5.6, 0.08), (2.25, 7.5, 0.16),
                        (0.0, 0.0, 0.0), road, target, 0.025)
    for index, x in enumerate(range(-16, 14, 2)):
        base29.base.add_box('iter31_walkway_plank_{:02d}'.format(index), (x, 3.22, 0.18),
                            (1.85, 0.34, 0.16), (0.0, 0.0, 0.0), wood, target, 0.025)
    for index, x in enumerate(range(-16, 14, 2)):
        base29.base.add_box('iter31_road_curb_top_{:02d}'.format(index), (x, 0.72, 0.18),
                            (1.85, 0.20, 0.22), (0.0, 0.0, 0.0), curb, target, 0.02)

    # Right hardstand and a half-destroyed low building.
    base29.base.add_box('iter31_right_hardstand', (16.0, 10.2, 0.08), (10.5, 8.0, 0.16),
                        (0.0, 0.0, 0.0), pad, target, 0.025)
    base29.base.add_box('iter31_right_house_wall', (17.0, 12.3, 1.5), (5.6, 0.35, 2.8),
                        (0.10, -0.08, 0.04), concrete, target, 0.06)
    base29.base.add_box('iter31_right_house_side', (19.5, 10.4, 1.3), (0.35, 4.0, 2.5),
                        (-0.12, 0.08, -0.06), raw, target, 0.06)
    base29.base.irregular_slab('iter31_right_house_broken_roof', (16.7, 11.2, 2.9),
                               4.4, 3.2, 0.24, (0.18, -0.22, 0.14), raw, brick, target)



def add_ground_details(target, templates):
    """Add one instanced-style mesh of dry/green grass blades around the ruins."""
    dry = ensure_flat_material('iter31_dry_grass', (0.30, 0.22, 0.09), 0.98)
    green = ensure_flat_material('iter31_green_grass', (0.10, 0.22, 0.07), 0.96)
    vertices = []
    faces = []
    material_ids = []
    random.seed(31313)
    for index in range(1900):
        if index < 1150:
            x = random.uniform(-17.5, 9.0)
            y = random.uniform(-7.8, 0.35)
        elif index < 1650:
            x = random.uniform(-17.0, -5.5)
            y = random.uniform(4.0, 13.5)
        else:
            x = random.uniform(8.0, 12.0)
            y = random.uniform(4.0, 8.5)
        # Keep hardstand, roadway and the protected head openings readable.
        if (0.65 < y < 3.45) or (11.8 < x < 14.6 and 2.5 < y < 9.5):
            continue
        if 10.5 < x < 21.5 and 6.0 < y < 14.4:
            continue
        height = random.uniform(0.18, 0.62)
        width = random.uniform(0.025, 0.075)
        lean_x = random.uniform(-0.12, 0.12)
        lean_y = random.uniform(-0.12, 0.12)
        base = len(vertices)
        vertices.extend(((x - width, y, 0.24), (x + width, y, 0.24),
                         (x + lean_x, y + lean_y, 0.24 + height),
                         (x, y - width, 0.24), (x, y + width, 0.24),
                         (x + lean_x, y + lean_y, 0.24 + height * 0.92)))
        faces.extend(((base, base + 1, base + 2), (base + 3, base + 4, base + 5)))
        mat_index = 1 if index % 7 in (0, 1) else 0
        material_ids.extend((mat_index, mat_index))
    mesh = bpy.data.meshes.new('iter31_ground_grass_mesh')
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(dry)
    mesh.materials.append(green)
    for poly, mat_index in zip(mesh.polygons, material_ids):
        poly.material_index = mat_index
    grass = bpy.data.objects.new('iter31_ground_grass', mesh)
    target.objects.link(grass)

def scale_inherited_trees():
    """Keep the previous tree meshes, correcting only their scene scale."""
    changed = 0
    for obj in bpy.data.objects:
        if not obj.name.startswith('iter07_tree_'):
            continue
        obj.scale = tuple(float(value) * 0.24 for value in obj.scale)
        changed += 1
    return changed

def tune_reference_camera(scene):
    camera = scene.camera or bpy.data.objects.get('uav_oblique_nadir_camera')
    if camera is None:
        bpy.ops.object.camera_add()
        camera = bpy.context.object
    camera.name = 'uav_reference_nadir_camera'
    camera.location = (1.0, -7.0, 64.0)
    camera.data.type = 'PERSP'
    camera.data.lens = 52.0
    camera.data.sensor_width = 32.0
    camera.data.dof.use_dof = False
    target = Vector((1.0, 3.2, 0.0))
    camera.rotation_euler = (target - camera.location).to_track_quat('-Z', 'Y').to_euler()
    scene.camera = camera
    scene['composition_reference'] = 'supplied post-earthquake nadir aerial photograph'
    scene['layout_zones'] = 'foreground collapsed main building; middle L road and walkway; left upper ruin; right hardstand and low house'
    scene['camera_reference'] = 'near-nadir perspective, 1:1 metre scale, no image compositing'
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
    print('LINEAGE_GUARD', validate_current_scene('iteration_31_topdown_reference'))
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
    add_reference_layout(target, concrete, raw, brick, metal, wood)
    add_ground_details(target, templates)
    scaled_trees = scale_inherited_trees()
    base29.add_collapsed_bay(target, concrete, raw, brick, metal, wood)
    add_foreground_collapse_band(target, templates)
    for index in range(4):
        add_victim_cavity(index, target, templates, raw, brick)
    scene = bpy.context.scene
    tune_reference_camera(scene)
    validate_victim_projection(scene)
    configure(scene)
    scene['iteration'] = 'v3.1.0-iteration-31-topdown-reference'
    scene['right_context_change'] = 'reference-aligned four-zone layout with continuous structural collapse'
    scene['victim_visibility_change'] = 'real MakeHuman victims in foreground collapse cavities; prior tree assets preserved'
    scene['victim_occlusion_target'] = '50-70 percent torso/legs covered; head/near shoulder opening'
    scene['rescue_personnel_preserved'] = True
    scene['inherited_tree_instances_scaled'] = scaled_trees
    scene['missing_image_fallbacks'] = missing_images
    scene['scene_lineage_input'] = str(INPUT)
    OUTDIR.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))
    bpy.ops.render.render(write_still=True)
    print('ITER31_RENDER', OUTPUT)
    print('ITER31_BLEND', BLEND)
    print('ITER31_OBJECTS', len(bpy.data.objects))


if __name__ == '__main__':
    main()
