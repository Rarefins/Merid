# Methodology and Experiment Plan

## Literature Assessment

The selected papers support the project direction, but they do not justify a
claim that synthetic data automatically transfers to real earthquake imagery.

### Directly useful

**ThermalSynth (WACV Workshops 2023).** The closest reference for an
engine-based human thermal pipeline. It demonstrates controllable human
scenarios and detector training, but its public setup uses a simplified
temperature/emissivity treatment and display tuning. Borrow the explicit scene
parameterization, paired annotations, and controlled synthetic/real training
experiments. Do not copy visible blackbody shader output as a radiometric model.

**Unlocking Thermal Aerial Imaging (ECMR 2025).** Useful for aerial geometry,
procedural target insertion, and evaluation on an established UAV thermal
dataset. Its synthetic target generation is evidence for augmentation, not by
itself proof of synthetic-to-real transfer to a new target domain. Borrow the
aerial scale controls and real-test evaluation protocol.

**AirSim-W and BIRDSAI.** Useful precedents for emissivity-aware Unreal/AirSim
simulation and large aerial thermal datasets. BIRDSAI is especially important
because direct synthetic-to-real performance is limited and domain adaptation
is needed. Borrow the domain-gap framing and treat adaptation as an experiment,
not an assumption.

### Evidence still required

The IEEE EIT 2025 Unreal/microbolometer paper and the SPIE 2024 MuSES work may
provide strong sensor and thermal-physics details, but the exact methods,
calibration data, and licensing must be checked from the full papers before
claiming equivalence. MuSES is also a commercial reference, not a reproducible
open-source baseline.

VTSaRNet is relevant to paired RGB-T augmentation and Copy-Paste/Mosaic, but
those image-space methods answer a different question from geometry-derived,
pixel-aligned physical rendering. It is best used as an augmentation baseline.

## What This Pipeline Borrows

| Source idea | Implementation here | Important difference |
| --- | --- | --- |
| Engine-controlled thermal humans | Blender scene and pose randomization | Radiance computed outside visible shaders |
| Aerial procedural generation | Fixed altitude/FOV/GSD metadata | Earthquake rubble and partially buried people |
| Temperature and emissivity materials | Per-object property maps with spatial variation | Reflection and path radiance are explicit |
| Detector-oriented synthetic data | YOLO labels and visibility filtering | Labels are derived from rendered instance masks |
| Synthetic domain adaptation concern | Real-only test protocol and ablations | No synthetic-to-real claim before real evaluation |

## Defensible Contribution

A defensible working statement is:

> An open, controllable Blender pipeline for geometrically aligned RGB-LWIR
> earthquake search scenes, with explicit band radiometry, sensor degradation,
> occlusion-aware labels, and reproducible metadata.

Avoid the phrases "first in the world" and "physics-level simulation" until:

- a systematic literature search establishes novelty;
- the target camera has been radiometrically calibrated;
- real-data statistics and downstream transfer have been reported;
- assets and code are released under clear licenses.

## Staged Experiment Plan

### Stage A: simulator verification

Generate 20-50 pilot pairs. Verify geometry, masks, human pixel sizes,
occlusion, histograms, and target-background contrast. Compare radiance or
apparent-temperature distributions with real radiometric frames from the
target sensor. Fit the sensor response only after preserving an untouched
calibration split.

Required gates:

- output validator passes;
- at least 90% of intended people have valid unoccluded masks;
- the accepted target-size distribution overlaps the real UAV data;
- no RGB/thermal geometric shift in the paired baseline;
- reviewers can reconstruct every frame from its config, seed, and metadata.

### Stage B: physics ablation

Use identical scene seeds for each variant:

| Variant | Emission | Reflection | Atmosphere | PSF/NETD/FPN/AGC |
| --- | --- | --- | --- | --- |
| P0 shader-like | yes | no | no | AGC only |
| P1 radiometric | yes | yes | yes | no |
| P2 full current model | yes | yes | yes | yes |
| P3 calibrated | yes | yes | fitted | fitted to target camera |

This isolates whether added physics improves real-test detection rather than
only making images look more thermal.

### Stage C: training data ablation

Keep one real-only validation set and one real-only test set fixed. Never tune
on the test set. Train the same detector and schedule with:

1. real data only;
2. synthetic data only;
3. real plus synthetic at 10%, 25%, 50%, and 100% of the real sample count;
4. real plus image-space Copy-Paste/Mosaic;
5. real plus synthetic with domain adaptation or style matching.

Report AP50, AP50-95, recall, precision, small-object AP, and performance by
visible fraction and target pixel height. Run at least three training seeds and
report mean and standard deviation. The main claim should depend on the fixed
real test set, not synthetic validation.

### Stage D: paired RGB-to-thermal use

Because both modalities are generated from one camera, the same data can test
paired translation or RGB-T fusion. Keep this separate from the detector claim:

- baseline strict pixel alignment;
- explicit 0.5-2 pixel translation/rotation perturbation;
- compare models with and without registration augmentation;
- evaluate translation with task metrics in addition to SSIM/PSNR/FID.

## Immediate Next Work

1. Run two Blender smoke samples and inspect all passes.
2. Run the strict validator and an RGB/thermal/mask overlay review.
3. Render 20-50 pilot samples only after the smoke test passes.
4. Obtain radiometric data and specifications for the target UAV camera.
5. Fit spectral response, transmission, PSF, NETD, and DN conversion.
6. Run P0/P1/P2 plus real/synthetic mixing experiments.
