# BEA Biometric KYC Backend (Milestone 3D / 3E-A)

Modular FastAPI backend for server-authoritative KYC session management, JWT auth (dev-only login), SQLite/PostgreSQL persistence via SQLAlchemy 2.x + Alembic, simulated DZD wallet & payment authorization, and a decoupled AI verification adapter boundary.

> **Current Scope**: `RealAIVerificationAdapter` is wired to `ai/` (YuNet + `QualityAssessor` + SFace) using server-controlled still-image fixtures (`FixtureRegistry`, disabled by default via `BEA_BIOMETRIC_FIXTURES_ENABLED=false`). Passive anti-spoofing (`UNAVAILABLE`) and temporal liveness (`NOT_IMPLEMENTED`) remain unavailable, so KYC sessions route to `MANUAL_REVIEW` and payments are **intentionally blocked** (`409 BIOMETRIC_VERIFICATION_INSUFFICIENT`).

---

## Structure
- `app/main.py` — FastAPI app, `/health`, `BackendError` handler
- `app/core/` — Environment settings (`BEA_*`) and domain exceptions
- `app/db/` — SQLAlchemy 2.x engine & session factory (SQLite locally, PostgreSQL-ready)
- `app/models/` — `KYCSession`, `AuditEvent`, `Wallet`, and `Payment` ORM models
- `app/schemas/` — Strict Pydantic v2 schemas (`extra="forbid"`)
- `app/security/` — PyJWT HS256 auth (`jwt.py`), `get_current_user()` (`deps.py`), `DevUserDirectory` (`users.py`)
- `app/api/v1/` — `auth.py` (dev-login), `kyc.py`, `wallet.py`, `payments.py`
- `app/services/` — `kyc_service.py`, `wallet_service.py`, `payment_policy.py`, `payment_service.py`, `audit_service.py`
- `app/ai/` — `fixture_registry.py` and `verification_adapter.py` (YuNet + Quality + SFace)
- `alembic/` — Database migrations (`0001_initial_kyc_tables.py` .. `0003_wallet_and_payments.py`)
- `tests/` — Pytest + FastAPI `TestClient` API, AI, auth, ownership, wallet, payment & OpenAPI contract tests

---

## Setup & Commands (from `backend/` directory)

```powershell
# 1. Run Alembic database migrations
.\.venv\Scripts\alembic.exe upgrade head

# 2. Run backend tests
.\.venv\Scripts\python.exe -m pytest tests -v

# 3. Start local development server (LAN-accessible for Flutter device/emulator)
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

> **Note**: `backend/.venv/Lib/site-packages/bea_paths.pth` registers the repository root (`..\..\..\..`) and `backend/` (`..\..\..`) so `app.*` and standalone `ai.*` resolve cleanly without `sys.path` hacks.
