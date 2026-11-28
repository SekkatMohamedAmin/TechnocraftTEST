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
| REQ-AI-01 | Real AI facial verification comparing ID document portrait to a suitable face frame from live capture (native `local_auth` / `BiometricPrompt` / `LocalAuthentication` alone is insufficient) | PDF (BEA Spec, Sec 1) + Team Decision (Task 01) | P0 | `ai/` | IN_PROGRESS | Still-image pair matching (`YuNet` + `QualityAssessor` + `SFace`) works in `ai/pipeline/match_experiment.py` and `RealAIVerificationAdapter`; live video frame extraction + PAD pending |
| REQ-AI-02 | Face detection handling normal variation in lighting, position, scale, and camera quality; outputs bounding box, landmarks (if available), crop, quality info | PDF (Team Plan, Sec 8.1, 23) | P0 | `ai/detection/` | TESTED | `ai/detection/face_detector.py` (`FaceDetectorYN`, `aspect_dynamic` + `letterbox`); tested in `ai/tests/test_face_detector.py` (11 tests) |
| REQ-AI-03 | Face alignment using facial landmarks to normalize rotation and improve ID-vs-live consistency | PDF (Team Plan, Sec 8.2) | P0 | `ai/detection/` or `ai/recognition/` | TESTED | `FaceRecognizer.extract_embedding()` via `cv2.FaceRecognizerSF.alignCrop()`; tested in `ai/tests/test_face_recognizer.py` |
| REQ-AI-04 | Face embedding extraction using pretrained model(s) (not trained from scratch) | PDF (BEA Spec & Team Plan, Sec 9, 12, 23) | P0 | `ai/recognition/` | TESTED | `ai/recognition/face_recognizer.py` (`SFace` ONNX, 128-D L2-normalized); tested in `ai/tests/test_face_recognizer.py` |
| REQ-AI-05 | Face matching via cosine similarity with experimentally calibrated threshold | PDF (Team Plan, Sec 10, 23) | P0 | `ai/matching/` | IN_PROGRESS | `ai/matching/similarity.py` tested in `ai/tests/test_similarity.py`; production threshold calibration pending multi-subject dataset (`KI-04`) |
| REQ-AI-06 | Liveness / anti-spoofing assessment from short guided live selfie video (~3–5s), returning a score; still selfie-with-ID is supporting evidence only, not sufficient liveness | PDF (Team Plan, Sec 8.3, 23) + Team Decision (Task 01) | P0 | `ai/liveness/` | BLOCKED | Interfaces, video frame sampler, and APCER/BPCER/ACER metrics tested in `ai/tests/test_liveness_framework.py`; PAD weights on HOLD (`KI-08`) |
| REQ-AI-07 | Multi-signal Decision Engine combining similarity, liveness, quality, and supporting evidence; returns structured JSON with three outcomes (`APPROVED`, `REJECTED`, `REVIEW`), not a bare Boolean | PDF (Team Plan, Sec 6.1, 11, 23) + Team Decision (Task 01) | P0 | `ai/pipeline/` | IN_PROGRESS | `ai/quality/quality_assessor.py` (`31`+`7` tests) and `VerificationOutcomeResponse` component checks implemented; 3-way auto-decision awaits PAD & calibrated threshold |
| REQ-AI-08 | Standalone, independently executable and testable AI module (`ai/`), with documented model selection | PDF (Team Plan, Sec 5.3, 13, 35 CP1) | P0 | `ai/`, `ai/tests/`, `docs/MODEL_SELECTION.md` | TESTED | `ai/` runs standalone (`38 passed` in `ai/tests/`) with `docs/MODEL_SELECTION.md` and `docs/LIVENESS_RESEARCH.md` |
| REQ-KYC-01 | Session-based Remote KYC onboarding flow: create session → ID front & back → selfie-with-ID (supporting evidence) → 3–5s live video → biometric verification → dossier submission | PDF (Team Plan, Sec 3, 16, 23, 35 CP4) + Team Decision (Task 01) | P0 | `backend/` (`kyc`), `lib/` (Flutter) | IN_PROGRESS | Backend KYC endpoints are implemented/tested; Flutter onboarding starts with ID/passport capture (upload + on-device OCR + server ICAO 9303 MRZ) to auto-fill identity and residence details ahead of SMS verification and the live biometric challenge (`ChallengeRecorder`). Physical-device KYC/camera alignment validation remains pending. |
| REQ-AUTH-01 | Biometric login (enrollment during registration, subsequent biometric verification) with PIN fallback | PDF (Team Plan, Sec 16, 23) | P0 | `backend/` (`auth`), `lib/` (Flutter) | IN_PROGRESS | Flutter now consumes the deployed server's biometric challenge/video/verify login flow; the checked-in backend source still only provides development `dev-login`, so local backend parity and device validation remain pending. |
| REQ-BANK-01 | Simulated Wallet, QR merchant payment flow, and backend-enforced biometric payment authorization | PDF (Team Plan, Sec 17, 23, 35 CP5) | P0 | `backend/` (`wallet`, `transactions`), `lib/` (Flutter) | IN_PROGRESS | DEC-025 transaction security pipeline: bank-signed merchant/personal QR, transfers by phone number, risk policy, face step-up bound to each intent, atomic double-entry execution (`backend/tests/test_transactions.py`, 22 tests). Flutter connected mode wired (`lib/transactions.dart`: server review, face result panel, OTP dialog, receipt with security section; QR scan, "Mon code QR", transfers by phone); tested with fakes only, not yet run on a phone |
| REQ-BE-01 | Single modular FastAPI backend exposing versioned REST APIs (KYC session endpoints, auth, wallet, payments, audit) | PDF (Team Plan, Sec 18, 20, 23) + Team Decision (Task 01) | P0 | `backend/app/` | IN_PROGRESS | Checked-in backend implements `/health`, `/auth/dev-login`, `/kyc/sessions/*`, `/wallet`, and `/payments/authorize` (`docs/API_CONTRACT.md`); `/audit/events`, biometric login, and production auth remain pending locally. |
| REQ-BE-02 | Database persistence for `users`, `kyc_dossiers`, `biometric_templates`, `verification_events`, `wallets`, `transactions` (plus KYC sessions) | PDF (Team Plan, Sec 19, 23) | P0 | `backend/app/models/`, `backend/app/db/` | IN_PROGRESS | `kyc_sessions`, `audit_events`, `wallets`, `payments` implemented via SQLAlchemy 2.x + Alembic (`0001..0003`); `users`, `kyc_dossiers`, `biometric_templates`, `verification_events` pending |
| REQ-SEC-01 | Never trust client-side Boolean verification (`{"verified": true}`); backend validates biometric scores/decisions and owns authorization | PDF (BEA Spec, Sec 15, 29) | P0 | `backend/app/security/`, `backend/app/services/` | TESTED | `extra="forbid"`, JWT ownership (`401`/`403`), server state machine, and `DefaultPaymentAuthorizationPolicy` tested across `backend/tests/` |
| REQ-SEC-02 | Biometric privacy: minimize raw biometric transmission, keep raw biometric data only as long as necessary, protect biometric templates, restrict access, use secure transport | PDF (BEA Spec, Sec 29) + Team Decision (Task 01) | P0 | `backend/`, `lib/` (Flutter) | IN_PROGRESS | `FixtureRegistry` containment + no raw images/embeddings in API/audit logs; production media TTL & template encryption pending (`OQ-07`) |
| REQ-SEC-03 | Audit logging of every important biometric verification event (`verification_id`, `user_id`, `model_version`, `face_similarity`, `liveness_score`, `quality_score`, `decision`, `timestamp`) | PDF (Team Plan, Sec 29, 30) | P0 | `backend/app/services/audit_service.py`, `audit_events` | IN_PROGRESS | `AuditEvent` logs KYC, auth-violation, and payment events (`test_kyc_api.py`, `test_wallet_and_payments.py`); dedicated `verification_events` table & `GET /audit/events` pending |
| REQ-SEC-04 | Use only authorized synthetic, public, or consented data; no confidential BEA data or unauthorized personal data | PDF (BEA Spec, Sec 27, 29) | P0 | `data/synthetic/`, `ai/evaluation/` | TESTED | 3 MIT-licensed portraits in `data/synthetic/`; unverified PAD datasets held (`docs/LIVENESS_RESEARCH.md`) |
| REQ-EVAL-01 | Evaluation pipeline measuring FAR, FRR, EER, latency, similarity distributions, and liveness performance across Genuine, Impostor, and Spoof test sets, with documented limitations | PDF (Team Plan, Sec 22 Ph6, 27, 29) | P0 | `ai/evaluation/` | IN_PROGRESS | `evaluate.py`, `benchmark_cpu.py`, and `ai/liveness/evaluation.py` implemented/tested; multi-subject dataset needed for calibration (`KI-04`) |
| REQ-MOB-01 | Complete Flutter Golden Path mobile application with mock-first API layer replaced by real FastAPI integration | PDF (Team Plan, Sec 5.2, 21, 23, 35 CP3) | P0 | `lib/` (Flutter) | NOT_STARTED | — |
| REQ-DEMO-01 | End-to-end Golden Demo covering Scenario A (legitimate user `APPROVED`) and Scenario B (spoof/wrong person `REJECTED` & payment blocked) without manual intervention | PDF (Team Plan, Sec 3, 22 Ph7, 35 CP6) | P0 | End-to-end system | NOT_STARTED | — |

## 2. P1 — High-Value Requirements (After P0 Stability)

| ID | Requirement | Source | Priority | Planned component | Status | Evidence |
|---|---|---|---|---|---|---|
| REQ-P1-01 | Technical Demo Screen / Evaluation Dashboard for judges | PDF (Team Plan, Sec 24, 28) | P1 | `lib/` (Flutter), `ai/evaluation/` | NOT_STARTED | — |
| REQ-P1-02 | Transaction history & digital receipts | PDF (Team Plan, Sec 24) | P1 | `backend/`, `lib/` (Flutter) | IN_PROGRESS | `GET /wallet/transactions` (debits + credits, balance after) and `GET /transactions/{id}/receipt` with security summary (DEC-025); Flutter history shows debits and credits and opens the server receipt |
| REQ-P1-03 | Notifications & security/privacy screen | PDF (Team Plan, Sec 24) | P1 | `lib/` (Flutter) | NOT_STARTED | — |
| REQ-P1-04 | Enhanced audit logging | PDF (Team Plan, Sec 24) | P1 | `backend/app/api/audit.py` | NOT_STARTED | — |
| REQ-P1-05 | Step-up authentication (high-risk transaction → additional verification / OTP) | PDF (Team Plan, Sec 17, 24) | P1 | `backend/`, `lib/` (Flutter) | IN_PROGRESS | Face step-up on every payment/transfer; OTP added at >= 50 000 DZD (DEC-025). OTP delivery is simulated in dev/demo only (no SMS gateway; production fails closed) |
| REQ-P1-06 | Improved document processing & multilingual support | PDF (Team Plan, Sec 24) | P1 | `ai/`, `lib/` (Flutter) | NOT_STARTED | — |
| REQ-P1-07 | Business & product deliverables | PDF (Team Plan, Sec 21, 34) | P1 | `docs/business/` | NOT_STARTED | — |

## 3. P2 — Only If Time Remains (Explicitly Deferrable)

| ID | Requirement | Source | Priority | Planned component | Status | Evidence |
|---|---|---|---|---|---|---|
| REQ-P2-01 | Offline payment, advanced fraud detection, advanced OCR, advanced document authenticity, complex microservices, MLflow/DVC, large-scale vector search, sophisticated risk engine | PDF (Team Plan, Sec 25, 26) | P2 | Deferred | NOT_STARTED | — |

## Mobile UX requested on 2026-11-27

The account-opening phone prefix, initially masked balances and card details, confirmation of demo card blocking and local preparation of card requests are covered by `test/widget_test.dart`, `test/card_management_test.dart`, and the connected wallet tests.
