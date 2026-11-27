# Current State

**Last Updated**: 2026-11-27  
**Current Phase**: Task 3E-A Complete (API Contract Reconciliation & Flutter Integration Readiness)

## What Currently Works
- **AI Workspace (`ai/.venv`, Python 3.12.10)**: YuNet detection (`aspect_dynamic` + `letterbox`), `QualityAssessor`, SFace embeddings, cosine similarity, `evaluate.py`, `benchmark_cpu.py`, `ai/liveness/` fail-closed streaming video decoder (`video_decoder.py`), temporal facial evidence analyzer (`temporal_analyzer.py`), `benchmark_video_cpu.py`, PAD evaluation framework (`49 passed`), and documented dataset/evaluation plan (`docs/DATASET_RESEARCH.md`, `docs/BIOMETRIC_EVALUATION_PLAN.md`).
- **Backend Workspace (`backend/.venv`, Python 3.12.10)**:
  - PyJWT HS256 auth + dev-only `POST /api/v1/auth/dev-login` (`user_a`, `user_b`, disabled by default).
  - KYC sessions (`owner_user_id`, Alembic `0001..0004`, `401`/`403`/`404` ownership, injected `Settings` TTL, `BEA_BIOMETRIC_FIXTURES_ENABLED=false` boundary, `RealAIVerificationAdapter` on still-image fixtures).
  - Simulated `Wallet` (`GET /api/v1/wallet`, `DZD` Decimal `Numeric(14, 2)`) & `Payment` (`POST /api/v1/payments/authorize`) with `DefaultPaymentAuthorizationPolicy`, freshness window (`10 min`), one-time session consumption (`payment_consumed_at` replay protection), atomic single-transaction debit + double-spend guard, and audit events.
  - **Biometric Payment Gate**: High similarity + `MANUAL_REVIEW` / `UNAVAILABLE` PAD **intentionally rejects** payment (`409 BIOMETRIC_VERIFICATION_INSUFFICIENT`).
  - **API & Migration Verification**: `docs/API_CONTRACT.md` guarded by `test_api_contract.py`; Alembic `0001..0004` upgrade/downgrade verified in isolated `test_migrations.py` (`26 passed` in `backend/tests/`).

## What Does Not Exist / Is Not Started Yet
- Cleared passive anti-spoofing weights (`KI-08`) and temporal liveness.
- Experimentally calibrated production similarity threshold (`KI-04`).
- Production media upload (multipart), `POST /api/v1/auth/login`, `GET /api/v1/audit/events`, and `mobile/flutter_app/` (developed separately on `feature/flutter-app`).

## Blockers
- **Liveness Weight Licensing (`KI-08`)**: Pending legal/team decision on passive anti-spoofing weights (`docs/LIVENESS_RESEARCH.md`).
- **Accuracy Evaluation Pending (`KI-04`)**: Multi-subject dataset needed for FAR/FRR/EER calibration.
