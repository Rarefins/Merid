# Iteration 30: optional licensed scan assets on iteration-29 lineage.

from pathlib import Path
import json
import math
import sys

import bpy
from mathutils import Vector

PROJECT = Path('/root/autodl-tmp/thermal_sim')
sys.path.insert(0, str(PROJECT))
import iteration_29_integrated_ruins_v3 as base30
from scene_lineage_guard_strict import validate_current_scene

INPUT = PROJECT / 'output_iteration_29_integrated_ruins_v3' / 'earthquake_rgb_iteration_29_integrated_ruins_v3.blend'
OUTDIR = PROJECT / 'output_iteration_30_asset_backed_ruins'
OUTPUT = OUTDIR / 'earthquake_rgb_iteration_30_asset_backed_ruins.png'
BLEND = OUTDIR / 'earthquake_rgb_iteration_30_asset_backed_ruins.blend'
ASSET_ROOT = PROJECT / 'assets' / 'external' / 'blenderkit'

ASSETS = (
    {'id': '930f3a3b-b6c3-4971-ab86-ce65c93b2a3c', 'name': 'Scan Pile of rubble',
     'license': 'cc_zero', 'role': 'near_camera_cavity_detail',
     'placement': (10.8, -4.0, 0.12), 'scale': 0.82, 'yaw': math.radians(-12.0)},
    {'id': '7d340c6e-a809-41c9-b3b9-5c325f929aa4', 'name': 'Scan Pile of rubble',
     'license': 'cc_zero', 'role': 'right_transition_mound',
     'placement': (15.7, -0.4, 0.10), 'scale': 1.05, 'yaw': math.radians(18.0)},
    {'id': '853f291b-6f22-4900-9979-75826dac8c27', 'name': 'Scan Rubble ruins',
     'license': 'cc_zero', 'role': 'ground_transition_strip',
     'placement': (12.0, 4.7, 0.08), 'scale': 1.25, 'yaw': math.radians(-26.0)},
)


def target_collection():
    value = bpy.data.collections.get('ITER30_LICENSED_SCAN_ASSETS')
    if value is None:
        value = bpy.data.collections.new('ITER30_LICENSED_SCAN_ASSETS')
        bpy.context.scene.collection.children.link(value)
    return value


def candidate_path(asset_id):
    for extension in ('.blend', '.glb', '.gltf', '.fbx'):
        path = ASSET_ROOT / (asset_id + extension)
        if path.exists():
            return path
    return None


def append_blend(path, target, asset_id):
    with bpy.data.libraries.load(str(path), link=False) as (data_from, data_to):
        data_to.objects = list(data_from.objects)
    imported = []
    for obj in data_to.objects:
        if obj is None:
            continue
        for current in list(obj.users_collection):
            current.objects.unlink(obj)
        target.objects.link(obj)
        obj['external_asset_id'] = asset_id
        imported.append(obj)
    return imported


def import_asset(path, target, asset):
    before = set(bpy.data.objects)
    if path.suffix.lower() == '.blend':
        imported = append_blend(path, target, asset['id'])
    elif path.suffix.lower() in ('.glb', '.gltf'):
        bpy.ops.import_scene.gltf(filepath=str(path))
        imported = [obj for obj in bpy.data.objects if obj not in before]
    elif path.suffix.lower() == '.fbx':
        bpy.ops.import_scene.fbx(filepath=str(path), automatic_bone_orientation=False)
        imported = [obj for obj in bpy.data.objects if obj not in before]
    else:
        raise RuntimeError('unsupported asset extension: {}'.format(path.suffix))
    location = Vector(asset['placement'])
    for obj in imported:
        obj.location += location
        obj.scale = tuple(float(value) * asset['scale'] for value in obj.scale)
        obj.rotation_euler.z += asset['yaw']
        obj['asset_role'] = asset['role']
        obj['thermal_material_class'] = 'rubble_concrete_brick_mixed'
        obj['asset_license'] = asset['license']
    return len(imported)


def hide_legacy_proxy_geometry():
    for obj in bpy.data.objects:
        if obj.name.startswith('victim_') and obj.name.endswith(('_head', '_head_fixed', '_neck_fixed')):
            obj.hide_render = True
            obj.hide_viewport = True


def configure(scene):
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'GPU'
    scene.cycles.samples = 192
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.008
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 10
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1200
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.color_depth = '8'
    scene.render.filepath = str(OUTPUT)
    for look in ('AgX - Medium High Contrast', 'Medium High Contrast', 'None'):
        try:
            scene.view_settings.look = look
            break
        except Exception:
            continue


def main():
    if not INPUT.exists():
        raise FileNotFoundError(INPUT)
    bpy.ops.wm.open_mainfile(filepath=str(INPUT))
    lineage = validate_current_scene('iteration_30_asset_backed_ruins')
    target = target_collection()
    imported = []
    missing = []
    for asset in ASSETS:
        path = candidate_path(asset['id'])
        if path is None:
            missing.append(asset['id'])
            continue
        imported.append({'id': asset['id'], 'path': str(path),
                         'objects': import_asset(path, target, asset)})
    hide_legacy_proxy_geometry()
    scene = bpy.context.scene
    configure(scene)
    scene['iteration'] = 'v3.0.0-iteration-30-asset-backed-ruins'
    scene['asset_intake'] = json.dumps({'imported': imported, 'missing': missing}, ensure_ascii=True)
    scene['asset_intake_status'] = 'complete' if not missing else 'waiting_authenticated_download'
    scene['asset_source_policy'] = 'licensed scanned components supplement structural causal collapse'
    scene['lineage_input'] = str(INPUT)
    OUTDIR.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))
    bpy.ops.render.render(write_still=True)
    print('ITER30_LINEAGE', lineage)
    print('ITER30_IMPORTED', imported)
    print('ITER30_MISSING', missing)
    print('ITER30_RENDER', OUTPUT)
    print('ITER30_BLEND', BLEND)


if __name__ == '__main__':
    main()
