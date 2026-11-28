# Current State

**Last Updated**: 2026-11-28
**Current Phase**: Phase 1 done (DEC-018/019): spec-§7 staged pipeline + decision engine + MiniFASNet passive PAD (demo licence); next: Phase 2 accounts + Face ID login (DEC-020)

## What Currently Works (verified through 2026-11-28)
- **AI Workspace (`ai/.venv`)**:
  - YuNet detection, `QualityAssessor`, SFace embeddings, cosine similarity, `evaluate.py` and the CPU benchmarks.
  - Fail-closed video decoder and temporal evidence analyzer, plus the PAD evaluation framework.
  - **New**: `ai/liveness/active_challenge.py` checks a server-issued head-turn challenge (LEFT/RIGHT/CENTER yaw sequence from 5-point landmarks), single-face frames and SFace identity consistency, and returns a frontal reference frame. It is weak liveness, NOT PAD.
  - Tests: `ai/.venv/Scripts/python -m pytest ai/tests -q` → **86 passed**.
- **Backend Workspace (`backend/.venv`)**:
  - PyJWT auth with the existing dev-only `dev-login`. The deployed server used by the Flutter app exposes biometric challenge/video/verify routes; those routes are not yet present in this checked-in backend source.
  - KYC sessions with ownership checks and Alembic `0001..0005`.
  - Simulated wallet and payments with replay protection and atomic debit.
  - **New**:
    - `POST /kyc/sessions/{id}/liveness/challenge` and `PUT /kyc/sessions/{id}/liveness/video` (raw video body, private bounded storage, deleted after verification or on session expiry).
    - The adapter's `verify_active_challenge_session`, which matches the ID fixture against a frame from the challenge video.
    - The `BEA_LIVENESS_POLICY` setting. With `active_challenge`, an end-to-end KYC approval followed by a successful payment is possible.
  - Tests: from `backend/`, `PYTHONPATH="..;." .venv/Scripts/python -m pytest tests -q` → **82 passed**.
- **Default stays fail-closed**: `BEA_LIVENESS_POLICY=strict_pad` keeps the earlier behaviour (no auto-approval, payments rejected).

## What Does Not Exist / Is Not Started Yet
- Cleared passive anti-spoofing weights (`KI-08`).
- A calibrated identity threshold: `0.363` is the SFace vendor default (`KI-04`).
- Real head-turn recordings to validate the yaw thresholds (`KI-12`).
- ID document image upload (documents are still allowlisted fixtures).
- Production users/accounts/enrollment and production authentication. The Flutter biometric login flow depends on deployed API routes that are not yet mirrored in this checked-in backend source. Merchant QR payload, transaction history, and `GET /audit/events` are also pending.
- A separate payment step-up verification: today's payment reuses the KYC session.
- Flutter app at repository root still uses the legacy fixture `/captures` flow, not the active challenge. This session ran `dart analyze lib` with no errors; device builds and full tests remain unverified.

## Blockers
- **Mobile integration**: Android/iOS device validation of the active challenge remains pending.
- **PAD licensing (`KI-08`)** and **evaluation data (`KI-04`)**: governance decisions pending.

## Mobile cards and privacy · 2026-11-27

The Accounts tab supports local demo card controls and saves one Mastercard selection per profile for completion in a branch. Account totals, payment-screen balances and demo card credentials start masked. The phone field uses the Algeria flag asset and fixed +213 prefix.

## Mobile document capture preview · 2026-11-28

After an ID recto, verso, or passport page is captured and accepted (and uploaded successfully in connected mode), the onboarding review replaces the sample with the captured image and shows per-side thumbnails. Switching document type or restarting an expired KYC session clears the captured previews. Physical-device validation remains pending.

## Live KYC camera guides · 2026-11-28

The in-app camera now processes its real image stream for live document corners (Apple Vision on iOS; OpenCV through `document_scan` on Android) and face bounds (on-device ML Kit). The guide polygon follows detected document edges for recto, verso, and passport pages; the selfie oval follows the detected face. A searching state remains visible until a real detection arrives, and detector failures are labeled rather than shown as successful matches. This is framing assistance only; server-side KYC still makes verification decisions. iOS release and Android release builds compiled; physical-device camera alignment and detection behavior remain to be checked.

## Document autofill · 2026-11-28

The mobile flow lets the applicant adjust all four detected corners on the still photo. If no edges are found, the applicant can position the initial frame manually. The app crops each document side, displays the accepted crop immediately and retains it for upload retries. On-device text extraction supplies an editable identity and residence form ahead of the biometric challenge. The form carries earlier contact details forward. Handset OCR quality and live alignment still need a physical capture.
