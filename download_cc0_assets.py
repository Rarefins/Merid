#!/usr/bin/env python3
"""Resolve and download a small, reproducible set of CC0 Poly Haven assets.

This script is intended to run on the render server.  It uses curl because the
Poly Haven API rejects urllib's default TLS/client fingerprint on some hosts.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlparse


API_ROOT = "https://api.polyhaven.com/files/"

MODEL_IDS = (
    'namaqualand_stones_01',
    'namaqualand_rocks_01',
    'rock_moss_set_01',
    "rock_09",
    "stone_01",
    "sand_rocks_small_01",
    "concrete_road_barrier",
    "modular_pipes",
    "cement_bag",
    # Context assets for the rescue operation.  These are CC0 Poly Haven
    # models and are downloaded only on the render server.
    "portable_generator",
    "wooden_ladder",
    "wooden_military_crate",
)

TEXTURE_IDS = (
    'broken_brick_wall',
    "concrete_debris",
    "concrete_floor_worn_001",
    "concrete_layers_02",
    "brick_wall_006",
    "brick_gravel",
    "gravel_embedded_concrete",
    "granular_concrete",
)

MAP_NAMES = {
    "diffuse",
    "diff",
    "albedo",
    "basecolor",
    "base_color",
    "nor_gl",
    "normal_gl",
    "rough",
    "roughness",
    "disp",
    "displacement",
}

MODEL_EXTENSIONS = {".fbx", ".obj", ".glb", ".gltf", ".blend"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".exr"}


def curl_bytes(url):
    return subprocess.check_output(
        [
            "curl",
            "-fsSL",
            "--retry",
            "5",
            "--retry-all-errors",
            "--connect-timeout",
            "20",
            "--max-time",
            "180",
            "-A",
            "Mozilla/5.0",
            url,
        ]
    )


def walk_urls(value, path=()):
    if isinstance(value, dict):
        if "url" in value and isinstance(value["url"], str):
            yield path, value
        for key, child in value.items():
            yield from walk_urls(child, path + (str(key),))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from walk_urls(child, path + (str(index),))


def resolution_score(path):
    lowered = [part.lower() for part in path]
    if '1k' in lowered:
        return -1
    if "2k" in lowered:
        return 0
    if "1k" in lowered:
        return 1
    if "4k" in lowered:
        return 2
    return 3


def select_model(entries):
    candidates = []
    extension_order = {".fbx": 0, ".obj": 1, ".glb": 2, ".gltf": 3, ".blend": 4}
    for path, leaf in entries:
        ext = Path(urlparse(leaf["url"]).path).suffix.lower()
        if ext in MODEL_EXTENSIONS:
            candidates.append((resolution_score(path), extension_order[ext], path, leaf))
    return min(candidates, default=None, key=lambda item: item[:2])


def select_maps(entries):
    selected = {}
    for path, leaf in entries:
        ext = Path(urlparse(leaf["url"]).path).suffix.lower()
        if ext not in IMAGE_EXTENSIONS:
            continue
        lowered = [part.lower() for part in path]
        map_name = next((part for part in lowered if part in MAP_NAMES), None)
        if map_name is None:
            continue
        canonical = {
            "diff": "diffuse",
            "albedo": "diffuse",
            "basecolor": "diffuse",
            "base_color": "diffuse",
            "normal_gl": "nor_gl",
            "roughness": "rough",
            "displacement": "disp",
        }.get(map_name, map_name)
        score = (resolution_score(path), 0 if ext in {".jpg", ".jpeg"} else 1)
        if canonical not in selected or score < selected[canonical][0]:
            selected[canonical] = (score, path, leaf)
    return selected


def safe_name(asset_id, map_name, url):
    ext = Path(urlparse(url).path).suffix.lower()
    return "{}_{}{}".format(asset_id, map_name, ext)


def download_legacy(url, destination, expected_md5=None):
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and destination.stat().st_size > 0:
        payload = destination.read_bytes()
    else:
        payload = curl_bytes(url)
        destination.write_bytes(payload)
    if expected_md5:
        digest = hashlib.md5(payload).hexdigest()
        if digest != expected_md5:
            raise RuntimeError("MD5 mismatch for {}".format(destination))
    return len(payload)


def download(url, destination, expected_md5=None):
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        if not expected_md5:
            return destination.stat().st_size
        digest = hashlib.md5(destination.read_bytes()).hexdigest()
        if digest == expected_md5:
            return destination.stat().st_size
        destination.unlink()

    partial = Path(str(destination) + '.part')
    command = [
        'curl',
        '-fL',
        '--retry',
        '5',
        '--retry-all-errors',
        '--connect-timeout',
        '20',
        '--max-time',
        '600',
        '--continue-at',
        '-',
        '-A',
        'Mozilla/5.0',
        '-o',
        str(partial),
        url,
    ]
    result = subprocess.run(command)
    if result.returncode != 0:
        raise RuntimeError('download failed for {}'.format(destination))
    if expected_md5:
        digest = hashlib.md5(partial.read_bytes()).hexdigest()
        if digest != expected_md5:
            raise RuntimeError('MD5 mismatch for {}'.format(partial))
    os.replace(str(partial), str(destination))
    return destination.stat().st_size


def resolve_asset(asset_id):
    data = json.loads(curl_bytes(API_ROOT + asset_id).decode("utf-8"))
    entries = list(walk_urls(data))
    return data, entries


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="assets/cc0")
    parser.add_argument("--list-only", action="store_true")
    parser.add_argument('--asset', action='append', default=[])
    args = parser.parse_args()

    root = Path(args.output).resolve()
    requested = set(args.asset)
    manifest = {"license": "CC0", "source": "Poly Haven", "assets": []}

    for kind, asset_ids in (("model", MODEL_IDS), ("texture", TEXTURE_IDS)):
        for asset_id in asset_ids:
            if requested and asset_id not in requested:
                continue
            print("Resolving {} {}".format(kind, asset_id), flush=True)
            try:
                _, entries = resolve_asset(asset_id)
            except (OSError, subprocess.CalledProcessError, ValueError) as exc:
                print("  skipped after network/API error: {}".format(exc), file=sys.stderr)
                continue
            chosen = []

            if kind == "model":
                model = select_model(entries)
                if model:
                    _, _, path, leaf = model
                    chosen.append(("model", path, leaf))

            for map_name, (_, path, leaf) in sorted(select_maps(entries).items()):
                chosen.append((map_name, path, leaf))

            if not chosen:
                print("  no compatible files", file=sys.stderr)
                continue

            record = {"id": asset_id, "kind": kind, "files": []}
            for map_name, path, leaf in chosen:
                url = leaf["url"]
                filename = safe_name(asset_id, map_name, url)
                destination = root / asset_id / filename
                print("  {:8s} {:45s} {}".format(map_name, "/".join(path), url))
                file_record = {
                    "map": map_name,
                    "path": str(destination),
                    "url": url,
                    "md5": leaf.get("md5"),
                }
                if not args.list_only:
                    file_record["bytes"] = download(url, destination, leaf.get("md5"))
                record["files"].append(file_record)
            manifest["assets"].append(record)

    if not args.list_only:
        root.mkdir(parents=True, exist_ok=True)
        manifest_path = root / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        print("Wrote {}".format(manifest_path))


if __name__ == "__main__":
    main()
