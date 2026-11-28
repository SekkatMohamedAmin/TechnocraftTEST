# Progress Log

## 2026-11-28 — Staff portal dashboard (DEC-026), main merged, demo liveness switch (DEC-027)
- Backend: encrypted evidence store (`models/evidence.py`, migration `0012_biometric_evidence`, `services/evidence_service.py`)
  hooked before raw media deletion (ID uploads, KYC challenge video, payment step-up video); staff read models and routes
  (`services/staff_insights_service.py`, `api/v1/staff_insights.py`: dashboard, accounts, transactions, attempts, evidence);
  new ABAC permissions; dev-only demo seed (`services/demo_seed.py`, `python -m app.cli.demo_data`). `cryptography` added to
  requirements (Fernet). Tests: `tests/test_staff_insights.py`.
- Live HTTP smoke on a scratch DB (migrate → seed 40 customers / 93 transactions → staff login with TOTP → every new
  endpoint): all 200, numbers consistent, no server errors. It caught duplicate receipt references on seeded rows (fixed).
- Staff portal (`staff_portal/`): Dashboard (KPIs + inline-SVG charts, demo banner, 30 s refresh), Accounts, Transactions
  + failed attempts, encrypted evidence gallery (also in KYC detail). `npm run build` passes. Not exercised in a browser.
- Merged origin/main (6 commits: live pose confirmation, MANUAL_REVIEW onboarding with `kyc_badge` (`0013_user_kyc_badge`),
  Docker Compose stack, liveness bypasses). Main's unconditional challenge PASS replaced by the gated DEC-027 switch (the 8
  anti-fraud tests that main broke pass again); the app's face-check skip kept at the team lead's request; payments
  blocked for PENDING_REVIEW accounts. Stale MANUAL_REVIEW submit test updated to main's intended behaviour.
- Checks: backend 140 passed, AI 159 passed, staff portal build OK. Flutter not run (team lead asked not to).

## 2026-11-28 — Merged origin/main 28c4d43 (unexpected-turn handling) and repaired temporal_analyzer.py
- Took `28c4d43` (MohamedAmin): `TURN_PENDING` evidence status, enrollment template kept for MANUAL_REVIEW sessions,
  `updated_at` refreshed on every KYC state change, `applicant_ref` on challenge issue, staff portal tweaks,
  `docs/RUN_SERVERS.md`. Merged cleanly into `feature/ai-production-readiness`.
- **Bug found on main**: `ai/liveness/temporal_analyzer.py` did not compile (`IndentationError`, line 171): the per-frame
  detection block was pasted twice and the copy was partly dedented, so the temporal liveness module could not be
  imported. Repaired by deleting the accidental duplicate only (31 lines); the first copy is complete. Note: the face
  detector never returns `UNEXPECTED_TURN` (that is an active-challenge reason code), so the new checks in this file never
  fire and `TURN_PENDING` is never produced; behaviour equals the pre-commit version. MohamedAmin should apply the same
  repair on main.
- Checks: AI 156 passed, backend 127 passed, single Alembic head `0011_transactions`. No Flutter files changed.

## 2026-11-28 — Merged origin/main into feature/ai-production-readiness
- Took the teammates' finished work from `origin/main` (`aeacccb`, which already contained our timestamp, review-expiry and
  calibration commits and `origin/front`): production staff portal with ABAC (`0010_staff_abac`), live AI head-turn coaching
  over WebSocket (DEC-023), ID-first onboarding with OCR + MRZ auto-fill (DEC-024), on-device document/face framing (DEC-022).
- Collisions resolved:
  - Our transaction-pipeline decision was renumbered DEC-022 → **DEC-025** (main already used DEC-022 to DEC-024).
  - Our migration was renumbered `0010_transactions` → **`0011_transactions`** (`down_revision = 0010_staff_abac`): single
    Alembic head; full chain upgrade / downgrade / re-upgrade checked on a scratch database.
  - `lib/onboarding.dart` taken unchanged from main; the phone-field helpers used by transfers moved to `lib/transactions.dart`.
  - The old `_payWithStepUp` / `confirmConnected` stay removed (replaced by the intent flow); main's additions to them were
    ported: haptic feedback on success and the live payment guidance session (`openPaymentGuidanceSession`) during the
    intent's face check.
  - History rows keep main's entrance animation and our server-receipt tap; API_CONTRACT keeps main's §11 and our §12.
- Checks: backend 127 passed, AI 156 passed, `flutter analyze --no-pub` 0 errors (1 warning + 4 infos, all in main's files).
  `flutter test`: merged 68 passed / 8 failed vs main 44 / 12 and our branch 53 / 11; no test that passed on main fails after
  the merge (see KI-29). `flutter pub get` fetched main's new packages (ML Kit, document_scan, shaders); the desktop-plugin
  symlink step still needs Windows Developer Mode.

## 2026-11-28 — Transaction Security Pipeline (DEC-025)
- Backend: `app/security/qr_codes.py` (bank-signed QR), `app/models/transaction.py` (merchants, intents, transactions,
  ledger), migration `0011_transactions` (+ `users.phone_number`), `app/services/transaction_service.py` (7-stage pipeline),
  `app/api/v1/transactions.py`, wallet history and receive-QR routes, `python -m app.cli.merchant`.
- Account opening now stores the normalised mobile number and `first_name last_name` as `full_name`.
- Tests: `backend/tests/test_transactions.py` (22): transfers by phone, merchant QR (fixed amount), personal QR (expiry),
  tampered / foreign-key / demo QR refused, single-use step-up bound to the intent, rejected face blocks money, OTP flow
  and attempt limit, production refuses simulated OTP, limits, unenrolled payer, expiry, ownership, lookup rate limit.
  Contract and migration guards updated. Backend 125 passed.
- Docs: API_CONTRACT §12, DEC-025, REQUIREMENTS_TRACEABILITY (REQ-BANK-01, REQ-P1-02, REQ-P1-05), OQ-09 resolved.
- Flutter (connected mode; demo mode unchanged): new `lib/transactions.dart` (review built from the server intent,
  face-check result panel with liveness / face match / anti-fraud statuses, OTP dialog with a labelled demo-code banner,
  receipt "Sécurité de l’opération"), `lib/core/bank/bank_qr.dart` (routing hint only), QR scanner sends `BEAQR1.` codes to
  the server, "Mon code QR" renders the server-signed code, transfers take a phone number, history uses
  `/wallet/transactions` and opens server receipts. `BankBackend` / `ApiBankBackend` / `DemoBankBackend` extended.
- Flutter checks (`--no-pub`, pub get needs Windows Developer Mode): analyze 0 errors (6 pre-existing warnings/infos in
  untouched files; the baseline compile error in `test/connected_design_test.dart` is fixed). Tests 53 passed / 11 failed vs
  baseline 29 / 7 on an untouched checkout: no test that passed before fails now; 24 new tests pass. The 11 failures are
  6 pre-existing ones plus 5 old KYC / sign-in tests in `connected_design_test.dart` that could not compile before and are
  stale against the current splash / PIN sign-in design (KI-29). Not run on a device or against a live server.

## 2026-11-28 — Coherent ID-First Onboarding & Combined OCR+MRZ Autofill
- Reordered `AccountOpening` (`lib/onboarding.dart`) into the logical KYC sequence: `Étape 1: Pièce d’identité` (capture & upload CNIBE recto/verso or passport) → `Étape 2: Informations & résidence` (unified form pre-filled from both on-device `readCardFields()` and server `documentMetadata['mrz_data']['fields']`) → `Étape 3: Vérification SMS` → `Étape 4: Biométrie & vivacité` (`lib/connected.dart`, `lib/verification.dart`).
- Replaced the duplicate post-SMS `AddressVerificationScreen` with `TextEditingController`-backed autofill right inside Étape 2 (resetting document-derived fields cleanly when switching between Carte nationale and Passeport while retaining contact preferences). Updated `lib/preview.dart`, `test/connected_design_test.dart`, and `test/widget_test.dart` (`CustomerNumber` also forwarded to `AccountReady`).

## 2026-11-28 — Production-Ready Real-Time AI Head-Turn Coaching & Release HTTP Support (`DEC-023`)
- Fixed release HTTP API error (`INSECURE_API_URL: La version de production exige une URL API HTTPS.`): added `--dart-define=REQUIRE_HTTPS=true` opt-in (`AppConfig.requireHttps`, default `false`) in `lib/core/config/app_config.dart` and `lib/core/network/api_client.dart`, Android `android/app/src/main/res/xml/network_security_config.xml` + `AndroidManifest.xml` cleartext support for LAN/remote test servers, and iOS `NSAllowsLocalNetworking` / ATS updates in `ios/Runner/Info.plist`.
- Upgraded AI live guidance (`ai/liveness/live_guidance.py`): inspects `QualityAssessor.metrics` directly to emit accurate `CENTER_FACE`, `MOVE_BACK`, `MOVE_CLOSER`, `IMPROVE_LIGHTING`, `TURN_LESS`, `LEVEL_HEAD`, `HOLD_STEADY`, `WRONG_DIRECTION`, and normalized `pose_progress`.
- Unified and extended backend guidance (`backend/app/api/v1/liveness_guidance.py`, `kyc.py`, `auth.py`, `payments.py`) to serve `POST` and `WS` real-time coaching (supporting `STEP:<step>\n<bytes>` binary frames) across KYC onboarding, biometric login, and payment step-up, keeping OpenAPI and `docs/API_CONTRACT.md` synced.
- Replaced unsafe `takePicture()` polling in `lib/features/liveness/challenge_recorder.dart` with `CameraImage` streaming (`startImageStream` before recording and concurrent `startVideoRecording(onAvailable: ...)` with device fallback), upright pure-Dart PNG/BMP frame encoding (`lib/core/camera/frame_encoder.dart`), persistent WebSocket + HTTP fallback (`lib/core/bank/api_bank_backend.dart`, `lib/core/network/ws_client.dart`), haptic + color/progress coaching HUD, and AI-confirmed dwell progression bounded inside `[1.9s, 12.5s]` (accounting for iOS front-camera `isVideoMirrored`).
- Wired `guidanceSession` into KYC onboarding, payment step-up (`lib/connected.dart`), and biometric login (`lib/features/auth/login_screen.dart`), and added unit/API tests (`ai/tests/test_live_guidance.py`, `backend/tests/test_live_guidance_api.py`, `test/api_client_test.dart`, `test/frame_encoder_test.dart`).

## 2026-11-28 — Document crop and address review (`origin/front`)
- Integrated still-image cropping and native text readers with account opening, including adjustable 4-corner handles (`CardCropFrame`) and full-resolution crop before upload/OCR (`cb6daec`).
- Mobile teammate verification on `origin/front`: focused Flutter tests (`card_scan_test.dart`, `connected_design_test.dart` subsets), Android release and unsigned iOS release builds succeeded; physical-phone capture remains unverified.

## 2026-11-28 — Live document and face framing guides (`origin/front`)
- Added live image-stream document edge detection and stabilized corner overlays for ID recto/verso and passport scans; added on-device ML Kit face detection that moves the selfie oval around the detected face. Empty detections show a searching state; detector errors are explicitly surfaced. Captures remain manual and still use the camera's full-resolution still photo.
- Added Android YUV420 → NV21 frame conversion for ML Kit and platform-specific camera rotation/preview mapping. Added the iOS face-detector resource bundle, SPM resolution pins, and required linker flags.
- Mobile teammate verification on `origin/front`: `dart analyze lib` had no errors; `flutter build ios --release --no-codesign` and `flutter build apk --release` succeeded. Physical-device camera alignment/runtime detection remains unverified.

## 2026-11-28 — Captured document photos in onboarding preview (`origin/front`)
- Kept accepted recto, verso, and passport image bytes in the onboarding screen state and replaced sample preview images with those captures; side cards show thumbnails.
- Switching document type and restarting an expired KYC session clear the captured previews. No API contract or image-retention behavior changed.

## 2026-11-28 — Connect mobile app to deployed BEA server (`origin/front`)
- Connected existing-account login to server challenge, video upload, and biometric verification routes, alongside the checked-in FastAPI Phase 2 routes.

## 2026-11-28 — Production Staff Operations Portal (`feature/staff-portal-prod`)
- Added ABAC attributes (`role` in `ADMIN|SUPERVISOR|REVIEWER|AUDITOR`, `department`, `wilaya_scope`, `clearance_level`, `permissions`) via Alembic `0010_staff_abac` and `require_staff_permission()`.
- Added staff agent provisioning & management (`GET/POST /api/v1/staff/agents`, `PATCH /api/v1/staff/agents/{staff_id}`), full search/filter/sort on `/kyc/queue`, `/audit/events`, and `/logins`, plus real-time onboarding & biometric login telemetry (`GET /api/v1/staff/telemetry/summary`, SSE `/api/v1/staff/telemetry/stream`).
- Upgraded `staff_portal/` React SPA with 5 ABAC-gated views: Live Onboardings & Logins, KYC Review & In-Depth AI Layer Inspector, Biometric Logins, Agents & ABAC, and Audit Log (`tsc -b && vite build` passing, backend `96 passed`).

## 2026-11-28 — Threshold Calibration Tooling for a Consented ENSIA Collection
- Decision (team lead): calibrate thresholds on a consented in-house collection; no public dataset is lawful and
  representative of Algerian customers (web search found only web-scraped sets such as FAGE_v2).
- Added `docs/CONSENTED_COLLECTION_PROTOCOL.md` (legal gate incl. Law 18-07 / ANPDP check, pseudonymous codes,
  encrypted storage, retention to 2027-03-31, capture plan: printed portrait, selfies, head-turn videos, print and
  screen-replay attacks, sample-size table) and `docs/forms/CONSENT_FORM_FR.md`.
- Added `ai/evaluation/calibrate.py`: manifest consent gate (signed, not withdrawn, scopes; unlisted folders are never
  read), participant-disjoint 50/50 split, threshold at target FAR (1 %, 0.1 %) / APCER (5 %, 10 %) chosen on the
  calibration half with a rule-of-three guard, single test scoring, participant-level bootstrap 95 % CIs, attack-type
  and self-declared subgroup breakdowns, failure-to-acquire counts.
- Tests: `ai/tests/test_calibrate.py` (13). They caught a rounding bug in the first draft (threshold rounded back
  onto the last allowed impostor score, giving FAR 1.1 % for a 1 % target). AI suite 155 passed. CLI smoke-run with
  real YuNet/SFace/MiniFASNet on the MIT synthetic portraits: runs end to end, correctly proposes no threshold.
- `.gitignore`: `data/consented/`, `ai/evaluation/results/consented/`, `.claude/`, `config/dev.json`.
- Not done: no participant has been recorded; thresholds unchanged (0.363 / 0.5 / 0.5).

## 2026-11-28 — Manual-Review Sessions No Longer Expire Before a Decision (review H1)
- Bug on `main`: the applicant's app polling a session in `MANUAL_REVIEW` after the 30-minute TTL flipped it to `EXPIRED`
  and purged its media and enrollment template, so reviewers could not decide; an approval also kept the old
  `expires_at`, so the applicant's next call expired the approved session before dossier submission.
- Fix: `kyc_service._is_expired()` exempts `SUBMITTED` and holds `MANUAL_REVIEW` for `manual_review_retention_days`
  (default 7, `BEA_MANUAL_REVIEW_RETENTION_DAYS`); `staff_service.decide_kyc_session()` resets `expires_at` on APPROVE and
  calls the new `kyc_service.purge_session_biometrics()` on REJECT; the decision route passes the request settings.
- Tests: new `backend/tests/test_manual_review_expiry.py` (8 tests; 6 failed before the fix). Backend 103 passed.

## 2026-11-28 — AI Layer: Mobile MP4 Timestamp Fix (KI-11) and Decoder Caps (KI-18)
- Base switched to the teammate's `origin/main` (347cbb2) on branch `feature/ai-production-readiness`; the previous local
  phase 2/3 work is kept unpushed on `backup/rami-local-phase2-3`.
- Root cause of 6/6 real-phone `UNRELIABLE_DURATION_TIMESTAMPS` rejections: `iter_sampled_video_frames()` compared each
  decoder timestamp with the last *yielded* timestamp, which included estimates. Phone MP4s start with repeated 0 ms
  timestamps (edit lists / B-frames) and then restart the clock; the estimate ran ahead and no later decoder timestamp
  could catch up, and any single estimate failed the whole clip.
- Fix (`ai/liveness/video_decoder.py`): usable = strictly advances the decoder clock; estimates are anchored on the last
  decoder timestamp; yielded timestamps stay strictly increasing; duration is the span between decoder timestamps and
  needs >= 80 % decoder coverage (`min_decoder_timestamp_ratio`). Estimates can never lengthen the duration.
- Caps: `max_frame_pixels` (3840x2160, `VIDEO_TOO_LARGE`), `max_grabbed_frames` (7 200) and `max_decode_seconds` (20 s)
  (`DECODE_BUDGET_EXCEEDED`), decoder span > `max_duration_seconds` (`VIDEO_TOO_LONG`). The stream summary now reports
  `decoder_timestamp_count` / `estimated_timestamp_count`.
- Tests: new `ai/tests/test_video_timestamps_mobile.py` (9 tests; 7 failed before the fix). AI suite 142 passed, backend 95 passed.
- Not verified with real phone recordings yet.

## 2026-11-28 — Real-Time AI Active-Challenge Guidance (REST + WebSocket + Flutter)
- Added `ai/liveness/live_guidance.py` (`evaluate_live_guidance_frame`) reusing `FaceDetector`, `QualityAssessor`, `compute_yaw_ratio`, and `classify_pose` to emit UX coaching hints (`NO_FACE`, `MULTIPLE_FACES`, `MOVE_CLOSER`, `IMPROVE_LIGHTING`, `TURN_LEFT`/`TURN_RIGHT`/`FACE_CENTER`, `TURN_MORE`, `STEP_COMPLETE`).
- Added `LiveGuidanceResponse` (`schemas/kyc.py`), `RealAIVerificationAdapter.guide_liveness_frame()` (`verification_adapter.py`), and `POST` + `WS /api/v1/kyc/sessions/{session_id}/liveness/guide` (`api/v1/kyc.py`).
- Wired Flutter `ChallengeRecorder` (`lib/features/liveness/challenge_recorder.dart`) via `BankBackend.guideLivenessFrame()` (`lib/connected.dart`) to display live coaching messages on the camera preview.
- Added `ai/tests/test_live_guidance.py` and `backend/tests/test_live_guidance_api.py`, and documented the contract in `docs/API_CONTRACT.md` and `docs/AI_PIPELINE.md`.

## 2026-11-28 — Phase 4 Complete (DEC-020: Server-Side ICAO 9303 MRZ OCR)
- Added `ai/ocr/mrz.py` (ICAO 9303 TD1 3x30 & TD3 2x44 parser with 7-3-1 check-digit validation) and `ai/ocr/tesseract_mrz.py` (OpenCV MRZ band ROI preprocessing + Tesseract 5 subprocess invocation with graceful `UNAVAILABLE` fallback when `tesseract` is not installed).
- Integrated best-effort MRZ extraction into `kyc_service.attach_document_image()` (attaching `document_metadata["mrz_data"]` when all required document sides are uploaded) and updated `docs/API_CONTRACT.md`.
- Cleaned up leftover merge conflict markers in `docs/DECISIONS.md`.
- Added `ai/tests/test_mrz_ocr.py` and `backend/tests/test_mrz_integration.py`.

## 2026-11-28 — Phase 2 & Phase 3 Complete (DEC-020: Accounts, Biometric Login & Staff Review Portal)
- Verified AI test suite (`121 passed`) after downloading and SHA-256 verifying `MiniFASNetV2.onnx` and `MiniFASNetV1SE.onnx` in `ai/models/`.
- Completed Phase 2 backend: `users` & `login_verifications` (`0008_users_and_biometric_login`), onboarding-scoped JWTs, `BEA-XXXXXXXX` customer numbers, biometric Face ID login challenge/verify with 3-attempt lockout (`test_accounts_and_biometric_login.py`).
- Completed Phase 3 Staff Review Portal:
  - Backend: `StaffUser` model (`0009_staff_users`), `kyc_sessions` review columns, `scrypt` + RFC 6238 TOTP (`staff_crypto.py`), CLI seeding (`python -m app.cli.seed_staff`), JWT isolation (`token_use="staff"`), and 8 `/api/v1/staff/*` endpoints including SSE `/kyc/queue/stream`, `pipeline_result` detail inspection, approve/reject decisions, audit events, and `ADMIN`-only customer unlock.
  - Frontend: React + TypeScript + Vite SPA in `staff_portal/` (`npm run build` passing via `tsc -b && vite build`).
  - Updated `docs/API_CONTRACT.md`, `backend/tests/test_migrations.py`, `backend/tests/test_api_contract.py`, and added `backend/tests/test_staff_portal_api.py`.

## 2026-11-26 — Infrastructure Adaptation: CPU-First Local + Optional Kaggle Workflow
- Adapted development and evaluation workflow for 16 GB RAM CPU-first local execution (no CUDA, PyTorch GPU, or `onnxruntime-gpu`), using **OpenCV DNN CPU** for the initial YuNet + SFace prototype.
- Created `notebooks/README.md` establishing that exploratory/Kaggle notebooks live in `notebooks/` while all reusable AI logic stays in `ai/`.
- Updated `ai/requirements.txt` to minimal CPU-only packages (`numpy`, `opencv-python`, `pytest`, `psutil`).
- Added reproducible CPU benchmark requirements (model load time, inference latency, processing time per image, RAM usage) and Kaggle CPU compatibility to `docs/DEVELOPMENT_WORKFLOW.md` and `docs/TESTING_AND_EVALUATION.md`.
- Recorded `DEC-013` in `docs/DECISIONS.md` and updated `project_memory/TECHNICAL_CONTEXT.md` and `project_memory/NEXT_ACTIONS.md`.
- Held off installing Python 3.12, packages, and model weights pending user approval.

## 2026-11-26 — Task 01: Finalize KYC Decisions & Investigate Biometric Stack
- Resolved open product/architecture questions (`OQ-02`, `OQ-05`, `OQ-08`) and recorded `DEC-007` through `DEC-012`.
- Updated `docs/` (`PROJECT_OVERVIEW.md`, `REQUIREMENTS_TRACEABILITY.md`, `AI_PIPELINE.md`, `API_CONTRACT.md`, `ARCHITECTURE.md`, `SECURITY_AND_PRIVACY.md`, `OPEN_QUESTIONS.md`) and created `docs/MODEL_SELECTION.md`.
- Scaffolded `ai/` directory structure and `data/synthetic/`.

## 2026-11-26 — Task 00: Project Initialization, Engineering Standards & Agentic Workspace
- Inspected repository and read `src/TECHNOCRAFT ENSIA × BEA.pdf` (v1.0).
- Created `AGENTS.md`, `GEMINI.md`, updated `README.md`, and initialized `docs/` and `project_memory/`.

## 2026-11-27 — Environment Setup Complete (Python 3.12 + CPU-Only `ai/.venv`)
- Installed Python `3.12.10` x64 alongside global Python `3.14.4` (`PrependPath=0`; global `python` remains `3.14.4`).
- Created isolated `ai/.venv` (186.48 MB) and installed `ai/requirements.txt`: `numpy 2.2.6`, `opencv-python 4.11.0.86`, `pytest 8.4.2`, `psutil 6.1.1`.
- Verified `pip check` (`No broken requirements found.`), `FaceDetectorYN: True`, `FaceRecognizerSF: True`, `DNN_BACKEND_OPENCV: 3`, `DNN_TARGET_CPU: 0`, `CUDA devices: 0`, and minimal imports (`cv2, numpy, psutil, pytest, ai`).
- Added `.gitignore` to exclude `.venv/`, `__pycache__/`, and large model binaries.

## 2026-11-27 — CPU Benchmark Adapted for Intel Core i5-4310M (2C/4T, 2.70 GHz, 16 GB RAM)
- Updated `docs/TESTING_AND_EVALUATION.md`, `project_memory/TECHNICAL_CONTEXT.md`, and `project_memory/NEXT_ACTIONS.md` with hardware-specific benchmark rules: sequential inference first, separate init vs. warm-up avg/p95 latency, `320x320` vs. `640x640` resolution checks, RAM RSS tracking, small local batches (with Kaggle CPU fallback for larger evaluations), and sampled frames for video liveness.

## 2026-11-27 — Task 02: Milestone 1 Complete (CPU-First YuNet + SFace Detection & Matching)
- Downloaded and SHA-256 verified `face_detection_yunet_2023mar.onnx` (232,589 bytes, MIT) and `face_recognition_sface_2021dec.onnx` (38,696,353 bytes, Apache 2.0) in `ai/models/`.
- Downloaded 3 MIT-licensed public test portraits (`person_a_1.jpg`, `person_a_2.jpg`, `person_b_1.jpg`) into `data/synthetic/`.
- Implemented `ai/detection/face_detector.py`, `ai/recognition/face_recognizer.py`, `ai/matching/similarity.py`, `ai/pipeline/match_experiment.py`, `ai/evaluation/benchmark_cpu.py`, and `ai/README.md`.
- Implemented 10 tests in `ai/tests/` (`test_face_detector.py`, `test_face_recognizer.py`, `test_similarity.py`, `test_match_experiment.py`) — all `10 passed in 7.11s`.
- Ran sequential CPU benchmark on Intel Core i5-4310M: `640x640` pair total avg `196.29 ms` (p95 `230.94 ms`), RSS `154.51 MB`, same-person cosine similarity `0.7099` vs. different-person `0.0451`. Observed that `320x320` missed the face in `person_b_1.jpg` (`2204x970` wide shot).
- Updated `docs/REQUIREMENTS_TRACEABILITY.md`, `project_memory/CURRENT_STATE.md`, `project_memory/NEXT_ACTIONS.md`, and `project_memory/KNOWN_ISSUES.md`.

## 2026-11-27 — Task 03: Milestone 1.5 Complete (Detection Robustness & Evaluation Framework)
- Diagnosed `320x320` miss on `person_b_1.jpg` (`970x2204`, `ar=0.440`): square `squash` resize distorted aspect ratio by `2.27x`, dropping YuNet confidence from `0.9344` to `0.89984` (below `0.90`).
- Implemented `preprocess_for_detection()` in `ai/detection/face_detector.py` with `aspect_dynamic` (default) and `letterbox` modes; `person_b_1.jpg` now detects at `320` (`score=0.9109`) and `640` (`score=0.9265`).
- Expanded `ai/tests/test_face_detector.py` (aspect ratios, small/large faces, severe blur, multiple/no/invalid faces) and added `ai/tests/test_evaluate.py` — all `18 passed in 3.53s`.
- Implemented `ai/evaluation/evaluate.py` (multi-identity pairing, ROC/AUC, FAR/FRR sweep, EER, identity-disjoint splitting); verified on `data/synthetic/` (`PENDING_DATA`, `eer: null` suppressed).
- Extended `ai/evaluation/benchmark_cpu.py` to 3 warm-up + 100 sequential runs (`avg`, `median`, `p95`, `std`, RSS); `640x640` `aspect_dynamic` averaged `155.49 ms` / p95 `204.95 ms` per pair (`146.18 MB` RSS).

## 2026-11-27 — Task 04: Correctness Audit Complete (24/24 Tests Passing)
- Audited `face_detector.py`, `face_recognizer.py`, `similarity.py`, `evaluate.py`, and `benchmark_cpu.py`.
- Added explicit numeric-dtype guard in `ai/matching/similarity.py` (`np.issubdtype(..., np.number)`).
- Diagnosed `320x320` benchmark variance via order-swapped controlled run (`320_then_640` vs `640_then_320`): `320x320` median (`126.07 ms`) is faster than `640x640` (`157.74 ms`), and first-block CPU/threadpool ramp + OS jitter caused the higher `320x320` p95/std. Added `opencv_threads` logging and `warmup_runs=5` default to `benchmark_cpu.py`.
- Added 6 audit tests (coordinate round-trip & letterbox consistency, consecutive mixed dimensions/landscape, alignment invariance across preprocessing modes, NaN/Inf/bool/scale-invariance similarity tests, overlapping ROC/EER & threshold direction, exact pair counts) — **`24 passed in 6.74s`**.
- Documented `MIN_IDENTITIES_FOR_EER`/`MIN_PAIRS_PER_CLASS_FOR_EER` structural-guard limitation in `docs/TESTING_AND_EVALUATION.md`.

## 2026-11-27 — Task 05: Milestone 2A Complete (Face Image Quality Assessment)
- Implemented `ai/quality/quality_assessor.py` (`QualityAssessor`, `QualityMetric`, `QualityResult`) with rule-based checks for bbox dimensions, relative face size, canonical `112x112` Laplacian sharpness, luminance brightness, 5-pt landmark roll/yaw proxy, and boundary visibility, returning `ACCEPTABLE`, `RETAKE_REQUIRED`, or `REVIEW` without arbitrary weighted scores.
- Integrated optional `quality_assessor` gate (with `allow_unacceptable_quality` diagnostic flag) into `ai/pipeline/match_experiment.py`.
- Added 7 deterministic and integration tests in `ai/tests/test_quality.py` — full suite: **`31 passed in 4.52s`**.
- Benchmarked on Intel Core i5-4310M (`--warmup 5 --runs 100`): standalone quality avg `1.037 ms` (med `0.835 ms`, p95 `1.818 ms`); quality-gated pair `640x640` avg `146.58 ms` (med `120.88 ms`, RSS `153.03 MB`).

## 2026-11-27 — Task 06: Milestone 2B (Passive Anti-Spoofing Research & Liveness Framework)
- Audited `MiniFASNetV2`, `MiniFASNetV1SE` (`minivision-ai/Silent-Face-Anti-Spoofing`, Apache-2.0 code, undocumented training-data provenance), and `anti-spoof-mn3` (Intel OMZ, MIT weights trained on non-commercial `CelebA-Spoof`). Marked all three as HOLD pending legal review; no unverified weights downloaded.
- Verified `onnxruntime-1.32.0-cp312-win_amd64` CPU wheel availability via `pip install --dry-run onnxruntime`.
- Documented findings in `docs/LIVENESS_RESEARCH.md` and `docs/MODEL_SELECTION.md`.
- Implemented `ai/liveness/` interfaces (`types.py`), CPU video frame sampler (`video_sampler.py` for 1/3/5/10 frames + redundant-frame filtering), PAD metrics (`evaluation.py`: APCER, BPCER, ACER), and unit tests (`ai/tests/test_liveness_framework.py`).

## 2026-11-27 — Task 07: Milestone 3A Complete (FastAPI Backend Skeleton & KYC Session Management)
- Created isolated `backend/.venv` (Python 3.12.10) with FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic, HTTPX, and Pytest.
- Implemented `backend/app/` modular structure (`core/`, `db/`, `models/`, `schemas/`, `api/v1/`, `services/`, `ai/verification_adapter.py`) and `alembic/versions/0001_initial_kyc_tables.py` (`kyc_sessions`, `audit_events`).
- Implemented server-authoritative 8-state KYC lifecycle (`CREATED`..`EXPIRED`), strict `extra="forbid"` schemas rejecting forged `verified`/`state` fields, session expiry (`410`), and `AuditEvent` logging.
- Verified `pip check`, `alembic upgrade head`, and `pytest backend/tests -v`.
- Updated `README.md`, `docs/BACKEND_DESIGN.md`, `docs/API_CONTRACT.md`, `docs/SECURITY_AND_PRIVACY.md`, `docs/REQUIREMENTS_TRACEABILITY.md`, and `project_memory/`.

## 2026-11-27 — Task 08: Milestone 3B Complete (FastAPI ↔ Real AI Verification Integration)
- Installed CPU-only `numpy 2.2.6`, `opencv-python 4.11.0.86`, `psutil 6.1.1` in `backend/.venv`.
- Implemented `backend/app/ai/fixture_registry.py` (allowlisted fixture IDs, path-traversal/size/format guards, no exposed filesystem paths) and `RealAIVerificationAdapter` in `backend/app/ai/verification_adapter.py` (reusing app-level YuNet + QualityAssessor + SFace behind a sequential `threading.Lock()`).
- Updated `backend/app/schemas/kyc.py`, `backend/app/services/kyc_service.py`, `backend/app/main.py`, and `backend/app/api/v1/kyc.py`: `EVIDENCE_COLLECTED`, `INSUFFICIENT_EVIDENCE`, and `PROCESSING_ERROR` all route to `MANUAL_REVIEW` (never `BIOMETRIC_APPROVED`).
- Added `backend/tests/test_ai_integration.py` and updated `test_kyc_api.py` — **`10 passed in 4.49s`**.
- Measured 10 sequential requests on i5-4310M: `model_load_ms=131.95 ms`, warm API median `261.14 ms` (AI `234.41 ms`), RSS `80.43 → 185.52 MB`.

## 2026-11-27 — Task 09: Milestone 3C Complete (JWT Auth, Session Ownership & Security Boundary)
- Installed `PyJWT 2.15.1` in `backend/.venv` and implemented `backend/app/security/` (`jwt.py`, `users.py`, `deps.py`) + `backend/app/api/v1/auth.py` (`POST /api/v1/auth/dev-login`, disabled by default).
- Added `owner_user_id` to `KYCSession` via Alembic migration `0002_add_session_owner.py`; enforced `401`/`403`/`404` ownership checks on all `/api/v1/kyc/sessions/*` endpoints and logged `UNAUTHORIZED_ACCESS_ATTEMPT` in `audit_events`.
- Added `BEA_BIOMETRIC_FIXTURES_ENABLED=false` default security boundary in `Settings` and `RealAIVerificationAdapter`.
- Added `backend/tests/test_auth_and_ownership.py` and updated `conftest.py`, `test_kyc_api.py`, `test_ai_integration.py` — **`14 passed in 5.81s`**.
- Ran 40-request warm sequential benchmark on i5-4310M: `API_verify` med `203.76 ms` (p95 `765.79 ms`), `AI_pipeline` med `167.74 ms` (p95 `338.35 ms`), `Fixture_decode_2x` med `22.27 ms`, RSS `80.99 → 122.17 → 191.12 MB`.

## 2026-11-27 — Task 10: Liveness / PAD Research, Decision Gate & RSS Diagnostic
- Completed rigorous licensing, technical, threat-model, and dataset audit in `docs/LIVENESS_RESEARCH.md` and `docs/MODEL_SELECTION.md`.
- Classified `MiniFASNetV2`, `MiniFASNetV1SE`, and `anti-spoof-mn3` as `HOLD — LEGAL UNCERTAINTY`; classified `CelebA-Spoof`, `OULU-NPU`, `Replay-Attack`, `CASIA-FASD`, `LCC-FASD`, and `NUAA` as `EVALUATION ONLY — NOT PRODUCTION DATA`.
- Decision: **Option B** — keep `passive_anti_spoofing = UNAVAILABLE` and `BIOMETRIC_APPROVED` disabled; do not integrate unverified/legally-uncertain weights.
- Ran `0 → 1 → 10 → 25 → 50 → 100` sequential RSS diagnostic on `RealAIVerificationAdapter` + `TestClient`: `81.34 → 122.49 → 183.90 → 185.65 → 185.71 → 186.06 → 186.28 MB` — RSS stabilizes flat; no memory leak established.

## 2026-11-27 — Task 11: Milestone 3D Complete (Simulated Wallet & Secure Payment Authorization)
- Added `Wallet` and `Payment` ORM models (`Numeric(14, 2)` Decimal, non-negative balance constraint) and Alembic migration `0003_wallet_and_payments.py` (making `audit_events.session_id` nullable with `actor_user_id`, `resource_type`, `resource_id`).
- Implemented `wallet_service.py`, `payment_policy.py` (`DefaultPaymentAuthorizationPolicy` with ownership, freshness, and authoritative biometric gate), `payment_service.py` (atomic single-transaction debit + `with_for_update()` + conditional `WHERE balance >= amount`), `GET /api/v1/wallet`, and `POST /api/v1/payments/authorize`.
- Added `backend/tests/test_wallet_and_payments.py` covering auth, wallet isolation, Decimal validation, forgery rejection, cross-user session ownership (`403`), freshness (`409`), high-similarity biometric payment blocking (`409 BIOMETRIC_VERIFICATION_INSUFFICIENT`), and concurrent double-spend protection (`ThreadPoolExecutor`).

## 2026-11-27 — Task 3E-A Complete (API Contract Reconciliation & Flutter Integration Readiness)
- Audited live FastAPI `app.openapi()` (`3.1.0`), routers, Pydantic v2 schemas, Alembic migrations (`0001..0003`), and `ai/` module against all repository docs.
- Rewrote `docs/API_CONTRACT.md` to match the 10 implemented endpoints, exact `extra="forbid"` request/response schemas, `KYCState` transitions, fixture-only limitations, nested `VerificationOutcomeResponse`, simulated `DZD` wallet/payment `409` behavior, and Flutter LAN/emulator integration guide.
- Reconciled `docs/BACKEND_DESIGN.md`, `backend/README.md`, `README.md`, `docs/REQUIREMENTS_TRACEABILITY.md`, and `project_memory/` (`CURRENT_STATE.md`, `TECHNICAL_CONTEXT.md`, `NEXT_ACTIONS.md`, `KNOWN_ISSUES.md`).
- Added `backend/tests/test_api_contract.py` to verify OpenAPI routes, strict `additionalProperties: false` request schemas, response fields, and `KYCState` enum against `docs/API_CONTRACT.md`.

## 2026-11-27 — Task 3E-B Complete (Security Hardening & Migration Verification)
- Implemented one-time verification session replay protection (`DEC-014`, Alembic `0004_payment_replay_protection`): added `payment_consumed_at` and `payment_consumed_by_payment_id` to `KYCSession`, rejected consumed sessions (`409 VERIFICATION_SESSION_ALREADY_CONSUMED`) in `DefaultPaymentAuthorizationPolicy`, and atomically claimed the session inside `authorize_payment()` so insufficient-balance/rejected attempts roll back without consuming the session.
- Added `backend/tests/test_migrations.py` verifying isolated `alembic upgrade head` (`0004`), schema/FK/index/check-constraint integrity, and `downgrade("base")` → `upgrade("head")` roundtrip without touching `backend/bea_kyc.db`.
- Fixed `kyc_service.create_session()` / `api/v1/kyc.py` to use injected `cfg: Settings = Depends(get_settings)` and added custom TTL regression test in `test_kyc_api.py`.
- Verified `26 passed` in `backend/tests/` and `pip check` clean.

## 2026-11-27 — Fix: Standardized Backend Imports to `app.*`
- Replaced `backend.app.*` imports with `app.*` across 28 files in `backend/app/`, `backend/alembic/env.py`, and `backend/tests/`.
- Added `backend/.venv/Lib/site-packages/bea_paths.pth` (`..\..\..\..` and `..\..\..`) so standalone `ai.*` and `app.*` resolve cleanly from `backend/` or repo root without `sys.path` manipulation.
- Verified `.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000` from `backend/`, `/health` (`200`), `/docs` (`200`), `/openapi.json` (10 routes), `pytest` (`26 passed`), and `pip check`.

## 2026-11-27 — AI Task 12 Complete (Video Evidence Processing & Temporal Analysis)
- Implemented streaming, memory-safe CPU video decoding & validation in `ai/liveness/video_decoder.py` (`validate_video_file`, `iter_sampled_video_frames` via `cap.grab()`/`cap.retrieve()`, timestamp preservation, explicit error codes).
- Implemented `ai/liveness/temporal_analyzer.py` (`analyze_video_temporal_evidence`) running YuNet + `QualityAssessor` per sampled frame, measuring face-presence consistency and observable 2D bbox/landmark geometry changes without claiming PAD, 3D head-pose, or `LIVE`/`SPOOF`.
- Added 8 comprehensive unit/integration tests in `ai/tests/test_video_temporal.py` (`46 passed in 8.34s` across `ai/tests/`, `pip check` clean).
- Benchmarked 3.0s @ 30fps `480x480` video (`max_sampled_frames=6`) in `ai/evaluation/benchmark_video_cpu.py`: end-to-end avg `533.662 ms` (med `382.644 ms`, p95 `1171.458 ms`), peak RSS `70.38 MB`.

## 2026-11-27 — Task 12A Complete (Independent Audit of Video Processing & Temporal Evidence)
- Audited `video_decoder.py`, `temporal_analyzer.py`, `test_video_temporal.py`, and `benchmark_video_cpu.py`.
- Fixed 4 defects: (1) VFR/unreliable `CAP_PROP_FRAME_COUNT <= 0` and lying-header EOF duration checks in `validate_video_file`/`iter_sampled_video_frames`; (2) monotonic timestamp fallback when `CAP_PROP_POS_MSEC` is non-monotonic/missing; (3) `validate_video_file` time included in `decode_ms`; (4) raised `min_face_presence_ratio` to `0.75` and blocked `PASS` on partial `DETECTOR_ERROR` in `temporal_analyzer.py`.
- Added 2 multi-case edge regression tests in `ai/tests/test_video_temporal.py` (`48 passed in 9.26s`, `pip check` clean).

## 2026-11-27 — Task 12A-Final Complete (Decoder Verification & Memory Sync)
- Added `timestamp_source` (`"decoder"` vs `"estimated"`) to `SampledVideoFrame` and `FrameTemporalEvidence` so FPS-estimated fallback timestamps are explicitly distinguishable from container decoder timestamps.
- Verified EOF duration calculation (`(last_seen_frame_idx + 1) / fps`) includes the final-frame interval, partial detector errors block `PASS`, and static/replayed video never yields `LIVE`/`SPOOF`.
- Synchronized `docs/AI_PIPELINE.md` and `project_memory/` (`TECHNICAL_CONTEXT.md`, `KNOWN_ISSUES.md` `KI-11`, `PROGRESS_LOG.md`).

## 2026-11-27 — Task 12B Complete (Fail-Closed Video Duration Validation)
- Updated `ai/liveness/video_decoder.py` (`VideoStreamSummary`, `iter_sampled_video_frames`) so `estimated_duration_seconds` is strictly diagnostic and never satisfies `min_duration_seconds`; duration validation requires `reliable_duration_seconds` computed from `>= 2` strictly monotonic `"decoder"` timestamps with zero `"estimated"` fallbacks (otherwise failing closed with `INSUFFICIENT_EVIDENCE` / `UNRELIABLE_DURATION_TIMESTAMPS`).
- Added `test_fail_closed_duration_validation_cases` in `ai/tests/test_video_temporal.py` covering reliable sufficient/insufficient duration, unreliable `0.0` timestamps, non-monotonic VFR timestamps, and misleading nominal FPS.
- Updated `docs/AI_PIPELINE.md`, `docs/LIVENESS_RESEARCH.md`, and `project_memory/` (`CURRENT_STATE.md`, `KNOWN_ISSUES.md`, `PROGRESS_LOG.md`).

## 2026-11-27 — Task 13A Complete (Biometric Dataset Research & Evaluation Design)
- Researched LFW, CFP-FP, AgeDB, CALFW, CPLFW, and VGGFace2 licensing, provenance, scale, and domain gaps (`docs/DATASET_RESEARCH.md`); classified all 6 as non-commercial/research-only or legally ambiguous (none cleared for commercial production).
- Designed identity-disjoint evaluation protocol (`docs/BIOMETRIC_EVALUATION_PLAN.md`) aligned with `ai/evaluation/evaluate.py` (calibration/test isolation, quality-stratified reporting, cluster-bootstrap CIs, Kaggle CPU fallback).
- Updated `project_memory/` (`CURRENT_STATE.md`, `NEXT_ACTIONS.md`, `KNOWN_ISSUES.md`, `PROGRESS_LOG.md`). No datasets downloaded, no thresholds selected.

## 2026-11-27 — Baseline Re-established on New Machine (Milestone 0)
- Machine has no Python 3.12; created `ai/.venv` and `backend/.venv` with Python 3.13 and installed pinned requirements (opencv 4.11.0, numpy 2.2.6).
- Downloaded YuNet `face_detection_yunet_2023mar.onnx` (MIT) and SFace `face_recognition_sface_2021dec.onnx` (Apache-2.0) from OpenCV Zoo into `ai/models/` (gitignored); sizes and SHA-256 match `ai/README.md`.
- Fixed stale assertion in `test_unreliable_metadata_zero_fps_lying_frame_count_and_non_monotonic_pos_msec`: since Task 12B the constant-`0.0` `POS_MSEC` mock fails closed with `UNRELIABLE_DURATION_TIMESTAMPS` (not `VIDEO_TOO_SHORT`). Added case 2b with monotonic decoder timestamps that still asserts `VIDEO_TOO_SHORT`.
- Results: `ai/.venv/Scripts/python -m pytest ai/tests -q` → 48 passed; `PYTHONPATH="..;." .venv/Scripts/python -m pytest tests -q` (from `backend/`) → 27 passed, 5 warnings. Note: backend tests need the repo root on `PYTHONPATH`; previously recorded "49 passed"/"26 passed" counts were not reproduced (actual totals are 48 / 27).

## 2026-11-27 — DEC-015 Active Head-Turn Challenge Liveness (user-approved route "b")
- AI (subagent): added `ai/liveness/active_challenge.py` (`generate_challenge`, `evaluate_active_challenge`, `validate_challenge_sequence`) + `ai/tests/test_active_challenge.py` (38 tests, incl. real-model static-video negative). AI suite: 86 passed (re-run independently by lead).
- Backend (lead): `BEA_LIVENESS_POLICY` (`strict_pad` default / `active_challenge`), challenge settings, `biometric_storage_dir` now an absolute private path (gitignored); `services/media_storage.py` (streamed, capped, signature-checked, server-named storage); `POST .../liveness/challenge`, `PUT .../liveness/video`; `kyc_service` challenge issuance, pre-body ownership check, atomic upload binding, retry-on-insufficient-evidence with max attempts, media deletion after verify/expiry; adapter refactor (shared `_match_pair`) + `verify_active_challenge_session` with SFace vendor threshold 0.363 (uncalibrated); payment policy branch accepting `ACTIVE_CHALLENGE` temporal PASS with PAD UNAVAILABLE only under `active_challenge`; Alembic `0005_liveness_challenge`; `backend/tests/test_liveness_challenge.py` (19 tests). Backend suite: 46 passed.
- Docs: `docs/API_CONTRACT.md` §2.6a/2.6b/2.7/3.1/5/6.2/7, `docs/DECISIONS.md` DEC-015 (incl. computed replay guess rates → default challenge length 5).
- Independent security review agent stalled once (watchdog); resumed.
- Independent security review (resumed) results: fixed H1 (atomic `BIOMETRIC_PENDING → VERIFYING` claim; concurrent verify now 409, evidence processed once; errors never leave `VERIFYING`), L2 (observed pose sequence no longer returned to clients), M3 (`active_challenge` refused unless `BEA_APP_ENV` is `development`/`demo`). Recorded H2, M1, M2, M4, L1 as `KI-14`, `KI-16`..`KI-19`. Suites: backend 51 passed, AI 86 passed.

## 2026-11-27 — Integrated `front` (Flutter app) with `feature/backend-ai` (DEC-016)
- Created `integrate/front-backend` from `feature/backend-ai` and merged `origin/front` (`be88c31`). Conflicts were only in `.gitignore` (theirs had dropped every Python/model/`.env` rule; combined) and `README.md` (combined).
- Checked the app's API usage against the contract: dev-login, KYC (`/documents`, legacy `/captures`, `/biometric/verify`, `/submit`), `/wallet` and `/payments/authorize` all match; the new actions and the `VERIFYING` state are tolerated. The app does not yet use the active challenge (`KI-21`). Flagged `assets/face.jpg` provenance (`KI-20`).
- Updated Flutter path references (`AGENTS.md`, `docs/ARCHITECTURE.md`, `docs/REQUIREMENTS_TRACEABILITY.md`, project memory). Suites on the merged tree: AI 86 passed, backend 51 passed. Flutter was not built (no SDK).

## 2026-11-27 — DEC-017 Design-Connected Flow (designed Flutter screens ↔ real FastAPI)
- User decisions: Android + iOS targets, build payment step-up, add ID document upload, edit on `integrate/front-backend`.
- Backend (lead):
  - `PUT /kyc/sessions/{id}/documents/{side}` (raw JPEG/PNG, signature + header dimension and 16 MP check, private storage, purged at final states/expiry).
  - Enrollment of the challenge-frame SFace embedding into `biometric_templates` on `/submit`, and `GET /biometric/enrollment`.
  - Payment step-up: `POST /payments/verifications` and `PUT .../video`, with authorize via `pver_` ids bound to the exact intent.
  - `GET /payments` history. The legacy KYC-session payment path is off by default (`BEA_ALLOW_KYC_SESSION_PAYMENTS`).
  - Alembic `0006`, contract §8, DEC-017.
- Independent security review: no CRITICAL. Fixed:
  - H1: the legacy KYC-session path bypassed step-up.
  - M1/M2: media purge used the wrong storage root on expiry, and documents were kept on MANUAL_REVIEW.
  - M3: PNG decompression bomb (16 MP cap).
  - L1: verification stuck in VERIFYING; L2: liveness policy re-checked at authorize; L3: embedding cleared on expiry; L4: amount upper bound.
  - All have regression tests. M4, L5–L8 recorded as KI-22/23.
- Mobile (subagent):
  - `BeaApp` (the design) now runs against the API when `API_BASE_URL` is set, through a `BankBackend` seam (`lib/core/bank/`) and `lib/connected.dart`.
  - Dev sign-in is labelled; document photos are uploaded; a head-turn challenge is recorded in-app (`camera` package, audio off) for KYC and for every payment; dashboard and history come from the server.
- Verified this session:
  - Backend 82 passed, AI 86 passed.
  - `flutter analyze`: clean. `flutter test`: 39 passed, 1 upstream failure (KI-25). `flutter build web`: OK.
  - Live HTTP smoke against the dev server: upload → challenge → static video rejected by the real models; step-up blocked when not enrolled; legacy session payment → `STEP_UP_REQUIRED`; no media left on disk.
  - In the browser: the designed app signs in, shows the server balance and history, and the payment shows "Biométrie non enrôlée".
  - Not verified: camera recording on Android/iOS (KI-24).

## 2026-11-27 — Phase 1: Staged Biometric Pipeline + Decision Engine (DEC-018/019/020)
- Requirements review with the user: the new PDF is the same v1.0 team plan, now with readable diagrams.
  - Decided: liveness = challenge + MiniFASNet (demo licence); selfie = best challenge frame; scores admin-only; server MRZ OCR (Tesseract); React review portal; no app PIN; build order pipeline → accounts → portal → MRZ.
- Downloaded MiniFASNetV2/V1SE ONNX (user-approved; sizes + SHA-256 in `ai/README.md`, gitignored). They run in OpenCV DNN, with no new dependency.
- AI:
  - New `ai/liveness/passive_pad.py`, `ai/pipeline/decision_engine.py` and `ai/pipeline/biometric_pipeline.py` (spec §7 stages + StageRecords).
  - `FaceRecognizer.align` / `embed_aligned`; `ActiveChallengeResult.center_frames` (top 5 frontal frames).
  - Document quality profile and ghost-portrait rule.
  - 30 new tests (real models; challenge stubbed for lack of real head-turn video).
- Backend:
  - The adapter runs the pipeline and maps it to stable public codes; scores are stripped from responses; the full record is in `kyc_sessions.pipeline_result` (migration 0007) and the step-up `result.pipeline`.
  - The enrollment template is the averaged frontal-frame embedding.
  - New config thresholds plus the PAD switch.
- App: French messages for `PASSIVE_LIVENESS_FAILED` / `PAD_UNAVAILABLE`; liveness disclaimer updated to mention the passive demo model.
- Tests: AI 116 passed, backend 82 passed, `flutter analyze` clean, `flutter test` 39/40 (upstream KI-25).
- Independent phase-1 review: no CRITICAL.
  - Fixed: H1 ghost-portrait exploit (same-person check + 20% face-area document rule); H2 match oracle after PAD fail (liveness now gates embedding).
  - Fixed: M1 quality WARNING → manual review restored; M2 reference PAD crop shifting; M4 strict_pad never auto-rejects on PAD.
  - Fixed: L1 alignment on the crop; L3 error codes; L5 labels.
  - All have regression tests. Final: AI 121 passed, backend 85 passed.

### 2026-11-27 · Mobile cards and privacy
Added confirmation for card lock/unlock, sign-out and saving a branch request. Regression tests cover cancellation, lock and draft restoration, balance visibility and the focused phone field. The catalogue contains BEA’s four personal and two corporate Mastercards.
