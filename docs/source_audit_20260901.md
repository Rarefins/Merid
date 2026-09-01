# Earthquake Ruin Asset and Tool Audit

Date: 2026-09-01

## Decision

The project path is real earthquake morphology references, licensed scanned
ruin/structural assets, physics-guided structural variants, aligned RGB/LWIR
rendering, quantitative filtering, then synthetic pretraining and real-domain
fine-tuning. A renderer or dataset framework does not create credible collapse
by itself; the dominant error remains source geometry and composition.

## Source decisions

| Source | Decision |
| --- | --- |
| KitBash3D Wreckage | Exclude as earthquake ground truth: it is battle damage. Use only neutral slabs/concrete/rebar after license review. |
| Fab ruined-building packs | Exact previous name was not verified; search current listings and archive price/license/receipt. |
| Open3DModel | Small optional component/reference source; verify every license. |
| BlenderKit | Preferred source for scanned rubble; record asset ID and license per download. |
| OpenTopography | Use Haiti/Kumamoto terrain and LiDAR for morphology/reconstruction, not color-photo training. |
| USGS and EEFIT | Use field photographs/reports for cracks, exposed reinforcement, floor collapse and failure mechanisms; confirm redistribution terms. |
| BlenderProc | Reuse camera/physics/segmentation pipeline ideas. It is not an earthquake generator. |
| RenderSynth | Blender 4.5+ workflow; test later, do not add a dependency before the current scene passes. |
| QuakeCity | 4,809 synthetic UAV damage-segmentation images; benchmark and synthetic/real mixing precedent, not evidence of Blender. |
| 3DGEN | No matching earthquake Blender/finite-element project verified; remove from claims until an original source is supplied. |

## BlenderKit candidates

- `853f291b-6f22-4900-9979-75826dac8c27`: Scan Rubble ruins, CC0,
  validated, about 150k faces. Thin rubble strip; transition only.
- `930f3a3b-b6c3-4971-ab86-ce65c93b2a3c`: Scan Pile of rubble, CC0,
  validated, about 700k faces. Main near-camera rubble/cavity detail.
- `7d340c6e-a809-41c9-b3b9-5c325f929aa4`: Scan Pile of rubble, CC0,
  validated, about 700k faces. Broad low mound; use sparingly.
- `3a493e7d-07af-4a68-aae8-d64e6a683e4b`: Rubble Pile Scan, royalty-free,
  validated, about 53k faces. Use only after terms are archived.

Anonymous BlenderKit model downloads returned HTTP 403. No login/token is
bypassed. These IDs are references until an authenticated download is made;
the current scene continues to use its existing CC0 Poly Haven/FreePoly assets.
