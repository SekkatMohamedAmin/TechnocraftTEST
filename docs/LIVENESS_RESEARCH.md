# Liveness / Presentation Attack Detection (PAD) Research & Decision Gate

**Date**: 2026-11-27  
**Task**: Task 10 (Research & Decision Gate — **no PAD model integrated into backend**)

---

## 1. Requirements vs. Decisions vs. Research Findings

- **Official Project Requirements (PDF / BEA Spec)**:
  - AI facial verification must incorporate basic liveness/authenticity checks; native OS `local_auth` / `BiometricPrompt` / `LocalAuthentication` alone is insufficient.
  - Authorized synthetic, public, or consented data only; no confidential BEA data or unauthorized personal data.
- **Team Decisions**:
  - Still selfie (including selfie-with-ID) is **not** sufficient liveness; a 3–5s guided live video is the intended liveness source.
  - CPU-first target: Intel Core i5-4310M (2C/4T), 16 GB RAM, Python 3.12, OpenCV DNN CPU preferred.
  - Backend currently keeps `passive_anti_spoofing = UNAVAILABLE`, `temporal_liveness = NOT_IMPLEMENTED`, and never auto-approves (`BIOMETRIC_APPROVED` disabled).
- **Research Findings (This Document)**:
  - Technical, licensing, dataset, and threat-model evaluation of candidate passive PAD models. Candidates are **not** BEA requirements.

---

## 2. Liveness vs. Identity (Core Distinction)

- **Face similarity** answers: *"Does this face resemble the reference face?"*
- **Liveness / PAD** answers: *"Does this capture appear to come from a live/legitimate presentation rather than a presentation attack?"*
- Neither alone proves full KYC validity. Full KYC requires combining **identity evidence + capture quality + PAD/liveness + document evidence + workflow/security controls**.

---

## 3. Candidate Comparison & Licensing Audit

> Code, pretrained weights, and training datasets are treated as separate legal objects.

| Candidate | Code License | Weight License | Training Data Status | Commercial Confidence | CPU | Input | Passive/Temporal | Technical Suitability | Decision |
|---|---|---|---|---|---|---|---|---|---|
| **MiniFASNetV2** (`minivision-ai/Silent-Face-Anti-Spoofing`, ONNX: `yakhyo/face-anti-spoofing`) | **Apache 2.0** (verified in upstream `LICENSE`) | Distributed in Apache-2.0 repo (no separate weight warranty) | Undocumented mixed public/proprietary data (community notes CelebA-Spoof/public) | **LOW / AMBIGUOUS** | Yes (~0.435M params, ~1.7–1.8 MB) | `80x80` BGR (`2.7x` bbox) | Passive (single-frame) | Good lightweight CPU baseline | **HOLD — LEGAL UNCERTAINTY** |
| **MiniFASNetV1SE** (`minivision-ai/Silent-Face-Anti-Spoofing`, ONNX: `yakhyo/face-anti-spoofing`) | **Apache 2.0** | Distributed in Apache-2.0 repo (no separate weight warranty) | Same undocumented dataset provenance | **LOW / AMBIGUOUS** | Yes (~0.414M–0.43M params, ~1.7–1.8 MB) | `80x80` BGR (`4.0x` bbox) | Passive (single-frame) | Good lightweight CPU baseline | **HOLD — LEGAL UNCERTAINTY** |
| **anti-spoof-mn3** (`openvinotoolkit/open_model_zoo`, MobileNetV3) | **MIT** | **MIT** (Intel Open Model Zoo) | Trained on **CelebA-Spoof (Non-Commercial Research Only)** | **LOW / CONFLICT** | Yes (3.02M params, 0.15 GFLOPs) | `128x128` RGB (`BGR` in IR) | Passive (single-frame) | Strong reported ACER (`3.81%` on CelebA-Spoof) | **HOLD — LEGAL UNCERTAINTY** |

### Technical Details Recorded
- **MiniFASNetV2 / MiniFASNetV1SE**: MobileFaceNet-derived CNNs with auxiliary Fourier-spectrum supervision; `80x80` BGR NCHW `float32`; 3-class softmax (`[live, print, replay]`, index order depends on export); ONNX/PyTorch; compatible with Python 3.12 + `onnxruntime-1.32.0` CPU (or OpenCV DNN if ops supported). Inference cost: `UNKNOWN` locally (not benchmarked because weights were not downloaded).
- **anti-spoof-mn3**: MobileNetV3 binary classifier (`3.02M` params, `0.15 GFLOPs`), `128x128` RGB with mean `[151.2405, 119.5950, 107.8395]` and scale `[63.0105, 56.4570, 55.0035]`; PyTorch/ONNX/OpenVINO IR; reported ACER `3.81%` on CelebA-Spoof. Local CPU latency: `UNKNOWN`.

---

## 4. Threat-Model Analysis

| Attack / Condition | MiniFASNetV2 / V1SE | anti-spoof-mn3 | Evidence Status |
|---|---|---|---|
| Printed photograph | **Theoretically relevant** | **Theoretically relevant** | Not locally tested |
| Phone/tablet screen photo | **Theoretically relevant** | **Theoretically relevant** | Not locally tested |
| Replayed video on screen | **Unsupported claim** (single-frame only; moiré/bezel cues fragile) | **Unsupported claim** (single-frame only) | Not tested |
| Low-quality print / lighting / blur / pose | **Theoretically relevant** (degrades under blur/low light) | **Theoretically relevant** | Not locally tested |
| 3D / silicone masks | **Unsupported claim** | **Unsupported claim** | Not tested |
| Deepfake / virtual camera injection | **Unsupported claim** | **Unsupported claim** | Not tested |
| Adversarial presentation attacks | **Unsupported claim** | **Unsupported claim** | Not tested |

---

## 5. Dataset Investigation

| Dataset | Source | License / Terms | Subjects | Attack Types | Media | Suitability |
|---|---|---|---|---|---|---|
| **CelebA-Spoof** | OpenMMLab / GitHub | **Non-Commercial Research Only** | >10,177 | Print, cutout, digital replay, 3D masks, synthetic | Images | **EVALUATION ONLY — NOT PRODUCTION DATA** |
| **OULU-NPU** | Univ. of Oulu (EULA) | **Non-Commercial / Academic Research Only** | 55 | Print (multiple printers), video replay | Videos | **EVALUATION ONLY — NOT PRODUCTION DATA** |
| **Replay-Attack** | Idiap Research Institute | **Non-Commercial / Academic Research Only** | 50 | Print, mobile/HD screen replay | Videos | **EVALUATION ONLY — NOT PRODUCTION DATA** |
| **CASIA-FASD** | CASIA | **Non-Commercial / Academic Research Only** | 50 | Wrapped/cut/printed photo, video replay | Videos | **EVALUATION ONLY — NOT PRODUCTION DATA** |
| **LCC-FASD** | Academic crowd-collected | **Academic Research** (no commercial subject release) | Crowd-collected | Print, replay | Images/Videos | **EVALUATION ONLY — NOT PRODUCTION DATA** |
| **NUAA** | NUAA | **Academic Research** (Kaggle mirrors lack subject likeness rights) | 15 | Printed photograph | Images | **EVALUATION ONLY — NOT PRODUCTION DATA** |

**Key Finding**: No investigated public PAD dataset grants commercial training/production rights. Any future commercial training requires either a commercially licensed dataset or consented in-house collection with signed biometric waivers.

---

## 6. Evaluation Protocol & Metrics (`ai/liveness/evaluation.py`)
- **Protocol**: Identity-disjoint splits separating genuine live captures from printed-photo and screen-replay attacks across lighting, camera quality, distance, and head-angle conditions.
- **Standard Metrics (ISO/IEC 30107-3)**:
  - **APCER** (Attack Presentation Classification Error Rate): lower is better (`0.0` = no spoofs accepted).
  - **BPCER** (Bona Fide Presentation Classification Error Rate): lower is better (`0.0` = no live users rejected).
  - **ACER** (`(APCER + BPCER) / 2`): lower is better.
  - **Supplementary**: ROC, DET curve, confusion matrix, per-attack breakdown, CPU latency, and RSS memory.

---

## 7. Final Decision & Explicit Non-Claims
- **2026-11-27 — SUPERSEDED for the hackathon demo by DEC-018**: the team accepted the MiniFASNet weight-provenance risk for **non-commercial demo use only**. MiniFASNetV2 + V1SE are integrated (`ai/liveness/passive_pad.py`) and combined with the active head-turn challenge (DEC-019). The original HOLD analysis below is kept as history and still applies to any commercial use.
- **Decision**: **Option B — Keep PAD `UNAVAILABLE` (`HOLD — LEGAL UNCERTAINTY`)**; passive anti-spoofing weights remain unintegrated.
- **Task 12 / 12B Update (2026-11-27)**: Implemented standalone CPU-first streaming video validation (`ai/liveness/video_decoder.py`) with fail-closed duration validation (`reliable_duration_seconds` from monotonic decoder timestamps vs diagnostic `estimated_duration_seconds`) and observable 2D temporal facial evidence extraction (`ai/liveness/temporal_analyzer.py`). This verifies video integrity, face-presence consistency, and non-static 2D bbox/landmark variation (`PASS` / `FAIL` / `INSUFFICIENT_EVIDENCE` / `NOT_MEASURABLE` / `PROCESSING_ERROR`), **not** `LIVE`/`SPOOF` or PAD.
- **Confidence**: **HIGH** on the licensing/legal-hold conclusion; **MEDIUM** on technical performance until evaluated locally on consented data.
- **Explicit Non-Claims**: Not production-grade biometric authentication; no PAD, deepfake, or replay-attack resistance; no 3D head-pose estimation; no fabricated liveness score; no automatic biometric approval.
