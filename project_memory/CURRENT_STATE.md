# Current State

**Last Updated**: 2026-11-27  
**Current Phase**: Phase 1 done (DEC-018/019): spec-§7 staged pipeline + decision engine + MiniFASNet passive PAD (demo licence); next: Phase 2 accounts + Face ID login (DEC-020)

## What Currently Works (verified in session on 2026-11-27)
- **AI Workspace (`ai/.venv`)**:
  - YuNet detection, `QualityAssessor`, SFace embeddings, cosine similarity, `evaluate.py` and the CPU benchmarks.
  - Fail-closed video decoder and temporal evidence analyzer, plus the PAD evaluation framework.
  - **New**: `ai/liveness/active_challenge.py` checks a server-issued head-turn challenge (LEFT/RIGHT/CENTER yaw sequence from 5-point landmarks), single-face frames and SFace identity consistency, and returns a frontal reference frame. It is weak liveness, NOT PAD.
  - Tests: `ai/.venv/Scripts/python -m pytest ai/tests -q` → **86 passed**.
- **Backend Workspace (`backend/.venv`)**:
  - PyJWT auth and dev-only `dev-login`.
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
- Users/accounts/enrollment, `POST /auth/login`, PIN fallback, merchant QR payload, transaction history, `GET /audit/events`.
- A separate payment step-up verification: today's payment reuses the KYC session.
- Flutter app (from `front`) uses only the legacy fixture `/captures` flow, not the active challenge; it has not been built or tested on this machine (no Flutter SDK).

## Blockers
- **Flutter app location and ownership**: unknown (asked the user).
- **PAD licensing (`KI-08`)** and **evaluation data (`KI-04`)**: governance decisions pending.

## Mobile cards and privacy · 2026-11-27

The Accounts tab supports local demo card controls and saves one Mastercard selection per profile for completion in a branch. Account totals, payment-screen balances and demo card credentials start masked. The phone field uses the Algeria flag asset and fixed +213 prefix.
