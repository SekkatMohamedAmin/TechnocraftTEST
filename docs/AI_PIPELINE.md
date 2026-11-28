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
- `ai/liveness/`:
  - `types.py` & `evaluation.py`: `PassiveLivenessBackend` protocol (weights on legal HOLD; `KI-08`) and APCER/BPCER/ACER metrics.
  - `video_decoder.py`: Streaming, memory-safe CPU video validation (`validate_video_file`) and timestamped frame sampling (`iter_sampled_video_frames` via `cap.grab()`/`cap.retrieve()`), resilient to unreliable container frame counts and non-monotonic VFR `POS_MSEC` metadata (`timestamp_source`: `"decoder"` vs `"estimated"`). **Fail-Closed Duration Validation**: `estimated_duration_seconds` (from `CAP_PROP_FPS` / estimated timestamps) is diagnostic only and **never** satisfies `min_duration_seconds`; only `reliable_duration_seconds` (from `>= 2` strictly monotonic `"decoder"` timestamps with `0` estimated fallbacks) can pass duration validation (otherwise `INSUFFICIENT_EVIDENCE` / `UNRELIABLE_DURATION_TIMESTAMPS`). **VFR Limitation**: Sampling uses a fixed frame-index step (`round(fps * sample_interval_seconds)`).
  - `temporal_analyzer.py`: `analyze_video_temporal_evidence()` runs YuNet + `QualityAssessor` on sampled frames, measures face-presence consistency (`>= 0.75` single-face ratio, fails on partial detector errors) and observable 2D bbox/landmark geometry changes, and returns `TemporalEvidenceResult` (`PASS` | `FAIL` | `INSUFFICIENT_EVIDENCE` | `NOT_MEASURABLE` | `PROCESSING_ERROR` — never `LIVE`/`SPOOF` and never claims PAD or 3D head-pose).
  - **Future Backend Adapter Boundary**: `backend/app/ai/verification_adapter.py` (`RealAIVerificationAdapter`) can eventually invoke `analyze_video_temporal_evidence()` on a validated temporary video file behind `self._lock` and map `TemporalEvidenceResult` into `ComponentCheckResult` for `temporal_liveness` without changing the standalone `ai/` contract.
  - **Honesty constraint**: Basic passive liveness and observable 2D temporal checks do not defeat sophisticated attacks (e.g., high-resolution 3D masks, virtual camera injection, or real-time deepfakes); limitations must be documented.
- `ai/recognition/`: Landmark-based face alignment and pretrained face embedding extraction.
- `ai/matching/`: Cosine similarity calculation between `embedding_id` and `embedding_live` (or enrolled `biometric_template`).
- `ai/pipeline/`: `match_image_pair()` orchestrates detection, optional quality gate, alignment/embedding, and cosine similarity. In Milestone 3B, `backend/app/ai/verification_adapter.py` invokes `ai/` on controlled fixtures while keeping passive/temporal liveness explicitly `UNAVAILABLE`/`NOT_IMPLEMENTED` (never auto-approving). Full 3-way `APPROVED`/`REJECTED`/`REVIEW` Decision Engine awaits cleared liveness & calibrated thresholds.
- `ai/evaluation/`: Automated evaluation (`evaluate.py`) over `genuine/`, `impostor/`, and `spoof/` test sets to calibrate thresholds and measure FAR, FRR, EER, and latency.
- `ai/tests/`: Unit and integration tests for each stage and end-to-end behavior.

## 4. Model Selection Rules (PDF Section 12–13)
- **Pretrained models only** (no training from scratch).
- Model candidates, licenses, compatibility, and the recommended initial stack are documented in [docs/MODEL_SELECTION.md](MODEL_SELECTION.md).
- **OCR is secondary (P2)** and must NOT block the core biometric pipeline.

## 5. Real-Time Active-Challenge Guidance (`ai/liveness/live_guidance.py`)
- `evaluate_live_guidance_frame()` reuses `FaceDetector`, `QualityAssessor`, `compute_yaw_ratio()`, and `classify_pose()` on individual preview frames during both pre-recording framing and active recording.
- Inspects `QualityAssessor.metrics` (`face_visibility_boundary`, `relative_face_size`, `bbox_dimensions`, `illumination_brightness`, `sharpness_laplacian`, `pose_roll_deg`, `pose_yaw_proxy`) and computes `pose_progress` (`0.0..1.0`) to emit granular coaching hints (`NO_FACE`, `MULTIPLE_FACES`, `CENTER_FACE`, `MOVE_CLOSER`, `MOVE_BACK`, `IMPROVE_LIGHTING`, `LEVEL_HEAD`, `TURN_LESS`, `WRONG_DIRECTION`, `HOLD_STEADY`, `TURN_LEFT` / `TURN_RIGHT` / `FACE_CENTER`, `TURN_MORE`, `STEP_COMPLETE`).
- Exposed via WebSocket + HTTP fallback on all 3 challenge flows (`KYC` `/api/v1/kyc/sessions/{id}/liveness/guide`, `Biometric Login` `/api/v1/auth/login/{id}/guide`, `Payment Step-Up` `/api/v1/payments/verifications/{id}/guide`) and consumed by `ChallengeRecorder` via `CameraImage` streaming (pre-recording `startImageStream` and simultaneous `startVideoRecording(onAvailable: ...)`).
- **Security boundary**: Live guidance is strictly UX coaching so users capture usable video on the first attempt; it never replaces the server-side video verification (`PUT .../video` + `/verify`).
- The recorder advances after live guidance confirms the current pose. Each pose can use the remaining recording time. If the recording limit is reached before confirmation, the app discards the clip and offers a retry.
