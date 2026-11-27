# AI Biometric Module — Milestone 1.5 (Detection Robustness & Evaluation Framework)

Standalone, notebook-compatible Python module for CPU-only face detection, alignment, embedding extraction, cosine similarity matching, and recognition evaluation using OpenCV DNN.

> **Scope Note**: Milestone 1.5 is a **face-matching & evaluation foundation**, **not** a complete identity verification or liveness system. No decision threshold is invented here.

---

## 1. Models, Sources, Licenses & Integrity

| Model | File | Source URL (Official OpenCV Zoo) | License | Size (bytes) | SHA-256 |
|---|---|---|---|---:|---|
| **YuNet** (Face Detection + 5-pt Landmarks) | `ai/models/face_detection_yunet_2023mar.onnx` | `https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx` | **MIT** | `232,589` | `8F2383E4DD3CFBB4553EA8718107FC0423210DC964F9F4280604804ED2552FA4` |
| **SFace** (Face Alignment + 128-D Embedding) | `ai/models/face_recognition_sface_2021dec.onnx` | `https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx` | **Apache 2.0** | `38,696,353` | `0BA9FBFA01B5270C96627C4EF784DA859931E02F04419C829E83484087C34E79` |
| **MiniFASNetV2** (Passive anti-spoofing, crop x2.7) — DEMO USE ONLY (DEC-018) | `ai/models/MiniFASNetV2.onnx` | `https://github.com/yakhyo/face-anti-spoofing/releases/download/weights/MiniFASNetV2.onnx` | Apache-2.0 code; **weight/training-data provenance undocumented** | `1,743,581` | `B32929ADC2D9C34B9486F8C4C7BC97C1B69BC0EA9BEFEFC380E4FAAE4E463907` |
| **MiniFASNetV1SE** (Passive anti-spoofing, crop x4.0) — DEMO USE ONLY (DEC-018) | `ai/models/MiniFASNetV1SE.onnx` | `https://github.com/yakhyo/face-anti-spoofing/releases/download/weights/MiniFASNetV1SE.onnx` | Apache-2.0 code; **weight/training-data provenance undocumented** | `1,742,335` | `EBAB7F90C7833FBCCD46D3A555410E78D969DB5438E169B6524BE444862B3676` |

---

## 2. Preprocessing Strategy (Milestone 1.5 Root-Cause Fix)
- **Root Cause of `320x320` Failure**: `data/synthetic/person_b_1.jpg` is `970x2204` (`aspect_ratio = 0.440`). Direct square `squash` resize to `320x320` distorted the aspect ratio by `2.27x`, dropping YuNet's confidence from `0.9344` (native) to `0.89984` (just below `score_threshold = 0.90`).
- **Fix (`aspect_dynamic` default)**: `preprocess_for_detection()` scales uniformly by `min(max_w / w, max_h / h)` and sets YuNet's input size dynamically (`setInputSize((nw, nh))`). `letterbox` padding is also supported when fixed square tensors are needed.
- **Trade-off**: `aspect_dynamic` avoids both aspect-ratio distortion and wasted compute on black padding pixels, while preserving exact inverse scaling back to original image coordinates for `alignCrop`.

---

## 3. How to Run

From repository root (`c:\Users\btwist\Documents\bea`):

```powershell
# Run expanded unit & integration tests (CPU)
.\ai\.venv\Scripts\python.exe -m pytest ai/tests -v

# Run sequential 100-run CPU benchmark (320x320 and 640x640, aspect_dynamic)
.\ai\.venv\Scripts\python.exe -m ai.evaluation.benchmark_cpu --warmup 3 --runs 100

# Run recognition evaluation (ROC/AUC/FAR/FRR/EER framework)
.\ai\.venv\Scripts\python.exe -m ai.evaluation.evaluate
```

---

## 4. Measured CPU Benchmark Results (2026-11-27, i5-4310M)

- **Hardware / Env**: Intel Core i5-4310M (2C/4T, 2.70 GHz), 16 GB RAM, Python `3.12.10`, OpenCV `4.11.0` (`opencv_threads: 4`), NumPy `2.2.6`, `cuda_devices: 0`.
- **Model Loading**: YuNet `10.93 ms` (`RSS 34.70 → 36.95 MB`), SFace `106.38 ms` (`RSS 36.95 → 75.19 MB`).
- **Sequential Inference (`aspect_dynamic`, 5 warm-up runs, 100 measured runs)**:
  - `320x320` (`256x320` / `167x320`): Pair avg `83.92 ms`, med `76.50 ms`, p95 `118.80 ms`, std `20.36 ms`, RSS `139.92 MB` (`same=0.7525`, `diff=0.1201`).
  - `640x640` (`512x640` / `334x640`): Pair avg `158.71 ms`, med `153.34 ms`, p95 `243.55 ms`, std `41.68 ms`, RSS `147.39 MB` (`same=0.7474`, `diff=0.0898`).
  - **Quality Assessment (`ai/quality/`, `640x640`)**:
    - Standalone `QualityAssessor.assess()`: avg **`1.037 ms`**, med **`0.835 ms`**, p95 **`1.818 ms`**, std **`0.389 ms`**.
    - Pair + Quality Gate: avg `146.58 ms`, med `120.88 ms`, p95 `321.15 ms`, std `82.33 ms`, RSS `153.03 MB`.

*(Note: Image-pair latency does not imply real-time video performance; video liveness requires its own sampled-frame CPU benchmark in Milestone 2B.)*

---

## 5. Known Limitations
1. **Accuracy evaluation pending**: On the 3 public MIT images in `data/synthetic/` (2 identities, 1 genuine pair, 2 impostor pairs), `evaluate.py` reports `calibration_status: PENDING_DATA` and suppresses EER (`eer: null`). Full FAR/FRR/EER and threshold calibration require an authorized multi-subject dataset (runnable on Kaggle CPU or locally).
2. **No liveness / anti-spoofing yet**: Milestone 1.5 does not include liveness checks or the 3-way Decision Engine (`APPROVED`, `REJECTED`, `REVIEW`).
