# Technical Context

## Local Environment (Observed 2026-11-26 / 2026-11-27)
- **OS**: Windows (x64)
- **Local Hardware**: Intel Core i5-4310M (2 cores / 4 threads, 2.70 GHz), 16 GB RAM, **CPU-first** (no local CUDA / PyTorch GPU / dedicated GPU dependency).
- **CPU Execution Rules**: Sequential inference first (avoid excessive parallel workers), benchmark `320x320` and `640x640`, separate init time from warm-up avg/p95 latency, sample frames for video liveness, test small batches locally and use **Kaggle CPU** for larger evaluations. Do not assume real-time performance until measured.
- **Optional Experiment Compute**: Kaggle Jupyter Notebooks (CPU-first fallback for larger evaluations; GPU optional for heavy experiments only, never a runtime dependency of the final app).
- **Workspace**: `c:\Users\btwist\Documents\bea`
- **Git Branch**: `feature/backend-ai` (tracking `origin/feature/backend-ai`; Flutter app from `front` (Boukhari Abdallah Yasser) at repo root; integrated on `integrate/front-backend`)
- **Installed Python**: Global `3.14.4` plus isolated `ai/.venv` and `backend/.venv` on **Python `3.12.10`** (`pip check` clean on both).
- **Package Tools**: `winget v1.29.380` available; `uv` not installed.
- **Flutter**: `3.47.0` (`channel stable`), **Dart**: `3.13.0`

## Key Technical Decisions & Constraints
1. **Recommended AI Python Version**: **Python 3.12** (pending user approval before installation; do NOT use Python 3.14 for `ai/.venv`).
2. **CPU-First Lightweight Runtime**:
   - Use **OpenCV DNN CPU** (`cv2.FaceDetectorYN`, `cv2.FaceRecognizerSF`) for the initial YuNet + SFace prototype (`numpy`, `opencv-python`, `pytest`, `psutil` in `ai/requirements.txt`).
   - Do **not** install `onnxruntime-gpu`, CUDA, or PyTorch GPU. Add CPU-only `onnxruntime` later only when MiniFASNet passive liveness is integrated.
3. **Notebook Compatibility (`notebooks/` + `ai/`)**:
   - Reusable detection, recognition, matching, liveness, and evaluation functions live in `ai/` and must be importable from both CLI scripts and Kaggle notebooks.
   - `notebooks/` holds exploratory notebooks only—never core application logic.
4. **Recommended Initial AI Stack** (see `docs/MODEL_SELECTION.md`):
   - **Face Detection & Landmarks**: OpenCV Zoo YuNet (`MIT`, ~230 KB ONNX)
   - **Face Alignment & Embeddings**: OpenCV Zoo SFace (`Apache 2.0`, ~38.7 MB ONNX, ~99.40% LFW)
   - **Passive Anti-Spoofing**: MiniFASNetV2 / MiniFASNetV1SE ONNX (`Apache 2.0`, CPU benchmarked before any GPU recommendation)
   - **Optional Temporal/Head-Pose**: MediaPipe Face Landmarker (`Apache 2.0`, Python ≤3.12)
   - **InsightFace Note**: Code is MIT, but official weights are **Non-Commercial Research Only**—avoided.
- **KYC Capture & Decision Rules**:
   - Session flow: `POST /api/v1/kyc/sessions` → `.../documents` → `.../captures` → `.../biometric/verify` → `.../submit`.
   - Video temporal evidence (`ai/liveness/video_decoder.py`, `temporal_analyzer.py`) provides 2D face-presence and non-static geometry checks (`PASS`/`FAIL`/`INSUFFICIENT_EVIDENCE`/`NOT_MEASURABLE`/`PROCESSING_ERROR`, never `LIVE`/`SPOOF`), while PAD remains `UNAVAILABLE` (`KI-08`), matching thresholds remain uncalibrated (`KI-04`), and backend payment authorization remains blocked (`409 BIOMETRIC_VERIFICATION_INSUFFICIENT`).
