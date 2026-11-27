# Model & Environment Selection (`docs/MODEL_SELECTION.md`)

**Date**: 2026-11-26  
**Status**: Evidence-based investigation (Task 01 — no large model weights downloaded yet).

---

## 1. Python Environment Investigation

### Observed Local Environment
- Command executed: `py -0p` and `where.exe python`
- Installed interpreters:
  - **Python 3.14.4** (`C:\Users\btwist\AppData\Local\Python\pythoncore-3.14-64\python.exe`, `C:\Python314\python.exe`)
  - Inkscape bundled Python (`F:\Inkscape\bin\python.exe` — not for project use)
- **Python 3.11 / 3.12**: **Not currently installed** on this machine.
- **`uv`**: Not installed; `winget v1.29.380` is available.

### Package Compatibility Findings (Windows x64)
- **Python 3.14.4**: Too new for the CV/ML ecosystem.
  - `mediapipe`: Official PyPI `win_amd64` binary wheels **do not support Python 3.14** (C++/Bazel build fails without wheels).
  - `opencv-python`: Official Windows binary wheels for Python 3.14 have missing/mismatched tags on several releases, risking fallback to source compilation.
  - `onnxruntime`: Newer releases (`1.32+`) publish `cp314` wheels, but pairing with OpenCV/MediaPipe/PyTorch on 3.14 is fragile.
- **Python 3.12 (Recommended)** or **Python 3.11**:
  - Mature, official `win_amd64` prebuilt wheels on PyPI for `numpy`, `opencv-python`, `onnxruntime`, `mediapipe`, `fastapi`, `pytest`, and (if needed) `torch` / `facenet-pytorch`.

### Environment Recommendation
Use **Python 3.12** for `ai/.venv` (and `backend/.venv`). Do **not** silently use Python 3.14 for `ai/.venv`.

---

## 2. Candidate Evaluation Criteria (PDF Section 13)
Every candidate is evaluated on:
1. Official repo / documentation
2. License & commercial-use implications
3. Python & Windows compatibility
4. ONNX / TFLite availability
5. Model size & compute requirements (when verified)
6. Integration complexity
7. Known limitations

> **Important License Finding**: For any toolkit, **code license** and **pretrained model weight license** must be checked separately. In particular, InsightFace's code is MIT, **but its official pretrained weights (`buffalo_l`, `antelopev2`) are Non-Commercial Research Only**.

---

## 3. Face Detection & Landmark Alignment Candidates

| Candidate | Official Source | Code / Weight License | Python & Win Compat | ONNX / TFLite | Verified Size & Benchmarks | Integration & Limitations |
|---|---|---|---|---|---|---|
| **OpenCV Zoo YuNet** (`face_detection_yunet_2023mar.onnx`) | OpenCV Zoo / Hugging Face | **MIT** (Code & Weights — commercial-friendly) | Python 3.11/3.12 (`opencv-python` `cv2.FaceDetectorYN` or `onnxruntime`) | **ONNX** | **~228–232 KB** (~75K–83K params). WIDER Face Val: Easy ~0.884, Med ~0.865, Hard ~0.750 | Very low complexity (built into OpenCV DNN). Outputs bbox + 5 landmarks (sufficient for 2D affine alignment). Less accurate on extreme side profiles than heavier detectors. |
| **MediaPipe Face Detector / Landmarker** | Google MediaPipe Tasks | **Apache 2.0** | Python **≤3.12** (`mediapipe` wheel; **no Python 3.14 wheel**) | **TFLite** (`.task` bundle) | Lightweight mobile-first models (exact `.task` MB varies by bundle, ~1–4 MB — *unverified exact byte size until downloaded*) | Low-medium complexity. 468-point 3D landmarks enable **head-pose estimation** (pitch/yaw/roll) for guided video temporal checks. |
| **InsightFace SCRFD** (`det_10g` / `buffalo_l`) | `deepinsight/insightface` | Code: **MIT**; **Weights: Non-Commercial Research Only** | Python 3.11/3.12 (`onnxruntime`, `insightface` often needs C++ build tools on Win unless using `onnxruntime` directly) | **ONNX** | High accuracy on WIDER Face; `buffalo_l` bundle is ~280–320 MB (*approx.*) | **License blocker for commercial banking use** without paid license. Good accuracy, but unnecessary if YuNet + SFace meets our benchmark. |

---

## 4. Face Embedding / Recognition Candidates

| Candidate | Official Source | Code / Weight License | Python & Win Compat | ONNX / TFLite | Verified Size & Benchmarks | Integration & Limitations |
|---|---|---|---|---|---|---|
| **OpenCV Zoo SFace** (`face_recognition_sface_2021dec.onnx`) | OpenCV Zoo (`opencv_zoo`) | **Apache 2.0** (Code & Weights — commercial-friendly) | Python 3.11/3.12 (`cv2.FaceRecognizerSF` or `onnxruntime`) | **ONNX** | **~38.7 MB** (FP32). **LFW accuracy: ~99.40%** (quantized ~99.32%) | Very low complexity. `cv2.FaceRecognizerSF.alignCrop()` directly consumes YuNet 5-point landmarks and outputs 128-D embeddings + cosine similarity. Needs evaluation on our ID-photo-to-live-video domain gap. |
| **InsightFace ArcFace** (`w600k_r50.onnx` / `buffalo_l`) | `deepinsight/insightface` | Code: **MIT**; **Weights: Non-Commercial Research Only** | Python 3.11/3.12 (`onnxruntime`) | **ONNX** | ~166 MB (ResNet50 ONNX, *approx.*). Very strong cross-domain/ID-vs-selfie accuracy | **Non-commercial weight license** restricts production/BEA commercial use without a commercial license from InsightFace. |
| **FaceNet-PyTorch** (`InceptionResnetV1`) | `timesler/facenet-pytorch` | Code: **MIT**; Weights: ported from Sandberg (`vggface2` ~107 MB / `casia-webface` ~111 MB; dataset terms apply) | Python 3.11/3.12 (requires `torch` + `torchvision` unless exported to ONNX) | Exportable to **ONNX** (~105–115 MB) | **107–111 MB**, 512-D embedding, `160x160` input | Heavy dependency footprint if keeping PyTorch at runtime; older architecture compared to ArcFace/SFace. |

---

## 5. Passive Face Anti-Spoofing (Liveness) Candidates

| Candidate | Official Source | Code / Weight License | Python & Win Compat | ONNX / TFLite | Verified Size & Benchmarks | Integration & Limitations |
|---|---|---|---|---|---|---|
| **Silent-Face-Anti-Spoofing (`MiniFASNetV2` / `MiniFASNetV1SE`)** | `minivision-ai/Silent-Face-Anti-Spoofing` (ONNX exports: `yakhyo/face-anti-spoofing`) | **Apache 2.0** (code); **Weight/dataset provenance undocumented** (mixed public/proprietary) | Python 3.12 (`onnxruntime-1.32.0` CPU or OpenCV DNN) | **ONNX** (~1.7–1.8 MB) | ~0.41–0.435M params; `80x80` BGR crop (`2.7x`/`4.0x` bbox) | **HOLD — LEGAL UNCERTAINTY** until legal review of training-data provenance (see `docs/LIVENESS_RESEARCH.md`). |
| **Intel OMZ `anti-spoof-mn3`** | `openvinotoolkit/open_model_zoo` | **MIT** (Intel weights); trained on **CelebA-Spoof (Non-Commercial)** | Python 3.12 (`onnxruntime` CPU) | **ONNX** | 3.02M params, 0.15 GFLOPs, `128x128` RGB (3.81% ACER on CelebA-Spoof) | **HOLD — LEGAL UNCERTAINTY** due to CelebA-Spoof non-commercial training-data terms. |
| **Basic Temporal / Head-Pose Checks** (via MediaPipe Face Landmarker) | MediaPipe Tasks | **Apache 2.0** | Python **≤3.12** | **TFLite** | Lightweight | Checks natural frame-to-frame motion / head-pose variation across the 3–5s guided video. **Limitation**: Can be fooled by video replay if used alone; serves as a complement to passive anti-spoofing, not a standalone defense. |

---

## 6. Recommended Initial Stack (For Milestone 1)

1. **Python Interpreter**: **Python 3.12** (Windows x64) in `ai/.venv`.
2. **Core Runtime Dependencies**: `numpy`, `opencv-python`, `onnxruntime`, `pytest` (lightweight, commercial-friendly, no PyTorch/TensorFlow required for inference).
3. **Recommended Initial Models (Commercial-Friendly, ONNX-Native, Lightweight)**:
   - **Face Detection & 5-pt Landmarks**: **OpenCV Zoo YuNet** (`MIT`, ~230 KB ONNX)
   - **Face Alignment & Embeddings**: **OpenCV Zoo SFace** (`Apache 2.0`, ~38.7 MB ONNX, ~99.40% LFW)
   - **Passive Liveness (Phase 2b)**: **MiniFASNetV2 / MiniFASNetV1SE ONNX** (`Apache 2.0`)
   - **Optional Temporal / Head-Pose Complement (Phase 2b)**: **MediaPipe Face Landmarker** (`Apache 2.0`, Python 3.12)
4. **Why This Stack**:
   - **100% commercial-friendly licenses** (MIT / Apache 2.0 / BSD) — avoids InsightFace's non-commercial weight restriction.
   - **Unified ONNX/OpenCV runtime** — fast CPU inference, tiny footprint (~40 MB total), easy to test and deploy in Docker or FastAPI, and portable to mobile ONNX Runtime if needed later.
   - **Honest baseline**: Gives us a real, measurable, explainable pipeline immediately; if SFace's ID-to-selfie accuracy proves insufficient during Phase 6 evaluation, the modular `ai/recognition/` interface lets us swap in another model with documented justification.
