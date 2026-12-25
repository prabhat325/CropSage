"""Merge multiple plant disease datasets into one canonical Crop___Disease ImageFolder."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}

# Maps PlantDoc / external dataset folder names to canonical PlantVillage-style labels.
DEFAULT_LABEL_MAP: dict[str, str] = {
    "Apple Scab Leaf": "Apple___Apple_scab",
    "Apple leaf": "Apple___healthy",
    "Apple rust leaf": "Apple___Cedar_apple_rust",
    "Bell_pepper leaf": "Pepper,_bell___healthy",
    "Bell_pepper leaf spot": "Pepper,_bell___Bacterial_spot",
    "Blueberry leaf": "Blueberry___healthy",
    "Cherry leaf": "Cherry_(including_sour)___healthy",
    "Corn Gray leaf spot": "Corn_(maize)___Cercospora_leaf_spot Gray_leaf_spot",
    "Corn leaf blight": "Corn_(maize)___Northern_Leaf_Blight",
    "Corn rust leaf": "Corn_(maize)___Common_rust_",
    "Peach leaf": "Peach___healthy",
    "Potato leaf early blight": "Potato___Early_blight",
    "Potato leaf late blight": "Potato___Late_blight",
    "Raspberry leaf": "Raspberry___healthy",
    "Soyabean leaf": "Soybean___healthy",
    "Squash Powdery mildew leaf": "Squash___Powdery_mildew",
    "Strawberry leaf": "Strawberry___healthy",
    "Tomato Early blight leaf": "Tomato___Early_blight",
    "Tomato Septoria leaf spot": "Tomato___Septoria_leaf_spot",
    "Tomato leaf": "Tomato___healthy",
    "Tomato leaf bacterial spot": "Tomato___Bacterial_spot",
    "Tomato leaf late blight": "Tomato___Late_blight",
    "Tomato leaf mosaic virus": "Tomato___Tomato_mosaic_virus",
    "Tomato leaf yellow virus": "Tomato___Tomato_Yellow_Leaf_Curl_Virus",
    "Tomato mold leaf": "Tomato___Leaf_Mold",
    "Tomato two spotted spider mites leaf": "Tomato___Spider_mites Two-spotted_spider_mite",
    "Tomato_two_spotted_spider_mites_leaf": "Tomato___Spider_mites Two-spotted_spider_mite",
    "grape leaf": "Grape___healthy",
    "grape leaf black rot": "Grape___Black_rot",
    # Indian staple crops (Wheat, Rice, Cotton, Sugarcane)
    "Wheat Brown rust": "Wheat___Brown_rust",
    "Wheat Yellow rust": "Wheat___Yellow_rust",
    "Wheat Loose Smut": "Wheat___Loose_smut",
    "Wheat Healthy": "Wheat___healthy",
    "Rice Bacterialblight": "Rice___Bacterial_blight",
    "Rice Blast": "Rice___Blast",
    "Rice Brownspot": "Rice___Brown_spot",
    "Rice Tungro": "Rice___Tungro",
    "Rice Healthy": "Rice___healthy",
    "Cotton Bacterial blight": "Cotton___Bacterial_blight",
    "Cotton Curl virus": "Cotton___Curl_virus",
    "Cotton Fussarium wilt": "Cotton___Fusarium_wilt",
    "Cotton Healthy": "Cotton___healthy",
    "Sugarcane RedRot": "Sugarcane___Red_rot",
    "Sugarcane Rust": "Sugarcane___Rust",
    "Sugarcane Healthy": "Sugarcane___healthy",
}


def resolve_canonical_label(raw_label: str, label_map: dict[str, str] | None = None) -> str:
    """Return the canonical 'Crop___Disease' label for a class folder name."""
    mapping = label_map if label_map is not None else DEFAULT_LABEL_MAP
    if raw_label in mapping:
        return mapping[raw_label]
    if "___" in raw_label:
        return raw_label
    return raw_label.replace(" ", "_")


def merge_datasets(
    source_dirs: list[Path],
    output_dir: Path,
    label_map: dict[str, str] | None = None,
    source_weights: list[int] | None = None,
    overwrite: bool = False,
) -> dict[str, int]:
    """Copy images from multiple ImageFolder sources into one unified output_dir."""
    if output_dir.exists() and any(output_dir.iterdir()):
        if not overwrite:
            raise FileExistsError(f"Output directory is not empty: {output_dir}. Pass --overwrite to replace.")
        shutil.rmtree(output_dir)

    weights = source_weights if source_weights is not None else [1] * len(source_dirs)
    if len(weights) != len(source_dirs):
        raise ValueError("source_weights length must match source_dirs length.")

    counts: dict[str, int] = {}
    for src_idx, (src_root, repeat) in enumerate(zip(source_dirs, weights)):
        if not src_root.is_dir():
            raise FileNotFoundError(f"Source directory not found: {src_root}")
        if repeat < 1:
            raise ValueError(f"Source weight must be >= 1, got {repeat}")

        for class_dir in sorted(p for p in src_root.iterdir() if p.is_dir()):
            canonical = resolve_canonical_label(class_dir.name, label_map=label_map)
            dest_dir = output_dir / canonical
            dest_dir.mkdir(parents=True, exist_ok=True)

            for img_idx, img_path in enumerate(sorted(class_dir.iterdir())):
                if img_path.is_file() and img_path.suffix.lower() in IMAGE_EXTENSIONS:
                    for rep in range(repeat):
                        suffix = f"_r{rep}" if repeat > 1 else ""
                        dest_name = f"src{src_idx}_{img_idx}{suffix}_{img_path.name}"
                        shutil.copy2(img_path, dest_dir / dest_name)
                        counts[canonical] = counts.get(canonical, 0) + 1

    if not counts:
        raise ValueError("No images were merged from the provided source directories.")
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Merge multiple crop disease datasets into one canonical ImageFolder.")
    parser.add_argument("--sources", type=Path, nargs="+", required=True, help="List of ImageFolder directories to merge.")
    parser.add_argument("--weights", type=int, nargs="*", default=None, help="Optional integer repeat weight per source (e.g. --weights 1 5 to oversample field data).")
    parser.add_argument("--output-dir", type=Path, required=True, help="Destination unified ImageFolder directory.")
    parser.add_argument("--overwrite", action="store_true", help="Replace output-dir if it already exists.")
    args = parser.parse_args()

    counts = merge_datasets(
        args.sources,
        args.output_dir,
        source_weights=args.weights,
        overwrite=args.overwrite,
    )
    print(f"Merged {sum(counts.values())} images across {len(counts)} canonical classes into {args.output_dir}.")


if __name__ == "__main__":
    main()
