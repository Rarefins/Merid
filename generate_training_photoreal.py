"""Render one asset-backed earthquake scene with aligned training outputs.

The RGB image is rendered with the asset-backed Cycles scene builder. Property
passes and masks reuse the exact camera and geometry in EEVEE, then the shared
thermal physics/sensor code produces LWIR and lossless DN output.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict

import bpy
import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import generate_dataset as dataset
import generate_photoreal_scene as photoreal


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--resolution-x", type=int, default=1001)
    parser.add_argument("--resolution-y", type=int, default=600)
    parser.add_argument("--samples", type=int, default=192)
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--start-index", type=int, default=0)
    parser.add_argument("--seed", type=int, default=260811)
    return parser.parse_args(argv)


def output_paths(root: Path, sample_id: str) -> Dict[str, Path]:
    return dataset.output_paths(root, sample_id)


def person_instance(name: str) -> int:
    if name == "injured_body" or name == "injured_person_head":
        return 8
    for pattern in (
        r"^(?:rescue_helmet|rescue_torso|rescue_lower_leg|rescue_upper_leg|"
        r"rescue_boot|rescue_upper_arm|rescue_forearm|rescue_glove|"
        r"helmet_brim|reflective_vest|reflective_band)_(\d+)",
    ):
        match = re.match(pattern, name)
        if match:
            return int(match.group(1)) + 1
    return 0


def classify_objects() -> int:
    """Attach thermal and instance metadata to every visible mesh."""
    max_instance = 0
    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        instance_id = person_instance(obj.name)
        max_instance = max(max_instance, instance_id)
        obj["instance_id"] = instance_id
        obj["semantic_id"] = 1 if instance_id else 0
        if instance_id == 8:
            temperature = 33.0 if "head" not in obj.name else 34.2
            emissivity = 0.975
            variation = 0.45
            noise_scale = 7.0
        elif instance_id:
            temperature = 30.0 if "reflective" in obj.name else 32.0
            emissivity = 0.94 if "helmet" not in obj.name else 0.90
            variation = 0.8
            noise_scale = 8.0
        elif "rebar" in obj.name or "metal" in obj.name or "barrier" in obj.name:
            temperature, emissivity, variation, noise_scale = 23.0, 0.78, 1.2, 9.0
        elif "wood" in obj.name or "timber" in obj.name:
            temperature, emissivity, variation, noise_scale = 21.0, 0.91, 1.0, 8.0
        else:
            temperature, emissivity, variation, noise_scale = 19.0, 0.92, 2.0, 6.0
        obj["thermal_temp_c"] = temperature
        obj["thermal_emissivity"] = emissivity
        obj["thermal_variation_c"] = variation
        obj["thermal_noise_scale"] = noise_scale
    return max_instance


def render_rgb(scene: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(path)
    scene.render.engine = "CYCLES"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    bpy.ops.render.render(write_still=True)


def camera_metadata(scene: Any, width: int, height: int) -> Dict[str, Any]:
    camera = scene.camera
    horizontal_fov = 2.0 * math.atan(camera.data.sensor_width / (2.0 * camera.data.lens))
    location = camera.matrix_world.translation
    target_distance = float(location.length)
    gsd = 2.0 * target_distance * math.tan(horizontal_fov / 2.0) / width
    return {
        "altitude_m": float(location.z),
        "off_nadir_deg": 0.0,
        "azimuth_deg": float(math.degrees(math.atan2(location.y, location.x))),
        "horizontal_fov_deg": float(math.degrees(horizontal_fov)),
        "estimated_center_gsd_m_per_px": gsd,
        "intrinsics_px": {
            "fx": width / (2.0 * math.tan(horizontal_fov / 2.0)),
            "fy": width / (2.0 * math.tan(horizontal_fov / 2.0)),
            "cx": width / 2.0,
            "cy": height / 2.0,
        },
        "camera_to_world": [
            [float(camera.matrix_world[row][column]) for column in range(4)]
            for row in range(4)
        ],
    }


def render_one(args: argparse.Namespace, root: Path, sample_id: str, sample_seed: int) -> Dict[str, Any]:
    import random

    random.seed(sample_seed)
    paths = output_paths(root, sample_id)
    scene = photoreal.build_scene(
        SimpleNamespace(
            engine="CYCLES",
            resolution_x=args.resolution_x,
            resolution_y=args.resolution_y,
            samples=args.samples,
            output=str(paths["rgb"]),
            save_blend=False,
        )
    )
    width, height = args.resolution_x, args.resolution_y
    person_count = classify_objects()
    render_rgb(scene, paths["rgb"])

    # Property passes reuse the exact scene/camera; EEVEE keeps scalar passes fast.
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 1
    temperature = dataset.render_property_pass("temperature", person_count)[:, :, 0]
    emissivity = dataset.render_property_pass("emissivity", person_count)[:, :, 0]
    depth = dataset.render_property_pass("depth", person_count)[:, :, 0]
    visible_rgb = dataset.render_property_pass("instance", person_count)
    full_rgb = dataset.render_property_pass("instance", person_count, hide_non_people=True)
    visible_mask = dataset.decode_instance_map(visible_rgb, person_count)
    full_mask = dataset.decode_instance_map(full_rgb, person_count)
    temperature_k = np.clip(
        dataset.THERMAL_MIN_K + temperature * (dataset.THERMAL_MAX_K - dataset.THERMAL_MIN_K),
        dataset.THERMAL_MIN_K,
        dataset.THERMAL_MAX_K,
    ).astype(np.float32)
    emissivity = np.clip(emissivity, 0.0, 1.0).astype(np.float32)
    depth_m = np.clip(depth * dataset.DEPTH_MAX_M, 0.0, dataset.DEPTH_MAX_M).astype(np.float32)
    lut = dataset.BlackbodyBandLUT(dataset.Bandpass())
    transmission = dataset.atmospheric_transmission(depth_m, 0.0008)
    ideal = dataset.at_sensor_radiance(temperature_k, emissivity, transmission, 293.15, 298.15, lut)
    sensor = dataset.simulate_sensor(ideal, lut, dataset.SensorConfig(), temporal_seed=sample_seed)
    dataset.write_grayscale_png(paths["thermal"], sensor["display"])
    dataset.write_grayscale_png(paths["thermal_dn"], sensor["dn"])
    dataset.write_grayscale_png(paths["instance_mask"], visible_mask)
    dataset.write_grayscale_png(paths["person_mask"], (visible_mask > 0).astype(np.uint8) * 255)
    for name, array in (("temperature", temperature_k), ("emissivity", emissivity), ("depth", depth_m), ("radiance", sensor["sensor_radiance"])):
        paths[name].parent.mkdir(parents=True, exist_ok=True)
        np.save(paths[name], np.asarray(array, dtype=np.float32))
    people = [{"instance_id": index, "pose": "standing" if index < 8 else "lying"} for index in range(1, person_count + 1)]
    labels, annotations = dataset.boxes_from_masks(
        visible_mask, full_mask, people, {"min_visible_pixels": 12, "min_visible_fraction": 0.15}
    )
    dataset.write_label(paths["label"], labels)
    metadata = {
        "schema_version": 1,
        "sample_id": sample_id,
        "sample_seed": sample_seed,
        "resolution": [width, height],
        "files": dataset.relative_paths(paths, root),
        "camera": camera_metadata(scene, width, height),
        "scene": {"scene_builder": "asset_backed_photoreal_scene", "people": people, "mesh_object_count": sum(obj.type == "MESH" for obj in bpy.data.objects)},
        "environment": {"air_temperature_c": 25.0, "reflected_temperature_c": 20.0, "extinction_per_m": 0.0008, "transmission_min": float(np.min(transmission)), "transmission_max": float(np.max(transmission))},
        "physics": {"model": "tau*(epsilon*B_band(T)+(1-epsilon)*B_band(T_refl))+(1-tau)*B_band(T_atm)", "temperature_range_k": [float(np.min(temperature_k)), float(np.max(temperature_k))], "emissivity_range": [float(np.min(emissivity)), float(np.max(emissivity))], "depth_range_m": [float(np.min(depth_m)), float(np.max(depth_m))]},
        "sensor": sensor["metadata"],
        "annotations": annotations,
        "accepted_person_count": sum(annotation["accepted"] for annotation in annotations),
    }
    dataset.write_json(paths["metadata"], metadata)
    return metadata


def main() -> None:
    args = parse_args()
    if args.count <= 0 or args.start_index < 0:
        raise ValueError("count must be positive and start-index non-negative")
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=True)
    results = []
    for index in range(args.start_index, args.start_index + args.count):
        sample_id = f"{index:06d}"
        metadata = render_one(args, root, sample_id, args.seed + index * 1009)
        results.append(metadata)
        print(json.dumps({"sample_id": sample_id, "people": len(metadata["annotations"]), "accepted": metadata["accepted_person_count"]}, sort_keys=True))
    dataset.rebuild_manifest(root)
    dataset.write_json(root / "provenance.json", {"scene_builder": "generate_photoreal_scene.py", "rgb_engine": "Cycles CUDA", "property_engine": "EEVEE", "resolution": [args.resolution_x, args.resolution_y], "samples": args.samples, "count": args.count, "seed": args.seed})
    print(json.dumps({"output": str(root), "samples": len(results), "accepted": sum(item["accepted_person_count"] for item in results)}, indent=2))


if __name__ == "__main__":
    main()
