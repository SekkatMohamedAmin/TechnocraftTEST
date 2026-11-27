# BEA Biometric KYC Backend (Milestone 3A)

Modular FastAPI backend for server-authoritative KYC session management, SQLite/PostgreSQL persistence via SQLAlchemy 2.x + Alembic, and a decoupled AI verification adapter boundary.

> **Milestone 3B Scope**: `RealAIVerificationAdapter` is wired to `ai/` (YuNet + `QualityAssessor` + SFace) using server-controlled fixtures (`FixtureRegistry`). Passive anti-spoofing (`UNAVAILABLE`) and temporal liveness (`NOT_IMPLEMENTED`) remain unimplemented, so sessions route to `MANUAL_REVIEW` and **never** auto-approve (`BIOMETRIC_APPROVED`). Auth, wallet, and payments are not implemented yet.

---

## Structure
- `app/main.py` — FastAPI app, `/health`, domain error handler
- `app/core/` — Environment settings (`BEA_*`) and domain exceptions
- `app/db/` — SQLAlchemy 2.x engine & session factory (SQLite locally, PostgreSQL-ready)
- `app/models/` — `KYCSession` and `AuditEvent` ORM models
- `app/schemas/` — Strict Pydantic v2 schemas (`extra="forbid"`)
- `app/services/` — Server-authoritative KYC state machine & audit logging
- `app/ai/verification_adapter.py` — Isolates FastAPI from `ai/` modules; reports `UNAVAILABLE` / `NOT_IMPLEMENTED` honestly
- `alembic/` — Database migrations (`0001_initial_kyc_tables.py`)
- `tests/` — Pytest + FastAPI `TestClient` / HTTPX tests

---

## Setup & Commands (from repo root `c:\Users\btwist\Documents\bea`)

```powershell
# 1. Run Alembic database migrations (from backend/)
Push-Location backend
..\backend\.venv\Scripts\alembic.exe upgrade head
Pop-Location

# 2. Run backend tests
.\backend\.venv\Scripts\python.exe -m pytest backend/tests -v

# 3. Start local development server
.\backend\.venv\Scripts\uvicorn.exe backend.app.main:app --reload --port 8000
```
