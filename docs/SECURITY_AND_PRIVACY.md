# Security & Privacy Principles

Source: PDF Sections 15, 27, 29, 30 and Team Decisions (Task 01).

## 1. Zero Client-Side Boolean Trust (Mandatory — BEA Spec)
The backend MUST **never** accept a client-supplied Boolean such as `{"verified": true}` as proof of identity.
- All verification results originate from the server-side biometric pipeline and are recorded in `verification_events` with a unique `verification_id`.
- Sensitive endpoints (`/kyc/sessions/{session_id}/submit`, production `/auth/login`, `/payments/authorize`) must validate the `verification_id` server-side:
  - Exists in `verification_events`
  - `decision == "APPROVED"` (or explicit handling for `REVIEW` if a manual review workflow is enabled)
  - Belongs to the expected user/session
  - Is fresh / not replayed across multiple operations
- Cryptographic device-bound signing may be added as an extra layer, but never replaces server-side biometric validation.

## 2. Biometric Data Retention & Protection (Team Decision — Task 01)
Raw biometric data must be kept **only as long as necessary** for verification and auditability:
- **Live selfie video (`3–5s`)**: Processed on the backend for liveness and best-frame extraction, then **deleted immediately** (or upon session completion/expiration) rather than retained long-term.
- **ID document images & selfie-with-ID**: Stored temporarily in session storage during active KYC onboarding (`kyc_sessions`) and purged/archived per retention policy once the KYC dossier is finalized or the session expires. *(Exact retention window and encryption-at-rest mechanism tracked in `OQ-07`.)*
- **Biometric templates (`biometric_templates`)**: Only numerical embedding vectors (`model_version`-tagged) are persisted for subsequent login and payment verification—never raw selfie videos.
- **Minimize transmission & logging**: Never log raw images, raw videos, or unredacted embeddings in application logs.
- **Secure transport**: Use HTTPS in any non-local environment. Mobile `ApiClient` supports `--dart-define=REQUIRE_HTTPS=true` for strict TLS enforcement in public production release builds, while defaulting `REQUIRE_HTTPS=false` (with Android `network_security_config.xml` and iOS ATS local networking exceptions) so local/LAN/demo HTTP servers operate during integration testing.

## 3. Liveness Honesty & Threat Boundaries (Team Decision — Task 01)
- A still selfie (including selfie-with-ID) is **not** sufficient evidence of liveness.
- The 3–5s live video is the source for liveness assessment.
- **Limitation**: Basic passive anti-spoofing (even with basic temporal/head-pose checks) reduces casual printed-photo and simple screen-replay attacks, but **does not claim to defeat sophisticated attacks** (e.g., high-resolution 3D masks, virtual camera injection, or real-time deepfakes).

## 4. Authorized Data Only (Mandatory — BEA Spec)
- **Never** use confidential BEA data or unauthorized personal data.
- **Never** commit real biometric images, ID photos, videos, secrets, or credentials to Git.
- Use only authorized synthetic, public benchmark, or explicitly consented test data in `data/synthetic/`.

## 5. Audit Logging (PDF Section 30)
Every important biometric verification must generate an immutable `verification_events` record:
```json
{
  "verification_id": "ver_123",
  "user_id": "user_123",
  "model_version": "face-model-v1",
  "face_similarity": 0.973,
  "liveness_score": 0.981,
  "quality_score": 0.94,
  "decision": "APPROVED",
  "timestamp": "..."
}
```
## 6. Milestone 3C Backend Security Boundary (Prototype — Not Production-Ready)
- **JWT Authentication**: Short-lived (15 min) HS256 Bearer tokens validated via `get_current_user()`. Secret configured via `BEA_JWT_SECRET_KEY` (ephemeral random dev key if unset in dev mode; never hardcoded). `POST /api/v1/auth/dev-login` is development-only (`BEA_DEV_AUTH_ENABLED=true`) and returns `404` when disabled or in production. A persisted production user store and identity provider are still pending.
- **Session Ownership Policy**: `owner_user_id` is derived exclusively from the authenticated JWT `sub` on creation. Unauthenticated requests return `401`; authenticated non-owners return `403` (and log `UNAUTHORIZED_ACCESS_ATTEMPT` in `audit_events`); missing sessions return `404`.
- **Fixture & Biometric Boundaries**: `BEA_BIOMETRIC_FIXTURES_ENABLED` defaults to `false`; fixture verification is rejected unless explicitly enabled in dev/test. `FixtureRegistry` enforces allowlist IDs, path containment, extensions, and `10 MB` size limits. Biometric evidence does **not** authorize KYC approval or payments (`Client input can request payment; client input cannot authorize payment`).
- **Simulated Wallet & Payment Invariants**: Decimal-only `Numeric(14, 2)` arithmetic (`balance >= 0` DB constraint), single-transaction atomic session consumption (`KYCSession.payment_consumed_at IS NULL` conditional update) + atomic debit (`with_for_update()` + conditional `WHERE balance >= amount`), verification session ownership (`403`), configurable freshness window (`BEA_PAYMENT_VERIFICATION_MAX_AGE_MINUTES=10`), and audit logging for all payment authorization events. Rejected or insufficient-balance attempts roll back without consuming the verification session. Note: `with_for_update()` is a no-op on SQLite; PostgreSQL row-level locking is required for multi-process production concurrency.
- **Remaining for Production**: Real user identity provider, HTTPS/TLS termination, multipart encrypted media ingestion, cleared passive/temporal liveness, calibrated thresholds, and real banking integration.
