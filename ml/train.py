"""Train or fine-tune the CropSage crop disease classifier."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from collections import Counter
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, Subset, WeightedRandomSampler, random_split
from torchvision.datasets import ImageFolder

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.model_utils import (
    DEFAULT_IMG_SIZE,
    SUPPORTED_BACKBONES,
    build_model,
    get_transforms,
)


def create_dataloaders(
    data_dir: Path,
    img_size: int,
    batch_size: int,
    val_split: float,
    num_workers: int,
    weighted_sampling: bool = False,
) -> tuple[DataLoader, DataLoader, list[str]]:
    """Build train and validation dataloaders from train/val subdirs or a single ImageFolder."""
    train_dir = data_dir / "train"
    val_dir = data_dir / "val"

    if train_dir.is_dir() and val_dir.is_dir():
        train_ds = ImageFolder(train_dir, transform=get_transforms(img_size, is_train=True))
        val_ds = ImageFolder(val_dir, transform=get_transforms(img_size, is_train=False))
        class_names = train_ds.classes
        train_targets = train_ds.targets
    else:
        base_ds = ImageFolder(data_dir)
        class_names = base_ds.classes
        val_len = int(len(base_ds) * val_split)
        train_len = len(base_ds) - val_len
        generator = torch.Generator().manual_seed(42)
        train_idx, val_idx = random_split(range(len(base_ds)), [train_len, val_len], generator=generator)
        train_ds = Subset(ImageFolder(data_dir, transform=get_transforms(img_size, is_train=True)), train_idx.indices)
        val_ds = Subset(ImageFolder(data_dir, transform=get_transforms(img_size, is_train=False)), val_idx.indices)
        train_targets = [base_ds.targets[i] for i in train_idx.indices]

    if weighted_sampling:
        counts = Counter(train_targets)
        sample_weights = [1.0 / counts[t] for t in train_targets]
        sampler = WeightedRandomSampler(sample_weights, num_samples=len(sample_weights), replacement=True)
        train_loader = DataLoader(train_ds, batch_size=batch_size, sampler=sampler, num_workers=num_workers)
    else:
        train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True, num_workers=num_workers)

    val_loader = DataLoader(val_ds, batch_size=batch_size, shuffle=False, num_workers=num_workers)
    return train_loader, val_loader, class_names


def evaluate_epoch(model: nn.Module, loader: DataLoader, criterion: nn.Module, device: torch.device) -> tuple[float, float]:
    """Run validation and return (avg_loss, accuracy)."""
    model.eval()
    total_loss = 0.0
    correct = 0
    total = 0

    with torch.no_grad():
        for images, labels in loader:
            images, labels = images.to(device), labels.to(device)
            outputs = model(images)
            loss = criterion(outputs, labels)
            total_loss += loss.item() * images.size(0)
            preds = outputs.argmax(dim=1)
            correct += (preds == labels).sum().item()
            total += images.size(0)

    return total_loss / max(total, 1), correct / max(total, 1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Train CropSage disease classification model.")
    parser.add_argument("--data-dir", type=Path, required=True, help="Path to ImageFolder dataset (or folder with train/ and val/).")
    parser.add_argument("--backbone", choices=SUPPORTED_BACKBONES, default="mobilenet_v3_large")
    parser.add_argument("--epochs", type=int, default=10)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--lr", type=float, default=3e-4)
    parser.add_argument("--val-split", type=float, default=0.2)
    parser.add_argument("--img-size", type=int, default=DEFAULT_IMG_SIZE)
    parser.add_argument("--num-workers", type=int, default=2)
    parser.add_argument("--resume", type=Path, default=None, help="Optional checkpoint path to fine-tune from (e.g. PlantVillage -> FieldPlant).")
    parser.add_argument("--weighted-sampling", action="store_true", help="Balance rare classes with inverse-frequency WeightedRandomSampler.")
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "ml" / "models" / "best_model.pt")
    args = parser.parse_args()

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Using device: {device}")

    train_loader, val_loader, class_names = create_dataloaders(
        args.data_dir, args.img_size, args.batch_size, args.val_split, args.num_workers, args.weighted_sampling
    )
    print(f"Found {len(class_names)} classes.")

    model = build_model(args.backbone, num_classes=len(class_names), pretrained=args.resume is None)
    if args.resume is not None:
        ckpt = torch.load(args.resume, map_location=device, weights_only=False)
        state = {k: v for k, v in ckpt["model_state_dict"].items() if not k.startswith("classifier.")}
        model.load_state_dict(state, strict=False)
        print(f"Loaded feature weights from {args.resume} for fine-tuning.")

    model.to(device)
    criterion = nn.CrossEntropyLoss()
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=args.epochs)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    best_acc = 0.0

    for epoch in range(1, args.epochs + 1):
        model.train()
        running_loss = 0.0
        total = 0

        for images, labels in train_loader:
            images, labels = images.to(device), labels.to(device)
            optimizer.zero_grad()
            outputs = model(images)
            loss = criterion(outputs, labels)
            loss.backward()
            optimizer.step()

            running_loss += loss.item() * images.size(0)
            total += images.size(0)

        scheduler.step()
        train_loss = running_loss / max(total, 1)
        val_loss, val_acc = evaluate_epoch(model, val_loader, criterion, device)
        print(f"Epoch {epoch:02d}/{args.epochs:02d} | train_loss={train_loss:.4f} | val_loss={val_loss:.4f} | val_acc={val_acc:.4f}")

        if val_acc >= best_acc:
            best_acc = val_acc
            torch.save(
                {
                    "backbone": args.backbone,
                    "class_names": class_names,
                    "img_size": args.img_size,
                    "val_acc": val_acc,
                    "model_state_dict": model.state_dict(),
                },
                args.output,
            )
            print(f"  -> Saved best model ({best_acc:.4f}) to {args.output}")


if __name__ == "__main__":
    main()
