# Architectural & Technical Decisions

> **Rule**: Never delete historical decisions. If a decision is superseded, mark its status as `SUPERSEDED by DEC-XXX` and explain why.

---

## DEC-001 — Use Pretrained Models Rather Than Training From Scratch
- **Date**: 2026-11-26
- **Status**: ACCEPTED (per PDF Section 12 & 26)
- **Context**: Hackathon timeline requires a reliable, explainable, testable biometric pipeline without dataset collection or model training.
- **Decision**: Use pretrained face detection, liveness/anti-spoofing, and face recognition embedding models, evaluated against explicit criteria (speed, accuracy, ONNX/TFLite compatibility, model size, licensing, integration ease, test reliability).
- **Alternatives Considered**: Training a custom face recognition or liveness model from scratch (explicitly rejected in PDF Sec 26).

## DEC-002 — Single Modular FastAPI Backend (No Microservices)
- **Date**: 2026-11-26
- **Status**: ACCEPTED (per PDF Section 18 & 26)
- **Context**: Separating backend into multiple deployed microservices adds DevOps overhead and integration risk during a hackathon.
- **Decision**: Build a single FastAPI application (`backend/app/`) with strictly separated modules (`api/`, `services/`, `models/`, `schemas/`, `security/`, `database/`) that can be extracted later if needed.
- **Alternatives Considered**: Separate microservices for KYC, Biometrics, and Payments (rejected per PDF Sec 18).

## DEC-003 — Standalone `ai/` Module Independent of Backend & Mobile
- **Date**: 2026-11-26
- **Status**: ACCEPTED (per PDF Section 5.3 & 14)
- **Context**: AI logic hidden inside backend route handlers or Flutter UI cannot be evaluated independently or moved between on-device and server-side inference.
- **Decision**: Isolate all AI components inside `ai/` (`detection/`, `liveness/`, `recognition/`, `matching/`, `pipeline/`, `evaluation/`, `tests/`) with a clean interface consumed by `backend/app/services/biometric_service.py`.
- **Alternatives Considered**: Embedding inference directly inside FastAPI routes or relying on Flutter-only inference.

## DEC-004 — API-First Development with Mocked Flutter Layer Initially
- **Date**: 2026-11-26
- **Status**: ACCEPTED (per PDF Section 5.2 & 21)
- **Context**: Mobile and backend/AI development must proceed in parallel without blocking each other.
- **Decision**: Define the REST API contract first (`docs/API_CONTRACT.md`). Flutter builds against a mock API client implementing the contract, then swaps to the real FastAPI endpoints at Checkpoint 3.
- **Alternatives Considered**: Waiting for backend/AI completion before building Flutter screens.

## DEC-005 — Backend-Owned Authorization (No Client-Side Boolean Trust)
- **Date**: 2026-11-26
- **Status**: ACCEPTED (per PDF Section 15 & 29)
- **Context**: A compromised or spoofed mobile client could send `{"verified": true}` to bypass security.
- **Decision**: The backend must never accept a client-supplied Boolean verification flag as proof. Biometric verification generates server-verified scores, a decision, and a persisted `verification_id` (`verification_events`) that subsequent endpoints validate server-side.
- **Alternatives Considered**: Client-side verification with boolean flag sent to backend (explicitly forbidden by BEA spec).

## DEC-006 — Root `AGENTS.md` + `GEMINI.md` as Native Antigravity Rules
- **Date**: 2026-11-26
- **Status**: ACCEPTED
- **Context**: Antigravity natively discovers `AGENTS.md` and `GEMINI.md` at the repository root. Creating a separate `.agents/rules/` copy of the same instructions would create redundant competing rule systems.
- **Decision**: Use `AGENTS.md` as the single engineering contract and `GEMINI.md` as the concise Antigravity-specific pointer file, backed by `docs/` and `project_memory/`.
- **Alternatives Considered**: Duplicating rules into `.agents/rules/*.md` (rejected to avoid redundancy).

## DEC-007 — Session-Based KYC Capture Journey & Supporting Evidence Role
- **Date**: 2026-11-26
- **Status**: ACCEPTED (Team Decision — Task 01)
- **Context**: The initial PDF outlined ID + selfie capture, leaving ambiguity about how selfie-with-ID and liveness relate.
- **Decision**: Adopt a 7-step session-based KYC journey: (1) create session, (2) upload ID front & back, (3) capture selfie-with-ID as **supporting evidence** that the user holds the document, (4) capture a 3–5s guided live selfie video, (5) compare ID portrait against a suitable frame from the live video, (6) assess quality/similarity/liveness/evidence, (7) submit dossier only after backend verification.
- **Alternatives Considered**: Single-step stateless upload of ID + still selfie (rejected because a still selfie is insufficient for liveness).

## DEC-008 — Live Video as Liveness Source (Still Selfie Insufficient)
- **Date**: 2026-11-26
- **Status**: ACCEPTED (Team Decision — Task 01)
- **Context**: A still selfie (including holding an ID) can be trivially spoofed with a printed photo or screen.
- **Decision**: A still selfie is NOT sufficient evidence of liveness. The 3–5s guided live video is the source for liveness assessment and live-frame face comparison. Basic passive liveness does not claim to defeat sophisticated attacks.
- **Alternatives Considered**: Still-image liveness only.

## DEC-009 — Three-Way Biometric Decision Outcome (`APPROVED`, `REJECTED`, `REVIEW`)
- **Date**: 2026-11-26
- **Status**: ACCEPTED (Team Decision — Task 01; extends PDF Sec 6.1 `PASS`/`FAIL`)
- **Context**: Real-world KYC pipelines encounter borderline quality or similarity cases where hard rejection causes poor UX while auto-approval risks false acceptance.
- **Decision**: The Decision Engine returns `APPROVED`, `REJECTED`, or `REVIEW`, using experimentally calibrated thresholds (never invented).
- **Alternatives Considered**: Binary `PASS`/`FAIL` only.

## DEC-010 — Passive Anti-Spoofing + Temporal/Head-Pose Investigation
- **Date**: 2026-11-26
- **Status**: ACCEPTED (Team Decision — Task 01)
- **Context**: Pure single-frame passive anti-spoofing has known limitations; a 3–5s guided video enables both frame-level passive anti-spoofing and basic temporal/head-pose consistency checks.
- **Decision**: Investigate pretrained passive anti-spoofing models (e.g., MiniFASNet ONNX) and evaluate whether basic temporal/head-pose checks can complement them.
- **Alternatives Considered**: Single-frame passive check only.

## DEC-011 — Raw Biometric Data Retention Policy
- **Date**: 2026-11-26
- **Status**: ACCEPTED (Team Decision — Task 01)
- **Context**: Retaining raw selfie videos and images unnecessarily increases privacy and breach risk.
- **Decision**: Keep raw biometric data only as long as necessary for verification/session completion; persist only protected embeddings (`biometric_templates`) and score/decision audit logs (`verification_events`) long-term.
- **Alternatives Considered**: Permanent storage of raw selfie videos.

## DEC-012 — Proposed KYC Session REST API Flow
- **Date**: 2026-11-26
- **Status**: ACCEPTED (Team Decision — Task 01; refines PDF Sec 20)
- **Context**: The session-based capture journey requires staged uploads before final verification and dossier submission.
- **Decision**: Adopt `POST /api/v1/kyc/sessions` → `.../documents` → `.../liveness` → `.../biometric/verify` → `.../submit` as the proposed v1 KYC API contract.
- **Alternatives Considered**: Single-request `POST /api/v1/biometric/verify` for onboarding.

## DEC-013 — CPU-First Local Inference & Optional Kaggle Notebook Workflow
- **Date**: 2026-11-26
- **Status**: ACCEPTED (Infrastructure Decision)
- **Context**: Local development machine has 16 GB RAM and should not rely on heavy GPU workloads, CUDA, or PyTorch GPU. Computationally intensive experiments are run optionally on Kaggle Jupyter Notebooks.
- **Decision**:
  1. Design the initial YuNet + SFace prototype for **OpenCV DNN CPU** inference locally (no CUDA, PyTorch GPU, or `onnxruntime-gpu`).
  2. Keep all reusable AI logic inside `ai/` so both local Python scripts and Kaggle CPU notebooks import the same functions; store exploratory notebooks in `notebooks/`.
  3. Include a reproducible CPU benchmark (`ai/evaluation/benchmark_cpu.py`) measuring model load time, inference latency, processing time per image, and RAM usage before considering GPU acceleration (including for liveness/video).
  4. Require explicit user approval after compatibility checks before installing Python 3.12, packages, or model weights.
- **Alternatives Considered**: Requiring local GPU/CUDA or `onnxruntime-gpu` by default (rejected due to hardware constraints and unnecessary complexity).

## DEC-014 — One-Time Verification Session Consumption for Payment Authorization
- **Date**: 2026-11-27
- **Status**: ACCEPTED (Task 3E-B Security Hardening)
- **Context**: A biometric verification session (`verification_session_id`) could otherwise be replayed for multiple payments within the 10-minute freshness window once `BIOMETRIC_APPROVED` is enabled.
- **Decision**: Persist `payment_consumed_at` and `payment_consumed_by_payment_id` on `kyc_sessions` (Alembic `0004_payment_replay_protection`). Enforce `payment_consumed_at is None` in `DefaultPaymentAuthorizationPolicy`, and atomically claim the session (`UPDATE kyc_sessions SET ... WHERE id = ... AND payment_consumed_at IS NULL`) inside the same transaction as the wallet debit so rejected or insufficient-balance attempts roll back without consuming the session.
- **Alternatives Considered**: Creating a separate `consumed_verifications` table (rejected as unnecessary schema complexity for a single-session 1:1 consumption rule).

## DEC-015 — Active Head-Turn Challenge as Weak Liveness for the Prototype Payment Path
- **Date**: 2026-11-27
- **Status**: ACCEPTED (User-approved security trade-off; supersedes nothing — DEC-008/DEC-010 still apply)
- **Context**: Passive anti-spoofing weights remain on licensing hold (`KI-08`), so the real pipeline could never reach `BIOMETRIC_APPROVED` and no biometric payment could succeed. The client also chose both comparison images (fixture IDs), which would become a bypass once auto-approval existed.
- **Decision**:
  1. The server issues a CSPRNG head-turn challenge (`LEFT`/`RIGHT`/`CENTER`, length 5, 120 s TTL, max 3 attempts). The client uploads one raw video answering it (`PUT .../liveness/video`), streamed to private storage with size/type/signature limits and deleted after verification or on session expiry.
  2. `ai/liveness/active_challenge.py` checks the ordered yaw sequence (YuNet 5-point nose/eye ratio, hysteresis), single-face frames, and SFace identity consistency across frames. The selfie reference frame comes from that video, so the client can no longer pick the comparison image.
  3. New setting `BEA_LIVENESS_POLICY`: `strict_pad` (default, fail-closed, unchanged behaviour) or `active_challenge`. Only under `active_challenge` may the adapter return `APPROVED`, and the payment policy accept `temporal_liveness.method == "ACTIVE_CHALLENGE"` with PAD `UNAVAILABLE`.
  4. Identity uses OpenCV's published SFace cosine threshold `0.363` (`BEA_IDENTITY_MATCH_THRESHOLD`), labelled as a vendor default, not calibrated.
- **Limitations (must be disclosed in the demo)**: this is NOT presentation-attack detection. It does not defeat a replayed matching recording, real-time deepfakes/reenactment, 3D masks, or camera/video injection. Yaw thresholds (0.20 / 0.08) are uncalibrated geometric heuristics, and no real head-turn video has been tested yet.
- **Replay guess rate (computed)**: extra CENTER segments are tolerated (natural head swings pass through centre), so one pre-recorded video of the victim that pauses at centre between turns matches every challenge with the same LEFT/RIGHT order. Worst case per attempt: length 4 = 3/14 (21%; 51% over 3 attempts), **length 5 (default) = 4/30 (13%; 35% over 3 attempts)**, length 6 = 6/62 (10%; 26%). Requiring exact CENTER placement would cut this to 1/30 per attempt but is expected to raise false rejects; revisit once real recordings exist.
- **Alternatives Considered**: (a) stay fail-closed with rejection-only demo; (c) clear a licence for MiniFASNet PAD weights (still open as `KI-08`).

## DEC-016 — Flutter App at Repository Root; `front` Integrated with `feature/backend-ai`
- **Date**: 2026-11-27
- **Status**: ACCEPTED (user-requested integration; layout chosen by the mobile developer on `front`)
- **Context**: `front` (Boukhari Abdallah Yasser) moved the Flutter app to the repository root, branched from `main` before the backend/AI work. `AGENTS.md`, `.gitignore`, and the docs expected `mobile/flutter_app/`.
- **Decision**: Keep the developer's root layout (`lib/`, `test/`, `assets/`, `android/`, `ios/`, `web/`, `pubspec.yaml`). Merge `front` into `integrate/front-backend` (based on `feature/backend-ai`). Combine `.gitignore`: keep all Python, model, database, biometric-media and `.env` rules, and add root-level Flutter rules. Combine `README.md`: project overview plus the mobile run guide. Update path references in `AGENTS.md`, `docs/ARCHITECTURE.md` and `docs/REQUIREMENTS_TRACEABILITY.md`.
- **Alternatives Considered**: Moving the app into `mobile/flutter_app/` (rejected for now: it would rewrite another developer's just-published work without coordination).

## DEC-017 — Design-Connected Flow: Document Upload, Biometric Enrollment, Payment Step-Up
- **Date**: 2026-11-27
- **Status**: ACCEPTED (user decisions: Android + iOS demo targets; build step-up verification; add document upload; edit on `integrate/front-backend`)
- **Context**: The designed Flutter screens (from `front`) ran only on fake data; the connected screens were plain test UIs. Payments could only be authorised inside the KYC onboarding session (same session, before `/submit`, within 10 minutes), so "open an account, pay later" was impossible. ID documents were server fixtures chosen by the client.
- **Decision**:
  1. **ID document upload**: `PUT /kyc/sessions/{id}/documents/{side}` (raw JPEG/PNG, 8 MB cap, signature + header-dimension check before decoding, private storage). The uploaded front image is the identity anchor for the challenge match, so fixtures are not needed. Images are deleted at a final decision or on expiry.
  2. **Enrollment**: on approval the frontal challenge-frame SFace embedding is held server-side and becomes the user's active `biometric_templates` row on dossier submission. Re-enrollment deactivates the previous template.
  3. **Payment step-up**: `POST /payments/verifications` binds a fresh head-turn challenge to one payment intent (amount, currency, recipient). `PUT .../video` evaluates the challenge and matches a frontal frame against the enrolled template (threshold 0.363, uncalibrated). `POST /payments/authorize` with the `pver_` id requires APPROVED, fresh, unused and an exact intent match, and is consumed atomically with the debit.
  4. **History / status**: `GET /payments` (own payments) and `GET /biometric/enrollment`. No embeddings or similarity scores are returned on step-up.
  5. The legacy KYC-session payment path stays for backward compatibility.
- **Limitations**:
  - Every DEC-015 limitation still applies: weak liveness, not PAD, and uncalibrated thresholds.
  - Templates are stored **unencrypted** (OQ-07).
  - Sign-in is still `dev-login`; there is no real registration, PIN or biometric login.
  - Uploaded ID images are real personal biometric data: use synthetic or consented documents only.
- **Alternatives Considered**: reusing the KYC session for one payment right after onboarding (rejected: only one payment per onboarding); keeping fixture documents (rejected by the user).

## DEC-018 — MiniFASNet Passive Anti-Spoofing Accepted for Demo Use Only
- **Date**: 2026-11-27
- **Status**: ACCEPTED (user decision; partially supersedes the KI-08 HOLD in docs/LIVENESS_RESEARCH.md §7 for the hackathon demo only)
- **Context**: Spec §8.3/§11 needs a numeric liveness score; the head-turn challenge alone is pass/fail and replayable.
- **Decision**:
  - Use the MiniFASNetV2 (crop ×2.7) + MiniFASNetV1SE (crop ×4.0) ONNX exports from `yakhyo/face-anti-spoofing` (release `weights`). Sizes and SHA-256 are recorded in `ai/README.md`.
  - They run on CPU through OpenCV DNN, so no new dependency is added.
  - Preprocessing follows the reference implementation: 80×80 raw BGR, softmax, class 1 = live.
  - The two models are averaged, and the median is taken over up to 5 frontal challenge frames.
- **Limitations**:
  - Weight provenance and training data are undocumented, so this is **not** for commercial use.
  - It is not validated on our population or capture conditions, and the 0.5 threshold is uncalibrated.
  - No spoof dataset has been run yet (APCER/BPCER unknown).
  - It does not defeat 3D masks, deepfakes or camera injection.
  - If the weights are missing, every liveness decision fails closed (RETRY / `PAD_UNAVAILABLE`).
- **Alternatives Considered**: challenge-only score (weaker, replayable); waiting for a cleared commercial PAD (blocks the demo).

## DEC-019 — Staged Biometric Pipeline and Decision Engine (Spec §7 / §11)
- **Date**: 2026-11-27
- **Status**: ACCEPTED (user decisions: liveness = challenge + passive PAD; selfie = best challenge frame; scores visible to staff only)
- **Decision**:
  1. `ai/pipeline/biometric_pipeline.py` implements spec §7 as explicit, recorded stages:
     - ID branch: detection (main portrait; a secondary face < 30% of its area is ignored as a ghost image) → image quality (document profile) → crop → alignment → embedding.
     - Live branch: active challenge → detection → quality (selfie profile) → crop → alignment → **liveness** → embedding (averaged over up to 5 frontal frames).
     - Then cosine similarity → decision engine.
  2. `ai/pipeline/decision_engine.py` implements spec §11:
     - Rules, in this order: a failed liveness gate → FAIL; missing evidence → RETRY; quality < `minimum_quality` → RETRY; liveness < threshold → FAIL; similarity < threshold → FAIL; otherwise PASS.
     - The output is the spec §6.1 JSON plus thresholds and a `thresholds_calibrated=false` flag.
  3. **Liveness score**: the active challenge is a hard gate (must PASS), and the numeric `liveness_score` is the passive PAD score.
  4. **Public API**: the backend keeps its public status and reason codes so the app doesn't break. It maps MATCH → `APPROVED_*`, FACE_MISMATCH → `IDENTITY_MISMATCH`, a failed challenge gate → `LIVENESS_CHALLENGE_FAILED`, and a low PAD score → `PASSIVE_LIVENESS_FAILED` (new).
  5. **Scores are admin-only**:
     - Every component `score` is stripped from client responses.
     - The full spec JSON (scores + stages) is stored server-side in `kyc_sessions.pipeline_result` (migration 0007) and in `payment_verifications.result.pipeline`, ready for the staff review portal.
  6. Thresholds are configuration (`BEA_IDENTITY_MATCH_THRESHOLD`, `BEA_LIVENESS_SCORE_THRESHOLD`, `BEA_MINIMUM_QUALITY_SCORE`), all **uncalibrated** (KI-04).
  7. `strict_pad` (the default) still never auto-decides: it gives `EVIDENCE_COLLECTED_AUTO_DECISION_DISABLED` → MANUAL_REVIEW, and step-up `PAD_REQUIRED`.
- **Quality**: quality `WARNING` (score 0.6) still sends onboarding to manual review (`QUALITY_REVIEW_REQUIRED`). A FAIL metric (score < 0.5) triggers RETRY.
- **Review hardening (2026-11-27)**:
  - **Ghost portrait:** a secondary face < 30% of the main face's area is accepted only if it is the *same person* (cosine ≥ the match threshold). Two different faces → `ID_AMBIGUOUS_MULTIPLE_FACES`.
  - **Document check:** an "ID" face covering > 20% of the image is rejected (`ID_FACE_TOO_LARGE_FOR_DOCUMENT`).
  - **Liveness gates matching:** a frame below the liveness threshold is never embedded or compared, so there is no match oracle.
  - **Anti-spoofing crop:** box shifting is ported from the reference implementation.
  - **Alignment** now consumes the crop.
  - **strict_pad:** a low passive score goes to manual review, never auto-rejection.
  - **Model and processing errors** are reported as `AI_PROCESSING_ERROR`, not as a user retake.

## DEC-020 — Product Decisions for the Production-Readiness Phases (recorded, not yet built)
- **Date**: 2026-11-27
- **Status**: ACCEPTED (user decisions during the requirements review)
- **Login**:
  - On every app launch, native iOS Face ID (iPhone passcode fallback) unlocks the Keychain, and then the AI head-turn login runs against the server.
  - **No app PIN.** This deliberately deviates from spec §23, which lists a PIN fallback.
  - After 3 AI failures the user sees a "re-verify / contact your branch" screen.
- **Accounts**:
  - A real `users` table; the login identifier is an email or a generated customer number.
  - Onboarding uses an anonymous, session-scoped token; the account is created at dossier submission.
  - **Dev login is removed entirely.** New wallets get a simulated 10 000 DZD.
- **Staff portal**:
  - React + Vite SPA for a KYC manual-review queue, with live updates over SSE.
  - Staff accounts: a CLI-seeded admin, ADMIN/REVIEWER roles, Argon2 passwords + TOTP.
- **MRZ auto-fill**: read the MRZ on the back of the card on the server with Tesseract 5 (spec P2; never blocks P0).
- **App**:
  - iOS-first, with the OS camera-permission flow (`permission_handler`) and an iOS privacy manifest.
  - The backend URL comes from per-environment `--dart-define-from-file` configs; release builds require HTTPS.
- **Build order**: pipeline (done) → accounts/login → review portal → MRZ.

### Mobile card requests · 2026-11-27

The mobile app saves the selected Mastercard on the device for a branch visit. Card controls apply to the demo card. Both use the existing secure storage, scoped by app mode and development identity. Visibility choices last only for the current visit and reset when the app loses focus. BEA lists six card products and requires branch subscription. [BEA Mastercard](https://bea.dz/mastercard)
## DEC-021 — Decoder Timestamp Tolerance for Mobile Recordings (2026-11-28)

**Context**: Real-phone challenge videos were all rejected with `UNRELIABLE_DURATION_TIMESTAMPS` (KI-11). The rule
"any estimated timestamp makes the duration unreliable" combined with comparing decoder timestamps against estimates
rejected every phone MP4 that starts with repeated 0 ms timestamps.

**Decision**: A decoder timestamp is usable when it strictly advances the decoder clock. The reliable duration is the span
between the first and last usable decoder timestamps, accepted only when at least 80 % of the sampled frames carry one.
Estimated timestamps are used for ordering only and never lengthen the measured duration. Decoding is bounded by pixel,
grab-count and wall-clock caps.

**Why not weaker**: Constant-zero and mostly-duplicate timestamp streams still fail closed; the measured duration can only
be shorter than the real one, so the minimum-duration check is not weakened.

**Status**: Implemented and unit-tested with simulated phone timestamp patterns; real-device confirmation pending.

## DEC-022 — On-device live KYC framing assistance
- **Date**: 2026-11-28
- **Status**: IMPLEMENTED
- **Decision**: Run live card-edge guidance with `document_scan` (Apple Vision on iOS and OpenCV on Android) and live face bounds with Google ML Kit. Draw actual detected geometry over the camera preview, with a clearly labeled searching/error state when no real geometry is available. Keep capture manual and leave identity/liveness approval to the existing server flow; these detectors only help position a document or face in the camera.
- **Native setup**: iOS includes the ML Kit face detector resource bundle and linker flags required by the plugin. Android camera YUV420 frames are converted to NV21 for the ML Kit face detector.
- **Validation**: `dart analyze lib`, `flutter build ios --release --no-codesign`, and `flutter build apk --release` succeed. Physical-device overlay alignment and camera behavior remain to be validated.

### Document and address review · 2026-11-28

Detect corners on each full-resolution still before cropping so preview scaling cannot shift the crop. The applicant can adjust the selected corners before confirming. The same colour JPEG supplies the review, upload and on-device text recognition. Applicants correct recognized fields and provide missing details before the biometric challenge. Dossier submission still requires server approval.

## DEC-023 — Production-Ready Real-Time Head-Turn Coaching & Release HTTP Flag (2026-11-28)

- **Context**: Calling `CameraController.takePicture()` during `startVideoRecording()` fails or stalls capture on real phones; `ApiClient` blocked non-HTTPS release URLs (`INSECURE_API_URL`) even for LAN/remote test servers; biometric login and payment step-up lacked live AI guidance.
- **Decision**:
  1. Stream downsampled upright PNG (`~280px` short side, `zlib` level 1 / BMP fallback) frames via `startImageStream` (ready) and `startVideoRecording(onAvailable: ...)` (recording) over persistent WebSocket (`STEP:<step>\n<bytes>`) with HTTP POST fallback, extended to KYC, biometric login (`/auth/login/{id}/guide`), and payment step-up (`/payments/verifications/{id}/guide`).
  2. Drive `ChallengeRecorder` step advancement with sustained AI `stepSatisfied` dwell (`>= 2` confirmations, bounded min/max hold inside `1.9s..12.5s`) and granular `QualityAssessor.metrics` coaching (`MOVE_BACK`, `CENTER_FACE`, `TURN_LESS`, `LEVEL_HEAD`, `WRONG_DIRECTION`, `pose_progress`). Account for iOS `captureVideoOutput.isVideoMirrored = true` vs Android un-mirrored frames.
  3. Add opt-in `--dart-define=REQUIRE_HTTPS=true` (`AppConfig.requireHttps`, default `false`) plus Android `network_security_config.xml` and iOS ATS local-networking exceptions so release APKs connect cleanly to HTTP test/LAN/remote servers while preserving strict HTTPS opt-in.
- **Security boundary**: Live guidance remains strictly UX coaching and never authorizes onboarding, login, or payments.

## DEC-024 — Coherent ID-First Onboarding & Combined OCR + MRZ Autofill (2026-11-28)

- **Context**: Account opening previously asked users to type `Prénom`, `Nom`, `Wilaya`, and phone OTP *before* capturing any ID card, then scanned the ID card and prompted `Nom`, `Prénom`, and residence address a second time on `AddressVerificationScreen`.
- **Decision**:
  1. Reorder `AccountOpening` (`lib/onboarding.dart`) into a coherent 4-step sequence: `Étape 1: Pièce d’identité` (capture & upload CNIBE recto/verso or passport) → `Étape 2: Informations & résidence` (single controller-backed form pre-filled from both on-device `readCardFields()` and server-side ICAO 9303 `documentMetadata['mrz_data']['fields']`) → `Étape 3: Vérification SMS` → `Étape 4: Biométrie & vivacité` (`lib/verification.dart`, `lib/connected.dart`).
  2. Remove duplicate `AddressVerificationScreen` and carry `customer_number` cleanly into `AccountReady`.
  3. Preserve document reset hygiene when switching document types (`Carte nationale` <-> `Passeport`), clearing stale ID/address fields without erasing manually entered contact preferences.

## DEC-025 — Transaction Security Pipeline: QR Payments, Transfers, Wallet (2026-11-28)

**Numbering note**: first committed as "DEC-022" (commit `b1e801a`) on `feature/ai-production-readiness`; renumbered to DEC-025 when merging `origin/main`, which already used DEC-022 to DEC-024.

**Context**: The spec (§3.2–3.3) asks for merchant QR payments, a personal QR to receive money, transfers to another user
by phone number, wallet balance and history, biometric authentication before each payment, OTP for high-value
transactions and digital receipts. The previous flow only debited a free-text `recipient_reference`: nobody was credited,
any string was accepted as a QR, and there was no risk policy.

**Decision** (team lead answers, 2026-11-28):
- Wallet consultation: session + device Face ID / Touch ID (client gate). AI face step-up on **every** payment and transfer.
- QR codes are **signed by the bank** (HMAC-SHA256, `BEA_QR_SIGNING_KEY`); merchant codes optionally fix the amount;
  personal receive codes expire after 15 minutes.
- Transfers are addressed by **phone number** (spec wording) or by the recipient's personal QR; the server returns the
  masked name ("Prénom N.") before the user authenticates. The team lead had picked customer number; the spec wins.
- Server-side intent (`txi_`) fixes counterparty, amount and required factors; the face step-up is bound to the intent id,
  so the verified operation is exactly the executed one. OTP is added at >= 50 000 DZD.
- Risk policy: 200 000 DZD per operation, 300 000 DZD per rolling 24 h, 10 operations per 10 min, 10 failed phone
  lookups per hour, balance check; flags HIGH_VALUE / NEW_RECIPIENT / FIXED_AMOUNT_QR.
- Execution is one database transaction: claim intent, consume step-up, conditional debit, credit, two ledger lines.
- Receipts show what protected the operation (factors and check statuses), never raw scores; the payee sees no security
  details of the payer.

**Not done / honest limits**: no SMS gateway (OTP returned only in development/demo, production refuses); merchants are
registered with a CLI, not a portal; limits are checked before the atomic block (a concurrent burst on SQLite is
serialised by the database, on PostgreSQL the daily-limit check would need a row lock); no push notifications; offline
mode not built. The legacy `/payments/*` routes remain for backward compatibility.

## DEC-026 — Staff Portal: Dashboard, Accounts, Transactions and Encrypted Evidence Images (2026-11-28)

**Decision** (team lead answers): staff see real ID images and video frames, kept **encrypted for 30 days**
(Fernet, `BEA_EVIDENCE_ENCRYPTION_KEY`, required outside development/demo), served only through an audited endpoint
(`EVIDENCE_VIEWED`). Raw uploads and videos are still deleted after the AI decision; the kept copy is a re-encoded JPEG
(EXIF dropped, max 1600 px documents / 720 px frames): ID recto/verso, 3 KYC challenge frames, 1 frame per payment
step-up. New ABAC permissions: `evidence:read`, `accounts:read`, `transactions:read` (SUPERVISOR all; REVIEWER evidence +
accounts; AUDITOR accounts + transactions). Dashboard numbers come only from real rows; a dev-only seed
(`python -m app.cli.demo_data seed|purge`) creates labelled synthetic customers, dossiers, merchants and double-entry
transactions, with no images, templates or AI scores. API_CONTRACT §13.

## DEC-027 — Demo Liveness Fallback Behind an Explicit Switch (2026-11-28)

**Context**: real-phone head-turn checks were failing during the app preview. `main` (57e6d550, e68f76ec) hard-coded
the challenge to PASS for any video with a face, in every environment and for onboarding, login and payments (a
static photo or a mid-video face swap passed), and the app skipped the face-check page.

**Decision** (team lead answer: "Demo switch, onboarding"): `BEA_DEMO_LIVENESS_BYPASS` (default off; the server
refuses to start with it on unless `BEA_APP_ENV` is development/demo).
- With it on, a failed head-turn challenge in **KYC onboarding** continues as PASS labelled
  `["DEMO_BYPASS", <real reasons>]`, the face match still runs, and `LIVENESS_DEMO_BYPASS_USED` is audited.
- At the team lead's request the app currently skips the face-check page (main's e68f76ec restored); the server
  accepts that submission only with the switch on, audits `DOSSIER_SUBMITTED_WITHOUT_FACE_CHECK_DEMO`, and opens the
  account as `PENDING_REVIEW` with no face template (so no AI face login and no payments for that account).
- Face login and payment step-ups never take the fallback. Accounts with `kyc_badge = PENDING_REVIEW` (also those opened
  from MANUAL_REVIEW, main a1377ed7) can receive money but cannot send it (`403 KYC_REVIEW_PENDING`).
- The switch is on in `.claude/run_backend_dev.ps1` (local) and `docker-compose.yml` (default true, dev/demo stack).

**To undo for the real demo**: set `BEA_DEMO_LIVENESS_BYPASS=false` and revert the `run()` skip in `lib/connected.dart`.
