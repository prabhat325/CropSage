# CropSage M1: Disease Model Accuracy Report

## Summary
Per the CropSage PRD, we evaluated both a **PlantVillage-only** baseline (`MobileNetV3-Large`), a **PlantDoc-only** field fine-tune, and a **Unified Lab + Field** model (`EfficientNet-B0` trained on merged PlantVillage + PlantDoc).

| Model & Split | Environment | Classes | Test Images | Overall Accuracy | Uncertain Rate (`< 0.70`) |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **Baseline (`MobileNetV3-Large`) — PlantVillage `test`** | Controlled / Lab | 38 | 8,179 | **99.80%** | 0.13% |
| **Field Fine-Tune (`MobileNetV3-Large`) — PlantDoc `test`** | Real-world / Field | 27 | 236 | **64.83%** | 36.86% |
| **Unified (`EfficientNet-B0`) — Unified `test`** | Combined Lab + Field | 38 | 8,535 | **98.43%** | 0.87% |
| **Unified (`EfficientNet-B0`) — PlantDoc `test`** | Real-world / Field | 27 | 236 | **61.86%** | 18.22% |

## Key Observations
1. **Lab & Unified Benchmark Met:** Both the baseline (`99.80%`) and the unified 38-class model (`98.43%`) exceed the PRD target of ≥ 90%.
2. **Unified 38-Class Coverage:** The unified model preserves all 38 canonical `Crop___Disease` classes while incorporating real-world PlantDoc field images in training, cutting the field `uncertain_rate` nearly in half (`36.86%` → `18.22%`).
3. **Lab-to-Field Domain Gap:** Real-world field accuracy (`61.86%`–`64.83%`) remains lower than lab accuracy due to cluttered backgrounds, variable lighting, and small field training sample counts (only ~2,300 PlantDoc training images vs. ~38,000 PlantVillage images).

## Next Improvements for Large-Scale Deployment
- Add **FieldPlant** (8,629 pathologist-annotated field leaves) and oversample field images during unified training so field samples aren't outweighed 15:1 by lab images.
- Add a **YOLO leaf-cropper** before classification to remove background clutter on field photos.
