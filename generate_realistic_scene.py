import bpy
import os, random, math

OUTPUT_DIR = "/root/autodl-tmp/thermal_sim/output"
RESOLUTION = 640

# ============================================================
# THERMAL PROPERTIES (Stefan-Boltzmann law based)
# ============================================================
SB_CONST = 5.670374419e-8

THERMAL_DB = {
    "person_skin":    (34, 0.95),
    "person_clothed": (28, 0.90),
    "rescue_vest":    (30, 0.85),
    "concrete_sun":   (40, 0.92),
    "concrete_shade": (22, 0.92),
    "brick":          (35, 0.90),
    "steel":          (50, 0.80),
    "steel_cold":     (25, 0.80),
    "soil_dry":       (35, 0.93),
    "soil_wet":       (20, 0.95),
    "wood":           (30, 0.90),
    "asphalt":        (45, 0.93),
    "glass":          (35, 0.85),
    "dust":           (30, 0.95),
    "water_puddle":   (18, 0.96),
    "vegetation":     (28, 0.97),
}

def temp_to_emission(temp_c, emissivity):
    T_K = temp_c + 273.15
    radiance = emissivity * SB_CONST * (T_K ** 4)
    ref = 0.95 * SB_CONST * (307.15 ** 4)
    # Wider scaling: human=1.0 reference, concrete=0.5-0.7, steel=0.8, cold=0.05
    return max(0.02, radiance / ref * 1.2)

def make_thermal_material(name, temp_c, emissivity, variation=0.1):
    """Create emission-only material with noise for realistic thermal texture."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    nodes.clear()

    strength = temp_to_emission(temp_c, emissivity)

    # Emission shader
    emit = nodes.new(type='ShaderNodeEmission')
    emit.inputs['Strength'].default_value = strength

    # Blackbody color
    bb = nodes.new(type='ShaderNodeBlackbody')
    bb.inputs['Temperature'].default_value = temp_c + 273.15

    # Noise texture for surface temperature variation (CRITICAL for realism)
    noise = nodes.new(type='ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = random.uniform(3.0, 15.0)
    noise.inputs['Detail'].default_value = random.uniform(2.0, 6.0)

    # Map noise to small strength variation
    color_ramp = nodes.new(type='ShaderNodeValToRGB')
    color_ramp.color_ramp.elements[0].position = 0.3
    color_ramp.color_ramp.elements[0].color = (0.7, 0.7, 0.7, 1.0)
    color_ramp.color_ramp.elements[1].position = 0.7
    color_ramp.color_ramp.elements[1].color = (1.3, 1.3, 1.3, 1.0)

    # Multiply noise with emission strength
    mult = nodes.new(type='ShaderNodeMath')
    mult.operation = 'MULTIPLY'
    mult.inputs[1].default_value = strength

    output = nodes.new(type='ShaderNodeOutputMaterial')
    mat.node_tree.links.new(bb.outputs['Color'], emit.inputs['Color'])
    mat.node_tree.links.new(noise.outputs['Fac'], color_ramp.inputs['Fac'])
    mat.node_tree.links.new(color_ramp.outputs['Color'], mult.inputs[0])
    mat.node_tree.links.new(mult.outputs['Value'], emit.inputs['Strength'])
    mat.node_tree.links.new(emit.outputs['Emission'], output.inputs['Surface'])
    return mat

def make_visible_material(name, color):
    """Create simple colored material for visible render."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    nodes.clear()
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = color
    bsdf.inputs['Roughness'].default_value = 0.8
    output = nodes.new(type='ShaderNodeOutputMaterial')
    mat.node_tree.links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    return mat

# ============================================================
# SCENE ELEMENTS
# ============================================================

def clear_scene():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    for m in bpy.data.materials:
        bpy.data.materials.remove(m)
    for t in bpy.data.textures:
        bpy.data.textures.remove(t)

def create_ground(size=120):
    """Create uneven rubble-strewn ground."""
    bpy.ops.mesh.primitive_plane_add(size=size, location=(0, 0, -0.05))
    ground = bpy.context.object
    ground.name = "ground"

    # Add noise displacement for uneven terrain
    tex = bpy.data.textures.new(name="terrain_noise", type='CLOUDS')
    tex.noise_scale = 0.3
    tex.noise_depth = 6

    disp = ground.modifiers.new(name="terrain_disp", type='DISPLACE')
    disp.texture = tex
    disp.strength = 1.5  # Gentle undulation

    # Subdivide for detail
    ground.modifiers.new(name="subdiv", type='SUBSURF')
    ground.modifiers['subdiv'].levels = 3
    ground.modifiers['subdiv'].render_levels = 4

    # Apply thermal material
    mat_t = make_thermal_material("t_ground", *THERMAL_DB["soil_dry"])
    mat_v = make_visible_material("v_ground", (0.55, 0.48, 0.40, 1.0))  # Dusty brown-gray
    ground.data.materials.append(mat_t)
    # Visible material added later during visible render
    return ground

def create_collapsed_building(cx, cy, floors=4, rotation=0):
    """
    Create a pancake-collapsed building.
    Floors stacked at slight angles, debris scattered around perimeter.
    """
    objects = []

    # Building footprint (rough rectangle)
    bw = random.uniform(8, 15)  # width
    bd = random.uniform(6, 12)  # depth
    fh = 0.3  # floor thickness

    # Create collapsed floors stacked at angles
    for i in range(floors):
        # Each floor pancaked at a different angle
        z = i * fh + random.uniform(-0.1, 0.2)
        rx = random.uniform(-0.3, 0.3)
        ry = random.uniform(-0.3, 0.3)
        rz = random.uniform(-0.2, 0.2) + rotation

        x = cx + random.uniform(-1.5, 1.5)
        y = cy + random.uniform(-1.0, 1.0)

        bpy.ops.mesh.primitive_cube_add(
            size=1, location=(x, y, z))
        obj = bpy.context.object
        obj.scale = (bw + random.uniform(-1, 1), bd + random.uniform(-0.5, 0.5), fh)
        obj.rotation_euler = (rx, ry, rz)
        obj.name = "floor_{}_{}".format(i, len(objects))

        mat_t = make_thermal_material("t_floor_{}".format(i), *THERMAL_DB["concrete_sun"], variation=0.3)
        obj.data.materials.append(mat_t)
        objects.append(obj)

    # Scattered wall fragments and debris around building
    for _ in range(random.randint(15, 30)):
        sx = random.uniform(0.3, 3.0)
        sy = random.uniform(0.3, 2.0)
        sz = random.uniform(0.1, 1.0)
        x = cx + random.uniform(-bw-3, bw+3)
        y = cy + random.uniform(-bd-3, bd+3)
        z = random.uniform(0, floors * fh * 0.7)

        bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, z + sz/2))
        obj = bpy.context.object
        obj.scale = (sx, sy, sz)
        obj.rotation_euler = (
            random.uniform(-0.8, 0.8),
            random.uniform(-0.8, 0.8),
            random.uniform(-0.8, 0.8)
        )
        obj.name = "debris_{}".format(len(objects))

        # Mix of concrete and brick
        if random.random() < 0.7:
            mat_t = make_thermal_material("t_debris_{}".format(len(objects)),
                                           *THERMAL_DB["concrete_sun"], variation=0.4)
        else:
            mat_t = make_thermal_material("t_brick_{}".format(len(objects)),
                                           *THERMAL_DB["brick"], variation=0.3)
        obj.data.materials.append(mat_t)
        objects.append(obj)

    # Exposed rebars
    for _ in range(random.randint(3, 8)):
        rx = cx + random.uniform(-bw, bw)
        ry = cy + random.uniform(-bd, bd)
        rz = random.uniform(0.5, floors * fh * 0.6)
        bpy.ops.mesh.primitive_cylinder_add(
            radius=0.04, depth=random.uniform(1, 3),
            location=(rx, ry, rz))
        obj = bpy.context.object
        obj.rotation_euler = (random.uniform(0, 1.5), random.uniform(0, 1.5), 0)
        obj.name = "rebar_{}".format(len(objects))
        mat_t = make_thermal_material("t_rebar_{}".format(len(objects)),
                                       *THERMAL_DB["steel"], variation=0.2)
        obj.data.materials.append(mat_t)
        objects.append(obj)

    return objects

def create_standing_wall(cx, cy, width, height, thickness=0.3, rotation=0):
    """Create a partially standing damaged wall."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=(cx, cy, height/2))
    wall = bpy.context.object
    wall.scale = (width, thickness, height)
    wall.rotation_euler = (0, 0, rotation)
    wall.name = "standing_wall"

    # Damage: irregular top edge via boolean cut
    # Simplified: just tilt slightly and add cracks
    mat_t = make_thermal_material("t_wall", *THERMAL_DB["concrete_sun"], variation=0.3)
    wall.data.materials.append(mat_t)
    return wall

def create_rubble_field(cx, cy, radius=8, density=50):
    """Create scattered small-medium debris in an area."""
    objects = []
    for _ in range(density):
        sx = random.uniform(0.15, 1.5)
        sy = random.uniform(0.15, 1.5)
        sz = random.uniform(0.05, 0.8)

        angle = random.uniform(0, 2 * math.pi)
        dist = random.uniform(0, radius)
        x = cx + dist * math.cos(angle)
        y = cy + dist * math.sin(angle)
        z = sz / 2

        bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, z))
        obj = bpy.context.object
        obj.scale = (sx, sy, sz)
        obj.rotation_euler = (
            random.uniform(-1.5, 1.5),
            random.uniform(-1.5, 1.5),
            random.uniform(-1.5, 1.5)
        )
        obj.name = "small_rubble_{}".format(len(objects))

        r = random.random()
        if r < 0.5:
            mat_t = make_thermal_material("t_sr_{}".format(len(objects)),
                                           *THERMAL_DB["concrete_sun"], variation=0.5)
        elif r < 0.8:
            mat_t = make_thermal_material("t_sr_{}".format(len(objects)),
                                           *THERMAL_DB["brick"], variation=0.4)
        else:
            mat_t = make_thermal_material("t_sr_{}".format(len(objects)),
                                           *THERMAL_DB["soil_dry"], variation=0.3)
        obj.data.materials.append(mat_t)
        objects.append(obj)
    return objects

def create_person(x, y, z, pose, wearing_vest=False):
    """Create a simplified person at small scale (~1.7m tall at this drone height)."""
    parts = []

    skin_mat = make_thermal_material("t_skin_{}".format(random.randint(0,9999)),
                                      *THERMAL_DB["person_skin"])
    cloth_mat = make_thermal_material("t_cloth_{}".format(random.randint(0,9999)),
                                       *THERMAL_DB["person_clothed"])
    vest_mat = make_thermal_material("t_vest_{}".format(random.randint(0,9999)),
                                      *THERMAL_DB["rescue_vest"]) if wearing_vest else cloth_mat

    if pose == "lying":
        # Torso
        bpy.ops.mesh.primitive_cylinder_add(radius=0.20, depth=0.9, location=(x, y, z + 0.2),
                                             rotation=(1.57, random.uniform(-0.2, 0.2), 0))
        torso = bpy.context.object
        torso.name = "p_torso"
        torso.data.materials.append(vest_mat if wearing_vest else cloth_mat)
        parts.append(torso)

        # Head
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.12, location=(x + 0.45, y, z + 0.25))
        head = bpy.context.object
        head.name = "p_head"
        head.data.materials.append(skin_mat)
        parts.append(head)

        # Arms
        for side in [-1, 1]:
            bpy.ops.mesh.primitive_cylinder_add(radius=0.06, depth=0.55,
                                                 location=(x + side * 0.25, y, z + 0.15),
                                                 rotation=(0, 1.57, random.uniform(-0.5, 0.5)))
            arm = bpy.context.object
            arm.data.materials.append(cloth_mat)
            parts.append(arm)

    elif pose == "sitting":
        bpy.ops.mesh.primitive_cylinder_add(radius=0.20, depth=0.6, location=(x, y, z + 0.45),
                                             rotation=(0, 0, 0))
        torso = bpy.context.object
        torso.name = "p_torso"
        torso.data.materials.append(vest_mat if wearing_vest else cloth_mat)
        parts.append(torso)

        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.12, location=(x, y, z + 0.85))
        head = bpy.context.object
        head.name = "p_head"
        head.data.materials.append(skin_mat)
        parts.append(head)

    elif pose == "half_buried":
        # Only visible: head + one arm/shoulder above rubble
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.12, location=(x, y, z + 0.15))
        head = bpy.context.object
        head.name = "p_head"
        head.data.materials.append(skin_mat)
        parts.append(head)

        bpy.ops.mesh.primitive_cylinder_add(radius=0.06, depth=0.4,
                                             location=(x + 0.15, y, z + 0.1),
                                             rotation=(0, 1.57, -0.5))
        arm = bpy.context.object
        arm.data.materials.append(cloth_mat)
        parts.append(arm)

    return parts

def create_vehicle_wreck(cx, cy, rotation=0):
    """Create a damaged/crushed vehicle partially buried in rubble."""
    objects = []

    # Car body (flattened box)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(cx, cy, 0.4))
    body = bpy.context.object
    body.scale = (2.0, 4.0, 0.5)  # ~4m long, 2m wide, crushed to 1m tall
    body.rotation_euler = (random.uniform(-0.2, 0.2), random.uniform(-0.2, 0.2), rotation)
    body.name = "vehicle_body"
    mat_t = make_thermal_material("t_car_body", *THERMAL_DB["steel"], variation=0.3)
    body.data.materials.append(mat_t)
    objects.append(body)

    # Windows (glass)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(cx + 0.6, cy, 0.6))
    window = bpy.context.object
    window.scale = (0.02, 2.5, 0.4)
    window.rotation_euler = (0, 0, rotation)
    window.name = "vehicle_window"
    mat_t2 = make_thermal_material("t_glass", *THERMAL_DB["glass"], variation=0.2)
    window.data.materials.append(mat_t2)
    objects.append(window)

    return objects

# ============================================================
# RENDERING
# ============================================================

def setup_render():
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = RESOLUTION
    scene.render.resolution_y = RESOLUTION
    scene.render.image_settings.color_depth = '8'
    # EEVEE settings for better quality
    scene.eevee.taa_render_samples = 64
    scene.eevee.use_ssr = True
    scene.eevee.use_gtao = True

def setup_drone_camera(height, distance, target_x=0, target_y=0):
    """Camera from UAV perspective at ~80-120m altitude, oblique angle."""
    bpy.ops.object.camera_add(location=(target_x, target_y - distance, height))
    cam = bpy.context.object
    # Look down at ~70 degrees from horizontal (= 20 degrees from vertical)
    cam.rotation_euler = (math.radians(70), 0, 0)

    # Add track-to constraint to look at target area
    constraint = cam.constraints.new(type='TRACK_TO')
    constraint.target = bpy.data.objects.get('camera_target')
    if not constraint.target:
        bpy.ops.object.empty_add(type='PLAIN_AXES', location=(target_x, target_y, 0))
        target = bpy.context.object
        target.name = 'camera_target'
        constraint.target = target

    bpy.context.scene.camera = cam
    return cam

def render_thermal():
    scene = bpy.context.scene
    # Black world (no light = pure thermal emission)
    world = bpy.data.worlds['World']
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.0

    scene.render.filepath = os.path.join(OUTPUT_DIR, "thermal", "test_thermal.png")
    scene.render.image_settings.color_mode = 'BW'
    bpy.ops.render.render(write_still=True)
    print("Thermal rendered")

def render_visible():
    scene = bpy.context.scene

    # Remove thermal materials, assign visible ones
    color_map = {
        "ground": (0.52, 0.45, 0.38, 1.0),
        "floor": (0.60, 0.55, 0.50, 1.0),
        "debris": (0.58, 0.52, 0.47, 1.0),
        "rebar": (0.30, 0.25, 0.20, 1.0),
        "standing_wall": (0.55, 0.50, 0.48, 1.0),
        "small_rubble": (0.55, 0.48, 0.42, 1.0),
        "p_head": (0.75, 0.60, 0.50, 1.0),
        "p_torso": (0.15, 0.25, 0.55, 1.0),
        "p_arm": (0.15, 0.25, 0.55, 1.0),
        "p_leg": (0.12, 0.20, 0.50, 1.0),
        "vehicle_body": (0.20, 0.25, 0.35, 1.0),
        "vehicle_window": (0.60, 0.70, 0.80, 1.0),
    }

    # Remove all thermal mats, assign visible ones
    for mat in bpy.data.materials:
        bpy.data.materials.remove(mat)

    for obj in bpy.data.objects:
        if obj.type == 'MESH':
            color = (0.5, 0.5, 0.5, 1.0)
            for key, c in color_map.items():
                if key in obj.name:
                    color = c
                    break
            mat = make_visible_material("v_{}".format(obj.name), color)
            obj.data.materials.clear()
            obj.data.materials.append(mat)

    # Add sun
    bpy.ops.object.light_add(type='SUN', location=(30, -50, 60))
    sun = bpy.context.object
    sun.data.energy = 6
    sun.data.angle = 0.5  # Softer shadows

    # Sky
    world = bpy.data.worlds['World']
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs['Strength'].default_value = 1.0
    world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.55, 0.65, 0.80, 1.0)

    scene.render.filepath = os.path.join(OUTPUT_DIR, "visible", "test_visible.png")
    scene.render.image_settings.color_mode = 'RGB'
    bpy.ops.render.render(write_still=True)

    bpy.data.objects.remove(sun)
    print("Visible rendered")

# ============================================================
# MAIN
# ============================================================
if __name__ == '__main__':
    random.seed(2026)

    clear_scene()
    setup_render()

    print("Building earthquake scene...")

    # Ground
    create_ground(size=120)

    # Cold sky background (emulates cold sky in LWIR ~ -30C = very dark)
    bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, 60))
    sky = bpy.context.object
    sky.name = 'cold_sky'
    mat_sky = make_thermal_material('t_sky', -40.0, 0.99)
    sky.data.materials.append(mat_sky)

    # Collapsed buildings (main features)
    create_collapsed_building(-15, -10, floors=4, rotation=0.1)
    create_collapsed_building(10, -15, floors=5, rotation=-0.2)
    create_collapsed_building(0, 8, floors=3, rotation=0.3)
    create_collapsed_building(-20, 5, floors=6, rotation=-0.15)
    create_collapsed_building(15, 10, floors=4, rotation=0.05)

    # Standing wall remnants
    create_standing_wall(-8, -5, 6, 3, rotation=0.3)
    create_standing_wall(12, -8, 4, 2.5, rotation=-0.1)

    # Scattered rubble fields
    for pos in [(-12, -5), (5, 0), (-5, 15), (18, -10), (0, -18)]:
        create_rubble_field(pos[0], pos[1], radius=random.uniform(5, 10), density=random.randint(30, 60))

    # People (victims + rescuers)
    # Victims - lying or half-buried in rubble
    create_person(-12, -8, 0.3, "lying", wearing_vest=False)
    create_person(8, -12, 0.1, "half_buried", wearing_vest=False)
    create_person(-3, 3, 0.2, "lying", wearing_vest=False)
    create_person(18, 5, 0.15, "half_buried", wearing_vest=False)
    create_person(-18, -12, 0.1, "lying", wearing_vest=False)

    # Rescue workers - sitting or standing near rubble
    create_person(-10, -3, 0.3, "sitting", wearing_vest=True)
    create_person(5, -5, 0.3, "sitting", wearing_vest=True)
    create_person(-5, 10, 0.3, "sitting", wearing_vest=True)

    # Damaged vehicle
    create_vehicle_wreck(-5, -12, rotation=0.4)
    create_vehicle_wreck(15, 2, rotation=-0.3)

    # Camera at drone altitude
    setup_drone_camera(height=45, distance=65, target_x=-2, target_y=-3)

    print("Scene built with {} objects".format(len(bpy.data.objects)))
    print("Rendering thermal...")
    render_thermal()
    print("Rendering visible...")
    render_visible()
    print("Done!")
