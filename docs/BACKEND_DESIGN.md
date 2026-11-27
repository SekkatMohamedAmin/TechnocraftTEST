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

## 2. Layer Responsibilities
- **API Layer (`api/`)**: HTTP routing, request parsing via `schemas/`, dependency injection, HTTP status mapping. No business logic or direct AI model calls.
- **Service Layer (`services/`)**: Domain rules, transaction atomicity, calling `ai/` through `biometric_service.py`, enforcing server-side verification checks before sensitive actions.
- **Security (`security/`)**: Password/PIN hashing, JWT/session token issuance and validation, verification-event validation (ensuring a `verification_id` is `PASS`, belongs to the user, is unused/fresh, and was not forged by the client).
- **Database (`models/`, `database/`)**: Persistence for all core entities.

## 3. Core Database Entities (PDF Section 19)
1. `users`: `id`, `phone`, `name`, `pin_hash`, `status`
2. `kyc_dossiers`: `id`, `user_id`, `status`, `document_status`, `verification_id`
3. `biometric_templates`: `id`, `user_id`, `embedding`, `model_version`, `created_at`
4. `verification_events`: `id`, `user_id`, `similarity_score`, `liveness_score`, `quality_score`, `decision`, `model_version`, `timestamp`
5. `wallets`: `id`, `user_id`, `balance`
6. `transactions`: `id`, `wallet_id`, `merchant`, `amount`, `status`, `authorization_method`, `timestamp`

## 4. Simulated Banking Services
Per hackathon scope (PDF Sec 26), banking operations (wallet balance, merchant QR payments) are **simulated locally** in the backend database. There is no real BEA core banking integration and no real money movement.
