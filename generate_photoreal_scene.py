"""Build one dense, asset-backed aerial earthquake scene and render RGB.

The reference photograph is used only for composition targets.  It is never
loaded by Blender, projected, composited, or used as a texture.
"""

import argparse
from array import array
import json
import math
import os
from pathlib import Path
import random
import sys

import bpy
from bpy_extras import node_shader_utils
from mathutils import Vector


SEED = 260811
random.seed(SEED)

PROJECT_ROOT = Path("/root/autodl-tmp/thermal_sim")
ASSET_ROOT = PROJECT_ROOT / "assets" / "cc0"


def parse_args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1 :] if "--" in argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output",
        default=str(PROJECT_ROOT / "output_photoreal_preview" / "earthquake_rgb.png"),
    )
    parser.add_argument("--resolution-x", type=int, default=1001)
    parser.add_argument("--resolution-y", type=int, default=600)
    parser.add_argument("--samples", type=int, default=192)
    parser.add_argument("--engine", choices=("CYCLES", "EEVEE"), default="CYCLES")
    parser.add_argument("--save-blend", action="store_true")
    return parser.parse_args(argv)


def clear_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for datablocks in (
        bpy.data.meshes,
        bpy.data.curves,
        bpy.data.materials,
        bpy.data.cameras,
        bpy.data.lights,
        bpy.data.images,
    ):
        for datablock in list(datablocks):
            if datablock.users == 0:
                datablocks.remove(datablock)


def collection(name):
    value = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(value)
    return value


def move_to_collection(obj, target):
    for current in list(obj.users_collection):
        current.objects.unlink(obj)
    target.objects.link(obj)


def find_map(asset_id, map_name):
    directory = ASSET_ROOT / asset_id
    matches = sorted(directory.glob("{}_{}.*".format(asset_id, map_name)))
    return matches[0] if matches else None


def image_node(nodes, path, non_color=False):
    node = nodes.new("ShaderNodeTexImage")
    node.image = bpy.data.images.load(str(path), check_existing=True)
    if non_color:
        try:
            node.image.colorspace_settings.name = "Non-Color"
        except TypeError:
            node.image.colorspace_settings.name = "Linear"
    node.projection = "BOX"
    node.projection_blend = 0.22
    return node


def pbr_material(name, asset_id, scale=4.0, generated=True, tint=None):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.88
    bsdf.inputs["Specular"].default_value = 0.28
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    coord = nodes.new("ShaderNodeTexCoord")
    mapping = nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (scale, scale, scale)
    source = coord.outputs["Generated"] if generated else coord.outputs["UV"]
    links.new(source, mapping.inputs["Vector"])

    diffuse_path = find_map(asset_id, "diffuse")
    if diffuse_path:
        diffuse = image_node(nodes, diffuse_path)
        links.new(mapping.outputs["Vector"], diffuse.inputs["Vector"])

        noise = nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 5.5
        noise.inputs["Detail"].default_value = 4.0
        noise.inputs["Roughness"].default_value = 0.72
        links.new(mapping.outputs["Vector"], noise.inputs["Vector"])

        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = (0.42, 0.40, 0.37, 1.0)
        ramp.color_ramp.elements[1].color = (0.95, 0.91, 0.84, 1.0)
        links.new(noise.outputs["Fac"], ramp.inputs["Fac"])

        mix = nodes.new("ShaderNodeMixRGB")
        mix.blend_type = "MULTIPLY"
        mix.inputs[0].default_value = 0.24
        links.new(diffuse.outputs["Color"], mix.inputs[1])
        links.new(ramp.outputs["Color"], mix.inputs[2])
        color_output = mix.outputs["Color"]

        if tint:
            tint_mix = nodes.new("ShaderNodeMixRGB")
            tint_mix.blend_type = "MULTIPLY"
            tint_mix.inputs[0].default_value = tint[3]
            tint_mix.inputs[2].default_value = (tint[0], tint[1], tint[2], 1.0)
            links.new(color_output, tint_mix.inputs[1])
            color_output = tint_mix.outputs["Color"]
        links.new(color_output, bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = tint[:3] + (1.0,) if tint else (0.32, 0.30, 0.27, 1.0)

    rough_path = find_map(asset_id, "rough")
    if rough_path:
        rough = image_node(nodes, rough_path, non_color=True)
        links.new(mapping.outputs["Vector"], rough.inputs["Vector"])
        links.new(rough.outputs["Color"], bsdf.inputs["Roughness"])

    normal_path = find_map(asset_id, "nor_gl")
    disp_path = find_map(asset_id, "disp")
    normal_output = None
    if normal_path:
        normal_tex = image_node(nodes, normal_path, non_color=True)
        normal_tex.projection_blend = 0.35
        links.new(mapping.outputs["Vector"], normal_tex.inputs["Vector"])
        normal = nodes.new("ShaderNodeNormalMap")
        normal.inputs["Strength"].default_value = 0.72
        links.new(normal_tex.outputs["Color"], normal.inputs["Color"])
        normal_output = normal.outputs["Normal"]

    if disp_path:
        disp = image_node(nodes, disp_path, non_color=True)
        links.new(mapping.outputs["Vector"], disp.inputs["Vector"])
        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.32
        bump.inputs["Distance"].default_value = 0.18
        links.new(disp.outputs["Color"], bump.inputs["Height"])
        if normal_output:
            links.new(normal_output, bump.inputs["Normal"])
        normal_output = bump.outputs["Normal"]
    if normal_output:
        links.new(normal_output, bsdf.inputs["Normal"])
    return mat


def procedural_material(name, base, roughness=0.8, metallic=0.0, noise_scale=5.0, bump=0.15):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = base
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Specular"].default_value = 0.25
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = noise_scale
    noise.inputs["Detail"].default_value = 5.0
    noise.inputs["Roughness"].default_value = 0.75
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = tuple(max(0.0, c * 0.55) for c in base[:3]) + (1.0,)
    ramp.color_ramp.elements[1].color = tuple(min(1.0, c * 1.18 + 0.03) for c in base[:3]) + (1.0,)
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    if bump:
        bump_node = nodes.new("ShaderNodeBump")
        bump_node.inputs["Strength"].default_value = bump
        bump_node.inputs["Distance"].default_value = 0.12
        links.new(noise.outputs["Fac"], bump_node.inputs["Height"])
        links.new(bump_node.outputs["Normal"], bsdf.inputs["Normal"])
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def set_active(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def add_bevel(obj, width=0.035, segments=2):
    if obj.type == "MESH":
        obj.data.use_auto_smooth = True
    bevel = obj.modifiers.new("broken_edge_bevel", "BEVEL")
    bevel.width = width
    bevel.segments = segments
    bevel.affect = "EDGES"
    normal = obj.modifiers.new("weighted_normals", "WEIGHTED_NORMAL")
    normal.keep_sharp = True


def create_box(name, location, dimensions, material, rotation=(0.0, 0.0, 0.0), bevel=0.025, target=None):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=location, rotation=rotation)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = dimensions
    set_active(obj)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(material)
    if bevel:
        add_bevel(obj, bevel, 2)
    if target:
        move_to_collection(obj, target)
    return obj


def jagged_rectangle(width, depth, edge_points=5, jitter=0.28):
    points = []
    for index in range(edge_points):
        t = index / float(edge_points)
        points.append((-width / 2 + width * t, -depth / 2 + random.uniform(-jitter, jitter)))
    for index in range(edge_points):
        t = index / float(edge_points)
        points.append((width / 2 + random.uniform(-jitter, jitter), -depth / 2 + depth * t))
    for index in range(edge_points):
        t = index / float(edge_points)
        points.append((width / 2 - width * t, depth / 2 + random.uniform(-jitter, jitter)))
    for index in range(edge_points):
        t = index / float(edge_points)
        points.append((-width / 2 + random.uniform(-jitter, jitter), depth / 2 - depth * t))
    return points


def create_slab(
    name,
    location,
    width,
    depth,
    thickness,
    rotation,
    top_material,
    edge_material,
    target,
    crack_material=None,
    crack_target=None,
):
    outline = jagged_rectangle(width, depth, random.randint(4, 7), min(width, depth) * 0.055)
    count = len(outline)
    vertices = [(x, y, -thickness / 2) for x, y in outline]
    vertices.extend((x, y, thickness / 2) for x, y in outline)
    faces = [tuple(reversed(range(count))), tuple(range(count, 2 * count))]
    faces.extend((i, (i + 1) % count, (i + 1) % count + count, i + count) for i in range(count))
    mesh = bpy.data.meshes.new(name + "_mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(top_material)
    mesh.materials.append(edge_material)
    for index, polygon in enumerate(mesh.polygons):
        polygon.material_index = 0 if index < 2 else 1
    obj = bpy.data.objects.new(name, mesh)
    target.objects.link(obj)
    obj.location = location
    obj.rotation_euler = rotation
    add_bevel(obj, min(0.065, thickness * 0.14), 2)
    if crack_material and crack_target:
        # Hairline cracks are real geometry so they receive the same lighting
        # and occlusion as the fracture face instead of becoming a flat decal.
        bpy.context.view_layer.update()
        crack_count = random.randint(1, 3)
        for crack_index in range(crack_count):
            cx = random.uniform(-width * 0.28, width * 0.28)
            cy = random.uniform(-depth * 0.28, depth * 0.28)
            points = []
            for step in range(random.randint(2, 4)):
                local_x = cx + step * random.uniform(-0.20, 0.20) * width
                local_y = cy + step * random.uniform(-0.17, 0.17) * depth
                local_z = thickness * 0.5 + 0.012
                points.append(obj.matrix_world @ Vector((local_x, local_y, local_z)))
            bent_wire(
                '{}_hairline_crack_{:02d}'.format(name, crack_index),
                points,
                random.uniform(0.008, 0.018),
                crack_material,
                crack_target,
            )
    return obj


def create_broken_wall(name, location, length, height, thickness, rotation_z, material, edge_material, target):
    segments = 8
    x_values = [-length / 2 + length * i / segments for i in range(segments + 1)]
    top = []
    for i, x_value in enumerate(x_values):
        edge_falloff = min(1.0, i / 2.0, (segments - i) / 2.0)
        top.append((x_value, height * (0.52 + 0.46 * edge_falloff) + random.uniform(-0.35, 0.28)))
    outline = [(-length / 2, 0.0), (length / 2, 0.0)] + list(reversed(top))
    count = len(outline)
    vertices = [(x, -thickness / 2, z) for x, z in outline]
    vertices.extend((x, thickness / 2, z) for x, z in outline)
    faces = [tuple(reversed(range(count))), tuple(range(count, 2 * count))]
    faces.extend((i, (i + 1) % count, (i + 1) % count + count, i + count) for i in range(count))
    mesh = bpy.data.meshes.new(name + "_mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(material)
    mesh.materials.append(edge_material)
    for index, polygon in enumerate(mesh.polygons):
        polygon.material_index = 0 if index < 2 else 1
    obj = bpy.data.objects.new(name, mesh)
    target.objects.link(obj)
    obj.location = location
    obj.rotation_euler[2] = rotation_z
    add_bevel(obj, 0.035, 2)
    return obj


def cylinder_between(name, start, end, radius, material, vertices=10, target=None):
    start = Vector(start)
    end = Vector(end)
    delta = end - start
    midpoint = (start + end) * 0.5
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=delta.length, location=midpoint)
    obj = bpy.context.object
    obj.name = name
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = delta.to_track_quat("Z", "Y")
    obj.data.materials.append(material)
    add_bevel(obj, min(radius * 0.22, 0.012), 1)
    if target:
        move_to_collection(obj, target)
    return obj


def cone_between(name, start, end, radius_start, radius_end, material, vertices=16, target=None):
    start = Vector(start)
    end = Vector(end)
    delta = end - start
    midpoint = (start + end) * 0.5
    bpy.ops.mesh.primitive_cone_add(
        vertices=vertices,
        radius1=radius_start,
        radius2=radius_end,
        depth=delta.length,
        location=midpoint,
    )
    obj = bpy.context.object
    obj.name = name
    obj.rotation_mode = 'QUATERNION'
    obj.rotation_quaternion = delta.to_track_quat('Z', 'Y')
    obj.data.materials.append(material)
    for polygon in obj.data.polygons:
        polygon.use_smooth = True
    add_bevel(obj, min(min(radius_start, radius_end) * 0.18, 0.012), 1)
    if target:
        move_to_collection(obj, target)
    return obj


def bent_wire(name, points, radius, material, target):
    curve = bpy.data.curves.new(name + "_curve", "CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = 1
    curve.bevel_depth = radius
    curve.bevel_resolution = 1
    spline = curve.splines.new("POLY")
    spline.points.add(len(points) - 1)
    for point, coordinate in zip(spline.points, points):
        point.co = tuple(coordinate) + (1.0,)
    obj = bpy.data.objects.new(name, curve)
    target.objects.link(obj)
    obj.data.materials.append(material)
    return obj


def import_fbx_prototype(asset_id, material, prototype_collection):
    candidates = sorted((ASSET_ROOT / asset_id).glob("{}_model.fbx".format(asset_id)))
    if not candidates:
        print("Missing FBX for {}".format(asset_id))
        return None
    wrapper = node_shader_utils.ShaderImageTextureWrapper
    if not getattr(wrapper, "_linear_fallback_installed", False):
        original_init = wrapper.__init__

        def compatible_init(self, *args, **kwargs):
            args = list(args)
            if len(args) >= 6 and args[5] == "Non-Color":
                args[5] = "Linear"
            if kwargs.get("colorspace_name") == "Non-Color":
                kwargs["colorspace_name"] = "Linear"
            original_init(self, *args, **kwargs)

        wrapper.__init__ = compatible_init
        wrapper._linear_fallback_installed = True

    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=str(candidates[0]), use_custom_normals=True)
    imported = [obj for obj in bpy.data.objects if obj not in before]
    meshes = [obj for obj in imported if obj.type == "MESH"]
    for extra in imported:
        if extra.type != "MESH":
            bpy.data.objects.remove(extra, do_unlink=True)
    if not meshes:
        return None
    bpy.ops.object.select_all(action="DESELECT")
    for obj in meshes:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    obj.name = "prototype_{}".format(asset_id)
    obj.data.materials.clear()
    obj.data.materials.append(material)
    bpy.context.view_layer.update()
    maximum = max(obj.dimensions)
    if maximum > 0:
        obj.scale = tuple(component / maximum for component in obj.scale)
    set_active(obj)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    for polygon in obj.data.polygons:
        polygon.use_smooth = True
    obj.location = (0.0, 0.0, -200.0)
    obj.hide_render = True
    move_to_collection(obj, prototype_collection)
    return obj


def import_fbx_prototypes(asset_id, material, prototype_collection):
    candidates = sorted((ASSET_ROOT / asset_id).glob("{}_model.fbx".format(asset_id)))
    if not candidates:
        print("Missing FBX collection for {}".format(asset_id))
        return []

    wrapper = node_shader_utils.ShaderImageTextureWrapper
    if not getattr(wrapper, "_linear_fallback_installed", False):
        original_init = wrapper.__init__

        def compatible_init(self, *args, **kwargs):
            args = list(args)
            if len(args) >= 6 and args[5] == "Non-Color":
                args[5] = "Linear"
            if kwargs.get("colorspace_name") == "Non-Color":
                kwargs["colorspace_name"] = "Linear"
            original_init(self, *args, **kwargs)

        wrapper.__init__ = compatible_init
        wrapper._linear_fallback_installed = True

    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=str(candidates[0]), use_custom_normals=True)
    imported = [obj for obj in bpy.data.objects if obj not in before]
    meshes = [obj for obj in imported if obj.type == "MESH"]
    for extra in imported:
        if extra.type != "MESH":
            bpy.data.objects.remove(extra, do_unlink=True)

    prototypes = []
    for index, obj in enumerate(meshes):
        obj.name = "prototype_{}_{:02d}".format(asset_id, index)
        obj.data.materials.clear()
        obj.data.materials.append(material)
        bpy.context.view_layer.update()
        maximum = max(obj.dimensions)
        if maximum > 0:
            obj.scale = tuple(component / maximum for component in obj.scale)
        set_active(obj)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        for polygon in obj.data.polygons:
            polygon.use_smooth = True
        obj.location = (0.0, 0.0, -200.0 - index * 2.0)
        obj.hide_render = True
        move_to_collection(obj, prototype_collection)
        prototypes.append(obj)
    print("Imported {} independent meshes from {}".format(len(prototypes), asset_id))
    return prototypes


def material_variant(prototype, name, material, prototype_collection):
    if prototype is None:
        return None
    variant = prototype.copy()
    variant.data = prototype.data.copy()
    variant.name = name
    variant.data.materials.clear()
    variant.data.materials.append(material)
    variant.hide_render = True
    prototype_collection.objects.link(variant)
    return variant


def instance(prototype, name, location, scale, rotation, target):
    if prototype is None:
        return None
    obj = prototype.copy()
    obj.data = prototype.data
    obj.name = name
    obj.location = location
    obj.scale = scale
    obj.rotation_euler = rotation
    obj.hide_render = False
    target.objects.link(obj)
    return obj


def make_brick_prototype(name, material, prototype_collection, dimensions=(0.24, 0.115, 0.072)):
    obj = create_box(name, (0.0, 0.0, -200.0), dimensions, material, bevel=0.012)
    move_to_collection(obj, prototype_collection)
    obj.hide_render = True
    return obj


def mound_height(x, y):
    mounds = (
        (-18.0, 3.0, 15.0, 2.5),
        (13.0, 5.0, 14.0, 2.8),
        (-8.0, -10.0, 13.0, 2.1),
        (22.0, -10.0, 12.0, 2.0),
        (-28.0, -7.0, 10.0, 1.8),
    )
    value = 0.05
    for cx, cy, radius, height in mounds:
        distance2 = (x - cx) ** 2 + (y - cy) ** 2
        value += height * math.exp(-distance2 / (radius * radius * 0.55))
    return min(value, 3.3)


def build_ground(material, target):
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=180, y_subdivisions=110, size=2.0, location=(0.0, 0.0, -0.32))
    ground = bpy.context.object
    ground.name = "continuous_dusty_debris_ground"
    ground.scale = (42.0, 28.0, 1.0)
    set_active(ground)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    ground.data.materials.append(material)
    texture = bpy.data.textures.new("ground_micro_relief", "CLOUDS")
    texture.noise_scale = 0.62
    texture.noise_depth = 2
    displacement = ground.modifiers.new("uneven_earthquake_ground", "DISPLACE")
    displacement.texture = texture
    displacement.strength = 0.44
    displacement.mid_level = 0.51
    move_to_collection(ground, target)
    return ground


def build_surviving_platform(materials, structure, detail):
    concrete, raw, brick, dark = materials
    for index, (x, width, depth, z, tilt) in enumerate(
        [(-23.0, 18.0, 12.0, 4.6, -0.025), (-5.0, 18.5, 12.8, 4.45, 0.018), (14.0, 20.0, 12.2, 4.72, -0.018), (29.0, 11.0, 11.5, 4.35, 0.035)]
    ):
        # Real collapsed roofs break into independently displaced fragments.
        # Splitting the old continuous cards also exposes gaps and shadows at
        # the top of the UAV frame.
        segment_count = 3 if width >= 17.0 else 2
        segment_width = width / float(segment_count)
        for segment_index in range(segment_count):
            offset = (segment_index - (segment_count - 1) * 0.5) * segment_width * 0.96
            create_slab(
                "surviving_roof_{:02d}_{:02d}".format(index, segment_index),
                (x + offset, 17.5 + random.uniform(-0.55, 0.55), z + random.uniform(-0.12, 0.10)),
                segment_width * random.uniform(0.82, 1.02),
                depth * random.uniform(0.82, 1.02),
                random.uniform(0.34, 0.52),
                (tilt + random.uniform(-0.035, 0.035), random.uniform(-0.08, 0.08), random.uniform(-0.06, 0.06)),
                concrete,
                raw,
                structure,
                crack_material=dark,
                crack_target=detail,
            )
    for x in range(-31, 33, 7):
        create_box(
            "damaged_column",
            (x + random.uniform(-0.3, 0.3), 13.5 + random.uniform(-0.6, 0.5), 2.0),
            (0.55, 0.62, random.uniform(3.0, 4.5)),
            raw,
            rotation=(random.uniform(-0.08, 0.08), random.uniform(-0.08, 0.08), random.uniform(-0.1, 0.1)),
            bevel=0.04,
            target=structure,
        )
    create_broken_wall("top_broken_brick_wall", (-10.0, 21.5, 4.9), 21.0, 4.0, 0.32, 0.03, brick, raw, structure)
    create_broken_wall("top_broken_plaster_wall", (17.0, 21.1, 4.8), 25.0, 3.5, 0.30, -0.04, concrete, raw, structure)
    for index in range(54):
        x = random.uniform(-34.0, 33.0)
        y = random.uniform(13.8, 21.0)
        z = random.uniform(4.75, 5.45)
        material = brick if random.random() < 0.34 else raw
        create_slab(
            "upper_ledger_debris_{:03d}".format(index),
            (x, y, z),
            random.uniform(0.24, 1.35),
            random.uniform(0.18, 0.72),
            random.uniform(0.08, 0.24),
            (random.uniform(-0.35, 0.35), random.uniform(-0.35, 0.35), random.random() * math.tau),
            material,
            raw,
            detail,
            crack_material=dark,
            crack_target=detail,
        )
    for _ in range(18):
        x = random.uniform(-33.0, 32.0)
        y = random.uniform(11.0, 13.5)
        z = random.uniform(1.3, 4.0)
        cylinder_between(
            "exposed_roof_rebar",
            (x, y, z),
            (x + random.uniform(-0.8, 0.8), y - random.uniform(0.5, 1.8), z + random.uniform(-0.5, 0.5)),
            0.025,
            dark,
            8,
            detail,
        )


def build_collapsed_clusters_grid(concrete, raw, dark, structure, detail):
    specs = (
        (-20.0, 3.0, -0.28, 20.0, 13.5, 3),
        (13.0, 4.5, 0.24, 19.0, 14.0, 3),
        (-8.0, -10.0, 0.12, 22.0, 13.0, 2),
        (22.0, -10.0, -0.36, 18.0, 12.0, 2),
        (-30.0, -8.0, 0.42, 13.0, 15.0, 2),
    )
    for cluster_index, (cx, cy, heading, width, depth, layers) in enumerate(specs):
        for layer in range(layers):
            columns = 3
            rows = 2
            for row in range(rows):
                for column in range(columns):
                    local_x = (column - 1) * width * 0.29 + random.uniform(-0.8, 0.8)
                    local_y = (row - 0.5) * depth * 0.38 + random.uniform(-0.7, 0.7)
                    world_x = cx + math.cos(heading) * local_x - math.sin(heading) * local_y
                    world_y = cy + math.sin(heading) * local_x + math.cos(heading) * local_y
                    z = 0.55 + layer * 0.62 + random.uniform(-0.18, 0.28)
                    slab = create_slab(
                        "collapsed_{:02d}_{:02d}_{:02d}".format(cluster_index, layer, row * columns + column),
                        (world_x, world_y, z),
                        width * random.uniform(0.27, 0.38),
                        depth * random.uniform(0.35, 0.52),
                        random.uniform(0.24, 0.48),
                        (
                            random.uniform(-0.16, 0.16),
                            random.uniform(-0.16, 0.16),
                            heading + random.uniform(-0.17, 0.17),
                        ),
                        concrete,
                        raw,
                        structure,
                    )
                    if random.random() < 0.46:
                        for _ in range(random.randint(2, 5)):
                            angle = slab.rotation_euler[2] + random.uniform(-0.4, 0.4)
                            start = (
                                world_x + random.uniform(-2.0, 2.0),
                                world_y + random.uniform(-1.5, 1.5),
                                z + random.uniform(0.0, 0.35),
                            )
                            length = random.uniform(1.2, 3.8)
                            end = (
                                start[0] + math.cos(angle) * length,
                                start[1] + math.sin(angle) * length,
                                start[2] + random.uniform(-0.35, 0.8),
                            )
                            cylinder_between("fracture_rebar", start, end, 0.018, dark, 8, detail)
            create_box(
                "deep_collapse_void",
                (cx + random.uniform(-2.0, 2.0), cy + random.uniform(-1.5, 1.5), 0.45 + layer * 0.5),
                (random.uniform(3.0, 6.5), random.uniform(1.2, 2.8), 0.22),
                dark,
                rotation=(0.0, 0.0, heading + random.uniform(-0.2, 0.2)),
                bevel=0.02,
                target=detail,
            )


def build_collapsed_clusters(concrete, raw, dark, structure, detail):
    specs = (
        (-20.0, 3.0, -0.28, 20.0, 13.5, 3),
        (13.0, 4.5, 0.24, 19.0, 14.0, 3),
        (-8.0, -10.0, 0.12, 22.0, 13.0, 2),
        (22.0, -10.0, -0.36, 18.0, 12.0, 2),
        (-30.0, -8.0, 0.42, 13.0, 15.0, 2),
    )
    for cluster_index, (cx, cy, heading, width, depth, layers) in enumerate(specs):
        # A smaller structural-fragment band avoids the repeated giant plate
        # shapes that dominated earlier overhead previews.
        piece_count = 13 + layers * 4
        for piece_index in range(piece_count):
            layer = min(layers - 1, int(piece_index * layers / float(piece_count)))
            radial = math.sqrt(random.random())
            local_x = random.uniform(-0.46, 0.46) * width * radial
            local_y = random.uniform(-0.44, 0.44) * depth * radial
            world_x = cx + math.cos(heading) * local_x - math.sin(heading) * local_y
            world_y = cy + math.sin(heading) * local_x + math.cos(heading) * local_y
            z = 0.42 + layer * random.uniform(0.52, 0.82) + random.uniform(-0.12, 0.34)
            piece_width = width * random.uniform(0.14, 0.38)
            piece_depth = depth * random.uniform(0.14, 0.38)
            rotation_z = heading + random.uniform(-0.48, 0.48)
            create_slab(
                'collapsed_irregular_{:02d}_{:02d}'.format(cluster_index, piece_index),
                (world_x, world_y, z),
                piece_width,
                piece_depth,
                random.uniform(0.22, 0.52),
                (
                    random.uniform(-0.28, 0.28),
                    random.uniform(-0.30, 0.30),
                    rotation_z,
                ),
                concrete if random.random() < 0.72 else raw,
                raw,
                structure,
                crack_material=dark,
                crack_target=detail,
            )
            if random.random() < 0.58:
                edge_angle = rotation_z + random.choice((-1.0, 1.0)) * random.uniform(0.2, 0.75)
                for bar_index in range(random.randint(2, 5)):
                    start = (
                        world_x + random.uniform(-0.42, 0.42) * piece_width,
                        world_y + random.uniform(-0.40, 0.40) * piece_depth,
                        z + random.uniform(0.05, 0.34),
                    )
                    bar_length = random.uniform(0.8, 3.8)
                    end = (
                        start[0] + math.cos(edge_angle) * bar_length,
                        start[1] + math.sin(edge_angle) * bar_length,
                        start[2] + random.uniform(-0.45, 0.55),
                    )
                    cylinder_between(
                        'exposed_fracture_rebar_{:02d}_{:02d}_{:02d}'.format(
                            cluster_index, piece_index, bar_index
                        ),
                        start,
                        end,
                        random.uniform(0.012, 0.026),
                        dark,
                        8,
                        detail,
                    )

        for void_index in range(3 if layers > 2 else 2):
            create_box(
                'collapse_shadow_void_{:02d}_{:02d}'.format(cluster_index, void_index),
                (
                    cx + random.uniform(-0.22, 0.22) * width,
                    cy + random.uniform(-0.25, 0.25) * depth,
                    random.uniform(0.35, 1.15),
                ),
                (
                    random.uniform(2.2, 5.8),
                    random.uniform(1.0, 2.7),
                    random.uniform(0.16, 0.36),
                ),
                dark,
                rotation=(
                    random.uniform(-0.18, 0.18),
                    random.uniform(-0.18, 0.18),
                    heading + random.uniform(-0.5, 0.5),
                ),
                bevel=0.02,
                target=detail,
            )

        if cluster_index in (0, 1, 3):
            wall = create_broken_wall(
                'fallen_facade_fragment_{:02d}'.format(cluster_index),
                (
                    cx + random.uniform(-0.18, 0.18) * width,
                    cy + random.uniform(-0.16, 0.16) * depth,
                    random.uniform(0.45, 1.4),
                ),
                width * random.uniform(0.35, 0.62),
                random.uniform(2.4, 4.5),
                random.uniform(0.24, 0.38),
                heading + random.uniform(-0.35, 0.35),
                concrete,
                raw,
                structure,
            )
            wall.rotation_euler[0] = random.uniform(0.62, 1.18)
            wall.rotation_euler[1] = random.uniform(-0.22, 0.22)


def scatter_debris_legacy(prototypes, brick_prototypes, debris_collection):
    rock_choices = [value for value in prototypes if value]
    for index in range(930):
        x = random.uniform(-39.0, 39.0)
        y = random.uniform(-22.5, 22.5)
        if y > 12.0 and random.random() < 0.65:
            continue
        height = mound_height(x, y)
        value = random.random()
        if value < 0.68:
            size = random.uniform(0.10, 0.38)
        elif value < 0.94:
            size = random.uniform(0.38, 0.95)
        else:
            size = random.uniform(0.95, 2.25)
        proto = random.choice(rock_choices)
        instance(
            proto,
            "scanned_rubble_{:04d}".format(index),
            (x, y, height + size * random.uniform(0.05, 0.32)),
            (size * random.uniform(0.65, 1.4), size * random.uniform(0.6, 1.6), size * random.uniform(0.45, 1.15)),
            (random.random() * math.pi, random.random() * math.pi, random.random() * math.tau),
            debris_collection,
        )

    for index in range(620):
        cluster = random.choice(((-18.0, 2.0, 14.0), (12.0, 4.0, 13.0), (-5.0, -10.0, 15.0), (24.0, -10.0, 12.0)))
        angle = random.random() * math.tau
        radius = cluster[2] * math.sqrt(random.random())
        x = cluster[0] + math.cos(angle) * radius
        y = cluster[1] + math.sin(angle) * radius
        z = mound_height(x, y) + random.uniform(0.02, 0.24)
        proto = random.choice(brick_prototypes)
        instance(
            proto,
            "loose_brick_{:04d}".format(index),
            (x, y, z),
            (random.uniform(0.78, 1.35), random.uniform(0.82, 1.28), random.uniform(0.8, 1.25)),
            (random.uniform(-1.1, 1.1), random.uniform(-1.1, 1.1), random.random() * math.tau),
            debris_collection,
        )


def sample_collapse_zone():
    cx, cy, radius_x, radius_y = random.choice(
        (
            (-20.0, 3.0, 15.0, 10.0),
            (13.0, 4.5, 14.0, 10.0),
            (-8.0, -10.0, 14.0, 9.0),
            (22.0, -10.0, 11.0, 8.0),
            (-30.0, -8.0, 8.0, 9.0),
        )
    )
    angle = random.random() * math.tau
    radial = math.sqrt(random.random())
    return (
        cx + math.cos(angle) * radius_x * radial,
        cy + math.sin(angle) * radius_y * radial,
    )


def scatter_debris(prototypes, brick_prototypes, debris_collection):
    rock_choices = [value for value in prototypes if value]
    if not rock_choices:
        raise RuntimeError("No rubble prototypes available")

    for index in range(1180):
        if random.random() < 0.90:
            x, y = sample_collapse_zone()
        else:
            x = random.uniform(-38.0, 38.0)
            y = random.uniform(-21.5, 12.0)
        height = mound_height(x, y)
        value = random.random()
        if value < 0.57:
            size = random.uniform(0.10, 0.30)
        elif value < 0.92:
            size = random.uniform(0.30, 0.82)
        else:
            size = random.uniform(0.82, 1.45)
        proto = random.choice(rock_choices)
        instance(
            proto,
            "graded_scanned_rubble_{:04d}".format(index),
            (x, y, height + size * random.uniform(0.08, 0.30)),
            (
                size * random.uniform(0.72, 1.30),
                size * random.uniform(0.70, 1.28),
                size * random.uniform(0.55, 1.12),
            ),
            (
                random.uniform(-1.25, 1.25),
                random.uniform(-1.25, 1.25),
                random.random() * math.tau,
            ),
            debris_collection,
        )

    for index in range(760):
        x, y = sample_collapse_zone()
        z = mound_height(x, y) + random.uniform(0.02, 0.18)
        proto = random.choice(brick_prototypes)
        instance(
            proto,
            "graded_loose_brick_{:04d}".format(index),
            (x, y, z),
            (
                random.uniform(0.78, 1.35),
                random.uniform(0.82, 1.28),
                random.uniform(0.80, 1.25),
            ),
            (
                random.uniform(-1.1, 1.1),
                random.uniform(-1.1, 1.1),
                random.random() * math.tau,
            ),
            debris_collection,
        )


def build_secondary_debris(materials, structure, detail):
    raw, wood, metal, pvc, brick, soot = materials
    for index in range(58):
        x = random.uniform(-36.0, 36.0)
        y = random.uniform(-20.0, 14.0)
        z = mound_height(x, y) + random.uniform(0.2, 1.2)
        length = random.uniform(1.0, 4.8)
        width = random.uniform(0.07, 0.24)
        create_box(
            "splintered_timber_{:03d}".format(index),
            (x, y, z),
            (length, width, random.uniform(0.07, 0.20)),
            wood,
            rotation=(random.uniform(-0.7, 0.7), random.uniform(-0.5, 0.5), random.random() * math.tau),
            bevel=0.015,
            target=detail,
        )
    for index in range(34):
        x = random.uniform(-35.0, 35.0)
        y = random.uniform(-19.0, 13.0)
        z = mound_height(x, y) + random.uniform(0.1, 0.8)
        angle = random.random() * math.tau
        length = random.uniform(1.0, 5.0)
        cylinder_between(
            "broken_pipe_{:03d}".format(index),
            (x, y, z),
            (x + math.cos(angle) * length, y + math.sin(angle) * length, z + random.uniform(-0.4, 0.6)),
            random.uniform(0.055, 0.16),
            pvc if random.random() < 0.46 else metal,
            14,
            detail,
        )
    for index in range(42):
        x = random.uniform(-34.0, 34.0)
        y = random.uniform(-19.0, 12.0)
        z = mound_height(x, y) + random.uniform(0.3, 1.4)
        points = [(x, y, z)]
        for step in range(random.randint(2, 5)):
            points.append(
                (
                    x + (step + 1) * random.uniform(-0.6, 0.6),
                    y + (step + 1) * random.uniform(-0.6, 0.6),
                    z + random.uniform(-0.3, 0.45),
                )
            )
        bent_wire("hanging_wire_{:03d}".format(index), points, random.uniform(0.008, 0.018), metal, detail)
    for index in range(23):
        x = random.uniform(-34.0, 34.0)
        y = random.uniform(-18.0, 13.0)
        z = mound_height(x, y) + 0.02
        create_slab(
            "brick_masonry_chunk_{:03d}".format(index),
            (x, y, z),
            random.uniform(0.8, 2.5),
            random.uniform(0.5, 1.7),
            random.uniform(0.12, 0.35),
            (random.uniform(-0.5, 0.5), random.uniform(-0.5, 0.5), random.random() * math.tau),
            brick,
            raw,
            structure,
        )
    # Broad, irregular soot and wet-dust stains create the regional tonal
    # variation visible in post-collapse ground without a tiled decal look.
    for index in range(34):
        x = random.uniform(-32.0, 32.0)
        y = random.uniform(-17.0, 12.0)
        create_slab(
            "soot_dust_patch_{:03d}".format(index),
            (x, y, mound_height(x, y) + 0.045),
            random.uniform(0.8, 3.8),
            random.uniform(0.5, 2.4),
            random.uniform(0.018, 0.045),
            (0.0, 0.0, random.random() * math.tau),
            soot,
            soot,
            detail,
        )


def create_rescuer_legacy(index, x, y, ground_z, heading, pose, materials, people):
    orange, orange_dark, helmet, reflective, glove = materials
    forward = Vector((math.sin(heading), math.cos(heading), 0.0))
    right = Vector((math.cos(heading), -math.sin(heading), 0.0))
    base = Vector((x, y, ground_z))
    if pose == "standing":
        hip = base + Vector((0.0, 0.0, 0.78))
        shoulder = base + Vector((0.0, 0.0, 1.34))
        head = base + Vector((0.0, 0.0, 1.65))
    elif pose == "kneeling":
        hip = base + forward * 0.12 + Vector((0.0, 0.0, 0.54))
        shoulder = base + forward * 0.35 + Vector((0.0, 0.0, 1.02))
        head = base + forward * 0.46 + Vector((0.0, 0.0, 1.28))
    else:
        hip = base + Vector((0.0, 0.0, 0.66))
        shoulder = base + forward * 0.48 + Vector((0.0, 0.0, 0.97))
        head = base + forward * 0.68 + Vector((0.0, 0.0, 1.14))

    cylinder_between("rescue_torso_{:02d}".format(index), hip, shoulder, 0.19, orange, 14, people)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, radius=0.145, location=head)
    head_obj = bpy.context.object
    head_obj.name = "rescue_helmet_{:02d}".format(index)
    head_obj.scale = (1.06, 1.0, 0.82)
    head_obj.data.materials.append(helmet)
    move_to_collection(head_obj, people)

    left_foot = base - forward * 0.11 + right * 0.13
    right_foot = base - forward * 0.11 - right * 0.13
    left_knee = base + forward * (0.08 if pose == "standing" else 0.30) + right * 0.13 + Vector((0.0, 0.0, 0.38))
    right_knee = base + forward * (0.05 if pose == "standing" else -0.03) - right * 0.13 + Vector((0.0, 0.0, 0.38))
    left_hip = hip + right * 0.10
    right_hip = hip - right * 0.10
    for suffix, p0, p1, p2 in (
        ("l", left_foot, left_knee, left_hip),
        ("r", right_foot, right_knee, right_hip),
    ):
        cylinder_between("rescue_lower_leg_{}_{}".format(index, suffix), p0, p1, 0.075, orange_dark, 10, people)
        cylinder_between("rescue_upper_leg_{}_{}".format(index, suffix), p1, p2, 0.09, orange, 10, people)

    left_shoulder = shoulder + right * 0.18
    right_shoulder = shoulder - right * 0.18
    reach = 0.52 if pose != "standing" else 0.36
    left_hand = shoulder + forward * reach + right * 0.26 - Vector((0.0, 0.0, 0.22))
    right_hand = shoulder + forward * reach - right * 0.26 - Vector((0.0, 0.0, 0.22))
    for suffix, p0, p1 in (("l", left_shoulder, left_hand), ("r", right_shoulder, right_hand)):
        elbow = (p0 + p1) * 0.5 + right * (0.10 if suffix == "l" else -0.10)
        cylinder_between("rescue_upper_arm_{}_{}".format(index, suffix), p0, elbow, 0.065, orange, 10, people)
        cylinder_between("rescue_forearm_{}_{}".format(index, suffix), elbow, p1, 0.055, orange_dark, 10, people)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=6, radius=0.065, location=p1)
        hand = bpy.context.object
        hand.name = "rescue_glove_{}_{}".format(index, suffix)
        hand.data.materials.append(glove)
        move_to_collection(hand, people)

    vest = create_box(
        "reflective_vest_{:02d}".format(index),
        shoulder - Vector((0.0, 0.0, 0.15)),
        (0.38, 0.24, 0.24),
        reflective,
        rotation=(0.0, 0.0, -heading),
        bevel=0.025,
        target=people,
    )
    return vest


def create_rescuer(index, x, y, ground_z, heading, pose, materials, people):
    orange, orange_dark, helmet, reflective, glove = materials
    forward = Vector((math.sin(heading), math.cos(heading), 0.0))
    right = Vector((math.cos(heading), -math.sin(heading), 0.0))
    base = Vector((x, y, ground_z))
    if pose == 'standing':
        hip = base + Vector((0.0, 0.0, 0.80))
        shoulder = base + Vector((0.0, 0.0, 1.36))
        head = base + Vector((0.0, 0.0, 1.67))
    elif pose == 'kneeling':
        hip = base + forward * 0.12 + Vector((0.0, 0.0, 0.54))
        shoulder = base + forward * 0.35 + Vector((0.0, 0.0, 1.02))
        head = base + forward * 0.46 + Vector((0.0, 0.0, 1.29))
    else:
        hip = base + Vector((0.0, 0.0, 0.66))
        shoulder = base + forward * 0.48 + Vector((0.0, 0.0, 0.97))
        head = base + forward * 0.68 + Vector((0.0, 0.0, 1.15))

    cone_between('rescue_torso_{:02d}'.format(index), hip, shoulder, 0.15, 0.23, orange, 20, people)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=10, radius=0.145, location=head)
    head_obj = bpy.context.object
    head_obj.name = 'rescue_helmet_{:02d}'.format(index)
    head_obj.scale = (1.06, 1.0, 0.82)
    head_obj.data.materials.append(helmet)
    for polygon in head_obj.data.polygons:
        polygon.use_smooth = True
    move_to_collection(head_obj, people)
    create_box(
        'helmet_brim_{:02d}'.format(index),
        head - forward * 0.06 - Vector((0.0, 0.0, 0.015)),
        (0.28, 0.22, 0.025),
        helmet,
        rotation=(0.0, 0.0, -heading),
        bevel=0.012,
        target=people,
    )

    left_foot = base - forward * 0.11 + right * 0.13
    right_foot = base - forward * 0.11 - right * 0.13
    left_knee = base + forward * (0.08 if pose == 'standing' else 0.30) + right * 0.13 + Vector((0.0, 0.0, 0.38))
    right_knee = base + forward * (0.05 if pose == 'standing' else -0.03) - right * 0.13 + Vector((0.0, 0.0, 0.38))
    for suffix, foot, knee, hip_point in (
        ('l', left_foot, left_knee, hip + right * 0.10),
        ('r', right_foot, right_knee, hip - right * 0.10),
    ):
        cone_between('rescue_lower_leg_{}_{}'.format(index, suffix), foot, knee, 0.060, 0.082, orange_dark, 14, people)
        cone_between('rescue_upper_leg_{}_{}'.format(index, suffix), knee, hip_point, 0.082, 0.105, orange, 14, people)
        create_box(
            'rescue_boot_{}_{}'.format(index, suffix),
            foot + forward * 0.055 + Vector((0.0, 0.0, 0.025)),
            (0.14, 0.27, 0.11),
            glove,
            rotation=(0.0, 0.0, -heading),
            bevel=0.025,
            target=people,
        )

    reach = 0.52 if pose != 'standing' else 0.36
    for suffix, side in (('l', 1.0), ('r', -1.0)):
        shoulder_point = shoulder + right * side * 0.18
        hand_point = shoulder + forward * reach + right * side * 0.26 - Vector((0.0, 0.0, 0.22))
        elbow = (shoulder_point + hand_point) * 0.5 + right * side * 0.10
        cone_between('rescue_upper_arm_{}_{}'.format(index, suffix), shoulder_point, elbow, 0.070, 0.058, orange, 14, people)
        cone_between('rescue_forearm_{}_{}'.format(index, suffix), elbow, hand_point, 0.058, 0.046, orange_dark, 14, people)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=6, radius=0.058, location=hand_point)
        hand = bpy.context.object
        hand.name = 'rescue_glove_{}_{}'.format(index, suffix)
        hand.data.materials.append(glove)
        move_to_collection(hand, people)

    return create_box(
        'reflective_vest_{:02d}'.format(index),
        shoulder - Vector((0.0, 0.0, 0.15)),
        (0.36, 0.22, 0.20),
        reflective,
        rotation=(0.0, 0.0, -heading),
        bevel=0.035,
        target=people,
    )


def add_reflective_bands(index, shoulder, heading, reflective, people):
    """Add thin fabric bands that break up the torso silhouette at UAV scale."""
    for band_index, offset in enumerate((0.08, -0.09)):
        create_box(
            'reflective_band_{:02d}_{}'.format(index, band_index),
            shoulder - Vector((0.0, 0.0, 0.15 + offset)),
            (0.40, 0.245, 0.028),
            reflective,
            rotation=(0.0, 0.0, -heading),
            bevel=0.008,
            target=people,
        )


def build_rescue_group(materials, people, detail):
    platform_z = 1.62
    create_slab(
        "central_access_slab",
        (0.0, 0.8, platform_z - 0.22),
        8.0,
        5.4,
        0.42,
        (0.02, -0.025, -0.05),
        materials["concrete"],
        materials["raw"],
        detail,
    )
    # Break the near edge into a real collapse boundary.  The UAV camera sees
    # this edge prominently; exposed reinforcement and voids stop the slab
    # reading as a clean presentation platform.
    front_edge_y = 0.8 - 2.7
    for chip_index, (chip_x, chip_y, chip_z, chip_size, chip_rotation) in enumerate(
        (
            (-3.28, front_edge_y - 0.02, platform_z - 0.11, (1.20, 0.52, 0.28), -0.28),
            (-2.05, front_edge_y + 0.04, platform_z - 0.15, (0.72, 0.42, 0.34), 0.18),
            (1.92, front_edge_y - 0.03, platform_z - 0.13, (1.05, 0.48, 0.30), -0.08),
            (3.08, front_edge_y + 0.06, platform_z - 0.18, (0.70, 0.38, 0.38), 0.31),
        )
    ):
        create_box(
            "central_slab_broken_edge_{:02d}".format(chip_index),
            (chip_x, chip_y, chip_z),
            chip_size,
            materials["raw"] if chip_index % 2 == 0 else materials["brick"],
            rotation=(random.uniform(-0.18, 0.18), random.uniform(-0.22, 0.22), chip_rotation),
            bevel=0.022,
            target=detail,
        )
    for rebar_index, x in enumerate((-3.45, -2.75, 2.45, 3.25)):
        bent_wire(
            "central_slab_exposed_rebar_{:02d}".format(rebar_index),
            (
                (x, front_edge_y + 0.04, platform_z - 0.02),
                (x + random.uniform(-0.16, 0.16), front_edge_y - 0.10, platform_z - 0.23),
                (x + random.uniform(-0.34, 0.34), front_edge_y - 0.18, platform_z - 0.17),
            ),
            0.026,
            materials["metal"],
            detail,
        )
    # Larger displaced pieces overlap the slab perimeter and the rubble field.
    # Their projected silhouettes remain readable in the full UAV frame.
    for boundary_index, (location, dimensions, rotation, material) in enumerate(
        (
            ((-3.82, -0.76, platform_z + 0.22), (1.55, 0.86, 0.42), (0.18, -0.20, -0.42), materials["raw"]),
            ((-3.46, 3.24, platform_z + 0.18), (1.28, 0.70, 0.35), (-0.12, 0.16, 0.30), materials["brick"]),
            ((3.66, -0.54, platform_z + 0.24), (1.35, 0.78, 0.46), (-0.16, 0.14, 0.26), materials["raw"]),
            ((3.48, 3.10, platform_z + 0.16), (1.12, 0.64, 0.34), (0.10, -0.18, -0.18), materials["brick"]),
        )
    ):
        create_box(
            "rescue_boundary_displaced_chunk_{:02d}".format(boundary_index),
            location,
            dimensions,
            material,
            rotation=rotation,
            bevel=0.045,
            target=detail,
        )
        bent_wire(
            "rescue_boundary_rebar_{:02d}".format(boundary_index),
            (
                (location[0] - dimensions[0] * 0.25, location[1], location[2] + dimensions[2] * 0.35),
                (location[0], location[1] - 0.18, location[2] + dimensions[2] * 0.62),
                (location[0] + dimensions[0] * 0.36, location[1] - 0.06, location[2] + dimensions[2] * 0.48),
            ),
            0.032,
            materials["metal"],
            detail,
        )
    # Blend the operational area into the collapse field. Thin irregular dust
    # deposits and embedded cracks prevent the slab from reading as a clean
    # presentation stage while remaining below the rescuers' feet.
    for patch_index, (px, py, width, depth, rotation) in enumerate(
        (
            (-3.1, 1.6, 1.7, 0.75, 0.18),
            (3.2, 0.5, 1.4, 0.65, -0.35),
            (-0.4, -1.0, 2.0, 0.55, 0.08),
            (2.2, 2.8, 1.1, 0.50, 0.48),
        )
    ):
        create_slab(
            'rescue_slab_dust_{:02d}'.format(patch_index),
            (px, py, platform_z - 0.004),
            width,
            depth,
            0.012,
            (0.0, 0.0, rotation),
            materials['soot'],
            materials['soot'],
            detail,
        )
    crack_z = platform_z + 0.006
    for crack_index, points in enumerate(
        (
            ((-4.0, 2.5, crack_z), (-3.2, 2.0, crack_z), (-2.5, 1.6, crack_z)),
            ((2.7, -1.2, crack_z), (2.1, -0.7, crack_z), (1.5, -0.4, crack_z)),
            ((3.8, 2.1, crack_z), (3.1, 1.8, crack_z), (2.7, 1.2, crack_z)),
        )
    ):
        bent_wire(
            'rescue_slab_crack_{:02d}'.format(crack_index),
            points,
            0.014,
            materials['dark'],
            detail,
        )
    create_box("stretcher_bed", (0.1, 0.9, platform_z + 0.19), (1.9, 0.58, 0.09), materials["stretcher"], rotation=(0.0, 0.0, 0.18), bevel=0.025, target=people)
    heading = 0.18
    rail_forward = Vector((math.cos(heading), math.sin(heading), 0.0))
    rail_side = Vector((-math.sin(heading), math.cos(heading), 0.0))
    center = Vector((0.1, 0.9, platform_z + 0.23))
    for side in (-1, 1):
        start = center - rail_forward * 1.02 + rail_side * side * 0.34
        end = center + rail_forward * 1.02 + rail_side * side * 0.34
        cylinder_between("stretcher_rail", start, end, 0.025, materials["metal"], 10, people)
    cylinder_between("injured_body", center - rail_forward * 0.55, center + rail_forward * 0.48, 0.16, materials["victim"], 14, people)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, radius=0.13, location=center + rail_forward * 0.72 + Vector((0.0, 0.0, 0.06)))
    victim_head = bpy.context.object
    victim_head.name = "injured_person_head"
    victim_head.data.materials.append(materials["skin"])
    move_to_collection(victim_head, people)

    create_box(
        'medical_response_bag',
        (-0.35, 2.45, platform_z + 0.12),
        (0.52, 0.34, 0.22),
        materials['stretcher'],
        rotation=(0.0, 0.0, -0.22),
        bevel=0.055,
        target=people,
    )
    cylinder_between(
        'medical_bag_handle',
        (-0.50, 2.44, platform_z + 0.25),
        (-0.20, 2.37, platform_z + 0.25),
        0.018,
        materials['glove'],
        8,
        people,
    )
    for fragment_index, (fx, fy, sx, sy) in enumerate(
        ((-4.0, -1.5, 0.45, 0.28), (4.0, 1.9, 0.38, 0.24), (-3.7, 3.1, 0.32, 0.20), (3.3, -1.4, 0.50, 0.30))
    ):
        create_box(
            'rescue_edge_fragment_{:02d}'.format(fragment_index),
            (fx, fy, platform_z + 0.06),
            (sx, sy, random.uniform(0.10, 0.18)),
            materials['raw'] if fragment_index % 2 == 0 else materials['brick'],
            rotation=(random.uniform(-0.25, 0.25), random.uniform(-0.25, 0.25), random.random() * math.tau),
            bevel=0.025,
            target=detail,
        )

    rescue_specs = (
        (-1.25, 1.85, -1.35, "kneeling"),
        (1.30, 1.55, 1.58, "bending"),
        (-1.15, 0.10, -0.35, "bending"),
        (1.35, -0.10, 2.72, "kneeling"),
        (-2.25, 2.75, 0.82, "standing"),
        (2.45, 2.50, -0.75, "standing"),
        (0.10, 3.05, math.pi, "standing"),
    )
    rescue_materials = (
        materials["orange"],
        materials["orange_dark"],
        materials["helmet"],
        materials["reflective"],
        materials["glove"],
    )
    for index, (x, y, person_heading, pose) in enumerate(rescue_specs):
        create_rescuer(index, x, y, platform_z + 0.02, person_heading, pose, rescue_materials, people)
        # The bands are separate geometry so they cast small, readable shadows
        # instead of flattening the entire torso to one orange primitive.
        forward = Vector((math.sin(person_heading), math.cos(person_heading), 0.0))
        shoulder_forward = 0.0 if pose == 'standing' else 0.35 if pose == 'kneeling' else 0.48
        shoulder_z = platform_z + (1.36 if pose == 'standing' else 1.02 if pose == 'kneeling' else 0.97)
        add_reflective_bands(
            index,
            Vector((x, y, platform_z + 0.02)) + forward * shoulder_forward + Vector((0.0, 0.0, shoulder_z - (platform_z + 0.02))),
            person_heading,
            materials['reflective'],
            people,
        )


def build_rescue_equipment(materials, detail, prototypes_collection):
    """Place varied field equipment around the active rescue area.

    Scanned props provide real-world scale cues and occlusion boundaries that
    procedural rubble alone cannot supply.  Missing downloads remain a valid
    degraded mode so the scene can still render from a clean checkout.
    """
    generator = import_fbx_prototype(
        "portable_generator", materials["equipment_metal"], prototypes_collection
    )
    ladder = import_fbx_prototype(
        "wooden_ladder", materials["equipment_wood"], prototypes_collection
    )
    crate = import_fbx_prototype(
        "wooden_military_crate", materials["equipment_wood"], prototypes_collection
    )

    platform_z = 1.62
    # The camera approaches from negative Y.  Props are intentionally offset
    # from the stretcher and partially tucked into the collapse edge.
    instance(
        generator,
        "rescue_generator_active",
        (3.15, 2.35, platform_z + 0.58),
        (0.92, 0.74, 0.70),
        (0.02, -0.08, -0.35),
        detail,
    )
    instance(
        generator,
        "rescue_generator_shadow",
        (-3.45, 2.95, platform_z + 0.46),
        (0.72, 0.58, 0.54),
        (0.04, 0.12, 1.1),
        detail,
    )
    instance(
        ladder,
        "rescue_ladder_leaning",
        (-3.0, 0.15, platform_z + 0.90),
        (1.82, 0.42, 0.42),
        (0.0, math.radians(-18.0), math.radians(14.0)),
        detail,
    )
    instance(
        ladder,
        "rescue_ladder_buried",
        (3.55, -0.35, platform_z + 0.38),
        (1.22, 0.30, 0.30),
        (math.radians(8.0), math.radians(22.0), math.radians(-28.0)),
        detail,
    )
    instance(
        crate,
        "rescue_crate_open_area",
        (-2.55, 2.15, platform_z + 0.40),
        (0.68, 0.62, 0.62),
        (0.0, 0.04, math.radians(-18.0)),
        detail,
    )


def build_collapsed_building_shell(materials, structure, detail):
    """Build a readable partial building collapse behind the rescue zone.

    The shell supplies structural causality missing from a rubble-only field:
    remaining floor levels, broken columns, a partial facade and displaced
    slabs.  It is intentionally incomplete so the camera still sees into the
    search area.
    """
    levels = ((3.55, 0.06), (5.72, -0.10), (7.82, 0.13))
    floor_specs = (
        (-5.4, 10.3, 15.5, 7.2, 0.06),
        (-4.8, 10.0, 13.8, 6.8, -0.12),
        (-5.2, 10.4, 12.8, 6.2, 0.10),
    )
    for level_index, ((z, tilt), (cx, cy, width, depth, yaw)) in enumerate(zip(levels, floor_specs)):
        create_slab(
            "collapsed_building_floor_{:02d}".format(level_index),
            (cx, cy, z),
            width,
            depth,
            random.uniform(0.30, 0.46),
            (tilt, random.uniform(-0.08, 0.08), yaw),
            materials["concrete"],
            materials["raw"],
            structure,
            crack_material=materials["dark"],
            crack_target=detail,
        )

    # Only some columns remain continuous; the missing bays explain the
    # displaced floors and expose the interior voids.
    column_positions = (
        (-11.3, 7.25, 2.4), (-5.5, 7.15, 3.2), (1.2, 7.35, 2.2),
        (-11.0, 13.3, 2.8), (-4.0, 13.4, 3.5), (1.4, 13.0, 2.0),
    )
    for index, (x, y, height) in enumerate(column_positions):
        create_box(
            "collapsed_building_column_{:02d}".format(index),
            (x, y, height),
            (0.48, 0.52, height * 1.55),
            materials["raw"],
            rotation=(random.uniform(-0.10, 0.10), random.uniform(-0.16, 0.16), random.uniform(-0.06, 0.06)),
            bevel=0.045,
            target=structure,
        )
        if index in (1, 4):
            bent_wire(
                "collapsed_column_rebar_{:02d}".format(index),
                (
                    (x - 0.16, y, height * 1.30),
                    (x + random.uniform(-0.25, 0.25), y - 0.16, height * 1.72),
                    (x + random.uniform(-0.42, 0.42), y - 0.25, height * 1.55),
                ),
                0.030,
                materials["metal"],
                detail,
            )

    # Broken front facade pieces make the remaining building legible without
    # forming a solid wall that hides the rescue activity.
    for index, (x, z, width, height, yaw) in enumerate(
        (
            (-9.0, 2.45, 5.3, 2.2, -0.06),
            (-1.6, 4.45, 4.4, 1.75, 0.12),
            (-8.0, 6.60, 4.8, 1.55, -0.14),
        )
    ):
        wall = create_broken_wall(
            "collapsed_building_facade_{:02d}".format(index),
            (x, 6.95, z),
            width,
            height,
            0.28,
            yaw,
            materials["brick"] if index == 0 else materials["concrete"],
            materials["raw"],
            structure,
        )
        wall.rotation_euler[0] = random.uniform(-0.16, 0.18)
        wall.rotation_euler[1] = random.uniform(-0.14, 0.14)

    # Two floors have fallen toward the search area, producing overlap and
    # strong occlusion instead of a stack of parallel horizontal cards.
    for index, (x, y, z, width, depth, rotation) in enumerate(
        (
            (-8.0, 6.0, 2.35, 7.0, 4.2, (0.38, -0.22, -0.22)),
            (-0.5, 7.0, 4.35, 5.8, 3.4, (-0.28, 0.26, 0.35)),
            (-6.2, 8.1, 6.25, 5.0, 3.0, (0.24, 0.18, -0.48)),
        )
    ):
        create_slab(
            "collapsed_building_displaced_floor_{:02d}".format(index),
            (x, y, z),
            width,
            depth,
            random.uniform(0.28, 0.42),
            rotation,
            materials["raw"],
            materials["brick"],
            structure,
            crack_material=materials["dark"],
            crack_target=detail,
        )
        for bar_index in range(4):
            start = (x + random.uniform(-width * 0.4, width * 0.4), y + random.uniform(-depth * 0.4, depth * 0.4), z + 0.15)
            end = (start[0] + random.uniform(-1.2, 1.5), start[1] - random.uniform(0.3, 1.5), start[2] + random.uniform(-0.7, 0.8))
            cylinder_between("collapsed_floor_rebar", start, end, 0.022, materials["metal"], 8, detail)


def build_foreground_occlusion(materials, detail, debris, rubble_prototypes):
    """Add near-camera structural occluders that frame the rescue operation.

    Aerial disaster photographs rarely expose every person and slab edge.  The
    foreground is interrupted by broken walls, beams and rubble.  These are
    deliberately offset to leave a central sightline to the stretcher while
    hiding lower bodies and platform edges at realistic depths.
    """
    create_broken_wall(
        "foreground_broken_wall_left",
        (-4.25, -4.45, 0.18),
        5.8,
        3.15,
        0.42,
        -0.32,
        materials["raw"],
        materials["brick"],
        detail,
    )
    create_broken_wall(
        "foreground_broken_wall_right",
        (4.25, -4.05, 0.08),
        3.8,
        2.55,
        0.34,
        0.25,
        materials["concrete"],
        materials["raw"],
        detail,
    )
    create_box(
        "foreground_collapsed_beam_left",
        (-2.75, -4.15, 3.15),
        (5.3, 0.58, 0.52),
        materials["raw"],
        rotation=(0.32, -0.18, -0.34),
        bevel=0.055,
        target=detail,
    )
    create_box(
        "foreground_collapsed_beam_right",
        (3.15, -3.45, 2.45),
        (3.9, 0.46, 0.38),
        materials["wood"],
        rotation=(-0.20, 0.24, 0.46),
        bevel=0.035,
        target=detail,
    )
    # Rebar is bent around the occluder edges rather than drawn as isolated
    # decorative lines, giving the foreground a plausible fracture origin.
    for index, x in enumerate((-5.4, -4.45, 4.0, 4.75)):
        bent_wire(
            "foreground_exposed_rebar_{:02d}".format(index),
            (
                (x, -4.55, 1.25 + random.uniform(-0.15, 0.2)),
                (x + random.uniform(-0.3, 0.25), -4.30, 2.25 + random.uniform(-0.18, 0.2)),
                (x + random.uniform(-0.55, 0.42), -4.02, 1.78 + random.uniform(-0.18, 0.18)),
            ),
            0.035,
            materials["metal"],
            detail,
        )
    if rubble_prototypes:
        for index, (x, y, size, z) in enumerate(
            (
                (-6.0, -2.75, 1.18, 0.54),
                (-4.9, -2.95, 0.82, 0.38),
                (4.9, -2.65, 1.12, 0.48),
                (5.8, -3.10, 0.72, 0.28),
                (0.0, -3.35, 0.68, 0.24),
            )
        ):
            proto = rubble_prototypes[index % len(rubble_prototypes)]
            instance(
                proto,
                "foreground_occluding_rubble_{:02d}".format(index),
                (x, y, z),
                (size, size * random.uniform(0.72, 1.18), size * random.uniform(0.62, 1.10)),
                (random.uniform(-0.7, 0.7), random.uniform(-0.7, 0.7), random.random() * math.tau),
                debris,
            )
    instance(
        crate,
        "rescue_crate_partially_buried",
        (2.55, 0.35, platform_z + 0.28),
        (0.58, 0.52, 0.48),
        (math.radians(-10.0), 0.0, math.radians(28.0)),
        detail,
    )


def setup_camera(scene):
    # Keep the nadir-oblique UAV look, but use a tighter field of view so the
    # rescue operation and the collapsed structure occupy useful image area.
    bpy.ops.object.camera_add(location=(3.0, -31.0, 36.0))
    camera = bpy.context.object
    camera.name = "uav_oblique_nadir_camera"
    camera.data.lens = 58.0
    camera.data.sensor_width = 36.0
    camera.data.dof.use_dof = False
    target = Vector((0.0, 2.0, 1.8))
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = camera
    return camera


def setup_lighting(scene):
    world = scene.world or bpy.data.worlds.new("earthquake_daylight_world")
    scene.world = world
    world.use_nodes = True
    nodes = world.node_tree.nodes
    links = world.node_tree.links
    nodes.clear()
    background = nodes.new("ShaderNodeBackground")
    background.inputs["Color"].default_value = (0.34, 0.39, 0.43, 1.0)
    background.inputs["Strength"].default_value = 0.46
    output = nodes.new("ShaderNodeOutputWorld")
    links.new(background.outputs["Background"], output.inputs["Surface"])

    bpy.ops.object.light_add(type="SUN", location=(-20.0, -30.0, 55.0))
    sun = bpy.context.object
    sun.name = "late_morning_hazy_sun"
    sun.rotation_euler = (math.radians(24.0), math.radians(-18.0), math.radians(-32.0))
    sun.data.energy = 2.85
    sun.data.angle = math.radians(3.0)
    sun.data.use_shadow = True
    sun.data.use_contact_shadow = True


def configure_render(scene, args):
    if args.engine == "CYCLES":
        scene.render.engine = "CYCLES"
        preferences = bpy.context.preferences.addons["cycles"].preferences
        preferences.compute_device_type = "CUDA"
        preferences.get_devices()
        cuda_devices = []
        for device in preferences.devices:
            device.use = device.type == "CUDA"
            if device.use:
                cuda_devices.append(device.name)
        if not cuda_devices:
            raise RuntimeError("No CUDA device available for Cycles")
        print("Cycles CUDA devices: {}".format(cuda_devices))
        scene.cycles.device = "GPU"
        scene.cycles.samples = args.samples
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = 0.025
        # Debian's Blender 3.0 build exposes no valid denoiser enum and returns
        # a black Render Result when denoising is enabled.
        scene.cycles.use_denoising = False
        scene.cycles.max_bounces = 5
        scene.cycles.diffuse_bounces = 2
        scene.cycles.glossy_bounces = 2
        scene.cycles.transmission_bounces = 2
        scene.cycles.volume_bounces = 0
        scene.cycles.use_caustics_reflective = False
        scene.cycles.use_caustics_refractive = False
    else:
        scene.render.engine = "BLENDER_EEVEE"
        scene.eevee.taa_render_samples = args.samples
        scene.eevee.use_gtao = True
        scene.eevee.gtao_distance = 3.5
        scene.eevee.gtao_factor = 1.28
        scene.eevee.use_soft_shadows = True
        scene.eevee.shadow_cube_size = "4096"
        scene.eevee.shadow_cascade_size = "4096"
        scene.eevee.use_volumetric_shadows = True
        scene.eevee.volumetric_tile_size = "4"
        scene.eevee.volumetric_samples = 64
    scene.render.resolution_x = args.resolution_x
    scene.render.resolution_y = args.resolution_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.film_transparent = False
    scene.render.use_file_extension = True
    scene.render.filepath = args.output
    scene.render.resolution_percentage = 100
    try:
        scene.view_settings.view_transform = "Filmic"
        scene.view_settings.look = "Medium High Contrast"
    except TypeError:
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.look = "None"
    scene.view_settings.exposure = -0.16
    scene.view_settings.gamma = 1.0
    scene.camera.data.lens = 58.0


def build_scene(args):
    clear_scene()
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0

    structure = collection("STRUCTURE")
    debris = collection("DENSE_DEBRIS")
    detail = collection("REBAR_PIPES_WOOD")
    people = collection("RESCUE_TEAM")
    prototypes_collection = collection("HIDDEN_PROTOTYPES")

    materials = {
        "ground": pbr_material("ground_concrete_debris", "concrete_debris", 7.5, True, (0.82, 0.76, 0.68, 0.26)),
        "concrete": pbr_material("worn_structural_concrete", "concrete_floor_worn_001", 3.2, True, (0.86, 0.83, 0.77, 0.18)),
        "raw": pbr_material("fresh_broken_concrete", "concrete_layers_02", 5.5, True, (0.78, 0.72, 0.64, 0.22)),
        "brick": pbr_material("dusty_red_brick", "brick_wall_006", 5.0, True, (0.72, 0.54, 0.43, 0.24)),
        "brick_gravel": pbr_material("loose_brick_gravel", "brick_gravel", 5.0, True),
        "dark": procedural_material("deep_void", (0.018, 0.016, 0.014, 1.0), 1.0, noise_scale=9.0, bump=0.0),
        "metal": procedural_material("rusted_rebar", (0.115, 0.055, 0.026, 1.0), 0.62, 0.55, 8.0, 0.22),
        "wood": procedural_material("splintered_dirty_wood", (0.20, 0.105, 0.052, 1.0), 0.86, 0.0, 7.0, 0.24),
        "pvc": procedural_material("dusty_pvc", (0.32, 0.35, 0.35, 1.0), 0.67, 0.0, 10.0, 0.08),
        "soot": procedural_material("soot_and_wet_dust", (0.095, 0.070, 0.052, 1.0), 0.96, 0.0, 5.0, 0.1),
        # Desaturated workwear retains the visual cue of a rescue team without
        # producing the synthetic neon-orange blobs seen in the first previews.
        "orange": procedural_material("rescue_orange", (0.64, 0.095, 0.018, 1.0), 0.68, 0.0, 10.0, 0.08),
        "orange_dark": procedural_material("rescue_orange_shadow", (0.30, 0.030, 0.008, 1.0), 0.76, 0.0, 8.0, 0.08),
        "helmet": procedural_material("rescue_helmet", (0.72, 0.18, 0.012, 1.0), 0.43, 0.0, 14.0, 0.05),
        "reflective": procedural_material("rescue_reflective", (0.62, 0.73, 0.105, 1.0), 0.48, 0.0, 12.0, 0.03),
        "glove": procedural_material("work_gloves", (0.08, 0.095, 0.105, 1.0), 0.82, 0.0, 10.0, 0.05),
        "stretcher": procedural_material("stretcher_fabric", (0.55, 0.045, 0.018, 1.0), 0.72, 0.0, 6.0, 0.05),
        "victim": procedural_material("victim_dusty_clothes", (0.11, 0.13, 0.14, 1.0), 0.88, 0.0, 8.0, 0.08),
        "skin": procedural_material("skin", (0.36, 0.19, 0.115, 1.0), 0.62, 0.0, 10.0, 0.03),
        "equipment_metal": procedural_material(
            "field_equipment_generator", (0.075, 0.090, 0.082, 1.0), 0.76, 0.18, 12.0, 0.12
        ),
        "equipment_wood": procedural_material(
            "field_equipment_weathered_wood", (0.18, 0.082, 0.030, 1.0), 0.90, 0.0, 7.0, 0.20
        ),
    }

    build_ground(materials["ground"], structure)
    build_surviving_platform(
        (materials["concrete"], materials["raw"], materials["brick"], materials["metal"]),
        structure,
        detail,
    )
    build_collapsed_clusters(materials["concrete"], materials["raw"], materials["dark"], structure, detail)

    rock_mat = pbr_material("scanned_rock_original", "rock_09", 1.0, False, (0.78, 0.75, 0.69, 0.18))
    stone_mat = pbr_material("scanned_stone_original", "stone_01", 1.0, False, (0.76, 0.72, 0.65, 0.22))
    small_rock_mat = pbr_material("scanned_small_rocks", "sand_rocks_small_01", 1.0, False, (0.75, 0.68, 0.58, 0.24))
    rock = import_fbx_prototype("rock_09", rock_mat, prototypes_collection)
    stone = import_fbx_prototype("stone_01", stone_mat, prototypes_collection)
    small_rock = import_fbx_prototype("sand_rocks_small_01", small_rock_mat, prototypes_collection)
    scanned_stones = import_fbx_prototypes(
        "namaqualand_stones_01", materials["raw"], prototypes_collection
    )
    scanned_rocks = import_fbx_prototypes(
        "namaqualand_rocks_01", materials["raw"], prototypes_collection
    )
    concrete_rock = material_variant(rock, "prototype_scanned_concrete_chunk", materials["raw"], prototypes_collection)
    brick_rock = material_variant(stone, "prototype_scanned_brick_chunk", materials["brick"], prototypes_collection)
    scanned_brick = [
        material_variant(
            prototype,
            "prototype_scanned_brick_{:02d}".format(index),
            materials["brick"],
            prototypes_collection,
        )
        for index, prototype in enumerate(scanned_stones)
    ]
    scatter_debris(
        [rock, stone, small_rock, concrete_rock, brick_rock]
        + scanned_stones
        + scanned_rocks
        + scanned_brick,
        [
            make_brick_prototype("prototype_red_brick", materials["brick"], prototypes_collection),
            make_brick_prototype("prototype_gray_block", materials["raw"], prototypes_collection, (0.32, 0.16, 0.11)),
        ],
        debris,
    )
    build_secondary_debris(
        (materials["raw"], materials["wood"], materials["metal"], materials["pvc"], materials["brick"], materials["soot"]),
        structure,
        detail,
    )
    build_collapsed_building_shell(materials, structure, detail)
    build_rescue_group(materials, people, detail)
    build_rescue_equipment(materials, detail, prototypes_collection)
    build_foreground_occlusion(
        materials,
        detail,
        debris,
        [value for value in (rock, concrete_rock) + tuple(scanned_stones) + tuple(scanned_rocks) if value],
    )

    barrier_material = pbr_material("barrier_scan_material", "concrete_road_barrier", 1.0, False)
    barrier = import_fbx_prototype("concrete_road_barrier", barrier_material, prototypes_collection)
    for index, values in enumerate(((-29.0, 8.5, 1.1, -0.6), (31.0, 5.0, 1.3, 0.9), (26.0, -17.0, 1.2, -0.2))):
        instance(barrier, "buried_barrier_{:02d}".format(index), values[:3], (2.2, 1.1, 1.0), (0.3, -0.2, values[3]), detail)

    setup_camera(scene)
    setup_lighting(scene)
    configure_render(scene, args)
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    return scene


def main():
    args = parse_args()
    scene = build_scene(args)
    if args.save_blend:
        blend_path = str(Path(args.output).with_suffix(".blend"))
        bpy.ops.wm.save_as_mainfile(filepath=blend_path)
        print("Saved {}".format(blend_path))
    bpy.ops.render.render(write_still=False)
    render_result = bpy.data.images["Render Result"]
    render_result.save_render(filepath=scene.render.filepath, scene=scene)
    saved_result = bpy.data.images.load(scene.render.filepath, check_existing=False)
    pixels = saved_result.pixels
    pixel_values = array("f", [0.0]) * len(pixels)
    pixels.foreach_get(pixel_values)
    pixel_count = len(pixel_values) // 4
    pixel_step = max(1, pixel_count // 16384)
    sampled_rgb = []
    for pixel_index in range(0, pixel_count, pixel_step):
        base = pixel_index * 4
        sampled_rgb.extend(
            (
                float(pixel_values[base]),
                float(pixel_values[base + 1]),
                float(pixel_values[base + 2]),
            )
        )
    mean_value = sum(sampled_rgb) / max(1, len(sampled_rgb))
    minimum = min(sampled_rgb, default=0.0)
    maximum = max(sampled_rgb, default=0.0)
    print(
        "Render acceptance: min={:.6f} mean={:.6f} max={:.6f}".format(
            minimum, mean_value, maximum
        )
    )
    if mean_value < 0.01 or maximum < 0.08:
        bpy.data.images.remove(saved_result)
        if os.path.exists(scene.render.filepath):
            os.unlink(scene.render.filepath)
        raise RuntimeError("Rendered RGB failed non-black pixel acceptance")
    bpy.data.images.remove(saved_result)
    print("Rendered {}".format(scene.render.filepath))


if __name__ == "__main__":
    main()
