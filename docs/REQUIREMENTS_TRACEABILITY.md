# Requirements Traceability Matrix

Source of truth: [src/TECHNOCRAFT ENSIA × BEA.pdf](../src/TECHNOCRAFT%20ENSIA%20%C3%97%20BEA.pdf) (Version 1.0) and approved team decisions in [DECISIONS.md](DECISIONS.md).

**Allowed Statuses**: `NOT_STARTED` | `IN_PROGRESS` | `IMPLEMENTED` | `TESTED` | `BLOCKED`

> **Source Classification**:
> - `PDF (BEA Spec)` = Requirement explicitly attributed to the BEA hackathon specification inside the repository PDF.
> - `PDF (Team Plan)` = Requirement/architecture/deliverable defined in our team's Technical Architecture & Development Plan PDF.
> - `Team Decision (Task 01)` = Approved product/architecture refinement decided by the team (not quoted from BEA).

## 1. P0 — Mandatory Core Requirements

| ID | Requirement | Source | Priority | Planned component | Status | Evidence |
|---|---|---|---|---|---|---|
| REQ-AI-01 | Real AI facial verification comparing ID document portrait to a suitable face frame from live capture (native `local_auth` / `BiometricPrompt` / `LocalAuthentication` alone is insufficient) | PDF (BEA Spec, Sec 1) + Team Decision (Task 01) | P0 | `ai/` | NOT_STARTED | — |
| REQ-AI-02 | Face detection handling normal variation in lighting, position, scale, and camera quality; outputs bounding box, landmarks (if available), crop, quality info | PDF (Team Plan, Sec 8.1, 23) | P0 | `ai/detection/` | IMPLEMENTED | `ai/detection/face_detector.py` (`FaceDetectorYN`), 5/5 tests pass in `ai/tests/test_face_detector.py` (quality scoring pending Milestone 2) |
| REQ-AI-03 | Face alignment using facial landmarks to normalize rotation and improve ID-vs-live consistency | PDF (Team Plan, Sec 8.2) | P0 | `ai/detection/` or `ai/recognition/` | TESTED | `FaceRecognizer.extract_embedding()` via `cv2.FaceRecognizerSF.alignCrop()`; tested in `ai/tests/test_face_recognizer.py` |
| REQ-AI-04 | Face embedding extraction using pretrained model(s) (not trained from scratch) | PDF (BEA Spec & Team Plan, Sec 9, 12, 23) | P0 | `ai/recognition/` | TESTED | `ai/recognition/face_recognizer.py` (`SFace` ONNX, 128-D L2-normalized); tested in `ai/tests/test_face_recognizer.py` |
| REQ-AI-05 | Face matching via cosine similarity with experimentally calibrated threshold | PDF (Team Plan, Sec 10, 23) | P0 | `ai/matching/` | IMPLEMENTED | `ai/matching/similarity.py` tested in `ai/tests/test_similarity.py` & `test_match_experiment.py`; threshold calibration pending Milestone 2 |
| REQ-AI-06 | Liveness / anti-spoofing assessment from short guided live selfie video (~3–5s), returning a score; still selfie-with-ID is supporting evidence only, not sufficient liveness | PDF (Team Plan, Sec 8.3, 23) + Team Decision (Task 01) | P0 | `ai/liveness/` | NOT_STARTED | — |
| REQ-AI-07 | Multi-signal Decision Engine combining similarity, liveness, quality, and supporting evidence; returns structured JSON with three outcomes (`APPROVED`, `REJECTED`, `REVIEW`), not a bare Boolean | PDF (Team Plan, Sec 6.1, 11, 23) + Team Decision (Task 01) | P0 | `ai/pipeline/` | NOT_STARTED | — |
| REQ-AI-08 | Standalone, independently executable and testable AI module (`ai/`), with documented model selection | PDF (Team Plan, Sec 5.3, 13, 35 CP1) | P0 | `ai/`, `ai/tests/`, `docs/MODEL_SELECTION.md` | IN_PROGRESS | `ai/` layout & `docs/MODEL_SELECTION.md` created |
| REQ-KYC-01 | Session-based Remote KYC onboarding flow: create session → ID front & back → selfie-with-ID (supporting evidence) → 3–5s live video → biometric verification → dossier submission | PDF (Team Plan, Sec 3, 16, 23, 35 CP4) + Team Decision (Task 01) | P0 | `backend/` (`kyc`), `mobile/flutter_app/` | NOT_STARTED | — |
| REQ-AUTH-01 | Biometric login (enrollment during registration, subsequent biometric verification) with PIN fallback | PDF (Team Plan, Sec 16, 23) | P0 | `backend/` (`auth`), `mobile/flutter_app/` | NOT_STARTED | — |
| REQ-BANK-01 | Simulated Wallet, QR merchant payment flow, and backend-enforced biometric payment authorization | PDF (Team Plan, Sec 17, 23, 35 CP5) | P0 | `backend/` (`wallet`, `payments`), `mobile/flutter_app/` | NOT_STARTED | — |
| REQ-BE-01 | Single modular FastAPI backend exposing versioned REST APIs (KYC session endpoints, auth, wallet, payments, audit) | PDF (Team Plan, Sec 18, 20, 23) + Team Decision (Task 01) | P0 | `backend/app/` | IN_PROGRESS | Milestone 3A KYC session endpoints (`POST/GET /api/v1/kyc/sessions/*`) & `VerificationAdapter` implemented and tested (`backend/tests/test_kyc_api.py`); auth/wallet/payments pending |
| REQ-BE-02 | Database persistence for `users`, `kyc_dossiers`, `biometric_templates`, `verification_events`, `wallets`, `transactions` (plus KYC sessions) | PDF (Team Plan, Sec 19, 23) | P0 | `backend/app/models/`, `backend/app/database/` | IN_PROGRESS | `kyc_sessions` & `audit_events` implemented via SQLAlchemy 2.x + Alembic (`0001_initial_kyc_tables.py`); remaining banking tables pending |
| REQ-SEC-01 | Never trust client-side Boolean verification (`{"verified": true}`); backend validates biometric scores/decisions and owns authorization | PDF (BEA Spec, Sec 15, 29) | P0 | `backend/app/security/`, `backend/app/services/` | IN_PROGRESS | Strict Pydantic `extra="forbid"` + server-authoritative state machine verified in `backend/tests/test_kyc_api.py`; auth ownership pending |
| REQ-SEC-02 | Biometric privacy: minimize raw biometric transmission, keep raw biometric data only as long as necessary, protect biometric templates, restrict access, use secure transport | PDF (BEA Spec, Sec 29) + Team Decision (Task 01) | P0 | `backend/`, `mobile/flutter_app/` | NOT_STARTED | — |
| REQ-SEC-03 | Audit logging of every important biometric verification event (`verification_id`, `user_id`, `model_version`, `face_similarity`, `liveness_score`, `quality_score`, `decision`, `timestamp`) | PDF (Team Plan, Sec 29, 30) | P0 | `backend/app/api/audit.py`, `verification_events` | NOT_STARTED | — |
| REQ-SEC-04 | Use only authorized synthetic, public, or consented data; no confidential BEA data or unauthorized personal data | PDF (BEA Spec, Sec 27, 29) | P0 | `data/synthetic/`, `ai/evaluation/` | NOT_STARTED | — |
| REQ-EVAL-01 | Evaluation pipeline measuring FAR, FRR, EER, latency, similarity distributions, and liveness performance across Genuine, Impostor, and Spoof test sets, with documented limitations | PDF (Team Plan, Sec 22 Ph6, 27, 29) | P0 | `ai/evaluation/` | NOT_STARTED | — |
| REQ-MOB-01 | Complete Flutter Golden Path mobile application with mock-first API layer replaced by real FastAPI integration | PDF (Team Plan, Sec 5.2, 21, 23, 35 CP3) | P0 | `mobile/flutter_app/` | NOT_STARTED | — |
| REQ-DEMO-01 | End-to-end Golden Demo covering Scenario A (legitimate user `APPROVED`) and Scenario B (spoof/wrong person `REJECTED` & payment blocked) without manual intervention | PDF (Team Plan, Sec 3, 22 Ph7, 35 CP6) | P0 | End-to-end system | NOT_STARTED | — |

## 2. P1 — High-Value Requirements (After P0 Stability)

| ID | Requirement | Source | Priority | Planned component | Status | Evidence |
|---|---|---|---|---|---|---|
| REQ-P1-01 | Technical Demo Screen / Evaluation Dashboard for judges | PDF (Team Plan, Sec 24, 28) | P1 | `mobile/flutter_app/`, `ai/evaluation/` | NOT_STARTED | — |
| REQ-P1-02 | Transaction history & digital receipts | PDF (Team Plan, Sec 24) | P1 | `backend/`, `mobile/flutter_app/` | NOT_STARTED | — |
| REQ-P1-03 | Notifications & security/privacy screen | PDF (Team Plan, Sec 24) | P1 | `mobile/flutter_app/` | NOT_STARTED | — |
| REQ-P1-04 | Enhanced audit logging | PDF (Team Plan, Sec 24) | P1 | `backend/app/api/audit.py` | NOT_STARTED | — |
| REQ-P1-05 | Step-up authentication (high-risk transaction → additional verification / OTP) | PDF (Team Plan, Sec 17, 24) | P1 | `backend/`, `mobile/flutter_app/` | NOT_STARTED | — |
| REQ-P1-06 | Improved document processing & multilingual support | PDF (Team Plan, Sec 24) | P1 | `ai/`, `mobile/flutter_app/` | NOT_STARTED | — |
| REQ-P1-07 | Business & product deliverables | PDF (Team Plan, Sec 21, 34) | P1 | `docs/business/` | NOT_STARTED | — |

## 3. P2 — Only If Time Remains (Explicitly Deferrable)

| ID | Requirement | Source | Priority | Planned component | Status | Evidence |
|---|---|---|---|---|---|---|
| REQ-P2-01 | Offline payment, advanced fraud detection, advanced OCR, advanced document authenticity, complex microservices, MLflow/DVC, large-scale vector search, sophisticated risk engine | PDF (Team Plan, Sec 25, 26) | P2 | Deferred | NOT_STARTED | — |
