"""Prepare stratified train/val/test ImageFolder splits for CropSage."""

from __future__ import annotations

import argparse
import random
import shutil
from pathlib import Path

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def collect_class_images(
    source_dir: Path,
    crops: list[str] | None = None,
) -> dict[str, list[Path]]:
    """Collect image paths grouped by class folder, optionally filtered by crop prefix."""
    if not source_dir.is_dir():
        raise FileNotFoundError(f"Source dataset directory not found: {source_dir}")

    crop_filters = {c.lower() for c in crops} if crops else None
    class_images: dict[str, list[Path]] = {}

    for class_dir in sorted(p for p in source_dir.iterdir() if p.is_dir()):
        class_name = class_dir.name
        if crop_filters is not None:
            crop_prefix = class_name.split("___", 1)[0].lower()
            if not any(crop_prefix.startswith(c) for c in crop_filters):
                continue

        images = sorted(
            p for p in class_dir.iterdir()
            if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
        )
        if images:
            class_images[class_name] = images

    if not class_images:
        raise ValueError(f"No matching image classes found in {source_dir}")
    return class_images


def split_dataset(
    source_dir: Path,
    output_dir: Path,
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
    test_ratio: float = 0.15,
    crops: list[str] | None = None,
    seed: int = 42,
    overwrite: bool = False,
) -> dict[str, dict[str, int]]:
    """Create stratified train/val/test splits under output_dir and return per-class counts."""
    if abs((train_ratio + val_ratio + test_ratio) - 1.0) > 1e-6:
        raise ValueError("train_ratio + val_ratio + test_ratio must equal 1.0")

    if output_dir.exists() and any(output_dir.iterdir()):
        if not overwrite:
            raise FileExistsError(f"Output directory is not empty: {output_dir}. Pass --overwrite to replace.")
        shutil.rmtree(output_dir)

    class_images = collect_class_images(source_dir, crops=crops)
    rng = random.Random(seed)
    summary: dict[str, dict[str, int]] = {}

    for class_name, images in class_images.items():
        shuffled = list(images)
        rng.shuffle(shuffled)
        n = len(shuffled)
        n_train = int(n * train_ratio)
        n_val = int(n * val_ratio)

        splits = {
            "train": shuffled[:n_train],
            "val": shuffled[n_train : n_train + n_val],
            "test": shuffled[n_train + n_val :],
        }

        summary[class_name] = {}
        for split_name, split_files in splits.items():
            summary[class_name][split_name] = len(split_files)
            if not split_files:
                continue
            dest_dir = output_dir / split_name / class_name
            dest_dir.mkdir(parents=True, exist_ok=True)
            for src_file in split_files:
                shutil.copy2(src_file, dest_dir / src_file.name)

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Create stratified train/val/test splits for CropSage.")
    parser.add_argument("--source-dir", type=Path, required=True, help="Raw ImageFolder dataset directory.")
    parser.add_argument("--output-dir", type=Path, required=True, help="Destination directory for train/val/test.")
    parser.add_argument("--crops", nargs="*", default=None, help="Optional crop prefixes to keep (e.g., Tomato Potato).")
    parser.add_argument("--train-ratio", type=float, default=0.70)
    parser.add_argument("--val-ratio", type=float, default=0.15)
    parser.add_argument("--test-ratio", type=float, default=0.15)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--overwrite", action="store_true", help="Replace output-dir if it already exists.")
    args = parser.parse_args()

    summary = split_dataset(
        source_dir=args.source_dir,
        output_dir=args.output_dir,
        train_ratio=args.train_ratio,
        val_ratio=args.val_ratio,
        test_ratio=args.test_ratio,
        crops=args.crops,
        seed=args.seed,
        overwrite=args.overwrite,
    )

    print(f"Prepared {len(summary)} classes in {args.output_dir}:")
    for cls, counts in summary.items():
        print(f"  {cls}: train={counts['train']}, val={counts['val']}, test={counts['test']}")


if __name__ == "__main__":
    main()
