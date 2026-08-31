"""Hard gates preventing an iteration from silently using an old scene.

This module runs inside Blender after opening the input Blend.  It intentionally
fails fast when a requested upgrade is pointed at an early cache that has lost
the MakeHuman people, tree context, structural collections, or directional sun.
"""

from __future__ import annotations

import bpy


def _names():
    return [obj.name.lower() for obj in bpy.data.objects]


def validate_current_scene(required_stage="human_asset_scene"):
    names = _names()
    collections = {collection.name.lower() for collection in bpy.data.collections}
    failures = []

    victim_meshes = [obj for obj in bpy.data.objects if obj.type == "MESH" and obj.name.lower().startswith("victim_")]
    rescue_meshes = [obj for obj in bpy.data.objects if obj.type == "MESH" and (obj.name.lower().startswith("rescue_") or "rescuer_" in obj.name.lower())]
    if len(victim_meshes) < 8:
        failures.append("MakeHuman victim meshes missing (expected >=8 victim_* meshes)")
    if len(rescue_meshes) < 8:
        failures.append("MakeHuman/rescue meshes missing (expected >=8 rescue meshes)")
    if not any(token in name for name in names for token in ("site_tree", "jacaranda", "tree_trunk")):
        failures.append("tree context missing")
    if not any(token in name for name in names for token in ("late_morning_hazy_sun", "sun", "solar")):
        failures.append("directional sun missing")
    if not any(token in name for name in collections for token in ("structure", "collapsed")):
        failures.append("structural collection missing")
    if not any(token in name for name in names for token in ("collapsed_building", "fallen_floor", "rear_floor", "broken_facade")):
        failures.append("collapsed-building geometry missing")

    if failures:
        raise RuntimeError(
            "LINEAGE_GUARD_FAILED stage={} :: {}".format(required_stage, "; ".join(failures))
        )
    scene = bpy.context.scene
    scene["lineage_guard"] = "passed"
    scene["lineage_guard_stage"] = required_stage
    scene["lineage_guard_victim_meshes"] = len(victim_meshes)
    scene["lineage_guard_rescue_meshes"] = len(rescue_meshes)
    return {
        "victim_meshes": len(victim_meshes),
        "rescue_meshes": len(rescue_meshes),
        "objects": len(bpy.data.objects),
    }
