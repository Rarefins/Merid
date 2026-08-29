"""Validate generated paired RGB/LWIR samples and report dataset statistics."""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List

import numpy as np
from PIL import Image

from dataset_io import write_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--strict", action="store_true", help="treat warnings as failures")
    parser.add_argument("--report", type=Path, help="optional JSON report path")
    return parser.parse_args()


def add_issue(issues, level: str, sample_id: str, message: str) -> None:
    issues.append({"level": level, "sample_id": sample_id, "message": message})


def load_png(path: Path) -> np.ndarray:
    with Image.open(path) as image:
        return np.array(image)


def read_png_ihdr(path: Path):
    data = path.read_bytes()
    if data[:8] != b'\x89PNG\r\n\x1a\n' or data[12:16] != b'IHDR':
        raise ValueError('invalid PNG signature or IHDR chunk')
    return struct.unpack('>IIBBBBB', data[16:29])


def validate_label(path: Path, expected_count: int, sample_id: str, issues) -> int:
    lines = [line.strip() for line in path.read_text(encoding="ascii").splitlines() if line.strip()]
    if len(lines) != expected_count:
        add_issue(
            issues,
            "error",
            sample_id,
            f"label count {len(lines)} differs from accepted annotations {expected_count}",
        )
    for line_number, line in enumerate(lines, start=1):
        fields = line.split()
        if len(fields) != 5:
            add_issue(issues, "error", sample_id, f"invalid label at line {line_number}")
            continue
        try:
            class_id = int(fields[0])
            values = [float(value) for value in fields[1:]]
        except ValueError:
            add_issue(issues, "error", sample_id, f"non-numeric label at line {line_number}")
            continue
        if class_id != 0 or not all(math.isfinite(value) for value in values):
            add_issue(issues, "error", sample_id, f"invalid class/value at line {line_number}")
        if not all(0.0 <= value <= 1.0 for value in values) or values[2] <= 0 or values[3] <= 0:
            add_issue(issues, "error", sample_id, f"out-of-range box at line {line_number}")
    return len(lines)


def validate_sample(root: Path, metadata_path: Path, issues, stats) -> None:
    with metadata_path.open("r", encoding="utf-8") as handle:
        metadata = json.load(handle)
    sample_id = str(metadata.get("sample_id", metadata_path.stem))
    files = metadata.get("files", {})
    required = {
        "rgb",
        "thermal",
        "thermal_dn",
        "temperature",
        "emissivity",
        "depth",
        "radiance",
        "instance_mask",
        "person_mask",
        "label",
    }
    missing_keys = required - set(files)
    if missing_keys:
        add_issue(issues, "error", sample_id, f"metadata missing file keys: {sorted(missing_keys)}")
        return
    paths = {key: root / value for key, value in files.items()}
    missing_files = [key for key in required if not paths[key].is_file()]
    if missing_files:
        add_issue(issues, "error", sample_id, f"missing files: {sorted(missing_files)}")
        return

    width, height = metadata["resolution"]
    expected_shape = (height, width)
    rgb = load_png(paths["rgb"])
    thermal = load_png(paths["thermal"])
    thermal_dn = load_png(paths["thermal_dn"])
    instance_mask = load_png(paths["instance_mask"])
    person_mask = load_png(paths["person_mask"])
    arrays = {
        "temperature": np.load(paths["temperature"]),
        "emissivity": np.load(paths["emissivity"]),
        "depth": np.load(paths["depth"]),
        "radiance": np.load(paths["radiance"]),
    }

    if rgb.shape[:2] != expected_shape or rgb.ndim != 3 or rgb.shape[2] not in (3, 4):
        add_issue(issues, "error", sample_id, f"RGB shape is {rgb.shape}, expected HxWx3/4")
    for name, array in {
        "thermal": thermal,
        "thermal_dn": thermal_dn,
        "instance_mask": instance_mask,
        "person_mask": person_mask,
        **arrays,
    }.items():
        if array.shape != expected_shape:
            add_issue(issues, "error", sample_id, f"{name} shape is {array.shape}, expected {expected_shape}")

    for name, array in arrays.items():
        if not np.all(np.isfinite(array)):
            add_issue(issues, "error", sample_id, f"{name} contains non-finite values")
    if float(np.min(arrays["temperature"])) < 180 or float(np.max(arrays["temperature"])) > 450:
        add_issue(issues, "error", sample_id, "temperature outside LUT limits")
    if float(np.min(arrays["emissivity"])) < 0 or float(np.max(arrays["emissivity"])) > 1:
        add_issue(issues, "error", sample_id, "emissivity outside [0, 1]")
    if float(np.min(arrays["depth"])) < 0:
        add_issue(issues, "error", sample_id, "negative depth")
    if float(np.min(arrays["radiance"])) < 0:
        add_issue(issues, "error", sample_id, "negative radiance")
    try:
        _, _, bit_depth, color_type, _, _, _ = read_png_ihdr(paths["thermal_dn"])
        if bit_depth != 16 or color_type != 0:
            add_issue(issues, "error", sample_id, f"thermal DN PNG is {bit_depth}-bit color type {color_type}, expected 16-bit grayscale")
    except (OSError, ValueError, struct.error) as error:
        add_issue(issues, "error", sample_id, f"invalid thermal DN PNG: {error}")
    adc_max = int(metadata.get("sensor", {}).get("adc_max", (1 << 16) - 1))
    if adc_max < 0:
        add_issue(issues, "error", sample_id, f"invalid sensor adc_max={adc_max}")
    elif thermal_dn.size and (int(np.min(thermal_dn)) < 0 or int(np.max(thermal_dn)) > adc_max):
        add_issue(issues, "error", sample_id, f"thermal DN values outside [0, {adc_max}]")
    if not np.array_equal(person_mask > 0, instance_mask > 0):
        add_issue(issues, "error", sample_id, "binary person mask and instance mask disagree")

    thermal_std = float(np.std(thermal))
    rgb_std = float(np.std(rgb[:, :, :3]))
    stats["thermal_std"].append(thermal_std)
    stats["rgb_std"].append(rgb_std)
    stats["gsd"].append(float(metadata["camera"]["estimated_center_gsd_m_per_px"]))
    stats["accepted_people"].append(float(metadata["accepted_person_count"]))
    if thermal_std < 3.0:
        add_issue(issues, "warning", sample_id, f"thermal image has low contrast (std={thermal_std:.2f})")
    if rgb_std < 5.0:
        add_issue(issues, "warning", sample_id, f"RGB image may be blank (std={rgb_std:.2f})")

    annotations = metadata.get("annotations", [])
    accepted = [annotation for annotation in annotations if annotation.get("accepted")]
    validate_label(paths["label"], len(accepted), sample_id, issues)
    for annotation in accepted:
        bbox = annotation.get("bbox_xyxy_px")
        if bbox:
            stats["bbox_height_px"].append(float(bbox[3] - bbox[1] + 1))
            stats["bbox_width_px"].append(float(bbox[2] - bbox[0] + 1))
        stats["visible_fraction"].append(float(annotation["visible_fraction"]))

    person_pixels = thermal[instance_mask > 0]
    background_pixels = thermal[instance_mask == 0]
    if person_pixels.size and background_pixels.size:
        contrast = abs(float(np.median(person_pixels)) - float(np.median(background_pixels)))
        stats["person_global_contrast_dn8"].append(contrast)
        if contrast < 2.0:
            add_issue(issues, "warning", sample_id, f"weak global person contrast ({contrast:.2f} DN8)")


def summarize(values: List[float]) -> Dict[str, float | int | None]:
    if not values:
        return {"count": 0, "min": None, "median": None, "mean": None, "max": None}
    array = np.asarray(values, dtype=np.float64)
    return {
        "count": int(array.size),
        "min": float(np.min(array)),
        "median": float(np.median(array)),
        "mean": float(np.mean(array)),
        "max": float(np.max(array)),
    }


def main() -> int:
    args = parse_args()
    root = args.dataset.resolve()
    metadata_paths = sorted((root / "metadata").glob("*.json"))
    issues = []
    stats: Dict[str, List[float]] = {
        "thermal_std": [],
        "rgb_std": [],
        "gsd": [],
        "accepted_people": [],
        "bbox_height_px": [],
        "bbox_width_px": [],
        "visible_fraction": [],
        "person_global_contrast_dn8": [],
    }
    if not metadata_paths:
        add_issue(issues, "error", "dataset", "no metadata JSON files found")
    for metadata_path in metadata_paths:
        try:
            validate_sample(root, metadata_path, issues, stats)
        except Exception as error:
            add_issue(issues, "error", metadata_path.stem, f"validation exception: {error}")

    manifest_path = root / "manifest.jsonl"
    manifest_count = 0
    if manifest_path.is_file():
        manifest_count = sum(
            1 for line in manifest_path.read_text(encoding="utf-8").splitlines() if line.strip()
        )
        if manifest_count != len(metadata_paths):
            add_issue(
                issues,
                "error",
                "dataset",
                f"manifest has {manifest_count} entries but metadata has {len(metadata_paths)}",
            )
    else:
        add_issue(issues, "error", "dataset", "manifest.jsonl is missing")

    counts = Counter(issue["level"] for issue in issues)
    report = {
        "dataset": str(root),
        "sample_count": len(metadata_paths),
        "manifest_count": manifest_count,
        "issue_counts": dict(counts),
        "statistics": {name: summarize(values) for name, values in stats.items()},
        "issues": issues,
    }
    report_path = args.report or (root / "validation_report.json")
    write_json(report_path, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if counts["error"] or (args.strict and counts["warning"]) else 0


if __name__ == "__main__":
    sys.exit(main())
