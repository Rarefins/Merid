"""Run iteration 18 with the right-hand context centered in the camera."""

from pathlib import Path
import sys

import bpy


PROJECT = Path("/root/autodl-tmp/thermal_sim")
sys.path.insert(0, str(PROJECT))

source_path = PROJECT / "iteration_18_reframe_mainline.py"
source = source_path.read_text(encoding="utf-8")
source = source.replace("target = Vector((0.8, 4.8, 2.5))", "target = Vector((4.0, 4.8, 2.5))")
source = source.replace("OUTPUT = OUTDIR / \"earthquake_rgb_iteration_18_reframe_preview.png\"", "OUTPUT = OUTDIR / \"earthquake_rgb_iteration_18_reframe_preview_v2.png\"")
source = source.replace("BLEND = OUTDIR / \"earthquake_rgb_iteration_18_reframe_preview.blend\"", "BLEND = OUTDIR / \"earthquake_rgb_iteration_18_reframe_preview_v2.blend\"")
namespace = {"__name__": "iteration_18_reframe_library", "__file__": str(source_path)}
exec(compile(source, str(source_path), "exec"), namespace)
namespace["main"]()
