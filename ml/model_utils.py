"""Shared model, transform, and label helpers for CropSage disease classification."""

from __future__ import annotations

from pathlib import Path
import torch
import torch.nn as nn
from torchvision import models, transforms

DEFAULT_IMG_SIZE = 224
SUPPORTED_BACKBONES = ("mobilenet_v3_large", "efficientnet_b0")


def build_model(backbone: str, num_classes: int, pretrained: bool = True) -> nn.Module:
    """Create a classification model with a replaced final classifier head."""
    if backbone == "mobilenet_v3_large":
        weights = models.MobileNet_V3_Large_Weights.DEFAULT if pretrained else None
        model = models.mobilenet_v3_large(weights=weights)
        in_features = model.classifier[-1].in_features
        model.classifier[-1] = nn.Linear(in_features, num_classes)
        return model

    if backbone == "efficientnet_b0":
        weights = models.EfficientNet_B0_Weights.DEFAULT if pretrained else None
        model = models.efficientnet_b0(weights=weights)
        in_features = model.classifier[-1].in_features
        model.classifier[-1] = nn.Linear(in_features, num_classes)
        return model

    raise ValueError(f"Unsupported backbone '{backbone}'. Choose from {SUPPORTED_BACKBONES}.")


def get_transforms(img_size: int = DEFAULT_IMG_SIZE, is_train: bool = False) -> transforms.Compose:
    """Return image preprocessing transforms; training includes field-robust augmentations."""
    normalize = transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225],
    )
    if is_train:
        return transforms.Compose([
            transforms.RandomResizedCrop(img_size, scale=(0.7, 1.0)),
            transforms.RandomHorizontalFlip(),
            transforms.RandomVerticalFlip(p=0.2),
            transforms.ColorJitter(brightness=0.3, contrast=0.3, saturation=0.3, hue=0.05),
            transforms.RandomRotation(20),
            transforms.ToTensor(),
            normalize,
        ])
    return transforms.Compose([
        transforms.Resize(int(img_size * 1.14)),
        transforms.CenterCrop(img_size),
        transforms.ToTensor(),
        normalize,
    ])


def parse_class_label(raw_label: str) -> tuple[str, str]:
    """Parse 'Crop___Disease_name' into ('Crop', 'Disease name')."""
    if "___" in raw_label:
        crop, disease = raw_label.split("___", 1)
    else:
        crop, disease = "Unknown", raw_label
    return crop.replace("_", " ").strip(), disease.replace("_", " ").strip()


def load_checkpoint(checkpoint_path: str | Path, device: torch.device) -> tuple[nn.Module, list[str], int]:
    """Load a saved CropSage checkpoint and return (model, class_names, img_size)."""
    ckpt = torch.load(checkpoint_path, map_location=device, weights_only=False)
    class_names: list[str] = ckpt["class_names"]
    backbone: str = ckpt["backbone"]
    img_size: int = ckpt.get("img_size", DEFAULT_IMG_SIZE)

    model = build_model(backbone=backbone, num_classes=len(class_names), pretrained=False)
    model.load_state_dict(ckpt["model_state_dict"])
    model.to(device)
    model.eval()
    return model, class_names, img_size
