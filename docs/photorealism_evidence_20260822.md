# Photorealism Evidence and Next-Round Plan (2026-08-22)

## What the literature says about the current failure

The latest preview is not failing because of Cycles sample count. It is failing
at the asset and scene-distribution level: procedural rescuers have weak human
silhouettes, the upper frame contains repeated clean slabs, and the scene lacks
the material/lighting variation expected from a real post-earthquake site.

### 1. BlenderProc / BlenderProc2

- Paper: [BlenderProc, arXiv:1911.01911](https://arxiv.org/abs/1911.01911)
- Code: [DLR-RM/BlenderProc](https://github.com/DLR-RM/BlenderProc)

The pipeline explicitly separates scene construction, physically based
materials, light sampling, camera sampling, and RGB/depth/segmentation output.
Its practical lesson for this project is to randomize *calibrated distributions*
of complete assets and cameras, rather than adding uniform noise to primitive
geometry. We already have the aligned-output contract; the next round must
improve the input assets and camera/scene distributions.

### 2. Hypersim (ICCV 2021)

- Paper: [Hypersim, arXiv:2011.02523](https://arxiv.org/abs/2011.02523)
- Project: [hypersim.is.tue.mpg.de](https://github.com/apple/ml-hypersim)

Hypersim uses artist-created complete scenes and stores geometry, materials,
lighting, camera metadata, and dense labels. The relevant finding is that
photo-realism comes from complete scene coverage and material/illumination
consistency. Our upper-frame roof strips violate that principle: they are large
unbroken surfaces with little surrounding context.

### 3. Kubric (CVPR 2022)

- Paper: [Kubric, arXiv:2203.03570](https://arxiv.org/abs/2203.03570)
- Code: [google-research/kubric](https://github.com/google-research/kubric)

Kubric combines Blender rendering with PyBullet physics and supports rich
annotations at scale. Its reusable idea is physics-based settling and explicit
control over object/texture complexity. We will apply the cheaper equivalent
first: split structural fragments into smaller irregular pieces and constrain
their spatial distribution to collapse zones; full rigid-body settling remains a
later option because it would change the deterministic dataset contract.

### 4. BEDLAM (CVPR 2023 Highlight)

- Paper: [BEDLAM, arXiv:2306.16940](https://arxiv.org/abs/2306.16940)
- Project and license: [bedlam.is.tue.mpg.de](https://bedlam.is.tue.mpg.de/)

BEDLAM obtains realistic humans through diverse body shapes, skin tones, hair,
clothing and commercially simulated cloth motion, rendered in varied scenes,
lighting and camera motion. It releases SMPL-X ground truth and clothing assets
for research, but access requires registration and its license must be followed.
This is the correct target for replacing our procedural rescue workers; a free
low-poly model would not solve the observed problem.

### 5. PeopleSansPeople (WACV 2022)

- Paper: [PeopleSansPeople, arXiv:2112.09290](https://arxiv.org/abs/2112.09290)
- Code: [Unity-Technologies/PeopleSansPeople](https://github.com/Unity-Technologies/PeopleSansPeople)

The generator provides 28 simulation-ready human assets, 39 animation clips,
parameterized lighting/cameras, and automatic human labels. Its few-shot
transfer result is a useful task-level precedent, but the released generator is
Unity-oriented and some human assets have separate licensing. We use it as the
specification for diversity/occlusion/pose coverage, not as an unverified asset
download for Blender.

### 6. Gen-B / controllable synthesis (2024)

- Paper: [Toward Human Understanding with Controllable Synthesis,
  arXiv:2411.08663](https://arxiv.org/abs/2411.08663)

This paper explicitly finds that making generated humans look more realistic can
break alignment with body ground truth. Therefore diffusion enhancement must not
be applied to the final training images unless pixel alignment is measured; it
may be used only as a visual reference or a separately evaluated ablation.

### 7. Google Scanned Objects (ICRA 2022)

- Paper: [Google Scanned Objects, arXiv:2204.11918](https://arxiv.org/abs/2204.11918)

The dataset shows the value of curated, high-quality scanned meshes and CC
licensing. It is household-object focused, so it does not replace structural
rubble, but it supports our decision to prefer scanned rubble assets over
repeated primitive rocks.

### 8. Real post-earthquake UAV evidence

- [DRespNeT, arXiv:2508.16016](https://arxiv.org/abs/2508.16016)
- [Computer Vision based inspection on post-earthquake with UAV synthetic
  dataset, arXiv:2210.05282](https://arxiv.org/abs/2210.05282)

DRespNeT reports 1080p aerial footage from real earthquake zones and annotates
damaged buildings, debris levels, access points, rescue personnel and vehicles.
The 2022 UAV synthetic-dataset paper demonstrates the value of a complete
inspection pipeline, but neither paper supplies a photo-realistic Blender human
asset. They are used to calibrate composition and class presence, not to claim
that our current render is real.

## Next-round implementation plan

1. Break the surviving roof strips into irregular 2-7 m fragments, add upper-ledger debris,
   and preserve visible columns/walls. This addresses the largest geometric
   artifact in the latest preview.
2. Add an optional external human-asset import path with explicit license and
   scale checks. The default fallback remains procedural and is labeled as such.
3. Add a camera preset matching the real UAV composition range from DRespNeT;
   validate target pixel coverage before high-resolution rendering.
4. Keep RGB, LWIR, depth, temperature, emissivity, masks and YOLO labels
   generated from the same scene graph. Do not use diffusion post-processing in
   the aligned training output.
5. Render one 640x384 preview first. Only a visual pass plus label/geometry
   checks can authorize the 1001x600 render.

## Acceptance criteria

- No continuous unbroken roof strip across the frame.
- At least two independent structural fragment scales visible in the upper and
  central regions.
- Human silhouettes remain anatomically readable after downsampling.
- No new floating geometry or label misalignment.
- Remote CUDA render and the 13-test local suite both pass.
