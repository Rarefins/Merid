from __future__ import annotations

import json
import sys
import tempfile
import types
import unittest
from pathlib import Path

import numpy as np


# Import the generator's pure functions without requiring a Blender installation.
sys.modules.setdefault("bpy", types.SimpleNamespace())
sys.modules.setdefault("mathutils", types.SimpleNamespace(Vector=object))

from generate_dataset import (
    boxes_from_masks,
    decode_instance_map,
    instance_palette,
    load_config,
    output_paths,
    rebuild_manifest,
)


class DatasetContractTests(unittest.TestCase):
    def test_default_config_loads(self) -> None:
        config = load_config(Path(__file__).parent / "config" / "default.json")
        self.assertEqual(config["render"]["resolution"], [640, 512])
        self.assertEqual(config["camera"]["altitude_m"], [80.0, 100.0])

    def test_instance_palette_round_trip(self) -> None:
        palette = instance_palette(5)
        rgb = np.zeros((2, 3, 4), dtype=np.float32)
        expected = np.array([[0, 1, 2], [3, 4, 5]], dtype=np.uint16)
        for row in range(2):
            for column in range(3):
                rgb[row, column, :3] = palette[int(expected[row, column])]
                rgb[row, column, 3] = 1.0
        actual = decode_instance_map(rgb, person_count=5)
        np.testing.assert_array_equal(actual, expected)

    def test_visibility_filter_and_yolo_box(self) -> None:
        visible = np.zeros((10, 20), dtype=np.uint16)
        full = np.zeros_like(visible)
        visible[2:6, 4:9] = 1
        full[1:7, 3:10] = 1
        visible[8, 15] = 2
        full[7:10, 14:18] = 2
        people = [
            {"instance_id": 1, "pose": "lying"},
            {"instance_id": 2, "pose": "half_buried"},
        ]
        labels, annotations = boxes_from_masks(
            visible,
            full,
            people,
            {"min_visible_pixels": 10, "min_visible_fraction": 0.15},
        )
        self.assertEqual(len(labels), 1)
        self.assertTrue(annotations[0]["accepted"])
        self.assertFalse(annotations[1]["accepted"])
        fields = labels[0].split()
        self.assertEqual(fields[0], "0")
        self.assertAlmostEqual(float(fields[1]), 6.5 / 20.0)
        self.assertAlmostEqual(float(fields[2]), 4.0 / 10.0)
        self.assertAlmostEqual(float(fields[3]), 5.0 / 20.0)
        self.assertAlmostEqual(float(fields[4]), 4.0 / 10.0)

    def test_output_paths_follow_yolo_images_labels_contract(self) -> None:
        paths = output_paths(Path("dataset"), "000017")
        self.assertEqual(paths["rgb"], Path("dataset/images/000017.png"))
        self.assertEqual(paths["label"], Path("dataset/labels/000017.txt"))
        self.assertEqual(paths["thermal"], Path("dataset/thermal/000017.png"))

    def test_manifest_rebuild_is_sorted_and_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            metadata = root / "metadata"
            metadata.mkdir()
            (metadata / "000002.json").write_text(
                json.dumps({"sample_id": "000002"}), encoding="utf-8"
            )
            (metadata / "000001.json").write_text(
                json.dumps({"sample_id": "000001"}), encoding="utf-8"
            )
            self.assertEqual(rebuild_manifest(root), 2)
            first = (root / "manifest.jsonl").read_text(encoding="utf-8")
            self.assertEqual(rebuild_manifest(root), 2)
            second = (root / "manifest.jsonl").read_text(encoding="utf-8")
            self.assertEqual(first, second)
            entries = [json.loads(line) for line in first.splitlines()]
            self.assertEqual([entry["sample_id"] for entry in entries], ["000001", "000002"])


if __name__ == "__main__":
    unittest.main()
