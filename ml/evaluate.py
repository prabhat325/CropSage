"""Evaluate a trained CropSage disease model on a test split (lab or field)."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys
import torch
from torch.utils.data import DataLoader
from torchvision.datasets import ImageFolder

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.model_utils import get_transforms, load_checkpoint


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate CropSage disease model.")
    parser.add_argument("--data-dir", type=Path, required=True, help="Path to test ImageFolder directory.")
    parser.add_argument("--checkpoint", type=Path, default=PROJECT_ROOT / "ml" / "models" / "best_model.pt")
    parser.add_argument("--threshold", type=float, default=0.70, help="Confidence threshold for uncertain predictions.")
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--report-out", type=Path, default=None, help="Optional JSON path to save evaluation metrics.")
    args = parser.parse_args()

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model, class_names, img_size = load_checkpoint(args.checkpoint, device)

    dataset = ImageFolder(args.data_dir, transform=get_transforms(img_size, is_train=False))
    loader = DataLoader(dataset, batch_size=args.batch_size, shuffle=False, num_workers=2)

    total = 0
    correct = 0
    uncertain_count = 0
    per_class_correct: dict[str, int] = defaultdict(int)
    per_class_total: dict[str, int] = defaultdict(int)

    with torch.no_grad():
        for images, labels in loader:
            images = images.to(device)
            probs = torch.softmax(model(images), dim=1)
            confs, preds = probs.max(dim=1)

            for label_idx, pred_idx, conf in zip(labels.tolist(), preds.cpu().tolist(), confs.cpu().tolist()):
                true_name = dataset.classes[label_idx]
                pred_name = class_names[pred_idx]
                total += 1
                per_class_total[true_name] += 1
                if conf < args.threshold:
                    uncertain_count += 1
                if pred_name == true_name:
                    correct += 1
                    per_class_correct[true_name] += 1

    overall_acc = correct / max(total, 1)
    uncertain_rate = uncertain_count / max(total, 1)
    per_class_acc = {
        cls: round(per_class_correct[cls] / per_class_total[cls], 4)
        for cls in sorted(per_class_total)
    }

    report = {
        "data_dir": str(args.data_dir),
        "checkpoint": str(args.checkpoint),
        "total_images": total,
        "overall_accuracy": round(overall_acc, 4),
        "confidence_threshold": args.threshold,
        "uncertain_rate": round(uncertain_rate, 4),
        "per_class_accuracy": per_class_acc,
    }

    print(json.dumps(report, indent=2))
    if args.report_out is not None:
        args.report_out.parent.mkdir(parents=True, exist_ok=True)
        args.report_out.write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
