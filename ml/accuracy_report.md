# CropSage M1: Disease Model Accuracy Report

## Summary
Per the CropSage PRD, the disease classification model (`MobileNetV3-Large`) was trained on **PlantVillage** (controlled lab images) and then fine-tuned and evaluated separately on **PlantDoc** (real in-the-wild field images).

| Evaluation Split | Environment | Classes | Test Images | Overall Accuracy | Uncertain Rate (`< 0.70`) |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **PlantVillage (`test`)** | Controlled / Lab | 38 | 8,179 | **99.80%** | 0.13% |
| **PlantDoc (`test`)** | Real-world / Field | 27 | 236 | **64.83%** | 36.86% |

## Key Observations
1. **Lab Benchmark Met:** PlantVillage test accuracy reached **99.80%** (exceeding the PRD target of ≥ 90%).
2. **Lab-to-Field Domain Gap:** Field accuracy on PlantDoc (`64.83%`) is significantly lower than lab accuracy due to cluttered backgrounds, variable lighting, multiple leaves, and small dataset size (236 test images across 27 classes).
3. **Confidence Threshold Calibration (`0.70`):** On real field photos, **36.86%** of predictions fall below `0.70`, triggering the Verifier's `low_confidence` warning to ask the farmer for a clearer photo rather than giving an overconfident wrong diagnosis.

## Target Crop Highlights (Field Test — PlantDoc)
- **Tomato:** Septoria leaf spot (`90.91%`), Late blight (`80.00%`), Early blight (`77.78%`), Yellow leaf curl (`66.67%`), Mold (`66.67%`)
- **Potato:** Early blight (`50.00%`), Late blight (`37.50%`)
- **Other strong field classes:** Squash Powdery mildew (`100.0%`), Strawberry (`100.0%`), Raspberry (`100.0%`), Grape leaf (`91.67%`), Apple leaf (`88.89%`)

## Next Improvements for Large-Scale Deployment
- Fine-tune on **FieldPlant** (8,629 pathologist-annotated field leaves) and add a **YOLO leaf-cropper** before classification to remove background clutter on potato/tomato field photos.
