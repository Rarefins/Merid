# Evidence and Acceptance Matrix

Last literature check: 2026-08-13.

This document links each implementation decision to published evidence and a
measurable acceptance gate. A visual render is a preview artifact; it is not by
itself evidence that the generated data improves a detector.

## Literature Boundary

The current search found adjacent work in five areas:

1. Engine-generated thermal humans: ThermalSynth, WACV Workshops 2023.
2. Procedural thermal targets from aerial viewpoints: Unlocking Thermal Aerial
   Imaging, ECMR 2025.
3. Aerial thermal detection datasets and simulation: HIT-UAV, BIRDSAI, and
   AirSim-W.
4. Post-disaster UAV scene understanding: RescueNet.
5. UAV visible/infrared earthquake-damage assessment: Remote Sensing 2020,
   DOI 10.3390/rs12162621.

The search did not find one work combining all of the following: earthquake
rubble, trapped or rescue personnel, UAV viewpoint, geometry-derived paired
RGB-LWIR, explicit band radiometry, and detector-oriented labels. The defensible
wording is therefore:

> No directly equivalent pipeline was found in the searched literature.

This is not proof of a worldwide first. The claim must be revisited before
paper submission using IEEE Xplore, Web of Science, Scopus, Google Scholar,
Crossref, arXiv, and backward/forward citation review.

## Decision Matrix

| Step | Evidence | Implementation consequence | Acceptance gate |
| --- | --- | --- | --- |
| UAV camera and target scale | Unlocking Thermal Aerial Imaging; HIT-UAV | Sample altitude, field of view, orientation, and target pixel height explicitly | Synthetic person-height and GSD distributions overlap the chosen real dataset |
| Human pose and occlusion | ThermalSynth | Use standing, bending, kneeling, lying, and partly buried poses; derive visibility from instance masks | Report AP and recall by pose, pixel height, and visible fraction |
| Collapse-scene semantics | RescueNet; earthquake-damage UAV RGB/IR work | Build connected slabs, facade remnants, voids, columns, brick, rebar, pipes, and access zones | Human review confirms recognizable structural collapse rather than random rock scatter |
| Surface radiometry | Planck integration and emissivity-aware precedents in ThermalSynth/AirSim-W | Store temperature and emissivity separately; compute 8-14 um band radiance outside the visible shader | Unit tests pass and radiance increases monotonically with temperature |
| Atmosphere and reflection | Radiative-transfer model used by this project | Include reflected apparent radiance and path radiance with configurable transmission | Ablation P0/P1/P2 uses identical scene seeds |
| Detector response | Thermal imaging practice; target camera specifications | Apply PSF, NETD noise, FPN, bad pixels, ADC, and AGC as explicit stages | Fit parameters to held-out radiometric camera data before calling the model calibrated |
| RGB realism | Synthetic-to-real domain-gap literature | Use real geometry, PBR materials, irregular fracture, plausible daylight, and documentary color response | Blind side-by-side review plus quantitative comparison to real-reference statistics |
| Training value | ThermalSynth, BIRDSAI, synthetic-to-real evaluation practice | Keep validation and test data real-only; never select a model on synthetic validation alone | Same detector and schedule, at least three seeds, report real-test AP50-95, AP-small, recall, and mean/std |
| Pair alignment | Shared-scene rendering design | Render all modalities without moving camera or geometry | Overlay checks show no unexplained pixel shift |

## Render Iteration Protocol

Every scene iteration follows the same order:

1. State the cited reason and the expected visual or dataset effect.
2. Change one category at a time: geometry, people, materials, camera, or light.
3. Run Python syntax and unit tests before remote upload.
4. Render a low-sample full-composition preview on CUDA.
5. Reject previews with clipping, blank pixels, implausible scale, repeated
   geometry, or unreadable rescue activity.
6. Render 1001 x 600 at high samples only after the preview passes.
7. Preserve the previous accepted output and record the code commit.

## Training-Ready Gate

Do not label the dataset training-ready until all conditions hold:

- RGB composition and material appearance pass review against real UAV imagery.
- Thermal target/background contrast overlaps real radiometric imagery from the
  intended operating conditions.
- Person scale, pose, and occlusion distributions overlap the real task.
- Masks, boxes, RGB, LWIR, temperature, emissivity, and depth are aligned.
- The strict structural validator passes.
- Adding synthetic data improves a fixed real-only test set over the real-only
  baseline without selecting on that test set.

## Primary Sources

- ThermalSynth: https://openaccess.thecvf.com/content/WACV2023W/RWS/html/Madan_ThermalSynth_A_Novel_Approach_for_Generating_Synthetic_Thermal_Human_Scenarios_WACVW_2023_paper.html
- Unlocking Thermal Aerial Imaging: https://arxiv.org/abs/2507.06797
- HIT-UAV: https://doi.org/10.1038/s41597-023-02066-6
- BIRDSAI: https://doi.org/10.1109/WACV45572.2020.9093284
- AirSim-W: https://doi.org/10.1145/3209811.3209880
- RescueNet: https://doi.org/10.1038/s41597-023-02799-4
- Earthquake-damaged building detection with UAV RGB/IR:
  https://doi.org/10.3390/rs12162621
