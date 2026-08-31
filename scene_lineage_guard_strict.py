"""Strict Blender lineage gate for the asset-backed mainline."""

import bpy


def validate_current_scene(stage="mainline"):
    names = [obj.name.lower() for obj in bpy.data.objects]
    collections = {collection.name.lower() for collection in bpy.data.collections}
    victims = [obj for obj in bpy.data.objects if obj.type == "MESH" and obj.name.lower().startswith("victim_") and any(token in obj.name.lower() for token in ("_body", "_clothing"))]
    rescue_bodies = [obj for obj in bpy.data.objects if obj.type == "MESH" and obj.name.lower().startswith("rescue_torso_")]
    rescue_suits = [obj for obj in rescue_bodies if obj.name.lower().endswith("_suit")]
    failures = []
    if len(victims) < 8:
        failures.append("MakeHuman victim body/clothing signatures missing")
    if len(rescue_bodies) < 10 or len(rescue_suits) < 5:
        failures.append("MakeHuman rescue body/suit signatures missing")
    if not any(token in name for name in names for token in ("site_tree", "jacaranda", "tree_trunk", "iter07_tree")):
        failures.append("tree context missing")
    if not any(token in name for name in names for token in ("late_morning_hazy_sun", "hazy_sun", "solar")):
        failures.append("directional sun missing")
    if not any(token in name for name in collections for token in ("structure", "collapsed")):
        failures.append("structural collection missing")
    if failures:
        raise RuntimeError("LINEAGE_GUARD_FAILED stage={} :: {}".format(stage, "; ".join(failures)))
    scene = bpy.context.scene
    scene["lineage_guard"] = "passed"
    scene["lineage_guard_stage"] = stage
    scene["lineage_guard_victim_meshes"] = len(victims)
    scene["lineage_guard_rescue_meshes"] = len(rescue_bodies)
    scene["lineage_guard_rescue_suit_meshes"] = len(rescue_suits)
    return {"victim_meshes": len(victims), "rescue_meshes": len(rescue_bodies), "rescue_suit_meshes": len(rescue_suits)}
