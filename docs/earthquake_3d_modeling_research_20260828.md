# Earthquake Collapse 3D Modeling Research (2026-08-28)

## Scope

This review asks a narrow question: how should the project model a recognizable,
physically plausible post-earthquake building instead of a field of manually
scattered slabs? It covers open-source Blender tools, structural-collapse
literature, post-earthquake UAV reconstruction, compatibility with the remote
Blender 3.0.1 environment, and a testable next experiment.

The goal is not to claim an engineering-grade earthquake forecast. The goal is
to produce visually and geometrically plausible collapse states for controlled
RGB-LWIR training-data experiments while preserving exact multimodal alignment.

## Main finding

There is no credible one-click open-source "earthquake scene generator". The
strongest reusable workflow is:

```text
intact structural model
-> separate beams, columns, slabs and infill walls
-> fracture only likely failure regions
-> connect touching elements with breakable constraints
-> apply lateral ground motion or a controlled support failure
-> simulate contact, fracture and settling
-> select and bake a stable collapse state
-> add scanned detail assets, people and rescue equipment
-> render RGB, LWIR, depth, masks and labels from the frozen scene graph
```

This differs fundamentally from the current generators. The current
`build_collapsed_clusters()` and `create_collapsed_building()` functions sample
independent transforms for slabs and rubble. Iteration 10 adds a manually
assembled residual shell, but the load path and the final debris arrangement
still do not come from one connected building. That is why the scene can contain
all the expected object names and still look staged.

## Most relevant open-source projects

### 1. Bullet Constraints Builder (highest methodological relevance)

- Code: <https://github.com/KaiKostack/bullet-constraints-builder>
- License: GPL-2.0
- Original context: EU FP7 INACHUS search-and-rescue project
- Repository evidence: examples include `example_simple-rc-building.blend`,
  `Multi-Family House.blend`, an IFC building, and
  `Earthquake_mag_7_accel.csv`.

This is the closest project found to the required modeling problem. It connects
rigid building components with multiple breakable constraints, evaluates forces
at joints, derives breaking thresholds from material properties, imports ground
motion, exports force/location histories, and includes cavity detection. The
declared application explicitly includes buildings affected by earthquakes and
explosions, debris accumulation, and survivor pockets.

What to borrow:

- Keep columns, beams, slabs and walls as identifiable structural components.
- Generate constraints at actual component interfaces rather than assigning
  random poses to disconnected debris.
- Use different connection/material groups for reinforced concrete, masonry
  infill and non-structural elements.
- Drive the foundation laterally from an acceleration record or a controlled
  synthetic pulse.
- Preserve residual load paths until joint thresholds are exceeded.
- Inspect cavity formation and debris accumulation after settling.

Compatibility decision: do not install the add-on directly in the production
environment yet. Its `bl_info` still declares Blender 2.78, imports deprecated
modules and can automatically attempt to install SymPy. Active 2026 commits show
that the algorithm is maintained, but they do not prove Blender 3.0.1 API
compatibility. Its methods, example scenes and parameters are valuable; direct
use requires an isolated compatibility test on the remote server.

### 2. Structura (best immediate Blender 3.0.1 candidate)

- Code: <https://github.com/bmpq/structura>
- License: GPL-3.0
- Declared Blender version: 3.0.0
- Current add-on version: 0.4.2

Structura builds a BVH for each selected mesh, detects overlapping component
pairs, places a rigid-body constraint at each contact, and can scale the
breaking threshold by exact Boolean intersection volume. It uses Blender APIs
available in the remote 3.0.1 installation and has no listed third-party Python
dependency.

What to borrow or test directly:

- Automatic contact graph generation for beams, columns, slabs and wall pieces.
- Constraint placement at real contact centroids.
- Connection strength scaled by contact/intersection volume.
- Small angular and linear joint leeway before breakage.

Limitations: it does not generate an intact building, fracture components,
calculate engineering material strength, import ground motion, or validate the
result against real collapse data. It supplies the connection layer, not the
whole earthquake model.

### 3. Cell Fracture and Smashing (fracture only, not the main solution)

- Smashing: <https://github.com/hanoixan/Smashing>
- Smashing declares Blender 2.91 and is an alpha add-on last developed in 2021.
- It depends on Cell Fracture and detects disconnected fragment chains.

The useful idea is localized fragmentation followed by a support-connectivity
check. Cell Fracture can create irregular chunks, while Smashing can release
pieces after collision and identify pieces disconnected from the ground.

Decision: do not make Smashing a project dependency. Its maintenance status,
alpha warning and Cell Fracture dependency add risk. Use Blender's fracture
capability only in a preprocessing experiment, and fracture selected column,
wall and slab regions rather than every object uniformly.

### 4. BlenderProc / BlenderProc2 (dataset pipeline reference)

- Code: <https://github.com/DLR-RM/BlenderProc>
- Paper: <https://doi.org/10.21105/joss.04901>
- License: GPL-3.0

BlenderProc is not an earthquake destruction model. It is the strongest
reference for the stage after collapse: asset loading, PBR materials, camera
sampling, collision/physics placement, RGB/depth/normal/segmentation rendering,
and COCO/BOP writing.

Decision: keep the current lightweight Blender script instead of installing the
full framework into Blender 3.0.1. Reuse its separation of scene generation,
camera sampling, rendering, label writing and validation.

### 5. Other projects reviewed but not selected

| Project | Useful idea | Reason not to adopt directly |
| --- | --- | --- |
| `hanoixan/Smashing` | Fracture plus disconnected-piece graph | Alpha, Blender 2.91, inactive, Cell Fracture dependency |
| `lsimic/ProceduralBuildingGenerator` | Parameterized intact building | Blender 2.79 and weak parameter validation |
| `wsparcie/procedural_buildings` | Geometry Nodes building presets | Provides intact facades, not structural members or collapse logic |
| `RobLe3/cc-blender-skill` | Reference-lock, render-review-repair loop | Targets a newer Blender/MCP/Claude toolchain; not a collapse engine |
| `FireQuakeEscape` | Disaster-scene composition | Interactive training project, not photo-real synthetic-data generation |

## Literature basis

### Structural breakup and collapse

1. **Discrete Element Modeling of the Seismic Behavior of Masonry
   Construction**, Buildings 2019, DOI
   [10.3390/buildings9020043](https://doi.org/10.3390/buildings9020043).

   The review supports representing construction as interacting blocks or
   structural units with contact, friction and separable interfaces. This is
   directly relevant after large cracks form and elements collide, rotate and
   accumulate as debris.

2. **A new discrete element model for the evaluation of the seismic behaviour
   of unreinforced masonry buildings**, Engineering Structures 2012, DOI
   [10.1016/j.engstruct.2012.02.039](https://doi.org/10.1016/j.engstruct.2012.02.039).

   This supports using element-level failure and contact for large-displacement
   collapse instead of only deforming a monolithic visual shell. It is an
   engineering precedent for the modeling family, not a claim that Blender's
   Bullet solver reproduces its numerical accuracy.

3. **Numerical procedures for the analysis of collapse mechanisms of masonry
   structures using discrete element modelling**, Engineering Structures 2021,
   DOI [10.1016/j.engstruct.2021.113047](https://doi.org/10.1016/j.engstruct.2021.113047).

   This reinforces the importance of collapse mechanisms and component
   interaction. For our visual model, the transferable requirement is causal
   continuity: fallen walls and slabs must retain evidence of where they came
   from and what support failed.

### Real post-earthquake geometry and aerial appearance

4. **Construction of 3D models of buildings damaged by earthquakes using UAV
   aerial images** (Yamazaki et al., 2015).

   This work uses real UAV images to reconstruct damaged buildings in 3D. Its
   role here is morphological calibration: real photogrammetric models and
   multi-view images should determine residual building shape, debris footprint,
   camera elevation and occlusion, rather than unrestricted randomization.

5. **UAV-Based Structural Damage Mapping: A Review**, IJGI 2020, DOI
   [10.3390/ijgi9010014](https://doi.org/10.3390/ijgi9010014).

   The review supports oblique and nadir UAV coverage for structural inspection.
   It also warns indirectly against optimizing one attractive camera: a useful
   synthetic dataset needs varied but task-relevant altitude, look angle,
   resolution and visible damage evidence.

6. **Automatic Detection of Earthquake-Damaged Buildings by Integrating UAV
   Oblique Photography and Infrared Thermal Imaging**, Remote Sensing 2020, DOI
   [10.3390/rs12162621](https://doi.org/10.3390/rs12162621).

   This is direct evidence that oblique RGB geometry and thermal data are useful
   together for earthquake damage assessment. It informs sensor/viewpoint and
   scene-content design, but it does not provide a collapse generator.

7. **Enhancing 3D Reconstruction Model by Deep Learning and Its Application in
   Building Damage Assessment after Earthquake**, Applied Sciences 2022, DOI
   [10.3390/app12199790](https://doi.org/10.3390/app12199790).

   The method reconstructs post-earthquake buildings from multi-view UAV images
   and assesses damage on the 3D result. For this project, the important lesson
   is to evaluate a collapse from multiple views and preserve fine structural
   detail, not merely match one rendered frame.

## Target structural archetype

The supplied main reference appears closest to a multi-storey reinforced-
concrete frame with infill walls and partial floor collapse. That interpretation
must remain an explicit modeling assumption until the reference is annotated or
matched to a known building.

The first prototype should therefore contain:

- three storeys and a 2 x 2 bay reinforced-concrete frame;
- separate columns, beams and floor slabs with stable object IDs;
- partial brick or block infill walls;
- reinforcement exposed only at selected failed joints and slab edges;
- one intentionally weakened column/joint zone;
- surviving rear/side bays that make the original building recognizable;
- a central void and overlapping displaced floors that create real occlusion.

The prototype should not mix reinforced-concrete pancake collapse, unreinforced
masonry wall collapse and arbitrary rockfall in one unlabeled random process.
Those should become separate scenario families later.

## Proposed implementation sequence

### Phase A: isolated structural proof of concept

1. Generate one intact 3-storey, 2 x 2 bay frame from deterministic dimensions.
2. Assign semantic IDs and material groups before any fracture or simulation.
3. Split only selected walls, slab edges and weakened joint regions.
4. Use Structura or equivalent local code to build the component contact graph.
5. Apply a short lateral base-motion curve or controlled first-storey support
   failure. Run at least three fixed seeds/parameter sets.
6. Let the model settle, reject explosive/floating states, and bake the accepted
   frame to fixed transforms.
7. Render clay RGB, depth and object-ID masks from three UAV views before adding
   textures, people or thermal parameters.

This small test isolates structural modeling from material, human and lighting
problems. A failed prototype can be diagnosed quickly and cheaply.

### Phase B: integration with the current scene

1. Import the accepted baked collapse as a scene assembly.
2. Replace broad random slab clusters near the primary building; retain only
   small secondary debris where physically justified.
3. Add high-quality PBR concrete, aggregate, masonry, dust and steel surfaces.
4. Place rescuers after the collapse is frozen and calculate visibility from
   masks, so occlusion is measured rather than staged by eye.
5. Render RGB, LWIR, depth, temperature, emissivity, instance masks and YOLO
   labels without moving geometry or camera between modalities.

### Phase C: dataset randomization

Randomize within named structural scenarios, not across arbitrary object poses:

- partial floor collapse;
- local first-storey/soft-storey collapse;
- progressive pancake collapse;
- infill-wall out-of-plane failure;
- corner or facade loss with a surviving frame.

Each sample must store the scenario, seed, original component IDs, failed
connections, final transforms, camera, light, material and thermal parameters.

## Acceptance gates

The structural proof of concept passes only if all of the following are true:

- The original multi-storey building and at least two floor levels remain
  recognizable from the primary UAV view.
- Fallen slabs overlap and rest on other components; they are not floating or
  independently scattered.
- Broken columns, displaced floors and facade loss form a causal chain visible
  in the final geometry.
- At least one real foreground/midground structural element partially occludes
  the target zone.
- No rigid body tunnels through a slab, explodes from the model, or remains
  unsupported after settling.
- Re-running the same seed produces the same baked transforms within a recorded
  tolerance.
- Object IDs survive preprocessing and yield valid depth/instance masks.
- A three-view review passes; matching one camera is insufficient.

The final data is not "training-ready" until a real-only detector test shows
that adding the synthetic samples improves real test performance. Visual realism
is necessary, not sufficient.

## Decision for the next iteration

Use **Structura-compatible contact constraints** for the first remote prototype
because its declared minimum version matches Blender 3.0.1. Borrow **Bullet
Constraints Builder's** structural grouping, ground-motion, break-threshold and
cavity ideas without installing its legacy add-on into production. Use fracture
only as offline preprocessing, then bake the result before dataset rendering.

Do not spend the next iteration increasing Cycles samples, adding more random
rubble, or refining tiny cracks. The current dominant error is structural
causality, followed by human and asset quality.

## Claims boundary

- No directly equivalent open-source earthquake-scene generator was found in
  this search; this is not proof that none exists worldwide.
- Blender rigid-body output can be visually plausible but is not automatically
  an engineering-valid seismic simulation.
- Building dimensions, connection thresholds, damping and ground motion must be
  recorded and calibrated before using terms such as "physics-based" in a
  paper. Until then, the accurate term is **physics-guided procedural collapse**.
- All third-party code and assets require license review before redistribution.
