# Backend Design — FastAPI

## 1. Architecture (Milestone 3A Implemented)
Single modular FastAPI application in `backend/app/` (isolated `backend/.venv`, Python 3.12, SQLAlchemy 2.x, Alembic, SQLite locally with PostgreSQL-ready config). No microservices.

```text
backend/
├── app/
│   ├── main.py                  # FastAPI app, /health, BackendError handler
│   ├── core/                    # config.py (BEA_* env vars), errors.py
│   ├── db/                      # base.py, session.py (SQLite/PostgreSQL)
│   ├── models/                  # kyc_session.py (KYCState), audit_event.py
│   ├── schemas/                 # kyc.py (strict Pydantic v2, extra="forbid")
│   ├── api/
│   │   ├── router.py            # /api/v1 router
│   │   └── v1/
│   │       ├── auth.py          # Dev-only JWT login (BEA_DEV_AUTH_ENABLED=true)
│   │       ├── kyc.py           # Authenticated, owner-enforced KYC endpoints
│   │       ├── wallet.py        # GET /api/v1/wallet (simulated DZD)
│   │       └── payments.py      # POST /api/v1/payments/authorize
│   ├── security/
│   │   ├── deps.py              # get_current_user() Bearer JWT dependency
│   │   ├── jwt.py               # PyJWT HS256 encode/decode
│   │   └── users.py             # UserDirectory interface + DevUserDirectory
│   ├── services/
│   │   ├── kyc_service.py       # Server-authoritative state machine & ownership
│   │   ├── wallet_service.py    # Decimal-safe simulated wallet
│   │   ├── payment_policy.py    # PaymentAuthorizationPolicy abstraction
│   │   ├── payment_service.py   # Atomic single-transaction debit & double-spend guard
│   │   └── audit_service.py     # AuditEvent persistence
│   └── ai/
│       ├── fixture_registry.py  # Allowlisted fixtures (gated by BEA_BIOMETRIC_FIXTURES_ENABLED)
│       └── verification_adapter.py # Bridges FastAPI to ai/ (YuNet + Quality + SFace)
├── alembic/                     # Migrations (0001..0003_wallet_and_payments)
├── tests/                       # Pytest + TestClient API, AI, auth & payment tests
├── requirements.txt
└── README.md
```

> **Note**: Wallet and payments are **simulated** (Decimal `DZD`, no real BEA integration or money movement). Biometric payment authorization is **intentionally blocked** (`BIOMETRIC_VERIFICATION_INSUFFICIENT`) while PAD/liveness is `UNAVAILABLE`/`NOT_IMPLEMENTED`.

## 2. Layer Responsibilities (Actual Implementation)
- **API Layer (`api/v1/`)**: HTTP routing, request parsing via strict `schemas/` (`extra="forbid"`), JWT dependency injection (`get_current_user()`), and HTTP status mapping. No business logic or direct AI model calls.
- **Service Layer (`services/`)**: Domain rules, transaction atomicity, calling `ai/` through `backend/app/ai/verification_adapter.py` (`RealAIVerificationAdapter`), enforcing server-side KYC state transitions (`kyc_service.py`), wallet isolation (`wallet_service.py`), payment policy (`payment_policy.py`), atomic debits (`payment_service.py`), and audit logging (`audit_service.py`).
- **Security (`security/`)**: PyJWT HS256 token issuance/validation (`jwt.py`), `get_current_user()` Bearer dependency (`deps.py`), and `DevUserDirectory` (`users.py`).
- **Database (`db/`, `models/`, `alembic/`)**: SQLAlchemy 2.x + Alembic persistence (`0001..0004`).

## 3. Database Entities (Implemented vs. Planned)
### Implemented (`backend/app/models/`, Alembic `0001..0004`)
1. `kyc_sessions`: `id`, `owner_user_id`, `applicant_ref`, `state`, `document_metadata`, `capture_metadata`, `verification_result`, `dossier_id`, `payment_consumed_at`, `payment_consumed_by_payment_id`, `notes`, `created_at`, `updated_at`, `expires_at`
2. `audit_events`: `id`, `session_id` (nullable), `actor_user_id`, `resource_type`, `resource_id`, `event_type`, `from_state`, `to_state`, `details`, `created_at`
3. `wallets`: `id`, `owner_user_id` (unique), `currency`, `balance` (`Numeric(14, 2)`, `balance >= 0`), `status`, `created_at`, `updated_at`
4. `payments`: `id`, `payer_user_id`, `wallet_id`, `amount` (`Numeric(14, 2)`), `currency`, `recipient_reference`, `status`, `authorization_method`, `verification_session_id`, `failure_reason`, `created_at`, `authorized_at`

### Planned / Not Yet Implemented (PDF Section 19)
- `users`, `kyc_dossiers` (separate table), `biometric_templates`, `verification_events` (dedicated table; currently verification results are stored on `kyc_sessions.verification_result` and logged in `audit_events`), and `transactions` (superseded in prototype by `payments`).

## 4. Simulated Banking Services
Per hackathon scope (PDF Sec 26), banking operations (wallet balance, merchant QR payments) are **simulated locally** in the backend database. There is no real BEA core banking integration and no real money movement.
