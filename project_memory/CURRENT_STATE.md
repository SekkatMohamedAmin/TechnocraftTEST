# Current State

- Live biometric recording now waits for AI confirmation of each pose. The recording limit still applies to the whole clip. An incomplete clip is discarded and the user can retry. Physical-device validation is pending.

**Last Updated**: 2026-11-28
**Current Phase**: Production Staff Operations Portal (`feature/staff-portal-prod`): ABAC + agent provisioning, full search/filter/sort, live onboarding & login SSE telemetry, document/MRZ inspection, threshold calibration tooling, mobile MP4 timestamp fix, on-device live KYC framing guides (`origin/front` `cb6daec` merged), and production-ready real-time AI head-turn coaching + HTTP/HTTPS release config.

## What Currently Works (verified in session on 2026-11-28)
- **AI Workspace (`ai/.venv`)**:
  - YuNet detection, `QualityAssessor`, SFace embeddings, cosine similarity, `evaluate.py` and the CPU benchmarks.
  - Fail-closed video decoder (mobile MP4 timestamp advance + pixel/grab/time caps), temporal evidence analyzer, active head-turn challenge (`ai/liveness/active_challenge.py`), MiniFASNetV2/V1SE passive PAD (`ai/models/MiniFASNetV2.onnx`, `MiniFASNetV1SE.onnx`), ICAO 9303 MRZ OCR (`ai/ocr/`), real-time challenge guidance (`ai/liveness/live_guidance.py` using structured `QualityAssessor.metrics`, wrong-direction & excessive-turn guards, and `pose_progress`), and consented calibration tooling (`ai/evaluation/calibrate.py`).
  - Tests: `.\ai\.venv\Scripts\python.exe -m pytest ai/tests -q` -> **156 passed**.
- **Backend Workspace (`backend/.venv`)**:
  - PyJWT auth, dev-only `dev-login`, onboarding-scoped JWTs, `BEA-XXXXXXXX` customer accounts, biometric Face ID login (`login_verifications`, 3-attempt lockout).
  - KYC sessions with Alembic `0001..0010`, ID image upload + best-effort MRZ OCR, active challenge + MiniFASNet passive PAD, real-time live guidance (`POST` + `WS` across `/kyc/sessions/{id}/liveness/guide`, `/auth/login/{id}/guide`, and `/payments/verifications/{id}/guide`), manual-review TTL retention + biometric purge on rejection, enrollment (`biometric_templates`), and payment step-up verification.
  - **Staff Review Portal (`/api/v1/staff/*`)**: CLI-seeded `ADMIN`/`SUPERVISOR`/`REVIEWER`/`AUDITOR` staff accounts (`python -m app.cli.seed_staff`, `scrypt` + TOTP), ABAC permission guards, agent management, isolated `token_use="staff"` JWTs, SSE `/kyc/queue/stream` and `/telemetry/stream`, full search/filter/sort, `pipeline_result` session detail inspection, approve/reject decisions, audit log viewer, and `ADMIN`-only customer unlock.
  - Tests: from `backend/`, `.\.venv\Scripts\python.exe -m pytest tests -q` (104 prior tests + new biometric login & payment step-up guidance tests). `staff_portal/` `tsc -b && vite build` passing.
- **Mobile Workspace (`lib/`, `android/`, `ios/`)**:
  - Coherent ID-first onboarding sequence: `1. Pièce d’identité` (capture + server validation + on-device OCR & ICAO 9303 MRZ extraction) → `2. Informations & résidence` (auto-filled unified form with editable identity, residence address, `+213` mobile, email, wilaya, account type) → `3. Vérification SMS` → `4. Biométrie & vivacité` (real-time AI coaching) → `AccountReady`.
  - Connected mode wired to `/auth/onboarding-session`, active head-turn challenge with live `CameraImage` streaming (pre-recording `startImageStream` + concurrent `startVideoRecording(onAvailable: ...)` PNG/BMP frame encoding over WebSocket with HTTP fallback and AI-confirmed pose dwell/progress HUD), biometric login (`createLoginChallenge`/`uploadLoginVideo`/`verifyLogin`/`verifyBiometricLogin`), payment step-up, document cropping & autofill, and release HTTP support (`AppConfig.requireHttps` opt-in + Android `network_security_config.xml` + iOS ATS local networking).
- **Default stays fail-closed**: `BEA_LIVENESS_POLICY=strict_pad` keeps the earlier behaviour (no auto-approval, payments rejected).

## What Does Not Exist / Is Not Started Yet
- Cleared passive anti-spoofing weights (`KI-08`; MiniFASNet weights are demo-only).
- A calibrated identity threshold: `0.363` is the SFace vendor default (`KI-04`).
- Real head-turn recordings to validate the yaw thresholds (`KI-12`).
- End-to-end verification on a physical Android/iOS device (`KI-24`).

## Blockers
- **Mobile integration**: Physical Android/iOS device validation of live overlays and end-to-end KYC/login flows remains pending (`KI-24`).
- **PAD licensing (`KI-08`)** and **evaluation data (`KI-04`)**: governance decisions pending.

## Mobile cards and privacy · 2026-11-27

The Accounts tab supports local demo card controls and saves one Mastercard selection per profile for completion in a branch. Account totals, payment-screen balances and demo card credentials start masked. The phone field uses the Algeria flag asset and fixed +213 prefix.

## Mobile document capture preview · 2026-11-28

After an ID recto, verso, or passport page is captured and accepted (and uploaded successfully in connected mode), the onboarding review replaces the sample with the captured image and shows per-side thumbnails. Switching document type or restarting an expired KYC session clears the captured previews. Physical-device validation remains pending.

## Live KYC camera guides · 2026-11-28

The in-app camera now processes its real image stream for live document corners (Apple Vision on iOS; OpenCV through `document_scan` on Android) and face bounds (on-device ML Kit). The guide polygon follows detected document edges for recto, verso, and passport pages; the selfie oval follows the detected face. A searching state remains visible until a real detection arrives, and detector failures are labeled rather than shown as successful matches. This is framing assistance only; server-side KYC still makes verification decisions. iOS release and Android release builds compiled; physical-device camera alignment and detection behavior remain to be checked.

## Document autofill · 2026-11-28

The mobile flow lets the applicant adjust all four detected corners on the still photo. If no edges are found, the applicant can position the initial frame manually. The app crops each document side, displays the accepted crop immediately and retains it for upload retries. On-device text extraction supplies an editable identity and residence form ahead of the biometric challenge. The form carries earlier contact details forward. Handset OCR quality and live alignment still need a physical capture.
