# AI Biometric Pipeline Design

## 1. Objective & Output Contract
Determine whether **the live person corresponds to the face presented in the identity document**, while assessing liveness from a short live video and evaluating image quality.

The pipeline MUST return structured diagnostic scores and one of three outcomes (`APPROVED`, `REJECTED`, `REVIEW`):
```json
{
  "decision": "APPROVED",
  "face_similarity": 0.973,
  "liveness_score": 0.981,
  "quality_score": 0.94,
  "reason": "MATCH"
}
```

## 2. Approved KYC Biometric Flow (Team Decision — Task 01)
- **ID Document (Front & Back)**: Portrait face is detected and extracted from the ID front image.
- **Selfie-with-ID**: Captured as **supporting evidence** that the customer is holding the submitted document. A still selfie (even holding an ID) is **not** sufficient evidence of liveness.
- **Guided Live Selfie Video (~3–5 seconds)**:
  1. Primary source for **liveness / anti-spoofing** assessment (passive anti-spoofing on sampled frames + investigation of basic temporal/head-pose checks).
  2. Source for selecting a **suitable high-quality face frame** for ID-portrait comparison.
- **Face Comparison**: Compares the **ID portrait embedding** against the **live video frame embedding** via cosine similarity.

```text
ID FRONT IMAGE                    GUIDED LIVE VIDEO (3-5s)            SELFIE WITH ID
      │                                     │                               │
      ▼                                     ▼                               ▼
Face Detection & Quality         Frame Sampling & Quality         Supporting Evidence
      │                                     │                     (presence / audit)
      ▼                                     ├──► Passive Liveness + Temporal/Head-Pose Checks
Face Alignment                              │
      │                                     ▼
      ▼                            Best Frame Face Alignment
Face Embedding                              │
      │                                     ▼
      │                            Face Embedding
      └─────────────────┬───────────────────┘
                        ▼
               Cosine Similarity
                        ▼
             Multi-Signal Decision Engine
                        ▼
          APPROVED / REJECTED / REVIEW + Reason
```

## 3. Component Responsibilities (`ai/`)
Per PDF Section 5.3, `ai/` must be independently executable and testable:
- `ai/detection/`: Face detection (YuNet CPU with **aspect-ratio-preserving `aspect_dynamic` preprocessing** by default), bounding box, and 5-point landmarks. Never silently selects an arbitrary face when multiple faces are present.
- `ai/quality/`: Independent rule-based image quality assessment (`QualityAssessor`) checking bounding-box dimensions, relative face size, canonical `112x112` Laplacian sharpness, luminance brightness, 5-pt landmark roll/yaw proxy, and boundary visibility—returning `ACCEPTABLE`, `RETAKE_REQUIRED`, or `REVIEW` (never determines identity or liveness).
- `ai/liveness/`: Pretrained passive anti-spoofing model(s) on video frames, plus investigation of basic temporal/head-pose checks. **Honesty constraint**: Basic passive liveness does not defeat sophisticated attacks (e.g., high-resolution 3D masks or advanced deepfake injection); limitations must be documented.
- `ai/recognition/`: Landmark-based face alignment and pretrained face embedding extraction.
- `ai/matching/`: Cosine similarity calculation between `embedding_id` and `embedding_live` (or enrolled `biometric_template`).
- `ai/pipeline/`: `match_image_pair()` orchestrates detection, optional quality gate, alignment/embedding, and cosine similarity. In Milestone 3B, `backend/app/ai/verification_adapter.py` invokes `ai/` on controlled fixtures while keeping passive/temporal liveness explicitly `UNAVAILABLE`/`NOT_IMPLEMENTED` (never auto-approving). Full 3-way `APPROVED`/`REJECTED`/`REVIEW` Decision Engine awaits cleared liveness & calibrated thresholds.
- `ai/evaluation/`: Automated evaluation (`evaluate.py`) over `genuine/`, `impostor/`, and `spoof/` test sets to calibrate thresholds and measure FAR, FRR, EER, and latency.
- `ai/tests/`: Unit and integration tests for each stage and end-to-end behavior.

## 4. Model Selection Rules (PDF Section 12–13)
- **Pretrained models only** (no training from scratch).
- Model candidates, licenses, compatibility, and the recommended initial stack are documented in [docs/MODEL_SELECTION.md](MODEL_SELECTION.md).
- **OCR is secondary (P2)** and must NOT block the core biometric pipeline.
