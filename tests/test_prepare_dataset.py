"""Unit tests for ml.prepare_dataset."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ml.prepare_dataset import collect_class_images, split_dataset


class TestPrepareDataset(unittest.TestCase):
    def _create_dummy_dataset(self, root: Path) -> None:
        classes = {
            "Tomato___Early_blight": 10,
            "Potato___Late_blight": 10,
            "Apple___Apple_scab": 10,
        }
        for cls, count in classes.items():
            cls_dir = root / cls
            cls_dir.mkdir(parents=True, exist_ok=True)
            for i in range(count):
                (cls_dir / f"img_{i}.jpg").write_bytes(b"fake-jpg")

    def test_crop_filtering_and_split_counts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            raw_dir = tmp_path / "raw"
            out_dir = tmp_path / "splits"
            self._create_dummy_dataset(raw_dir)

            summary = split_dataset(
                source_dir=raw_dir,
                output_dir=out_dir,
                train_ratio=0.70,
                val_ratio=0.15,
                test_ratio=0.15,
                crops=["Tomato", "Potato"],
                seed=42,
            )

            self.assertEqual(set(summary.keys()), {"Tomato___Early_blight", "Potato___Late_blight"})
            for counts in summary.values():
                self.assertEqual(counts["train"], 7)
                self.assertEqual(counts["val"], 1)
                self.assertEqual(counts["test"], 2)

            self.assertFalse((out_dir / "train" / "Apple___Apple_scab").exists())

    def test_invalid_ratios_raise(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            with self.assertRaises(ValueError):
                split_dataset(
                    source_dir=tmp_path,
                    output_dir=tmp_path / "out",
                    train_ratio=0.5,
                    val_ratio=0.2,
                    test_ratio=0.1,
                )

    def test_missing_source_raises(self) -> None:
        with self.assertRaises(FileNotFoundError):
            collect_class_images(Path("non_existent_dir_12345"))


if __name__ == "__main__":
    unittest.main()
