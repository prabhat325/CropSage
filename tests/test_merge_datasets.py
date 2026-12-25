"""Unit tests for ml.merge_datasets."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ml.merge_datasets import merge_datasets, resolve_canonical_label


class TestMergeDatasets(unittest.TestCase):
    def test_resolve_canonical_label(self) -> None:
        self.assertEqual(resolve_canonical_label("Tomato Early blight leaf"), "Tomato___Early_blight")
        self.assertEqual(resolve_canonical_label("Potato leaf late blight"), "Potato___Late_blight")
        self.assertEqual(resolve_canonical_label("Tomato___Early_blight"), "Tomato___Early_blight")
        self.assertEqual(resolve_canonical_label("Wheat Brown rust"), "Wheat___Brown_rust")
        self.assertEqual(resolve_canonical_label("Rice Blast"), "Rice___Blast")
        self.assertEqual(resolve_canonical_label("Cotton Curl virus"), "Cotton___Curl_virus")
        self.assertEqual(resolve_canonical_label("Sugarcane RedRot"), "Sugarcane___Red_rot")

    def test_merge_combines_plantvillage_and_plantdoc(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pv_dir = root / "pv" / "Tomato___Early_blight"
            pd_dir = root / "pd" / "Tomato Early blight leaf"
            pv_dir.mkdir(parents=True)
            pd_dir.mkdir(parents=True)

            (pv_dir / "img1.jpg").write_bytes(b"pv1")
            (pv_dir / "img2.jpg").write_bytes(b"pv2")
            (pd_dir / "img1.jpg").write_bytes(b"pd1")

            out_dir = root / "unified"
            counts = merge_datasets([root / "pv", root / "pd"], out_dir)

            self.assertEqual(counts, {"Tomato___Early_blight": 3})
            merged_files = list((out_dir / "Tomato___Early_blight").iterdir())
            self.assertEqual(len(merged_files), 3)

    def test_merge_source_weights_oversample_field_images(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pv_dir = root / "pv" / "Tomato___Early_blight"
            pd_dir = root / "pd" / "Tomato Early blight leaf"
            pv_dir.mkdir(parents=True)
            pd_dir.mkdir(parents=True)

            (pv_dir / "img1.jpg").write_bytes(b"pv1")
            (pd_dir / "img1.jpg").write_bytes(b"pd1")

            out_dir = root / "unified_weighted"
            counts = merge_datasets([root / "pv", root / "pd"], out_dir, source_weights=[1, 4])

            self.assertEqual(counts, {"Tomato___Early_blight": 5})
            self.assertEqual(len(list((out_dir / "Tomato___Early_blight").iterdir())), 5)


if __name__ == "__main__":
    unittest.main()
