# Current State

**Last Updated**: 2026-11-27  
**Current Phase**: Milestone 3D Complete (Simulated Wallet & Secure Payment Authorization Foundation) → Ready for Mobile Mock-First Integration or Consented Data/PAD Resolution

## What Currently Works
- **AI Workspace (`ai/.venv`, Python 3.12.10)**: YuNet detection (`aspect_dynamic` + `letterbox`), `QualityAssessor`, SFace embeddings, cosine similarity, `evaluate.py`, `benchmark_cpu.py`, and `ai/liveness/` sampling/PAD evaluation framework (`38 passed`).
- **Backend Workspace (`backend/.venv`, Python 3.12.10)**:
  - PyJWT HS256 auth + dev-only `POST /api/v1/auth/dev-login` (`user_a`, `user_b`, disabled by default).
  - KYC sessions (`owner_user_id`, Alembic `0001..0003`, `401`/`403`/`404` ownership, `BEA_BIOMETRIC_FIXTURES_ENABLED=false` boundary, `RealAIVerificationAdapter`).
  - Simulated `Wallet` (`GET /api/v1/wallet`, `DZD` Decimal `Numeric(14, 2)`) & `Payment` (`POST /api/v1/payments/authorize`) with `DefaultPaymentAuthorizationPolicy`, freshness window (`10 min`), atomic single-transaction debit + double-spend guard, and audit events.
  - **Biometric Payment Gate**: High similarity + `MANUAL_REVIEW` / `UNAVAILABLE` PAD **intentionally rejects** payment (`409 BIOMETRIC_VERIFICATION_INSUFFICIENT`).

## What Does Not Exist / Is Not Started Yet
- Cleared passive anti-spoofing weights (`KI-08`) and temporal liveness.
- Experimentally calibrated production similarity threshold (`KI-04`).
- Production media upload (multipart) and `mobile/flutter_app/`.

## Blockers
- **Liveness Weight Licensing (`KI-08`)**: Pending legal/team decision on passive anti-spoofing weights (`docs/LIVENESS_RESEARCH.md`).
- **Accuracy Evaluation Pending (`KI-04`)**: Multi-subject dataset needed for FAR/FRR/EER calibration.
