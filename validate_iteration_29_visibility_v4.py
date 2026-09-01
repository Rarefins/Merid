"""Measure trapped-victim visibility for iteration 29 using Cycles masks.

Run only after `iteration_29_integrated_ruins_v3.py` has produced its Blend.
The server has no usable headless EGL path, so both mask renders remain on
Cycles and do not switch to EEVEE.
"""

from pathlib import Path
import json
import re
import sys

import bpy
import numpy as np

PROJECT = Path('/root/autodl-tmp/thermal_sim')
sys.path.insert(0, str(PROJECT))
import generate_dataset as dataset

INPUT = PROJECT / 'output_iteration_29_integrated_ruins_v4' / 'earthquake_rgb_iteration_29_integrated_ruins_v4.blend'
OUTDIR = PROJECT / 'output_iteration_29_integrated_ruins_v4' / 'acceptance'
VISIBLE_MASK = OUTDIR / 'victim_visible_instance.png'
FULL_MASK = OUTDIR / 'victim_unoccluded_instance.png'
REPORT = OUTDIR / 'victim_visibility.json'


def person_instance(name):
    match = re.match(r'^victim_(\d+)_(?:body|clothing)(?:_\d+)?$', name)
    if match:
        return int(match.group(1)) + 1
    match = re.match(
        r'^(?:rescue_helmet|rescue_torso|rescue_lower_leg|rescue_upper_leg|'
        r'rescue_boot|rescue_upper_arm|rescue_forearm|rescue_glove|'
        r'helmet_brim|reflective_vest|reflective_band|rescue)_(\d+)',
        name,
    )
    if match:
        return int(match.group(1)) + 5
    return 0


def classify_people():
    maximum = 0
    for obj in bpy.data.objects:
        if obj.type != 'MESH':
            continue
        instance_id = person_instance(obj.name)
        obj['instance_id'] = instance_id
        obj['semantic_id'] = 1 if instance_id else 0
        maximum = max(maximum, instance_id)
    if maximum < 9:
        raise RuntimeError('expected four victims and five rescuers, max instance={}'.format(maximum))
    return maximum


def configure_cycles_masks(scene):
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'GPU'
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 1
    scene.render.resolution_x = 960
    scene.render.resolution_y = 600
    scene.render.resolution_percentage = 100
    scene.render.image_settings.color_mode = 'RGBA'
    scene.view_settings.view_transform = 'Standard'
    # The enum changed between Blender 3.x and 5.x. Display transforms must not
    # abort a numerically valid instance-mask render.
    for look in ('AgX - Medium High Contrast', 'Medium High Contrast', 'None'):
        try:
            scene.view_settings.look = look
            break
        except Exception:
            continue
    addon = bpy.context.preferences.addons.get('cycles')
    if addon:
        addon.preferences.compute_device_type = 'OPTIX'
        addon.preferences.get_devices()
        for device in addon.preferences.devices:
            device.use = device.type != 'CPU'


def write_report(visible_mask, full_mask):
    rows = []
    passed = True
    for instance_id in range(1, 5):
        visible_pixels = int(np.count_nonzero(visible_mask == instance_id))
        full_pixels = int(np.count_nonzero(full_mask == instance_id))
        visible_fraction = visible_pixels / max(1, full_pixels)
        accepted = (
            visible_pixels >= 24
            and full_pixels > 0
            and 0.30 <= visible_fraction <= 0.50
        )
        rows.append({
            'instance_id': instance_id,
            'role': 'trapped_victim',
            'visible_pixels': visible_pixels,
            'unoccluded_pixels': full_pixels,
            'visible_fraction': round(float(visible_fraction), 6),
            'occlusion_fraction': round(float(1.0 - visible_fraction), 6),
            'target_visible_fraction': [0.30, 0.50],
            'target_occlusion_fraction': [0.50, 0.70],
            'accepted': bool(accepted),
        })
        passed = passed and accepted
    payload = {
        'scene': str(INPUT),
        'engine': 'Cycles OptiX',
        'resolution': [960, 600],
        'all_victims_accepted': bool(passed),
        'victims': rows,
    }
    OUTDIR.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(payload, ensure_ascii=True, indent=2) + '\n', encoding='utf-8')
    print('ITER29_V4_VISIBILITY_REPORT', json.dumps(payload, sort_keys=True))
    return passed

def render_per_victim_unoccluded_mask(scene, person_count):
    people = [obj for obj in bpy.data.objects if obj.type == 'MESH' and int(obj.get('semantic_id', 0)) == 1]
    hidden_snapshot = {obj.name: bool(obj.hide_render) for obj in people}
    height = int(scene.render.resolution_y * scene.render.resolution_percentage / 100)
    width = int(scene.render.resolution_x * scene.render.resolution_percentage / 100)
    full_mask = np.zeros((height, width), dtype=np.uint16)
    try:
        for target_id in range(1, 5):
            for obj in people:
                obj.hide_render = hidden_snapshot[obj.name] or int(obj.get('instance_id', 0)) != target_id
            decoded = dataset.decode_instance_map(dataset.render_property_pass('instance', person_count, hide_non_people=True), person_count)
            full_mask[decoded == target_id] = target_id
    finally:
        for obj in people:
            obj.hide_render = hidden_snapshot[obj.name]
    return full_mask


def main():
    if not INPUT.exists():
        raise FileNotFoundError(INPUT)
    bpy.ops.wm.open_mainfile(filepath=str(INPUT))
    scene = bpy.context.scene
    person_count = classify_people()
    configure_cycles_masks(scene)
    visible_rgb = dataset.render_property_pass('instance', person_count)
    visible_mask = dataset.decode_instance_map(visible_rgb, person_count)
    full_mask = render_per_victim_unoccluded_mask(scene, person_count)
    dataset.write_grayscale_png(VISIBLE_MASK, visible_mask)
    dataset.write_grayscale_png(FULL_MASK, full_mask)
    passed = write_report(visible_mask, full_mask)
    print('ITER29_V4_VISIBILITY_ACCEPTED', passed)
    if not passed:
        raise RuntimeError('Iteration 29 victim visibility gate failed; inspect {}'.format(REPORT))


if __name__ == '__main__':
    main()
