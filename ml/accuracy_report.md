# CropSage M1: Disease Model Accuracy Report

## Summary
Per the CropSage PRD, we evaluated our progression across four stages:
1. **PlantVillage-only** baseline (`MobileNetV3-Large`)
2. **PlantDoc-only** field fine-tune (`MobileNetV3-Large`)
3. **Unified Lab + Field** (`EfficientNet-B0`, unweighted)
4. **Unified Lab + Field (5× Field Oversampling + `WeightedRandomSampler`)** (`EfficientNet-B0`, trained on Kaggle)

| Model & Split | Environment | Classes | Test Images | Overall Accuracy | Uncertain Rate (`< 0.70`) |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **Baseline (`MobileNetV3-Large`) — PlantVillage `test`** | Controlled / Lab | 38 | 8,179 | **99.80%** | 0.13% |
| **Field Fine-Tune (`MobileNetV3-Large`) — PlantDoc `test`** | Real-world / Field | 27 | 236 | **64.83%** | 36.86% |
| **Unified (`EfficientNet-B0`, unweighted) — Unified `test`** | Combined Lab + Field | 38 | 8,535 | **98.43%** | 0.87% |
| **Unified (`EfficientNet-B0`, unweighted) — PlantDoc `test`** | Real-world / Field | 27 | 236 | **61.86%** | 18.22% |
| **Unified (`EfficientNet-B0`, 5× Field + Balanced) — Unified `test`** | Combined Lab + Field | 38 | 9,940 | **99.46%** | 0.28% |
| **Unified (`EfficientNet-B0`, 5× Field + Balanced) — PlantDoc `test`** | Real-world / Field | 27 | 236 | **66.53%** | 13.56% |

## Key Observations
1. **Best Unified & Field Performance:** Adding 5× field oversampling (`--weights 1 5`) and class-balanced sampling (`--weighted-sampling`) improved unified test accuracy from **98.43% → 99.46%** and boosted held-out real-world field accuracy from **61.86% → 66.53%** (beating even the PlantDoc-only model while preserving all 38 classes).
2. **Confidence Calibration:** Uncertain rate on real field photos dropped from **36.86% → 13.56%**, while still flagging genuinely ambiguous images below `0.70`.

## Next Improvements for Large-Scale Deployment
- Add **FieldPlant** (8,629 pathologist-annotated field leaves) and **Wheat / Rice** datasets using `ml/merge_datasets.py`.
- Add a **YOLO leaf-cropper** before classification to remove background clutter on field photos.
