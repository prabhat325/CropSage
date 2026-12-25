# CropSage M1: Disease Model Accuracy Report

## Summary
Per the CropSage PRD, we evaluated our progression across five stages, scaling up to a **19-crop / 87-class** production model (`EfficientNet-B0` with FP16 AMP and `WeightedRandomSampler`, trained on Kaggle):

| Model & Split | Environment | Classes | Test Images | Overall Accuracy | Uncertain Rate (`< 0.70`) |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **Baseline (`MobileNetV3-Large`) — PlantVillage `test`** | Controlled / Lab | 38 | 8,179 | **99.80%** | 0.13% |
| **Field Fine-Tune (`MobileNetV3-Large`) — PlantDoc `test`** | Real-world / Field | 27 | 236 | **64.83%** | 36.86% |
| **Unified (`EfficientNet-B0`, unweighted) — Unified `test`** | Combined Lab + Field | 38 | 8,535 | **98.43%** | 0.87% |
| **Unified (`EfficientNet-B0`, unweighted) — PlantDoc `test`** | Real-world / Field | 27 | 236 | **61.86%** | 18.22% |
| **Unified (`EfficientNet-B0`, 5× Field + Balanced) — Unified `test`** | Combined Lab + Field | 38 | 9,940 | **99.46%** | 0.28% |
| **Unified (`EfficientNet-B0`, 5× Field + Balanced) — PlantDoc `test`** | Real-world / Field | 27 | 236 | **66.53%** | 13.56% |
| **19-Crop Master (`EfficientNet-B0`, AMP + Balanced) — Master `test`** | Multi-Crop (19 Crops) | 87 | 14,454 | **97.14%** | 2.76% |

## 19-Crop Master Model Highlights (`master19_report.json`)
- **Guava:** Anthracnose (`100.0%`), Fruit fly (`100.0%`), Healthy (`100.0%`)
- **Wheat:** Yellow rust (`98.53%`), Fusarium head blight (`96.92%`), Septoria (`94.44%`), Healthy (`93.33%`), Blast (`89.83%`), Brown rust (`88.62%`)
- **Rice:** Healthy (`96.08%`), Diseased (`82.69%`)
- **Cotton:** Healthy (`100.0%`), Target spot (`97.90%`), Powdery mildew (`97.65%`), Army worm (`97.42%`), Aphids (`94.74%`), Bacterial blight (`93.99%`)
- **Sugarcane:** Bacterial blight (`100.0%`), Rust (`96.47%`), Red rot (`91.35%`), Mosaic (`90.57%`)
- **Tomato & Potato:** Potato early blight (`100.0%`), Potato late blight (`98.70%`), Tomato early blight (`99.17%`), Tomato late blight (`97.84%`), Tomato Septoria (`100.0%`), Tomato Yellow Leaf Curl (`99.59%`)
- **Additional Crops Covered:** Apple, Bean, Bell Pepper, Cherry, Corn, Cucumber, Grape, Groundnut, Lemon, Peach, Pumpkin, Strawberry.

## Key Observations
1. **Large-Scale Multi-Crop Coverage:** Scaled from 38 classes (14 crops) to **87 classes (19 crops)** at **97.14%** accuracy across **14,454** held-out test images, exceeding the ≥ 90% PRD target.
2. **Fast Local Inference:** Exported to a 16.5 MB self-contained ONNX model (`best_model.onnx`) with 4-view batched TTA, achieving **2.099s** cold-start `stdio` MCP latency on Windows CPU.
