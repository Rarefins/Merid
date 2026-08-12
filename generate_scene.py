import bpy
import os, random, json, math

OUTPUT_DIR = "/root/autodl-tmp/thermal_sim/output"
RESOLUTION = 640

# Thermal properties: (temperature_C, emissivity) from literature
THERMAL_DB = {
    "person_skin":    (34, 0.95),
    "person_clothed": (28, 0.90),
    "concrete":       (35, 0.92),
    "concrete_shade": (22, 0.92),
    "steel":          (45, 0.80),
    "soil":           (30, 0.93),
    "vegetation":     (25, 0.97),
    "water":          (18, 0.95),
    "wood":           (28, 0.90),
    "asphalt":        (40, 0.93),
}

SB_CONST = 5.670374419e-8

def temp_to_emission(temp_c, emissivity):
    T_K = temp_c + 273.15
    radiance = emissivity * SB_CONST * (T_K ** 4)
    # Normalize to Blender-friendly range
    ref = 0.95 * SB_CONST * (307.15 ** 4)  # human body reference ~520 W/m2
    return max(0.1, radiance / ref * 5.0)  # Human ~5, concrete ~3, cold ~0.5

def make_thermal_material(name, temp_c, emissivity):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    nodes.clear()
    emit = nodes.new(type='ShaderNodeEmission')
    emit.inputs['Strength'].default_value = temp_to_emission(temp_c, emissivity)
    bb = nodes.new(type='ShaderNodeBlackbody')
    bb.inputs['Temperature'].default_value = temp_c + 273.15
    output = nodes.new(type='ShaderNodeOutputMaterial')
    mat.node_tree.links.new(bb.outputs['Color'], emit.inputs['Color'])
    mat.node_tree.links.new(emit.outputs['Emission'], output.inputs['Surface'])
    return mat

def clear_scene():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    for m in bpy.data.materials:
        bpy.data.materials.remove(m)

def setup_rendering():
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = RESOLUTION
    scene.render.resolution_y = RESOLUTION
    scene.render.image_settings.color_depth = '8'

def create_ground(size=80):
    bpy.ops.mesh.primitive_plane_add(size=size, location=(0, 0, -0.1))
    ground = bpy.context.object
    ground.name = "ground_plane"
    tex = bpy.data.textures.new(name="gnd_tex", type='STUCCI')
    tex.noise_scale = 0.5
    disp = ground.modifiers.new(name="disp", type='DISPLACE')
    disp.texture = tex
    disp.strength = 0.5
    mat = make_thermal_material("mat_ground", *THERMAL_DB["soil"])
    ground.data.materials.append(mat)

def create_rubble_pile(cx, cy, count=15):
    pieces = []
    for i in range(count):
        sx = random.uniform(0.5, 3.0)
        sy = random.uniform(0.5, 3.0)
        sz = random.uniform(0.2, 1.5)
        x = cx + random.uniform(-3, 3)
        y = cy + random.uniform(-3, 3)
        z = random.uniform(0, 3)
        bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, z + sx/2))
        obj = bpy.context.object
        obj.scale = (sx, sy, sz)
        obj.rotation_euler = (random.uniform(-0.3, 0.3), random.uniform(-0.3, 0.3), random.uniform(-0.3, 0.3))
        obj.name = "rubble_{}".format(i)
        if random.random() < 0.6:
            mat = make_thermal_material("mat_rb_hot_{}".format(i), *THERMAL_DB["concrete"])
        else:
            mat = make_thermal_material("mat_rb_cool_{}".format(i), *THERMAL_DB["concrete_shade"])
        obj.data.materials.append(mat)
        pieces.append(obj)
    return pieces

def create_steel_rebar(x, y, z):
    bpy.ops.mesh.primitive_cylinder_add(radius=0.05, depth=random.uniform(1, 3),
                                         location=(x, y, z))
    obj = bpy.context.object
    obj.name = "rebar"
    obj.rotation_euler = (random.uniform(0, 1.57), random.uniform(0, 1.57), 0)
    mat = make_thermal_material("mat_steel", *THERMAL_DB["steel"])
    obj.data.materials.append(mat)
    return obj

def create_person(x, y, z, pose):
    parts = []
    skin_mat = make_thermal_material("mat_skin_{}".format(len(bpy.data.materials)),
                                      *THERMAL_DB["person_skin"])
    cloth_mat = make_thermal_material("mat_cloth_{}".format(len(bpy.data.materials)),
                                       *THERMAL_DB["person_clothed"])

    if pose == "lying":
        bpy.ops.mesh.primitive_cylinder_add(radius=0.25, depth=1.2,
                                             location=(x, y, z + 0.3),
                                             rotation=(1.57, random.uniform(-0.2, 0.2), 0))
        torso = bpy.context.object
        torso.name = "person_torso"
        torso.data.materials.append(cloth_mat)
        parts.append(torso)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.15, location=(x + 0.6, y, z + 0.35))
        head = bpy.context.object
        head.name = "person_head"
        head.data.materials.append(skin_mat)
        parts.append(head)
        for side in [-1, 1]:
            bpy.ops.mesh.primitive_cylinder_add(radius=0.08, depth=0.7,
                                                 location=(x + side * 0.3, y, z + 0.2),
                                                 rotation=(0, 1.57, random.uniform(-0.5, 0.5)))
            arm = bpy.context.object
            arm.data.materials.append(cloth_mat)
            parts.append(arm)
        for lo in [-0.3, -0.5]:
            bpy.ops.mesh.primitive_cylinder_add(radius=0.12, depth=0.9,
                                                 location=(x + lo, y, z + 0.15),
                                                 rotation=(1.57, random.uniform(-0.3, 0.3), 0))
            leg = bpy.context.object
            leg.data.materials.append(cloth_mat)
            parts.append(leg)

    elif pose == "sitting":
        bpy.ops.mesh.primitive_cylinder_add(radius=0.25, depth=0.8,
                                             location=(x, y, z + 0.6), rotation=(0, 0, 0))
        torso = bpy.context.object
        torso.data.materials.append(cloth_mat)
        parts.append(torso)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.15, location=(x, y, z + 1.1))
        head = bpy.context.object
        head.data.materials.append(skin_mat)
        parts.append(head)
        for side in [-1, 1]:
            bpy.ops.mesh.primitive_cylinder_add(radius=0.08, depth=0.6,
                                                 location=(x + side * 0.3, y, z + 0.6),
                                                 rotation=(0, 1.57, random.uniform(-0.3, 0.3)))
            arm = bpy.context.object
            arm.data.materials.append(cloth_mat)
            parts.append(arm)

    elif pose == "half_buried":
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.15, location=(x, y, z + 0.2))
        head = bpy.context.object
        head.data.materials.append(skin_mat)
        parts.append(head)
        bpy.ops.mesh.primitive_cylinder_add(radius=0.08, depth=0.5,
                                             location=(x + 0.2, y, z + 0.15),
                                             rotation=(0, 1.57, -0.5))
        arm = bpy.context.object
        arm.data.materials.append(cloth_mat)
        parts.append(arm)

    return parts

def setup_camera_drone(height, distance):
    bpy.ops.object.camera_add(location=(0, -distance, height))
    cam = bpy.context.object
    cam.rotation_euler = (1.4, 0, 0)
    bpy.context.scene.camera = cam
    return cam

def render_thermal():
    scene = bpy.context.scene
    world = bpy.data.worlds['World']
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.0
    scene.render.filepath = os.path.join(OUTPUT_DIR, "thermal", "test_thermal.png")
    scene.render.image_settings.color_mode = 'BW'
    scene.render.image_settings.file_format = 'PNG'
    bpy.ops.render.render(write_still=True)
    print("Thermal rendered")

def render_visible():
    """Render visible RGB pass with simple colored materials and sun lighting."""
    scene = bpy.context.scene

    # Remove old materials and assign simple colored ones
    for mat in bpy.data.materials:
        bpy.data.materials.remove(mat)

    # Create simple colored materials
    color_map = {
        "ground_plane": (0.45, 0.40, 0.35, 1.0),
        "rubble": (0.55, 0.50, 0.45, 1.0),
        "rebar": (0.25, 0.22, 0.20, 1.0),
        "person_head": (0.75, 0.60, 0.50, 1.0),
        "person_torso": (0.15, 0.25, 0.65, 1.0),
        "person_arm": (0.15, 0.25, 0.65, 1.0),
        "person_leg": (0.15, 0.20, 0.55, 1.0),
    }

    for obj in bpy.data.objects:
        if obj.type == 'MESH':
            color = (0.5, 0.5, 0.5, 1.0)  # default gray
            for key, c in color_map.items():
                if key in obj.name:
                    color = c
                    break
            mat = bpy.data.materials.new(name="vis_{}".format(obj.name))
            mat.use_nodes = True
            nodes = mat.node_tree.nodes
            nodes.clear()
            bsdf = nodes.new(type='ShaderNodeBsdfDiffuse')
            bsdf.inputs['Color'].default_value = color
            output = nodes.new(type='ShaderNodeOutputMaterial')
            mat.node_tree.links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
            obj.data.materials.clear()
            obj.data.materials.append(mat)

    # Add sun light
    bpy.ops.object.light_add(type='SUN', location=(30, -50, 60))
    sun = bpy.context.object
    sun.data.energy = 8
    sun.data.angle = 0.5

    # Sky background
    world = bpy.data.worlds['World']
    world.use_nodes = True
    nodes = world.node_tree.nodes
    nodes['Background'].inputs['Strength'].default_value = 1.5
    nodes['Background'].inputs['Color'].default_value = (0.6, 0.75, 1.0, 1.0)

    scene.render.filepath = os.path.join(OUTPUT_DIR, "visible", "test_visible.png")
    scene.render.image_settings.color_mode = 'RGB'
    bpy.ops.render.render(write_still=True)

    # Cleanup
    bpy.data.objects.remove(sun)
    for mat in bpy.data.materials:
        bpy.data.materials.remove(mat)
    print("Visible rendered")

# === MAIN ===
if __name__ == '__main__':
    random.seed(42)
    clear_scene()
    setup_rendering()

    print("Building earthquake scene...")
    create_ground(size=80)

    rubble_positions = [
        (-15, -10), (10, -15), (0, 5), (-5, 20), (15, 10),
        (-20, 0), (20, -5), (0, -20), (-10, 15), (5, -8)
    ]
    for pos in rubble_positions:
        create_rubble_pile(pos[0], pos[1], count=random.randint(8, 20))

    for _ in range(8):
        create_steel_rebar(random.uniform(-20, 20), random.uniform(-20, 20),
                          random.uniform(0.5, 2))

    person_configs = [
        (-8, 3, "lying"),
        (12, -8, "sitting"),
        (-3, -15, "half_buried"),
        (5, 10, "lying"),
        (-15, -5, "half_buried"),
        (18, 3, "lying"),
        (-12, 12, "sitting"),
    ]
    for px, py, pose in person_configs:
        create_person(px, py, 0, pose)

    setup_camera_drone(height=40, distance=60)
    print("Scene built. Rendering...")
    render_thermal()
    render_visible()
    print("Done!")
