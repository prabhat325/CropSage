"""Unit tests for ml.predict and mcp_servers.disease."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from PIL import Image

from mcp_servers.disease.predict import DEFAULT_ONNX_MODEL, _parse_class_label, predict_disease
from mcp_servers.disease.server import detect_disease
from ml.predict import predict_disease as ml_predict_disease


class TestDiseaseMCP(unittest.TestCase):
    def test_label_parsing_plantvillage_and_plantdoc(self) -> None:
        self.assertEqual(_parse_class_label("Tomato___Early_blight"), ("Tomato", "Early blight"))
        self.assertEqual(_parse_class_label("Tomato Early blight leaf"), ("Tomato", "Early blight leaf"))
        self.assertEqual(_parse_class_label("Potato leaf late blight"), ("Potato", "late blight"))
        self.assertEqual(_parse_class_label("Apple leaf"), ("Apple", "healthy"))
    def test_missing_image_returns_error(self) -> None:
        res = detect_disease("non_existent_leaf_12345.jpg")
        self.assertFalse(res["ok"])
        self.assertIsNone(res["data"])
        self.assertIn("not found", res["error"].lower())

    def test_invalid_extension_returns_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad_file = Path(tmp) / "notes.txt"
            bad_file.write_text("not an image", encoding="utf-8")
            res = predict_disease(str(bad_file))
            self.assertFalse(res["ok"])
            self.assertIn("unsupported image format", res["error"].lower())

    def test_missing_model_returns_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            img_path = Path(tmp) / "leaf.jpg"
            Image.new("RGB", (64, 64), color=(34, 139, 34)).save(img_path)
            res = predict_disease(
                str(img_path),
                checkpoint_path=Path(tmp) / "missing.pt",
                onnx_path=Path(tmp) / "missing.onnx",
                meta_path=Path(tmp) / "missing.json",
            )
            self.assertFalse(res["ok"])
            self.assertIn("no trained model found", res["error"].lower())

    @unittest.skipUnless(DEFAULT_ONNX_MODEL.is_file(), "ONNX model not present locally")
    def test_onnx_inference_and_m3_schema(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            img_path = Path(tmp) / "synthetic_leaf.png"
            Image.new("RGB", (224, 224), color=(40, 120, 40)).save(img_path)

            ml_res = ml_predict_disease(str(img_path))
            self.assertIn("crop", ml_res)
            self.assertIn("disease", ml_res)
            self.assertIn("confidence", ml_res)
            self.assertEqual(len(ml_res["top_predictions"]), 3)

            mcp_res = detect_disease(str(img_path))
            self.assertTrue(mcp_res["ok"])
            self.assertIsNone(mcp_res["error"])
            data = mcp_res["data"]
            for key in ("crop", "disease", "confidence", "low_confidence", "top_predictions", "image_path", "is_mock"):
                self.assertIn(key, data)
            self.assertFalse(data["is_mock"])
            self.assertIsInstance(data["low_confidence"], bool)


if __name__ == "__main__":
    unittest.main()
