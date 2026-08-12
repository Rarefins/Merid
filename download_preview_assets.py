#!/usr/bin/env python3
"""Fetch the compact CC0 subset needed for a 1001x600 preview render."""

from concurrent.futures import ThreadPoolExecutor, as_completed
import os
from pathlib import Path
import subprocess


ROOT = Path("/root/autodl-tmp/thermal_sim/assets/cc0")
BASE = "https://dl.polyhaven.org/file/ph-assets"

MODELS = (
    "rock_09",
    "stone_01",
    "sand_rocks_small_01",
    "concrete_road_barrier",
)

TEXTURES = (
    "concrete_debris",
    "concrete_floor_worn_001",
    "concrete_layers_02",
    "brick_wall_006",
    "brick_gravel",
)

MAPS = ("diff", "nor_gl", "rough", "disp")
MAP_OUTPUT_NAMES = {
    "diff": "diffuse",
    "nor_gl": "nor_gl",
    "rough": "rough",
    "disp": "disp",
}


def jobs():
    for asset_id in MODELS:
        directory = ROOT / asset_id
        model = directory / "{}_model.fbx".format(asset_id)
        yield (
            "{}/Models/fbx/1k/{}/{}_1k.fbx".format(BASE, asset_id, asset_id),
            model,
        )
        for map_name in MAPS:
            output_name = MAP_OUTPUT_NAMES[map_name]
            yield (
                "{}/Models/jpg/1k/{}/{}_{}_1k.jpg".format(BASE, asset_id, asset_id, map_name),
                directory / "{}_{}.jpg".format(asset_id, output_name),
            )
    for asset_id in TEXTURES:
        directory = ROOT / asset_id
        for map_name in MAPS:
            output_name = MAP_OUTPUT_NAMES[map_name]
            yield (
                "{}/Textures/jpg/1k/{}/{}_{}_1k.jpg".format(BASE, asset_id, asset_id, map_name),
                directory / "{}_{}.jpg".format(asset_id, output_name),
            )


def fetch(job):
    url, destination = job
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and destination.stat().st_size > 8192:
        return "cached", destination, destination.stat().st_size
    partial = Path(str(destination) + ".part")
    if partial.exists():
        partial.unlink()
    command = [
        "curl",
        "-fsSL",
        "--connect-timeout",
        "15",
        "--max-time",
        "60",
        "--retry",
        "1",
        "-A",
        "Mozilla/5.0",
        "-o",
        str(partial),
        url,
    ]
    result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if result.returncode != 0 or not partial.exists() or partial.stat().st_size <= 8192:
        if partial.exists():
            partial.unlink()
        message = result.stderr.decode("utf-8", errors="replace").strip().splitlines()
        return "failed", destination, message[-1] if message else "curl failed"
    os.replace(str(partial), str(destination))
    return "downloaded", destination, destination.stat().st_size


def main():
    all_jobs = list(jobs())
    failures = 0
    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = [executor.submit(fetch, job) for job in all_jobs]
        for future in as_completed(futures):
            status, destination, detail = future.result()
            print("{:10s} {:8s} {}".format(status, str(detail), destination), flush=True)
            failures += status == "failed"
    print("Completed {} files with {} failures".format(len(all_jobs), failures))


if __name__ == "__main__":
    main()
