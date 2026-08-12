"""Generate paired RGB/LWIR earthquake-search data in Blender.

Run with Blender, for example:

    blender -b --python generate_dataset.py -- \
        --config config/default.json --samples 3 --output output_smoke

Blender renders geometry-derived property maps. Long-wave radiance and sensor
effects are computed afterward by ``thermal_physics`` and ``thermal_sensor``.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence, Tuple

import bpy
import numpy as np
from mathutils import Vector


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from dataset_io import write_grayscale_png, write_json
from thermal_physics import (
    Bandpass,
    BlackbodyBandLUT,
    at_sensor_radiance,
    atmospheric_transmission,
)
from thermal_sensor import SensorConfig, simulate_sensor


PERSON_CLASS_ID = 0
THERMAL_MIN_K = 220.0
THERMAL_MAX_K = 380.0
DEPTH_MAX_M = 180.0


def parse_args() -> argparse.Namespace:
    arguments = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        default=str(SCRIPT_DIR / "config" / "default.json"),
        help="JSON configuration file",
    )
    parser.add_argument("--samples", type=int, help="override number of samples")
    parser.add_argument("--start-index", type=int, default=0)
    parser.add_argument("--output", help="override output directory")
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="replace individual samples that already exist",
    )
    return parser.parse_args(arguments)


def load_config(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        config = json.load(handle)
    required = {"seed", "num_samples", "render", "camera", "environment", "scene", "materials", "sensor"}
    missing = required - set(config)
    if missing:
        raise ValueError(f"configuration is missing keys: {sorted(missing)}")
    return config


def uniform(rng: random.Random, bounds: Sequence[float]) -> float:
    if len(bounds) != 2 or bounds[1] < bounds[0]:
        raise ValueError(f"invalid range: {bounds}")
    return rng.uniform(float(bounds[0]), float(bounds[1]))


def randint_inclusive(rng: random.Random, bounds: Sequence[int]) -> int:
    if len(bounds) != 2 or bounds[1] < bounds[0]:
        raise ValueError(f"invalid integer range: {bounds}")
    return rng.randint(int(bounds[0]), int(bounds[1]))


def clear_scene() -> None:
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for collection_name in ("meshes", "curves", "materials", "cameras", "lights"):
        collection = getattr(bpy.data, collection_name)
        for block in list(collection):
            collection.remove(block)


def configure_render(config: Dict[str, Any]) -> Tuple[int, int]:
    scene = bpy.context.scene
    width, height = (int(value) for value in config["render"]["resolution"])
    if width < 64 or height < 64:
        raise ValueError("render resolution is unexpectedly small")

    scene.render.engine = (
        "BLENDER_EEVEE_NEXT" if bpy.app.version >= (4, 2, 0) else "BLENDER_EEVEE"
    )
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_depth = "8"
    scene.render.film_transparent = False
    scene.render.use_file_extension = True
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    set_render_samples(int(config["render"].get("rgb_samples", 32)))
    return width, height


def set_render_samples(samples: int) -> None:
    scene = bpy.context.scene
    if hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = samples
    if hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_samples"):
        scene.eevee.taa_samples = samples


def make_visible_material(
    name: str,
    color: Sequence[float],
    roughness: float = 0.8,
    noise_scale: float = 5.0,
):
    material = bpy.data.materials.new(name=name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    nodes.clear()
    base = np.asarray(color[:3], dtype=np.float64)
    coordinates = nodes.new(type="ShaderNodeTexCoord")
    noise = nodes.new(type="ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = noise_scale
    noise.inputs["Detail"].default_value = 4.0
    ramp = nodes.new(type="ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (*np.clip(base * 0.58, 0.0, 1.0), 1.0)
    ramp.color_ramp.elements[1].color = (*np.clip(base * 1.28, 0.0, 1.0), 1.0)
    shader = nodes.new(type="ShaderNodeBsdfPrincipled")
    shader.inputs["Roughness"].default_value = roughness
    bump = nodes.new(type="ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.22
    bump.inputs["Distance"].default_value = 0.08
    output = nodes.new(type="ShaderNodeOutputMaterial")
    links = material.node_tree.links
    links.new(coordinates.outputs["Generated"], noise.inputs["Vector"])
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], shader.inputs["Base Color"])
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    links.new(shader.outputs["BSDF"], output.inputs["Surface"])
    return material


def make_emission_material(name: str, color: Sequence[float]):
    material = bpy.data.materials.new(name=name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    nodes.clear()
    emission = nodes.new(type="ShaderNodeEmission")
    emission.inputs["Color"].default_value = tuple(color)
    emission.inputs["Strength"].default_value = 1.0
    output = nodes.new(type="ShaderNodeOutputMaterial")
    material.node_tree.links.new(emission.outputs["Emission"], output.inputs["Surface"])
    return material


def make_temperature_material(obj, name: str):
    base_k = float(obj["thermal_temp_c"]) + 273.15
    variation_k = float(obj["thermal_variation_c"])
    base_normalized = (base_k - THERMAL_MIN_K) / (THERMAL_MAX_K - THERMAL_MIN_K)
    variation_normalized = variation_k / (THERMAL_MAX_K - THERMAL_MIN_K)

    material = bpy.data.materials.new(name=name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    nodes.clear()
    coordinates = nodes.new(type="ShaderNodeTexCoord")
    noise = nodes.new(type="ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = float(obj["thermal_noise_scale"])
    noise.inputs["Detail"].default_value = 3.0
    center = nodes.new(type="ShaderNodeMath")
    center.operation = "SUBTRACT"
    center.inputs[1].default_value = 0.5
    scale = nodes.new(type="ShaderNodeMath")
    scale.operation = "MULTIPLY"
    scale.inputs[1].default_value = 2.0 * variation_normalized
    add = nodes.new(type="ShaderNodeMath")
    add.operation = "ADD"
    add.inputs[1].default_value = base_normalized
    add.use_clamp = True
    emission = nodes.new(type="ShaderNodeEmission")
    emission.inputs["Strength"].default_value = 1.0
    output = nodes.new(type="ShaderNodeOutputMaterial")
    links = material.node_tree.links
    links.new(coordinates.outputs["Generated"], noise.inputs["Vector"])
    links.new(noise.outputs["Fac"], center.inputs[0])
    links.new(center.outputs[0], scale.inputs[0])
    links.new(scale.outputs[0], add.inputs[0])
    links.new(add.outputs[0], emission.inputs["Color"])
    links.new(emission.outputs["Emission"], output.inputs["Surface"])
    return material


def make_depth_material(name: str):
    material = bpy.data.materials.new(name=name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    nodes.clear()
    camera_data = nodes.new(type="ShaderNodeCameraData")
    divide = nodes.new(type="ShaderNodeMath")
    divide.operation = "DIVIDE"
    divide.inputs[1].default_value = DEPTH_MAX_M
    divide.use_clamp = True
    emission = nodes.new(type="ShaderNodeEmission")
    emission.inputs["Strength"].default_value = 1.0
    output = nodes.new(type="ShaderNodeOutputMaterial")
    links = material.node_tree.links
    links.new(camera_data.outputs["View Distance"], divide.inputs[0])
    links.new(divide.outputs[0], emission.inputs["Color"])
    links.new(emission.outputs["Emission"], output.inputs["Surface"])
    return material


def sample_material(config: Dict[str, Any], key: str, rng: random.Random) -> Dict[str, float]:
    values = config["materials"][key]
    return {
        "temperature_c": uniform(rng, values["temperature_c"]),
        "emissivity": uniform(rng, values["emissivity"]),
        "variation_c": uniform(rng, values.get("variation_c", [0.0, 0.0])),
        "noise_scale": uniform(rng, values.get("noise_scale", [3.0, 10.0])),
    }


def mark_thermal_object(
    obj,
    properties: Dict[str, float],
    visible_material,
    material_key: str,
    instance_id: int = 0,
    semantic_id: int = 0,
) -> None:
    obj["thermal_temp_c"] = float(properties["temperature_c"])
    obj["thermal_emissivity"] = float(properties["emissivity"])
    obj["thermal_variation_c"] = float(properties["variation_c"])
    obj["thermal_noise_scale"] = float(properties["noise_scale"])
    obj["material_key"] = material_key
    obj["instance_id"] = int(instance_id)
    obj["semantic_id"] = int(semantic_id)
    obj.data.materials.clear()
    obj.data.materials.append(visible_material)


def add_bevel(obj, width: float = 0.06, segments: int = 2) -> None:
    modifier = obj.modifiers.new(name="edge_softening", type="BEVEL")
    modifier.width = width
    modifier.segments = segments


def create_ground(
    scene_size: float,
    rng: random.Random,
    thermal_config: Dict[str, Any],
    visible_material,
):
    subdivisions = 38
    vertices = []
    faces = []
    for row in range(subdivisions + 1):
        y = -scene_size / 2.0 + scene_size * row / subdivisions
        for column in range(subdivisions + 1):
            x = -scene_size / 2.0 + scene_size * column / subdivisions
            z = (
                0.14 * math.sin(x * 0.16)
                + 0.10 * math.cos(y * 0.13)
                + 0.05 * math.sin((x + y) * 0.41)
                + rng.uniform(-0.035, 0.035)
            )
            vertices.append((x, y, z))
    stride = subdivisions + 1
    for row in range(subdivisions):
        for column in range(subdivisions):
            lower_left = row * stride + column
            faces.append(
                (
                    lower_left,
                    lower_left + 1,
                    lower_left + stride + 1,
                    lower_left + stride,
                )
            )
    mesh = bpy.data.meshes.new("terrain_mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    ground = bpy.data.objects.new("terrain", mesh)
    bpy.context.collection.objects.link(ground)
    mark_thermal_object(ground, thermal_config, visible_material, "soil")
    return ground


def create_box(
    name: str,
    location: Sequence[float],
    dimensions: Sequence[float],
    rotation: Sequence[float],
    properties: Dict[str, float],
    visible_material,
    material_key: str,
    bevel: float = 0.04,
):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=tuple(location), rotation=tuple(rotation))
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = tuple(dimensions)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel > 0:
        add_bevel(obj, min(bevel, min(dimensions) * 0.2))
    mark_thermal_object(obj, properties, visible_material, material_key)
    return obj


def create_collapsed_building(
    center: Tuple[float, float],
    rng: random.Random,
    config: Dict[str, Any],
    materials: Dict[str, Any],
) -> List[Any]:
    objects = []
    cx, cy = center
    width = rng.uniform(7.0, 12.0)
    depth = rng.uniform(6.0, 10.0)
    floors = rng.randint(3, 6)
    base_rotation = rng.uniform(-math.pi, math.pi)
    slab_index = 0
    for floor in range(floors):
        for _ in range(rng.randint(3, 5)):
            piece_width = width * rng.uniform(0.26, 0.58)
            piece_depth = depth * rng.uniform(0.24, 0.56)
            slab = create_box(
                f"fractured_slab_{slab_index}",
                (
                    cx + rng.uniform(-width * 0.34, width * 0.34),
                    cy + rng.uniform(-depth * 0.34, depth * 0.34),
                    0.15 + floor * 0.22 + rng.uniform(-0.10, 0.16),
                ),
                (piece_width, piece_depth, rng.uniform(0.18, 0.30)),
                (
                    rng.uniform(-0.30, 0.30),
                    rng.uniform(-0.30, 0.30),
                    base_rotation + rng.uniform(-0.75, 0.75),
                ),
                sample_material(config, "concrete", rng),
                materials["concrete"],
                "concrete",
                bevel=0.055,
            )
            objects.append(slab)
            slab_index += 1

    for index in range(rng.randint(9, 16)):
        length = rng.uniform(1.8, 5.5)
        beam = create_box(
            f"collapsed_beam_{index}",
            (
                cx + rng.uniform(-width * 0.6, width * 0.6),
                cy + rng.uniform(-depth * 0.6, depth * 0.6),
                rng.uniform(0.18, 1.35),
            ),
            (length, rng.uniform(0.16, 0.38), rng.uniform(0.16, 0.38)),
            (
                rng.uniform(-0.55, 0.55),
                rng.uniform(-0.55, 0.55),
                rng.uniform(-math.pi, math.pi),
            ),
            sample_material(config, "concrete", rng),
            materials["concrete"],
            "concrete",
            bevel=0.035,
        )
        objects.append(beam)

    for index in range(rng.randint(30, 48)):
        angle = rng.uniform(0, 2 * math.pi)
        radius = rng.uniform(1.0, max(width, depth) * 0.95)
        x = cx + math.cos(angle) * radius
        y = cy + math.sin(angle) * radius
        dimensions = (
            rng.uniform(0.20, 1.8),
            rng.uniform(0.18, 1.5),
            rng.uniform(0.10, 0.58),
        )
        material_key = "brick" if rng.random() < 0.28 else "concrete"
        debris = create_box(
            f"building_debris_{index}",
            (x, y, max(0.08, dimensions[2] / 2.0)),
            dimensions,
            tuple(rng.uniform(-0.8, 0.8) for _ in range(3)),
            sample_material(config, material_key, rng),
            materials[material_key],
            material_key,
            bevel=0.05,
        )
        objects.append(debris)

    for index in range(rng.randint(6, 12)):
        length = rng.uniform(1.0, 3.5)
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=10,
            radius=0.035,
            depth=length,
            location=(
                cx + rng.uniform(-width / 2, width / 2),
                cy + rng.uniform(-depth / 2, depth / 2),
                rng.uniform(0.4, 1.5),
            ),
            rotation=(rng.uniform(0.1, 1.4), rng.uniform(0.1, 1.4), rng.uniform(-math.pi, math.pi)),
        )
        rebar = bpy.context.object
        rebar.name = f"exposed_rebar_{index}"
        mark_thermal_object(
            rebar,
            sample_material(config, "steel", rng),
            materials["steel"],
            "steel",
        )
        objects.append(rebar)
    return objects


def create_scattered_rubble(
    count: int,
    radius: float,
    rng: random.Random,
    config: Dict[str, Any],
    materials: Dict[str, Any],
) -> None:
    for index in range(count):
        angle = rng.uniform(0, 2 * math.pi)
        distance = radius * math.sqrt(rng.random())
        x, y = math.cos(angle) * distance, math.sin(angle) * distance
        if rng.random() < 0.20:
            size = np.array(
                [rng.uniform(1.5, 4.5), rng.uniform(0.12, 0.36), rng.uniform(0.10, 0.32)]
            )
        else:
            size = np.array(
                [rng.uniform(0.15, 1.45), rng.uniform(0.15, 1.25), rng.uniform(0.08, 0.60)]
            )
        key = rng.choices(["concrete", "brick", "wood"], weights=[0.62, 0.25, 0.13])[0]
        create_box(
            f"scattered_rubble_{index}",
            (x, y, float(size[2] / 2.0)),
            size,
            tuple(rng.uniform(-1.1, 1.1) for _ in range(3)),
            sample_material(config, key, rng),
            materials[key],
            key,
            bevel=0.035,
        )


def transform_point(point: Sequence[float], origin: Vector, yaw: float) -> Vector:
    x, y, z = point
    return origin + Vector(
        (
            math.cos(yaw) * x - math.sin(yaw) * y,
            math.sin(yaw) * x + math.cos(yaw) * y,
            z,
        )
    )


def create_ellipsoid(
    name: str,
    center: Vector,
    scale: Sequence[float],
    properties: Dict[str, float],
    visible_material,
    instance_id: int,
):
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=16,
        ring_count=8,
        radius=1.0,
        location=center,
    )
    obj = bpy.context.object
    obj.name = name
    obj.scale = tuple(scale)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    mark_thermal_object(
        obj,
        properties,
        visible_material,
        "person_skin" if "head" in name else "person_clothing",
        instance_id=instance_id,
        semantic_id=1,
    )
    return obj


def create_limb(
    name: str,
    start: Vector,
    end: Vector,
    radius: float,
    properties: Dict[str, float],
    visible_material,
    instance_id: int,
    material_key: str = "person_clothing",
):
    direction = end - start
    length = direction.length
    if length <= 1e-6:
        raise ValueError("limb endpoints are identical")
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=12,
        radius=radius,
        depth=length,
        location=(start + end) * 0.5,
    )
    obj = bpy.context.object
    obj.name = name
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = Vector((0.0, 0.0, 1.0)).rotation_difference(direction.normalized())
    mark_thermal_object(
        obj,
        properties,
        visible_material,
        material_key,
        instance_id=instance_id,
        semantic_id=1,
    )
    return obj


def create_person(
    instance_id: int,
    location: Sequence[float],
    pose: str,
    yaw: float,
    rng: random.Random,
    config: Dict[str, Any],
    materials: Dict[str, Any],
    rescue_worker: bool = False,
) -> Dict[str, Any]:
    origin = Vector(location)
    skin = sample_material(config, "person_skin", rng)
    clothing = sample_material(config, "person_clothing", rng)
    skin_material = materials["person_skin"]
    clothing_material = (
        materials["person_clothing"][-1]
        if rescue_worker
        else rng.choice(materials["person_clothing"])
    )

    if pose == "lying":
        joints = {
            "hip": (-0.15, 0.0, 0.20),
            "shoulder": (0.42, 0.0, 0.24),
            "head": (0.72, 0.0, 0.27),
            "left_elbow": (0.25, 0.34, 0.18),
            "left_hand": (0.52, 0.54, 0.14),
            "right_elbow": (0.18, -0.34, 0.18),
            "right_hand": (-0.05, -0.53, 0.13),
            "left_knee": (-0.55, 0.18, 0.18),
            "left_foot": (-0.90, 0.30, 0.12),
            "right_knee": (-0.53, -0.18, 0.18),
            "right_foot": (-0.92, -0.25, 0.12),
        }
    elif pose == "sitting":
        joints = {
            "hip": (0.0, 0.0, 0.42),
            "shoulder": (0.0, 0.0, 0.93),
            "head": (0.0, 0.0, 1.24),
            "left_elbow": (0.12, 0.32, 0.72),
            "left_hand": (0.36, 0.32, 0.48),
            "right_elbow": (0.12, -0.32, 0.72),
            "right_hand": (0.36, -0.32, 0.48),
            "left_knee": (0.44, 0.18, 0.38),
            "left_foot": (0.54, 0.18, 0.08),
            "right_knee": (0.44, -0.18, 0.38),
            "right_foot": (0.54, -0.18, 0.08),
        }
    elif pose == "standing":
        joints = {
            "hip": (0.0, 0.0, 0.88),
            "shoulder": (0.0, 0.0, 1.34),
            "head": (0.0, 0.0, 1.62),
            "left_elbow": (0.10, 0.27, 1.12),
            "left_hand": (0.18, 0.34, 0.88),
            "right_elbow": (-0.08, -0.27, 1.10),
            "right_hand": (0.10, -0.34, 0.86),
            "left_knee": (0.02, 0.11, 0.47),
            "left_foot": (0.13, 0.13, 0.08),
            "right_knee": (-0.02, -0.11, 0.47),
            "right_foot": (-0.10, -0.13, 0.08),
        }
    elif pose == "half_buried":
        joints = {
            "hip": (-0.18, 0.0, 0.08),
            "shoulder": (0.25, 0.0, 0.16),
            "head": (0.53, 0.0, 0.23),
            "left_elbow": (0.15, 0.30, 0.12),
            "left_hand": (0.42, 0.45, 0.10),
            "right_elbow": (0.05, -0.22, 0.08),
            "right_hand": (-0.16, -0.35, 0.06),
            "left_knee": (-0.45, 0.13, -0.04),
            "left_foot": (-0.78, 0.18, -0.10),
            "right_knee": (-0.46, -0.13, -0.04),
            "right_foot": (-0.79, -0.20, -0.10),
        }
    else:
        raise ValueError(f"unknown pose: {pose}")

    points = {name: transform_point(point, origin, yaw) for name, point in joints.items()}
    parts = []
    torso_length = (points["shoulder"] - points["hip"]).length
    torso = create_limb(
        f"person_{instance_id}_torso",
        points["hip"],
        points["shoulder"],
        0.17,
        clothing,
        clothing_material,
        instance_id,
    )
    parts.append(torso)
    head = create_ellipsoid(
        f"person_{instance_id}_head",
        points["head"],
        (0.115, 0.095, 0.13),
        skin,
        skin_material,
        instance_id,
    )
    parts.append(head)
    for side in ("left", "right"):
        parts.append(
            create_limb(
                f"person_{instance_id}_{side}_upper_arm",
                points["shoulder"],
                points[f"{side}_elbow"],
                0.055,
                clothing,
                clothing_material,
                instance_id,
            )
        )
        exposed_forearm = rng.random() < 0.55
        parts.append(
            create_limb(
                f"person_{instance_id}_{side}_forearm",
                points[f"{side}_elbow"],
                points[f"{side}_hand"],
                0.047,
                skin if exposed_forearm else clothing,
                skin_material if exposed_forearm else clothing_material,
                instance_id,
                "person_skin" if exposed_forearm else "person_clothing",
            )
        )
        parts.append(
            create_limb(
                f"person_{instance_id}_{side}_thigh",
                points["hip"],
                points[f"{side}_knee"],
                0.075,
                clothing,
                clothing_material,
                instance_id,
            )
        )
        parts.append(
            create_limb(
                f"person_{instance_id}_{side}_lower_leg",
                points[f"{side}_knee"],
                points[f"{side}_foot"],
                0.06,
                clothing,
                clothing_material,
                instance_id,
            )
        )

    for part in parts:
        part["person_pose"] = pose
    return {
        "instance_id": instance_id,
        "pose": pose,
        "location": [float(value) for value in location],
        "yaw_rad": float(yaw),
        "part_count": len(parts),
        "torso_length_m": float(torso_length),
    }


def create_lighting(rng: random.Random) -> Dict[str, float]:
    bpy.ops.object.light_add(type="SUN", location=(20.0, -30.0, 50.0))
    sun = bpy.context.object
    sun.name = "sun"
    sun.rotation_euler = (
        rng.uniform(math.radians(20), math.radians(55)),
        rng.uniform(-0.25, 0.25),
        rng.uniform(-math.pi, math.pi),
    )
    sun.data.energy = rng.uniform(1.2, 1.9)
    sun.data.angle = rng.uniform(math.radians(4), math.radians(12))

    world = bpy.context.scene.world
    if world is None:
        world = bpy.data.worlds.new("World")
        bpy.context.scene.world = world
    world.use_nodes = True
    background = world.node_tree.nodes.get("Background")
    background.inputs["Color"].default_value = (0.48, 0.58, 0.72, 1.0)
    background.inputs["Strength"].default_value = rng.uniform(0.32, 0.48)
    return {
        "sun_energy": float(sun.data.energy),
        "sun_angle_rad": float(sun.data.angle),
        "world_strength": float(background.inputs["Strength"].default_value),
    }


def setup_camera(
    camera_config: Dict[str, Any],
    width: int,
    height: int,
    rng: random.Random,
) -> Dict[str, Any]:
    altitude = uniform(rng, camera_config["altitude_m"])
    off_nadir = math.radians(uniform(rng, camera_config["off_nadir_deg"]))
    azimuth = rng.uniform(-math.pi, math.pi)
    horizontal_offset = altitude * math.tan(off_nadir)
    location = Vector(
        (
            -math.cos(azimuth) * horizontal_offset,
            -math.sin(azimuth) * horizontal_offset,
            altitude,
        )
    )
    target = Vector((0.0, 0.0, 0.0))
    bpy.ops.object.camera_add(location=location)
    camera = bpy.context.object
    camera.name = "uav_camera"
    camera.rotation_euler = (target - location).to_track_quat("-Z", "Y").to_euler()
    camera.data.type = "PERSP"
    camera.data.sensor_fit = "HORIZONTAL"
    camera.data.sensor_width = 36.0
    horizontal_fov = math.radians(uniform(rng, camera_config["horizontal_fov_deg"]))
    camera.data.lens = 0.5 * camera.data.sensor_width / math.tan(horizontal_fov / 2.0)
    camera.data.clip_start = 0.1
    camera.data.clip_end = DEPTH_MAX_M
    bpy.context.scene.camera = camera

    slant_range = float((target - location).length)
    fx = width / (2.0 * math.tan(horizontal_fov / 2.0))
    vertical_fov = 2.0 * math.atan((height / width) * math.tan(horizontal_fov / 2.0))
    gsd_center = 2.0 * slant_range * math.tan(horizontal_fov / 2.0) / width
    matrix = [[float(camera.matrix_world[row][column]) for column in range(4)] for row in range(4)]
    return {
        "altitude_m": float(altitude),
        "off_nadir_deg": float(math.degrees(off_nadir)),
        "azimuth_deg": float(math.degrees(azimuth)),
        "horizontal_fov_deg": float(math.degrees(horizontal_fov)),
        "vertical_fov_deg": float(math.degrees(vertical_fov)),
        "slant_range_m": slant_range,
        "estimated_center_gsd_m_per_px": float(gsd_center),
        "intrinsics_px": {
            "fx": float(fx),
            "fy": float(fx),
            "cx": width / 2.0,
            "cy": height / 2.0,
        },
        "camera_to_world": matrix,
    }


def create_visible_materials(rng: random.Random) -> Dict[str, Any]:
    clothing_options = [
        (0.06, 0.16, 0.34, 1.0),
        (0.43, 0.10, 0.08, 1.0),
        (0.12, 0.28, 0.16, 1.0),
        (0.65, 0.38, 0.06, 1.0),
    ]
    return {
        "soil": make_visible_material("rgb_soil", (0.18, 0.15, 0.13, 1.0), 0.96, 9.0),
        "concrete": make_visible_material("rgb_concrete", (0.27, 0.26, 0.24, 1.0), 0.9, 5.0),
        "brick": make_visible_material("rgb_brick", (0.32, 0.12, 0.07, 1.0), 0.92, 7.0),
        "steel": make_visible_material("rgb_steel", (0.06, 0.055, 0.05, 1.0), 0.62, 11.0),
        "wood": make_visible_material("rgb_wood", (0.20, 0.10, 0.045, 1.0), 0.84, 6.0),
        "person_skin": make_visible_material("rgb_skin", (0.43, 0.24, 0.16, 1.0), 0.72, 4.0),
        "person_clothing": [
            make_visible_material(f"rgb_clothing_{index}", color, 0.84, 5.0)
            for index, color in enumerate(clothing_options)
        ],
    }


def build_scene(config: Dict[str, Any], rng: random.Random) -> Dict[str, Any]:
    materials = create_visible_materials(rng)
    scene_config = config["scene"]
    create_ground(
        float(scene_config["size_m"]),
        rng,
        sample_material(config, "soil", rng),
        materials["soil"],
    )

    building_count = randint_inclusive(rng, scene_config["collapsed_buildings"])
    centers: List[Tuple[float, float]] = []
    for index in range(building_count):
        angle = 2.0 * math.pi * index / max(1, building_count) + rng.uniform(-0.35, 0.35)
        radius = rng.uniform(11.0, 23.0)
        center = (math.cos(angle) * radius, math.sin(angle) * radius)
        centers.append(center)
        create_collapsed_building(center, rng, config, materials)

    create_scattered_rubble(
        randint_inclusive(rng, scene_config["scattered_rubble"]),
        float(scene_config["rubble_radius_m"]),
        rng,
        config,
        materials,
    )

    people = []
    person_count = randint_inclusive(rng, scene_config["people"])
    cluster_rescuers = bool(scene_config.get("cluster_rescuers", False))
    for instance_id in range(1, person_count + 1):
        angle = rng.uniform(0, 2 * math.pi)
        if cluster_rescuers:
            radius = rng.uniform(0.8, 5.2)
            pose = rng.choices(["standing", "sitting"], weights=[0.72, 0.28])[0]
            location = (
                math.cos(angle) * radius,
                -2.5 + math.sin(angle) * radius,
                0.06,
            )
        else:
            radius = rng.uniform(3.0, float(scene_config["person_radius_m"]))
            pose = rng.choices(
                ["lying", "sitting", "half_buried"],
                weights=[0.48, 0.18, 0.34],
            )[0]
            location = (math.cos(angle) * radius, math.sin(angle) * radius, 0.06)
        people.append(
            create_person(
                instance_id,
                location,
                pose,
                rng.uniform(-math.pi, math.pi),
                rng,
                config,
                materials,
                rescue_worker=cluster_rescuers,
            )
        )
        if pose == "half_buried":
            cover_size = (rng.uniform(0.5, 0.9), rng.uniform(0.35, 0.7), rng.uniform(0.12, 0.24))
            create_box(
                f"person_{instance_id}_covering_rubble",
                (location[0] - 0.25, location[1], 0.12),
                cover_size,
                (rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2), rng.uniform(-math.pi, math.pi)),
                sample_material(config, "concrete", rng),
                materials["concrete"],
                "concrete",
                bevel=0.04,
            )

    lighting = create_lighting(rng)
    return {
        "building_count": building_count,
        "building_centers": [[float(x), float(y)] for x, y in centers],
        "people": people,
        "lighting": lighting,
        "mesh_object_count": sum(obj.type == "MESH" for obj in bpy.data.objects),
    }


def set_world_emission(value: float) -> None:
    world = bpy.context.scene.world
    if world is None:
        world = bpy.data.worlds.new("World")
        bpy.context.scene.world = world
    world.use_nodes = True
    nodes = world.node_tree.nodes
    background = nodes.get("Background")
    background.inputs["Color"].default_value = (value, value, value, 1.0)
    background.inputs["Strength"].default_value = 1.0


def render_float_result() -> np.ndarray:
    descriptor, temporary_path = tempfile.mkstemp(suffix=".exr")
    os.close(descriptor)
    os.unlink(temporary_path)
    scene = bpy.context.scene
    scene.render.filepath = temporary_path
    scene.render.image_settings.file_format = "OPEN_EXR"
    scene.render.image_settings.color_depth = "32"
    scene.render.image_settings.color_mode = "RGBA"
    try:
        bpy.ops.render.render(write_still=True)
        image = bpy.data.images.load(temporary_path, check_existing=False)
        try:
            width, height = (int(value) for value in image.size)
            pixels = np.asarray(image.pixels[:], dtype=np.float32)
            expected = width * height * 4
            if width <= 0 or height <= 0 or pixels.size != expected:
                raise RuntimeError(
                    f"invalid EXR pass dimensions {width}x{height}, pixels={pixels.size}"
                )
            return np.flipud(pixels.reshape(height, width, 4))
        finally:
            bpy.data.images.remove(image)
    finally:
        if os.path.exists(temporary_path):
            os.unlink(temporary_path)


def render_property_pass(kind: str, person_count: int, hide_non_people: bool = False) -> np.ndarray:
    scene = bpy.context.scene
    mesh_objects = [obj for obj in bpy.data.objects if obj.type == "MESH"]
    material_snapshot = {obj.name: list(obj.data.materials) for obj in mesh_objects}
    hidden_snapshot = {obj.name: bool(obj.hide_render) for obj in mesh_objects}
    temporary_materials = []
    set_render_samples(1)

    if kind == "temperature":
        set_world_emission((273.15 - THERMAL_MIN_K) / (THERMAL_MAX_K - THERMAL_MIN_K))
    elif kind == "emissivity":
        set_world_emission(1.0)
    elif kind == "depth":
        set_world_emission(1.0)
    elif kind == "instance":
        set_world_emission(0.0)
    else:
        raise ValueError(f"unknown property pass: {kind}")

    palette = instance_palette(person_count)
    shared_depth = make_depth_material("pass_depth") if kind == "depth" else None
    if shared_depth is not None:
        temporary_materials.append(shared_depth)
    try:
        for obj in mesh_objects:
            if hide_non_people and int(obj.get("semantic_id", 0)) != 1:
                obj.hide_render = True
            if kind == "temperature":
                material = make_temperature_material(obj, f"pass_temperature_{obj.name}")
                temporary_materials.append(material)
            elif kind == "emissivity":
                value = float(obj["thermal_emissivity"])
                material = make_emission_material(
                    f"pass_emissivity_{obj.name}", (value, value, value, 1.0)
                )
                temporary_materials.append(material)
            elif kind == "depth":
                material = shared_depth
            else:
                instance_id = int(obj.get("instance_id", 0))
                color = palette[instance_id]
                material = make_emission_material(
                    f"pass_instance_{obj.name}", (*color, 1.0)
                )
                temporary_materials.append(material)
            obj.data.materials.clear()
            obj.data.materials.append(material)

        result = render_float_result()
    finally:
        for obj in mesh_objects:
            obj.hide_render = hidden_snapshot[obj.name]
            obj.data.materials.clear()
            for material in material_snapshot[obj.name]:
                obj.data.materials.append(material)
        for material in temporary_materials:
            if material is not None and material.name in bpy.data.materials:
                bpy.data.materials.remove(material)
    return result


def instance_palette(person_count: int) -> Dict[int, Tuple[float, float, float]]:
    palette = {0: (0.0, 0.0, 0.0)}
    for instance_id in range(1, person_count + 1):
        hue = (instance_id * 0.61803398875) % 1.0
        sector = int(hue * 6.0)
        fraction = hue * 6.0 - sector
        p, q, t = 0.16, 1.0 - 0.84 * fraction, 0.16 + 0.84 * fraction
        colors = ((1.0, t, p), (q, 1.0, p), (p, 1.0, t), (p, q, 1.0), (t, p, 1.0), (1.0, p, q))
        palette[instance_id] = colors[sector % 6]
    return palette


def decode_instance_map(rgb: np.ndarray, person_count: int) -> np.ndarray:
    palette = instance_palette(person_count)
    identifiers = np.array(sorted(palette), dtype=np.uint16)
    colors = np.array([palette[int(identifier)] for identifier in identifiers], dtype=np.float32)
    distances = np.sum((rgb[:, :, None, :3] - colors[None, None, :, :]) ** 2, axis=-1)
    nearest = np.argmin(distances, axis=-1)
    decoded = identifiers[nearest]
    nearest_distance = np.take_along_axis(distances, nearest[..., None], axis=-1)[..., 0]
    decoded[nearest_distance > 0.20] = 0
    return decoded.astype(np.uint16)


def restore_visible_world(lighting: Dict[str, float]) -> None:
    world = bpy.context.scene.world
    world.use_nodes = True
    background = world.node_tree.nodes.get("Background")
    background.inputs["Color"].default_value = (0.48, 0.58, 0.72, 1.0)
    background.inputs["Strength"].default_value = lighting["world_strength"]


def render_rgb(path: Path, rgb_samples: int) -> None:
    scene = bpy.context.scene
    set_render_samples(rgb_samples)
    scene.render.filepath = str(path)
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.render.render(write_still=True)


def boxes_from_masks(
    visible_mask: np.ndarray,
    full_mask: np.ndarray,
    people: List[Dict[str, Any]],
    quality: Dict[str, Any],
) -> Tuple[List[str], List[Dict[str, Any]]]:
    height, width = visible_mask.shape
    labels = []
    annotations = []
    for person in people:
        instance_id = int(person["instance_id"])
        ys, xs = np.nonzero(visible_mask == instance_id)
        full_pixels = int(np.count_nonzero(full_mask == instance_id))
        visible_pixels = int(xs.size)
        visible_fraction = visible_pixels / max(1, full_pixels)
        accepted = (
            visible_pixels >= int(quality["min_visible_pixels"])
            and visible_fraction >= float(quality["min_visible_fraction"])
        )
        annotation: Dict[str, Any] = {
            "instance_id": instance_id,
            "pose": person["pose"],
            "visible_pixels": visible_pixels,
            "unoccluded_pixels": full_pixels,
            "visible_fraction": float(visible_fraction),
            "accepted": bool(accepted),
        }
        if visible_pixels:
            x_min, x_max = int(xs.min()), int(xs.max())
            y_min, y_max = int(ys.min()), int(ys.max())
            box_width = x_max - x_min + 1
            box_height = y_max - y_min + 1
            x_center = (x_min + x_max + 1) / (2.0 * width)
            y_center = (y_min + y_max + 1) / (2.0 * height)
            normalized_width = box_width / width
            normalized_height = box_height / height
            annotation["bbox_xyxy_px"] = [x_min, y_min, x_max, y_max]
            annotation["bbox_yolo"] = [
                float(x_center),
                float(y_center),
                float(normalized_width),
                float(normalized_height),
            ]
            if accepted:
                labels.append(
                    f"{PERSON_CLASS_ID} {x_center:.8f} {y_center:.8f} "
                    f"{normalized_width:.8f} {normalized_height:.8f}"
                )
        annotations.append(annotation)
    return labels, annotations


def output_paths(root: Path, sample_id: str) -> Dict[str, Path]:
    return {
        "rgb": root / "images" / f"{sample_id}.png",
        "thermal": root / "thermal" / f"{sample_id}.png",
        "thermal_dn": root / "thermal_dn" / f"{sample_id}.png",
        "temperature": root / "temperature" / f"{sample_id}.npy",
        "emissivity": root / "emissivity" / f"{sample_id}.npy",
        "depth": root / "depth" / f"{sample_id}.npy",
        "radiance": root / "radiance" / f"{sample_id}.npy",
        "instance_mask": root / "masks" / "person_instance" / f"{sample_id}.png",
        "person_mask": root / "masks" / "person" / f"{sample_id}.png",
        "label": root / "labels" / f"{sample_id}.txt",
        "metadata": root / "metadata" / f"{sample_id}.json",
    }


def relative_paths(paths: Dict[str, Path], root: Path) -> Dict[str, str]:
    return {key: path.relative_to(root).as_posix() for key, path in paths.items()}


def write_label(path: Path, lines: Iterable[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    text = "\n".join(lines)
    temporary.write_text(text + ("\n" if text else ""), encoding="ascii")
    os.replace(temporary, path)


def render_sample(
    sample_index: int,
    config: Dict[str, Any],
    output_root: Path,
    overwrite: bool,
) -> Dict[str, Any]:
    sample_id = f"{sample_index:06d}"
    paths = output_paths(output_root, sample_id)
    existing = [path for path in paths.values() if path.exists()]
    if existing and not overwrite:
        raise FileExistsError(
            f"sample {sample_id} already has {len(existing)} files; use --overwrite or a new start index"
        )

    sample_seed = int(config["seed"]) + sample_index * 1009
    rng = random.Random(sample_seed)
    clear_scene()
    width, height = configure_render(config)
    scene_metadata = build_scene(config, rng)
    camera_metadata = setup_camera(config["camera"], width, height, rng)
    restore_visible_world(scene_metadata["lighting"])
    render_rgb(paths["rgb"], int(config["render"].get("rgb_samples", 32)))

    person_count = len(scene_metadata["people"])
    temperature_encoded = render_property_pass("temperature", person_count)[:, :, 0]
    emissivity = render_property_pass("emissivity", person_count)[:, :, 0]
    depth_encoded = render_property_pass("depth", person_count)[:, :, 0]
    visible_instance_rgb = render_property_pass("instance", person_count)
    full_instance_rgb = render_property_pass("instance", person_count, hide_non_people=True)

    temperature_k = np.clip(
        THERMAL_MIN_K + temperature_encoded * (THERMAL_MAX_K - THERMAL_MIN_K),
        THERMAL_MIN_K,
        THERMAL_MAX_K,
    ).astype(np.float32)
    emissivity = np.clip(emissivity, 0.0, 1.0).astype(np.float32)
    depth_m = np.clip(depth_encoded * DEPTH_MAX_M, 0.0, DEPTH_MAX_M).astype(np.float32)
    visible_mask = decode_instance_map(visible_instance_rgb, person_count)
    full_mask = decode_instance_map(full_instance_rgb, person_count)

    environment = config["environment"]
    air_temperature_c = uniform(rng, environment["air_temperature_c"])
    reflected_temperature_c = uniform(rng, environment["reflected_temperature_c"])
    extinction = uniform(rng, environment["extinction_per_m"])
    transmission = atmospheric_transmission(depth_m, extinction)
    bandpass = Bandpass(**config.get("bandpass", {}))
    lut = BlackbodyBandLUT(bandpass=bandpass)
    ideal_radiance = at_sensor_radiance(
        temperature_k,
        emissivity,
        transmission,
        reflected_temperature_c + 273.15,
        air_temperature_c + 273.15,
        lut,
    )
    sensor_config = SensorConfig.from_dict(config["sensor"])
    sensor = simulate_sensor(
        ideal_radiance,
        lut,
        sensor_config,
        temporal_seed=sample_seed + 503,
    )

    labels, annotations = boxes_from_masks(
        visible_mask,
        full_mask,
        scene_metadata["people"],
        config["quality"],
    )
    write_grayscale_png(paths["thermal"], sensor["display"])
    write_grayscale_png(paths["thermal_dn"], sensor["dn"])
    write_grayscale_png(paths["instance_mask"], visible_mask)
    write_grayscale_png(paths["person_mask"], (visible_mask > 0).astype(np.uint8) * 255)
    for name, array in (
        ("temperature", temperature_k),
        ("emissivity", emissivity),
        ("depth", depth_m),
        ("radiance", sensor["sensor_radiance"]),
    ):
        paths[name].parent.mkdir(parents=True, exist_ok=True)
        np.save(paths[name], np.asarray(array, dtype=np.float32))
    write_label(paths["label"], labels)

    metadata: Dict[str, Any] = {
        "schema_version": 1,
        "sample_id": sample_id,
        "sample_seed": sample_seed,
        "resolution": [width, height],
        "files": relative_paths(paths, output_root),
        "camera": camera_metadata,
        "scene": scene_metadata,
        "environment": {
            "air_temperature_c": float(air_temperature_c),
            "reflected_temperature_c": float(reflected_temperature_c),
            "extinction_per_m": float(extinction),
            "transmission_min": float(np.min(transmission)),
            "transmission_max": float(np.max(transmission)),
        },
        "physics": {
            "model": "tau*(epsilon*B_band(T)+(1-epsilon)*B_band(T_refl))+(1-tau)*B_band(T_atm)",
            "bandpass": asdict(bandpass),
            "temperature_range_k": [float(np.min(temperature_k)), float(np.max(temperature_k))],
            "emissivity_range": [float(np.min(emissivity)), float(np.max(emissivity))],
            "depth_range_m": [float(np.min(depth_m)), float(np.max(depth_m))],
            "ideal_radiance_range": [float(np.min(ideal_radiance)), float(np.max(ideal_radiance))],
        },
        "sensor": sensor["metadata"],
        "annotations": annotations,
        "accepted_person_count": sum(annotation["accepted"] for annotation in annotations),
    }
    write_json(paths["metadata"], metadata)
    return metadata


def prepare_dataset(output_root: Path, config: Dict[str, Any], config_path: Path) -> None:
    output_root.mkdir(parents=True, exist_ok=True)
    write_json(output_root / "config_resolved.json", config)
    dataset_yaml = (
        f"path: {output_root.as_posix()}\n"
        "train: images\n"
        "val: images\n"
        "names:\n"
        "  0: person\n"
    )
    (output_root / "dataset.yaml").write_text(dataset_yaml, encoding="ascii")
    write_json(
        output_root / "provenance.json",
        {
            "generator": str(Path(__file__).resolve()),
            "config_source": str(config_path.resolve()),
            "blender_version": bpy.app.version_string,
            "numpy_version": np.__version__,
        },
    )


def rebuild_manifest(output_root: Path) -> int:
    metadata_paths = sorted((output_root / "metadata").glob("*.json"))
    entries = []
    for metadata_path in metadata_paths:
        with metadata_path.open("r", encoding="utf-8") as handle:
            entries.append(json.load(handle))
    manifest_path = output_root / "manifest.jsonl"
    temporary = manifest_path.with_suffix(".jsonl.tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        for entry in entries:
            handle.write(json.dumps(entry, ensure_ascii=True, sort_keys=True) + "\n")
    os.replace(temporary, manifest_path)
    return len(entries)


def main() -> None:
    args = parse_args()
    config_path = Path(args.config).resolve()
    config = load_config(config_path)
    sample_count = int(args.samples if args.samples is not None else config["num_samples"])
    if sample_count <= 0 or args.start_index < 0:
        raise ValueError("sample count must be positive and start index non-negative")
    output_value = args.output if args.output is not None else config.get("output_dir", "output_v2")
    output_root = Path(output_value)
    if not output_root.is_absolute():
        output_root = (SCRIPT_DIR / output_root).resolve()
    prepare_dataset(output_root, config, config_path)

    print(f"Generating {sample_count} samples in {output_root}")
    for sample_index in range(args.start_index, args.start_index + sample_count):
        metadata = render_sample(sample_index, config, output_root, args.overwrite)
        print(
            f"[{metadata['sample_id']}] objects={metadata['scene']['mesh_object_count']} "
            f"people={len(metadata['annotations'])} accepted={metadata['accepted_person_count']}"
        )
    manifest_count = rebuild_manifest(output_root)
    print(f"Dataset generation complete; manifest contains {manifest_count} samples")


if __name__ == "__main__":
    main()
