# Current State

**Last Updated**: 2026-11-28
**Current Phase**: Production Staff Operations Portal (`feature/staff-portal-prod`): ABAC + agent provisioning, full search/filter/sort, live onboarding & login SSE telemetry, document/MRZ inspection, and in-depth AI layer diagnostics (`96` backend tests passing, `staff_portal` build passing).

## What Currently Works (verified in session on 2026-11-28)
- **AI Workspace (`ai/.venv`)**:
  - YuNet detection, `QualityAssessor`, SFace embeddings, cosine similarity, `evaluate.py` and the CPU benchmarks.
  - Fail-closed video decoder, temporal evidence analyzer, active head-turn challenge (`ai/liveness/active_challenge.py`), and MiniFASNetV2/V1SE passive PAD (`ai/models/MiniFASNetV2.onnx`, `MiniFASNetV1SE.onnx`).
  - Tests: `.\ai\.venv\Scripts\python.exe -m pytest ai/tests -q` -> **121 passed**.
- **Backend Workspace (`backend/.venv`)**:
  - PyJWT auth, dev-only `dev-login`, onboarding-scoped JWTs, `BEA-XXXXXXXX` customer accounts, biometric Face ID login (`login_verifications`, 3-attempt lockout).
  - KYC sessions with Alembic `0001..0009`, ID image upload, active challenge + MiniFASNet passive PAD, enrollment (`biometric_templates`), and payment step-up verification.
  - **Staff Review Portal (`/api/v1/staff/*`)**: CLI-seeded `ADMIN`/`REVIEWER` staff accounts (`python -m app.cli.seed_staff`, `scrypt` + TOTP), isolated `token_use="staff"` JWTs, SSE `/kyc/queue/stream`, `pipeline_result` session detail inspection, approve/reject decisions, audit log viewer, and `ADMIN`-only customer unlock.
  - Tests: from `backend/`, `.\.venv\Scripts\python.exe -m pytest tests -q` -> **90 passed, 5 warnings**; `pip check` -> `No broken requirements found.`
- **Staff Review Portal Frontend (`staff_portal/`)**:
  - React + TypeScript + Vite SPA with TOTP login, live SSE KYC manual-review queue, `pipeline_result` inspector, approve/reject decision form, audit log tab, and admin account unlock.
  - Build: `npm run build` (`tsc -b && vite build`) -> **passing**.
- **Default stays fail-closed**: `BEA_LIVENESS_POLICY=strict_pad` keeps the earlier behaviour (no auto-approval, payments rejected).

## What Does Not Exist / Is Not Started Yet
- Cleared passive anti-spoofing weights (`KI-08`; MiniFASNet weights are demo-only).
- A calibrated identity threshold: `0.363` is the SFace vendor default (`KI-04`).
- Real head-turn recordings to validate the yaw thresholds (`KI-12`).
- End-to-end verification on a physical Android/iOS device (`KI-24`).

## Blockers
- **PAD licensing (`KI-08`)** and **evaluation data (`KI-04`)**: governance decisions pending.

## Mobile cards and privacy · 2026-11-27

The Accounts tab supports local demo card controls and saves one Mastercard selection per profile for completion in a branch. Account totals, payment-screen balances and demo card credentials start masked. The phone field uses the Algeria flag asset and fixed +213 prefix.
