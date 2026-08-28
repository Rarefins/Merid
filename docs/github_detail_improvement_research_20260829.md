# GitHub Detail Improvement Research (2026-08-29)

## Scope and revised target

This is a GitHub implementation review for the earthquake UAV RGB-LWIR
training-data pipeline. The target has been revised from extreme
photorealism to **training usability**. A frame does not need to be
indistinguishable from a photograph, but it must preserve the target cue,
occlusion pattern, modality alignment, label correctness and a useful
real-data distribution.

The remote server was powered off during this review. No Blender add-on was
installed and no render was claimed as verified in this checkpoint.

## Search method and evidence boundary

Repositories were checked through their public GitHub README/source files and
repository metadata on 2026-08-29. The review considered stated Blender
version, license, maintenance signal, dependencies and whether the code solves
our actual data problem. Search results are leads, not independent scientific
validation. README metrics from small personal projects are not treated as
evidence of detector transfer.

There is still no verified one-click open-source generator that combines
earthquake collapse, buried people, UAV RGB/LWIR, radiometry and detector
labels. The defensible project claim remains a combination of established
components, not a claim that every component is novel.

## Repository review

| Repository | What it contributes | Version/license risk | Decision |
| --- | --- | --- | --- |
| [`bmpq/structura`](https://github.com/bmpq/structura) | Detects touching rigid bodies with BVH, places contact joints and can scale joint strength by intersection volume. `bl_info` declares Blender 3.0.0. | GPL-3.0; it supplies contact constraints, not building generation, material strength or seismic calibration. | **Test first on Blender 3.0.1.** Use for a small structural contact graph. |
| [`KaiKostack/bullet-constraints-builder`](https://github.com/KaiKostack/bullet-constraints-builder) | Built for the INACHUS search-and-rescue project. Separates columns/beams/slabs/walls, creates breakable constraints, derives thresholds, imports earthquake acceleration and studies survivor cavities. | GPL-2.0; legacy `bl_info`/imports target Blender 2.78, so direct installation may fail in 3.0.1. | **Borrow the model and parameters; isolate compatibility testing.** This is the strongest earthquake-specific precedent. |
| [`DLR-RM/BlenderProc`](https://github.com/DLR-RM/BlenderProc) | Procedural asset/material/camera/physics pipeline, segmentation, depth, normals, COCO/BOP writing. Its `Dust.py` uses surface normal orientation for deposition; `LensDistortionUtility.py` implements Brown-Conrady mapping for rendered passes. | GPL-3.0; current main branch may require a newer Blender/Python than 3.0.1. | **Port small functions**, do not install the whole framework. |
| [`AxisCommunications/blenderset-addon`](https://github.com/AxisCommunications/blenderset-addon) | `bl_info` declares Blender 3.0. It combines real background images, human/vehicle assets, lighting randomization, ROI placement, instance masks and boxes. | MIT code, but character assets/metadata have separate terms and the setup has substantial dependencies. | **Borrow asset metadata, ROI sampling and annotation architecture.** Do not copy its assets without their licenses. |
| [`google-research/kubric`](https://github.com/google-research/kubric) | CVPR 2022 scalable generator using PyBullet + Blender, with instance masks, depth, optical flow, controllable train/test combinations and rich metadata. | Docker image uses Blender 2.93; too heavy for the current 3.0.1 minimal environment. | **Borrow split-by-scene/seed and metadata discipline.** No dependency installation now. |
| [`Poly-Haven/polyhavenassets`](https://github.com/Poly-Haven/polyhavenassets) | Real-size texture mapping, adaptive subdivision displacement and HDRI controls; Poly Haven materials/assets are CC0. | The Blender asset-browser add-on itself is paid until released; current add-on targets newer Blender. | **Use CC0 assets/API and manifest only.** Do not depend on the paid add-on. |
| [`SBCV/Blender-Addon-Photogrammetry-Importer`](https://github.com/SBCV/Blender-Addon-Photogrammetry-Importer) | Imports COLMAP/Meshroom/OpenMVG/Open3D reconstructions and camera poses; supports point-cloud/mesh alignment. | Latest release targets Blender 5.0.2+, so direct use in 3.0.1 is not assumed. | **Use an older compatible release or import OBJ/PLY directly** after server-side reconstruction. |
| [`roboptics/destruction_scenarios_generator`](https://github.com/roboptics/destruction_scenarios_generator) | Reproducible house/garage destruction scripts using Cell Fracture and Bullet Constraints Tool. | GPL; tested with Blender 2.76b and can take hours per simulation. | **Use as historical workflow evidence only.** Do not make it a production dependency. |
| [`boschresearch/amira_blender_rendering`](https://github.com/boschresearch/amira_blender_rendering) | Lean programmatic physics-based photorealistic-rendering architecture, Apache-2.0. | Documentation mentions a Python 3.7 environment; old framework and no earthquake logic. | **Architecture reference only** for separating generation, rendering and outputs. |
| [`Jonathan-Jesni/SynthRescue-Engine`](https://github.com/Jonathan-Jesni/SynthRescue-Engine) | Directly similar theme: Blender disaster scenes, high-burial placement, negative rubble samples, YOLO labels and real/synthetic merging. | No repository license found; low-poly assets and README metrics lack an independently documented benchmark. | **Borrow experiment design only**: 4-8 occluders, negative samples and fixed real test set. Do not cite its metrics as proof. |

### What was deliberately not selected

Cell Fracture/Smashing-style add-ons can produce irregular fragments, but they
do not decide which structural member should fail. Uniformly fracturing every
slab would increase polygon count while preserving the current causal error.
Parametric building generators create intact facades but do not model load
paths. Human-generator projects such as MPFB2 require Blender 4.2, and legacy
SMPL/Surreal pipelines require model/data licenses and older Blender versions.

## Current code mapped to the findings

### Already good enough for a first training baseline

`generate_dataset.py` is materially ahead of the old visual preview for data
generation:

- `create_person()` creates four pose families (`lying`, `sitting`, `standing`,
  `half_buried`) and assigns one instance ID to all body parts.
- `render_property_pass()` renders visible and full-person instance maps from
  the same camera.
- `boxes_from_masks()` derives boxes from the **visible** mask, records visible
  fraction and rejects targets below pixel/visibility thresholds. This is more
  defensible than projecting an unoccluded 3D box after an occluder is added.
- `setup_camera()` records altitude, off-nadir angle, FOV, GSD and the camera
  matrix; `config/default.json` exposes 80-100 m, 2-16 degrees and 36-42 degree
  ranges.
- Temperature, emissivity, depth, radiance, thermal DN, masks, labels and
  metadata are written under one sample ID, with deterministic per-sample
  seeds.

These properties mean a small pilot can be useful for a detector even before
the scene is photograph-grade.

### Remaining gaps with direct training impact

| Priority | Current gap | Source evidence | Why it matters for training | Smallest useful fix |
| --- | --- | --- | --- | --- |
| P0 | The batch generator creates disconnected slabs, beams and rubble in `create_collapsed_building()` and `create_scattered_rubble()`. The older preview additionally scatters 1,180 rocks and 760 bricks from a small prototype set. | Structura/Bullet Constraints Builder; discrete-element collapse literature. | A detector can learn arbitrary object/color arrangements instead of earthquake morphology; occlusion and target context become non-causal. | Build one deterministic 3-storey, 2 x 2-bay frame; weaken one joint/support; connect touching parts; run a short offline rigid-body simulation; bake the accepted final transforms. |
| P0 | Preview and batch data use different scene builders and camera distributions. | BlenderProc/Kubric reproducibility patterns. | A preview accepted by eye does not validate the data actually used for training. | Make one scene-builder interface and one config-driven camera sampler; render the same acceptance overlays for both. |
| P0 | No real-only detector comparison has yet established that synthetic data helps. | ThermalSynth/BIRDSAI and synthetic-to-real evaluation practice. | Visual quality cannot prove transfer. | Fix a real-only test set; compare real-only, synthetic-only and real+synthetic at 10/25/50/100% with three training seeds. |
| P1 | Person geometry is procedural limbs/ellipsoids rather than a licensed human mesh. | Blenderset character metadata/ROI design; ThermalSynth pose coverage. | Silhouette and clothing shortcuts can dominate person detection. | Add an FBX/GLB import interface; keep procedural people as a fallback and tag asset source. |
| P1 | Occlusion is currently one small covering block for `half_buried`; the batch generator does not model burial depth as a distribution tied to structural debris. | SynthRescue high-burial idea; current `boxes_from_masks()` visibility gate. | The model may see only clean, isolated people and fail on the intended rescue cases. | Sample visible fraction bins (for example 0.15-0.30, 0.30-0.60, 0.60-1.0), place 2-8 nearby occluders, and report each bin. |
| P1 | Negative rubble-only samples are not an explicit configurable proportion in `config/default.json`. | SynthRescue README and Blenderset scene composition. | False positives on warm rubble are a likely deployment failure. | Add a named `negative_scene_fraction`; write empty labels and include rubble-only frames in validation. |
| P2 | `pbr_material()` connects displacement maps to a Bump node; `create_slab()` has a flat solid interior and jagged outline but no aggregate/void cross-section. | Poly Haven real-size/displacement workflow. | At target UAV GSD, large fracture edges and material statistics matter more than tiny shader noise. | Use a small library of concrete/brick/rebar assets; add real displacement only to camera-facing fracture surfaces and preserve scale. |
| P2 | Preview dust/stains are thin slabs (`build_secondary_debris()`); they are not oriented to surface normals. | BlenderProc `Dust.py`. | Floating decals create high-frequency artifacts and unrealistic thermal/RGB boundaries. | Use normal-Z/ambient-occlusion-weighted material dust on actual surfaces; keep geometry patches only for thick deposits. |
| P2 | Debris is independently scattered and repeated. | BlenderProc physics positioning; Kubric controllable object variation. | Repeated prototypes create an easy synthetic fingerprint and unrealistic settling. | Instance a larger asset family, sample by size strata, then drop and settle above a passive ground/structure; freeze transforms before rendering. |
| P3 | RGB camera and image degradation are simplified; the dataset camera is configurable but the old preview fixes 58 mm and has no distortion. | BlenderProc lens utility; Blenderset fisheye example; UAV damage literature. | A detector trained on a single clean pinhole response will overfit camera appearance. | Sample calibrated intrinsics/FOV; apply one explicit Brown-Conrady distortion/blur/noise stage to RGB and record parameters. |
| P3 | Lighting is a sampled sun/world color, not a measured weather/HDRI distribution. | Poly Haven HDRI controls; Blenderset lighting randomization. | Shadow direction and exposure can become an artificial scene cue. | Add a small licensed/CC0 HDRI set and record sun/HDRI/exposure; do not increase Cycles samples as a substitute. |
| P4 | Thermal model is explicit but not fitted to a target camera. | ThermalSynth/AirSim-W precedents and current `thermal_physics.py`/`thermal_sensor.py`. | A physically plausible radiance value is not automatically the distribution of the deployed sensor. | Treat current outputs as physics-guided; fit PSF, NETD, FPN, AGC and DN mapping on held-out radiometric data before calibration claims. |

## Revised implementation plan for “usable” data

### Gate 1: structural and label smoke test

On the server, run 2 samples at low RGB samples and inspect RGB, thermal,
person mask, instance mask, depth and metadata overlays. The gate passes only
if files are complete, masks are aligned, labels are in range, no target is
floating through debris, and at least one target is partially occluded.

### Gate 2: 20-50 image pilot

Use fixed seeds and report:

- number of people and accepted labels;
- visible fraction and visible pixel histograms;
- person bounding-box height and estimated GSD;
- target/background thermal contrast;
- fraction of rubble-only negatives;
- RGB/thermal/mask pixel alignment;
- counts by scene scenario, camera bin and pose.

The pilot is “usable for a baseline” when it has no structural/contract errors,
its target-size and visibility bins overlap the selected real data, and a human
review finds the intended earthquake context in most frames. Perfect texture,
skin detail and cinematic lighting are not required at this gate.

### Gate 3: detector evidence

Keep the real validation and test sets untouched and split by scene/location,
not by adjacent frames. Train the same detector and schedule for:

1. real-only;
2. synthetic-only;
3. real + synthetic at 10%, 25%, 50% and 100% of the real count;
4. real + image-space Copy-Paste/Mosaic;
5. real + synthetic with registration/domain augmentation.

Run at least three training seeds. Report AP50, AP50-95, precision, recall,
small-object AP, and results grouped by visible fraction and person pixel
height. Synthetic data is useful only if the mixed-data result improves or
reliably does not degrade the fixed real-only test set; synthetic validation
accuracy alone is not evidence.

## Recommended order and stop conditions

1. **P0 structural prototype and unified scene builder.** Stop if the same seed
   does not reproduce the baked transforms or if the final frame contains
   floating/tunneling bodies.
2. **P0 pilot and real-test protocol.** Stop scaling if target-size or visibility
   distributions are outside the real task, or if mixed training degrades the
   fixed real test set.
3. **P1 human import and burial distribution.** Stop if imported assets break
   instance IDs, masks or modality alignment.
4. **P1 negatives and asset variation.** Stop if rubble-only frames are absent
   from validation or if a classifier separates synthetic from real by a simple
   texture/color cue.
5. **P2 surface/dust improvements.** Implement only after the detector pilot
   identifies a material/edge failure; do not spend the budget on samples alone.
6. **P3 camera/lighting and P4 sensor calibration.** These are needed for a
   deployment-oriented dataset, not for the first proof that synthetic data can
   improve a detector.

## Bottom-line assessment

The project is feasible as a **physics-guided procedural training-data
baseline**. The existing batch pipeline already has the important data-contract
pieces: deterministic seeds, paired modalities, visible-mask-derived boxes,
thermal property maps and validation code. The highest-risk missing evidence is
not photo-level detail; it is whether the synthetic distribution and occlusion
patterns improve a fixed real earthquake/UAV test set.

The next server session should therefore test one connected collapse prototype
and a 20-50 sample pilot. It should not begin a large render or a high-sample
photorealism pass until the pilot and real-data comparison pass these gates.

## Source links

- BlenderProc paper and code: <https://github.com/DLR-RM/BlenderProc>
- BlenderProc dust implementation: <https://github.com/DLR-RM/BlenderProc/blob/main/blenderproc/python/material/Dust.py>
- BlenderProc lens implementation: <https://github.com/DLR-RM/BlenderProc/blob/main/blenderproc/python/camera/LensDistortionUtility.py>
- Structura: <https://github.com/bmpq/structura>
- Bullet Constraints Builder: <https://github.com/KaiKostack/bullet-constraints-builder>
- Blenderset: <https://github.com/AxisCommunications/blenderset-addon>
- Kubric: <https://github.com/google-research/kubric>
- Poly Haven assets add-on/API project: <https://github.com/Poly-Haven/polyhavenassets>
- Photogrammetry importer: <https://github.com/SBCV/Blender-Addon-Photogrammetry-Importer>
- Destruction scenarios generator: <https://github.com/roboptics/destruction_scenarios_generator>
- AMIRA Blender Rendering: <https://github.com/boschresearch/amira_blender_rendering>
- SynthRescue-Engine: <https://github.com/Jonathan-Jesni/SynthRescue-Engine>
