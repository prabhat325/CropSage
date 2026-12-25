"""Export a trained CropSage PyTorch checkpoint to ONNX + metadata JSON."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import torch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.model_utils import load_checkpoint


def export_to_onnx(checkpoint_path: Path, onnx_path: Path, meta_path: Path) -> None:
    """Export a .pt checkpoint to ONNX and save class_names/img_size metadata."""
    device = torch.device("cpu")
    model, class_names, img_size = load_checkpoint(checkpoint_path, device)

    dummy_input = torch.randn(1, 3, img_size, img_size, device=device)
    onnx_path.parent.mkdir(parents=True, exist_ok=True)

    torch.onnx.export(
        model,
        dummy_input,
        str(onnx_path),
        input_names=["image"],
        output_names=["logits"],
        dynamic_axes={"image": {0: "batch_size"}, "logits": {0: "batch_size"}},
        opset_version=17,
        dynamo=False,
    )

    meta_path.write_text(
        json.dumps({"class_names": class_names, "img_size": img_size}, indent=2),
        encoding="utf-8",
    )
    print(f"Exported ONNX model to {onnx_path} and metadata to {meta_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Export CropSage .pt checkpoint to ONNX.")
    parser.add_argument("--checkpoint", type=Path, default=PROJECT_ROOT / "ml" / "models" / "best_model.pt")
    parser.add_argument("--onnx-out", type=Path, default=PROJECT_ROOT / "ml" / "models" / "best_model.onnx")
    parser.add_argument("--meta-out", type=Path, default=PROJECT_ROOT / "ml" / "models" / "model_meta.json")
    args = parser.parse_args()

    export_to_onnx(args.checkpoint, args.onnx_out, args.meta_out)


if __name__ == "__main__":
    main()
