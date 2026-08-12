# Earthquake UAV RGB-LWIR Simulator

用于生成地震废墟无人机视角 RGB-LWIR 配对训练数据的可复现 Blender 管线。项目以真实
三维几何、CC0 PBR 材质和可审计的热辐射/传感器模型为基础，RGB、温度、发射率、深度、
人员掩码和热红外图像由同一相机与场景生成，天然逐像素对齐。

This repository is a reproducible Blender pipeline for paired visible and
long-wave infrared UAV data in earthquake-collapse scenes. It uses real 3D
geometry, downloadable CC0 PBR assets, and inspectable radiometry and sensor
models. RGB, temperature, emissivity, depth, person masks, and LWIR products
share one camera and scene, preserving pixel alignment.

## Version Status

`v0.1.0-baseline` is the first tested technical baseline:

- Blender 3.0.1 and Cycles CUDA were verified on an NVIDIA RTX 4090 D.
- The reference-sized RGB scene renders at 1001 x 600 with 192 samples.
- The render is saved and reloaded before a non-black pixel acceptance gate.
- The local pure-Python contract and physics suite passes 13 tests.
- No reference photograph is loaded, projected, composited, or used as a texture.

This tag proves that the GPU render and data pipeline run end to end. It is not
a claim that RGB photorealism is finished. Geometry fracture, debris diversity,
human assets, lighting, and color response still require visual iteration before
the RGB appearance can be accepted or large-scale LWIR generation should begin.

## Model

Blender renders aligned RGB, surface temperature, emissivity, camera distance,
and person instance maps. The post-process computes 8-14 um band radiance:

```text
L_sensor = tau * [epsilon * B_band(T_surface)
                  + (1 - epsilon) * B_band(T_reflected)]
           + (1 - tau) * B_band(T_atmosphere)
```

`B_band` is a numerical Planck-law integration, not a visible blackbody color.
Atmospheric transmission uses a configurable band-averaged Beer-Lambert
coefficient. The detector model then applies PSF blur, response non-uniformity,
column noise, offset FPN, NETD-equivalent temporal noise, bad pixels, 14-bit
quantization, and percentile AGC.

This is a physically informed simulator. It must not be described as a
calibrated or fully physical camera model until its spectral response,
transmission, NETD, PSF, and radiometric transfer curve have been fitted to a
real sensor.

## Files

- `generate_photoreal_scene.py`: Cycles GPU earthquake-scene RGB baseline.
- `download_preview_assets.py`: compact CC0 asset subset for the RGB preview.
- `download_cc0_assets.py`: reproducible Poly Haven asset resolver and manifest.
- `generate_dataset.py`: Blender scene, property passes, pairing, masks, and labels.
- `thermal_physics.py`: Planck integration, atmosphere, reflection, and LUT.
- `thermal_sensor.py`: optics, detector noise, ADC, and display AGC.
- `dataset_io.py`: dependency-free 8/16-bit PNG and metadata writers.
- `config/default.json`: all scene, environment, material, camera, and sensor ranges.
- `validate_outputs.py`: structural and statistical dataset quality gates.
- `test_physics_sensor.py`: numerical and image-I/O unit tests.
- `docs/methodology.md`: literature decisions and the proposed experiment matrix.

## Generate

Blender 3.6 LTS or a recent Blender 4.x build with its bundled NumPy is
required. Run a two-sample smoke test before generating a full dataset:

```bash
cd /root/autodl-tmp/thermal_sim
blender -b --python generate_dataset.py -- \
  --config config/default.json \
  --samples 2 \
  --output output_smoke
```

Existing sample files are protected by default. Use a different
`--start-index`, or pass `--overwrite` only when intentionally regenerating
the same sample IDs. The manifest is rebuilt from per-sample metadata, so
reruns cannot create duplicate manifest entries.

The default pilot configuration is deliberately small:

- 640 x 512 aligned RGB and thermal frames
- 80-100 m camera altitude
- 36-42 degree horizontal field of view
- 3-7 people in lying, sitting, or partly buried poses
- deterministic per-sample seeds and one fixed detector FPN realization

## Render the RGB Baseline

Download the compact CC0 material/model subset on the render server, then run
Blender in background mode. Downloaded assets and generated images are excluded
from Git because they are reproducible external inputs and build outputs.

```bash
cd /root/autodl-tmp/thermal_sim
python download_preview_assets.py
blender -b --python generate_photoreal_scene.py -- \
  --engine CYCLES \
  --resolution-x 1001 \
  --resolution-y 600 \
  --samples 192 \
  --output output_photoreal_preview/earthquake_rgb.png
```

The Cycles path deliberately fails if no CUDA device is available. The current
Blender 3.0 compatibility path disables denoising and validates the PNG reloaded
from disk, because that build can expose a stale zero-valued `Render Result`
pixel buffer after a successful CUDA render.

The asset scripts retrieve CC0 content from Poly Haven and write a local asset
manifest. Third-party files are not vendored in this repository; inspect the
generated manifest before redistribution.

## Validate

Run the pure Python tests:

```bash
python -m unittest discover -s . -p test_*.py -v
```

Validate a rendered dataset:

```bash
python validate_outputs.py output_smoke --strict
```

The validator checks file completeness, dimensions, finite physical maps,
temperature/emissivity/depth limits, 16-bit DN preservation, mask consistency,
YOLO label ranges, image contrast, person pixel sizes, visibility, GSD, and
manifest consistency. It writes `validation_report.json`.

## Output Contract

Each sample ID has:

| Path | Meaning |
| --- | --- |
| `images/000000.png` | Visible RGB image and YOLO image source |
| `thermal/000000.png` | 8-bit AGC display image |
| `thermal_dn/000000.png` | 14-bit values stored losslessly in uint16 PNG |
| `temperature/000000.npy` | Surface temperature in Kelvin |
| `emissivity/000000.npy` | Long-wave emissivity |
| `depth/000000.npy` | Camera-to-surface distance in meters |
| `radiance/000000.npy` | Noisy at-sensor band radiance |
| `masks/person_instance/000000.png` | Visible person instance IDs |
| `masks/person/000000.png` | Binary visible person mask |
| `labels/000000.txt` | YOLO class-0 visible bounding boxes |
| `metadata/000000.json` | Parameters, seeds, camera, physics, sensor, and occlusion |

RGB and all property maps use one unchanged camera and scene. Optional
misregistration should be introduced later as an explicit augmentation, never
silently in the baseline paired data.

## Acceptance Before Scaling

Do not generate thousands of samples until a 20-50 image pilot passes:

1. No structural validation errors.
2. Human boxes have a useful pixel-size distribution at the target GSD.
3. Accepted targets meet the configured visible-pixel and visibility gates.
4. RGB/thermal/mask overlays are visually aligned.
5. Thermal histograms and target-background contrast overlap real UAV thermal data.
6. A detector trained with synthetic data improves a fixed, real-only test set.

RGB realism is an additional hard gate: a scene must first be accepted against
the target UAV reference for composition, scale, fracture detail, material
variation, lighting, and documentary color response. A technically valid render
alone is not sufficient.
