# API Contract (v1) — Verified Against Running FastAPI Backend

> **Status**: Authoritative contract for the currently implemented FastAPI backend (`BEA Biometric KYC Backend v0.1.0`, OpenAPI `3.1.0`).  
> **Coordination Rule**: Do not change request/response schemas or routes without coordinating between Backend (`feature/backend-ai`) and Mobile (`feature/flutter-app`) and updating this document + contract tests.

Base URL prefix for versioned APIs: `/api/v1`

---

## 1. Common Conventions & Error Formats

### 1.1 Authentication Header
Protected endpoints require a Bearer JWT issued by `POST /api/v1/auth/dev-login`:
```http
Authorization: Bearer <access_token>
Content-Type: application/json
```

### 1.2 Strict Request Validation (`extra="forbid"`)
All JSON request bodies use Pydantic v2 `ConfigDict(extra="forbid")`. Sending unknown or client-forged fields (such as `{"verified": true}`, `{"state": "BIOMETRIC_APPROVED"}`, or `{"payer_user_id": "..."}`) is rejected with **HTTP `422 Unprocessable Entity`**.

### 1.3 Error Response Formats
The backend emits two JSON error shapes depending on the layer:

1. **Domain / Business Errors (`BackendError` handler)** — used for `403`, `404` (session not found), `409`, `410`, and `422` (`UNSUPPORTED_CURRENCY`):
   ```json
   {
     "error": {
       "code": "BIOMETRIC_VERIFICATION_INSUFFICIENT",
       "message": "Payment authorization rejected: BIOMETRIC_VERIFICATION_INSUFFICIENT."
     }
   }
   ```
2. **Auth / FastAPI `HTTPException` & Pydantic Validation Errors** — used for `401`, `404` (disabled dev-login), and `422` (schema validation):
   ```json
   {
     "detail": "Missing or invalid Authorization header."
   }
   ```
   *(For `422` schema validation, `detail` is a list of Pydantic validation error objects.)*

---

## 2. Implemented Endpoints

### 2.1 Health Check
- **Method & Path**: `GET /health`
- **Authentication**: None
- **Request Headers**: None required
- **Request Schema**: None
- **Success Status**: `200 OK`
- **Response Schema**: `object` (`additionalProperties: string`)
- **Example Response (`200 OK`)**:
  ```json
  {
    "status": "ok",
    "service": "bea-kyc-backend"
  }
  ```

---

### 2.2 Development Login (Dev/Test Only)
- **Method & Path**: `POST /api/v1/auth/dev-login`
- **Authentication**: None (gated by server config)
- **Request Headers**: `Content-Type: application/json`
- **Request Schema (`DevLoginRequest`, `additionalProperties: false`)**:
  - `user_id` (`string`, **required**, `minLength: 1`, `maxLength: 64`)
- **Response Schema (`TokenResponse`)**:
  - `access_token` (`string`, **required**) — HS256 JWT (`iss: "bea-kyc-backend"`, `sub: user_id`, `15 min` default TTL)
  - `token_type` (`string`, default `"bearer"`)
  - `expires_in` (`integer`, **required**) — seconds until expiration (e.g., `900`)
  - `user_id` (`string`, **required**)
- **Success Status**: `200 OK`
- **Error Status Codes**:
  - `401 Unauthorized` — `user_id` is not in `DevUserDirectory` (currently `"user_a"` and `"user_b"`).
  - `404 Not Found` — `BEA_DEV_AUTH_ENABLED` is `false` (the default) or `BEA_APP_ENV == "production"`.
  - `422 Unprocessable Entity` — missing/invalid `user_id` or extra fields.
- **Business Rules**: Strictly for local development and automated tests; must remain disabled in production.
- **Example Request**:
  ```json
  {
    "user_id": "user_a"
  }
  ```
- **Example Response (`200 OK`)**:
  ```json
  {
    "access_token": "<jwt_token>",
    "token_type": "bearer",
    "expires_in": 900,
    "user_id": "user_a"
  }
  ```

---

### 2.3 Create KYC Session
- **Method & Path**: `POST /api/v1/kyc/sessions`
- **Authentication**: Bearer JWT required
- **Request Headers**: `Authorization: Bearer <token>`, `Content-Type: application/json`
- **Request Schema (`CreateSessionRequest`, `additionalProperties: false`)**:
  - `applicant_ref` (`string | null`, **optional**, default `null`, `maxLength: 128`) — non-authoritative metadata only.
- **Response Schema (`KYCSessionResponse`)**:
  - `session_id` (`string`, **required**)
  - `owner_user_id` (`string`, **required**) — derived strictly from JWT `sub`
  - `state` (`string`, **required**) — `"CREATED"`
  - `applicant_ref` (`string | null`)
  - `created_at` (`string`, `date-time`, **required**)
  - `updated_at` (`string`, `date-time`, **required**)
  - `expires_at` (`string`, `date-time`, **required**) — `created_at + 30 min` default
  - `permitted_next_actions` (`array[string]`, **required**) — `["submit_documents"]`
  - `document_metadata` (`object | null`)
  - `capture_metadata` (`object | null`)
  - `verification_result` (`object | null`)
  - `dossier_id` (`string | null`)
- **Success Status**: `201 Created`
- **Error Status Codes**: `401`, `422`
- **Business Rules**: `owner_user_id` is always derived from the authenticated JWT, never from `applicant_ref`.
- **Example Request**:
  ```json
  {
    "applicant_ref": "demo_applicant_01"
  }
  ```
- **Example Response (`201 Created`)**:
  ```json
  {
    "session_id": "kyc_sess_a1b2c3d4e5f6",
    "owner_user_id": "user_a",
    "state": "CREATED",
    "applicant_ref": "demo_applicant_01",
    "created_at": "2026-11-27T04:00:00Z",
    "updated_at": "2026-11-27T04:00:00Z",
    "expires_at": "2026-11-27T04:30:00Z",
    "permitted_next_actions": ["submit_documents"],
    "document_metadata": null,
    "capture_metadata": null,
    "verification_result": null,
    "dossier_id": null
  }
  ```

---

### 2.4 Get KYC Session
- **Method & Path**: `GET /api/v1/kyc/sessions/{session_id}`
- **Authentication**: Bearer JWT required (must be session owner)
- **Request Headers**: `Authorization: Bearer <token>`
- **Path Parameters**: `session_id` (`string`, **required**)
- **Response Schema**: `KYCSessionResponse`
- **Success Status**: `200 OK`
- **Error Status Codes**:
  - `401 Unauthorized` — missing/invalid/expired JWT.
  - `403 Forbidden` — authenticated user is not `owner_user_id` (logs `UNAUTHORIZED_ACCESS_ATTEMPT`).
  - `404 Not Found` — `SESSION_NOT_FOUND`.
- **Business Rules**: If the session is past `expires_at`, `GET` transitions its persisted state to `"EXPIRED"` with `permitted_next_actions: []` and still returns `200 OK` (subsequent mutating calls return `410 SESSION_EXPIRED`).

---

### 2.5 Submit KYC Documents (Fixture Metadata)
- **Method & Path**: `POST /api/v1/kyc/sessions/{session_id}/documents`
- **Authentication**: Bearer JWT required (must be session owner)
- **Request Headers**: `Authorization: Bearer <token>`, `Content-Type: application/json`
- **Request Schema (`SubmitDocumentsRequest`, `additionalProperties: false`)**:
  - `document_type` (`string`, **required**, `minLength: 2`, `maxLength: 64`)
  - `front_fixture_ref` (`string`, **required**, `minLength: 1`, `maxLength: 64`)
  - `back_fixture_ref` (`string`, **required**, `minLength: 1`, `maxLength: 64`)
  - `document_country` (`string`, **optional**, default `"DZ"`, `minLength: 2`, `maxLength: 8`)
- **Response Schema**: `KYCSessionResponse` (`state: "DOCUMENTS_SUBMITTED"`, `permitted_next_actions: ["submit_captures"]`)
- **Success Status**: `200 OK`
- **Error Status Codes**: `401`, `403`, `404`, `409` (`INVALID_STATE_TRANSITION`), `410` (`SESSION_EXPIRED`), `422`
- **Business Rules**: Only permitted when `state == "CREATED"`. Accepts logical fixture IDs only (not filesystem paths or binary uploads).
- **Example Request**:
  ```json
  {
    "document_type": "national_id",
    "front_fixture_ref": "person_a_1",
    "back_fixture_ref": "person_a_1",
    "document_country": "DZ"
  }
  ```

---

### 2.6 Submit KYC Captures (Fixture Metadata)
- **Method & Path**: `POST /api/v1/kyc/sessions/{session_id}/captures`
- **Authentication**: Bearer JWT required (must be session owner)
- **Request Headers**: `Authorization: Bearer <token>`, `Content-Type: application/json`
- **Request Schema (`SubmitCapturesRequest`, `additionalProperties: false`)**:
  - `selfie_with_id_ref` (`string`, **required**, `minLength: 1`, `maxLength: 64`)
  - `live_video_ref` (`string`, **required**, `minLength: 1`, `maxLength: 64`)
  - `video_duration_seconds` (`number`, **required**, `>= 1.0`, `<= 30.0`)
  - `capture_source` (`"in_app_camera" | "synthetic_fixture"`, **optional**, default `"in_app_camera"`)
- **Response Schema**: `KYCSessionResponse` (`state: "BIOMETRIC_PENDING"`, `permitted_next_actions: ["verify_biometrics"]`)
- **Success Status**: `200 OK`
- **Error Status Codes**: `401`, `403`, `404`, `409` (`INVALID_STATE_TRANSITION`), `410` (`SESSION_EXPIRED`), `422`
- **Business Rules**: Only permitted when `state == "DOCUMENTS_SUBMITTED"`. Server sets `capture_metadata.liveness_verified = false`. **`live_video_ref` is recorded as metadata only and is NOT evidence of completed temporal liveness.**
- **Example Request**:
  ```json
  {
    "selfie_with_id_ref": "person_a_2",
    "live_video_ref": "synthetic_live_3s",
    "video_duration_seconds": 3.5,
    "capture_source": "synthetic_fixture"
  }
  ```

---

### 2.7 Run Biometric Verification
- **Method & Path**: `POST /api/v1/kyc/sessions/{session_id}/biometric/verify`
- **Authentication**: Bearer JWT required (must be session owner)
- **Request Headers**: `Authorization: Bearer <token>`
- **Request Body**: None
- **Response Schema**: `KYCSessionResponse` (with populated `verification_result` — see Section 4 for full nested schema)
- **Success Status**: `200 OK`
- **Error Status Codes**: `401`, `403`, `404`, `409` (`INVALID_STATE_TRANSITION`), `410` (`SESSION_EXPIRED`)
- **Business Rules**:
  - Only permitted when `state == "BIOMETRIC_PENDING"`.
  - Runs `RealAIVerificationAdapter` (YuNet + `QualityAssessor` + SFace cosine similarity) on `front_fixture_ref` vs `selfie_with_id_ref` when `BEA_BIOMETRIC_FIXTURES_ENABLED=true`.
  - When `BEA_BIOMETRIC_FIXTURES_ENABLED=false` (default), returns `overall_status: "PROCESSING_ERROR"`, `reason: "BIOMETRIC_FIXTURES_DISABLED"`, and routes the session to `state: "MANUAL_REVIEW"`.
  - Under the current implementation, **all** real AI outcomes (`EVIDENCE_COLLECTED`, `INSUFFICIENT_EVIDENCE`, `PROCESSING_ERROR`) route to `state: "MANUAL_REVIEW"` because PAD and temporal liveness are unavailable.

---

### 2.8 Submit KYC Dossier
- **Method & Path**: `POST /api/v1/kyc/sessions/{session_id}/submit`
- **Authentication**: Bearer JWT required (must be session owner)
- **Request Headers**: `Authorization: Bearer <token>`, `Content-Type: application/json`
- **Request Schema (`SubmitDossierRequest`, `additionalProperties: false`)**:
  - `personal_information` (`object`, **optional**, default `{}`)
- **Response Schema (`SubmitDossierResponse`)**:
  - `session_id` (`string`, **required**)
  - `dossier_id` (`string`, **required**)
  - `state` (`string`, **required**) — `"SUBMITTED"`
  - `submitted_at` (`string`, `date-time`, **required**)
- **Success Status**: `200 OK`
- **Error Status Codes**: `401`, `403`, `404`, `409` (`INVALID_STATE_TRANSITION`), `410` (`SESSION_EXPIRED`), `422`
- **Business Rules**: Only permitted when `state == "BIOMETRIC_APPROVED"`. Currently **blocked (`409`)** for all sessions processed by `RealAIVerificationAdapter` because sessions route to `MANUAL_REVIEW`.
- **Example Request**:
  ```json
  {
    "personal_information": {
      "city": "Algiers"
    }
  }
  ```

---

### 2.9 Get Simulated Wallet
- **Method & Path**: `GET /api/v1/wallet`
- **Authentication**: Bearer JWT required
- **Request Headers**: `Authorization: Bearer <token>`
- **Request Schema**: None
- **Response Schema (`WalletResponse`)**:
  - `currency` (`string`, **required**) — `"DZD"`
  - `balance` (`string`, **required**) — Decimal formatted to 2 places (e.g., `"10000.00"`)
  - `status` (`string`, **required**) — `"ACTIVE"`
- **Success Status**: `200 OK`
- **Error Status Codes**: `401`
- **Business Rules**: Returns the authenticated user's simulated `DZD` wallet (auto-created with `"10000.00"` on first access). Does not expose internal `wallet.id` or `owner_user_id`.
- **Example Response (`200 OK`)**:
  ```json
  {
    "currency": "DZD",
    "balance": "10000.00",
    "status": "ACTIVE"
  }
  ```

---

### 2.10 Authorize Simulated Payment
- **Method & Path**: `POST /api/v1/payments/authorize`
- **Authentication**: Bearer JWT required
- **Request Headers**: `Authorization: Bearer <token>`, `Content-Type: application/json`
- **Request Schema (`PaymentAuthorizeRequest`, `additionalProperties: false`)**:
  - `amount` (`number | string`, **required**) — Decimal > `0`, finite, max 2 decimal places
  - `currency` (`string`, **required**, `minLength: 3`, `maxLength: 8`) — normalized to uppercase; must equal `"DZD"`
  - `recipient_reference` (`string`, **required**, `minLength: 2`, `maxLength: 128`)
  - `verification_session_id` (`string`, **required**, `minLength: 1`, `maxLength: 64`)
- **Response Schema (`PaymentAuthorizeResponse`)**:
  - `payment_id` (`string`, **required**)
  - `status` (`"AUTHORIZED" | "REJECTED"`, **required**)
  - `reason` (`string`, **required**)
  - `amount` (`string`, **required**)
  - `currency` (`string`, **required**)
  - `recipient_reference` (`string`, **required**)
  - `authorized_at` (`string | null`, `date-time`)
- **Success Status**: `200 OK` *(schema possibility; currently blocked by policy)*
- **Error Status Codes**:
  - `401 Unauthorized` — missing/invalid/expired JWT.
  - `403 Forbidden` — `VERIFICATION_OWNERSHIP_VIOLATION` (`verification_session_id` belongs to another user).
  - `404 Not Found` — `VERIFICATION_SESSION_NOT_FOUND`.
  - `409 Conflict` — `VERIFICATION_SESSION_EXPIRED`, `VERIFICATION_EXPIRED_STALE` (>10 min old), `VERIFICATION_SESSION_ALREADY_CONSUMED` (one-time use), `BIOMETRIC_VERIFICATION_INSUFFICIENT`, `INSUFFICIENT_BALANCE`, `WALLET_INACTIVE`.
  - `422 Unprocessable Entity` — `UNSUPPORTED_CURRENCY` (anything other than `"DZD"`), invalid `amount`, or extra/forged fields.
- **Example Request**:
  ```json
  {
    "amount": "250.00",
    "currency": "DZD",
    "recipient_reference": "merchant_demo_01",
    "verification_session_id": "kyc_sess_a1b2c3d4e5f6"
  }
  ```
- **Current Expected Response (`409 Conflict`)**:
  ```json
  {
    "error": {
      "code": "BIOMETRIC_VERIFICATION_INSUFFICIENT",
      "message": "Payment authorization rejected: BIOMETRIC_VERIFICATION_INSUFFICIENT."
    }
  }
  ```

---

## 3. KYC State Machine & Fixture Workflow

### 3.1 `KYCState` Enum & Transitions
Defined in `backend/app/models/kyc_session.py` and enforced in `backend/app/services/kyc_service.py`:

| State | Permitted Next Actions | Currently Reachable? | Notes |
|---|---|---|---|
| `CREATED` | `submit_documents` | Yes | Initial state on `POST /sessions` |
| `DOCUMENTS_SUBMITTED` | `submit_captures` | Yes | After `POST /documents` |
| `BIOMETRIC_PENDING` | `verify_biometrics` | Yes | After `POST /captures` |
| `MANUAL_REVIEW` | `[]` (terminal for client) | **Yes (current default)** | All `RealAIVerificationAdapter` outcomes route here |
| `BIOMETRIC_APPROVED` | `submit_dossier` | **Blocked in real adapter** | Schema/service state exists; unreachable until PAD & temporal liveness are cleared |
| `BIOMETRIC_REJECTED` | `[]` | Schema/service only | Reachable only if an adapter returns `overall_status: "REJECTED"` |
| `SUBMITTED` | `[]` | **Blocked** | Requires `BIOMETRIC_APPROVED` |
| `EXPIRED` | `[]` | Yes | Triggered when `expires_at <= now` |

### 3.2 Fixture-Based Development Workflow & Limitations
- Fixture references (`front_fixture_ref`, `back_fixture_ref`, `selfie_with_id_ref`) are **logical IDs** resolved by `FixtureRegistry` against `data/synthetic/` (`person_a_1`, `person_a_2`, `person_b_1`).
- Clients must **never** send filesystem paths (`/` or `..` fail regex validation).
- `BEA_BIOMETRIC_FIXTURES_ENABLED` defaults to **`false`** and is strictly a development/test feature.
- The current adapter compares **two still-image fixtures** (`front_fixture_ref` vs `selfie_with_id_ref`). It does **not** ingest uploaded camera images or video, and `live_video_ref` is not processed for temporal liveness. This is **not** full remote KYC.

---

## 4. Biometric Verification Response Schema

`POST /api/v1/kyc/sessions/{session_id}/biometric/verify` returns `KYCSessionResponse` with `verification_result` matching `VerificationOutcomeResponse`:

- `verification_id` (`string`)
- `overall_status`: `"EVIDENCE_COLLECTED"` | `"INSUFFICIENT_EVIDENCE"` | `"PROCESSING_ERROR"` | `"MANUAL_REVIEW"` | `"UNAVAILABLE"` | `"APPROVED"` | `"REJECTED"`
  - *Note*: `"APPROVED"` and `"REJECTED"` are schema possibilities for future/test adapters; `RealAIVerificationAdapter` only emits `"EVIDENCE_COLLECTED"`, `"INSUFFICIENT_EVIDENCE"`, or `"PROCESSING_ERROR"`.
- **5 Component Checks (`ComponentCheckResult`: `{status, measurable, score, detail}`)**:
  - `face_detection`: `"PASS"` (score = min YuNet confidence), `"FAIL"`, or `"NOT_MEASURABLE"`
  - `image_quality`: `"PASS"`, `"WARNING"`, `"FAIL"`, or `"NOT_MEASURABLE"` (`score` is `null`; rule-based `QualityAssessor` avoids arbitrary single-number scores)
  - `identity_similarity`: `"PASS"` (score = SFace cosine similarity), `"FAIL"`, or `"NOT_MEASURABLE"` (**similarity alone is NOT identity approval**)
  - `passive_anti_spoofing`: Always `"UNAVAILABLE"` (`measurable: false`, `score: null`)
  - `temporal_liveness`: Always `"NOT_IMPLEMENTED"` (`measurable: false`, `score: null`)
- `reason` (`string`), `ai_latency_ms` (`float | null`), `executed_at` (`date-time`)

**Actual Example Response (`200 OK` from `RealAIVerificationAdapter` with `BEA_BIOMETRIC_FIXTURES_ENABLED=true`)**:
```json
{
  "session_id": "kyc_sess_a1b2c3d4e5f6",
  "owner_user_id": "user_a",
  "state": "MANUAL_REVIEW",
  "applicant_ref": null,
  "created_at": "2026-11-27T04:00:00Z",
  "updated_at": "2026-11-27T04:00:01Z",
  "expires_at": "2026-11-27T04:30:00Z",
  "permitted_next_actions": [],
  "document_metadata": {
    "document_type": "national_id",
    "document_country": "DZ",
    "front_fixture_ref": "person_a_1",
    "back_fixture_ref": "person_a_1",
    "recorded_at": "2026-11-27T04:00:00.100000+00:00"
  },
  "capture_metadata": {
    "selfie_with_id_ref": "person_a_2",
    "live_video_ref": "synthetic_live_3s",
    "video_duration_seconds": 3.5,
    "capture_source": "synthetic_fixture",
    "liveness_verified": false,
    "recorded_at": "2026-11-27T04:00:00.200000+00:00"
  },
  "verification_result": {
    "verification_id": "ver_1234567890ab",
    "overall_status": "EVIDENCE_COLLECTED",
    "face_detection": {
      "status": "PASS",
      "measurable": true,
      "score": 0.9312,
      "detail": "Single face detected in both ID portrait and selfie fixture."
    },
    "image_quality": {
      "status": "PASS",
      "measurable": true,
      "score": null,
      "detail": "doc=ACCEPTABLE, selfie=ACCEPTABLE"
    },
    "identity_similarity": {
      "status": "PASS",
      "measurable": true,
      "score": 0.7474,
      "detail": "Cosine similarity computed (no production threshold applied)."
    },
    "passive_anti_spoofing": {
      "status": "UNAVAILABLE",
      "measurable": false,
      "score": null,
      "detail": "Passive anti-spoofing weights held pending commercial license review."
    },
    "temporal_liveness": {
      "status": "NOT_IMPLEMENTED",
      "measurable": false,
      "score": null,
      "detail": "Temporal liveness is not implemented."
    },
    "reason": "EVIDENCE_COLLECTED_LIVENESS_UNAVAILABLE",
    "ai_latency_ms": 210.5,
    "executed_at": "2026-11-27T04:00:01Z"
  },
  "dossier_id": null
}
```

---

## 5. Simulated Wallet & Payment Rules
- **Simulated Only**: Wallet balances (`"10000.00"` `DZD` default) and payments are local database simulations; there is **no** connection to real BEA core banking or real money movement.
- **Currency & Amounts**: Only `"DZD"` is supported (`422 UNSUPPORTED_CURRENCY` otherwise). Amounts are `Decimal` (`Numeric(14, 2)`), strictly positive, finite, and max 2 decimal places.
- **Policy Enforcement (`DefaultPaymentAuthorizationPolicy`)**:
  - `verification_session_id` must exist (`404`) and belong to the authenticated payer (`403`).
  - Session must not be expired (`409`) and `verification_result.executed_at` must be within `10` minutes (`409 VERIFICATION_EXPIRED_STALE`).
  - Requires `state == "BIOMETRIC_APPROVED"`, `overall_status == "APPROVED"`, `passive_anti_spoofing.status == "PASS"`, and `temporal_liveness.status == "PASS"`.
  - Because PAD is `UNAVAILABLE` and temporal liveness is `NOT_IMPLEMENTED`, `POST /api/v1/payments/authorize` **always rejects with `409 BIOMETRIC_VERIFICATION_INSUFFICIENT`** in the real pipeline, leaving the wallet balance untouched.

---

## 6. Flutter Integration Guide

### 6.1 Authentication
1. Call `POST /api/v1/auth/dev-login` with `{"user_id": "user_a"}` (when backend is started with `BEA_DEV_AUTH_ENABLED=true`).
2. Extract `access_token` (`expires_in`: `900` seconds).
3. Store `access_token` securely (e.g., `flutter_secure_storage`) in memory/secure storage; never log it.
4. Attach `Authorization: Bearer <access_token>` to all `/kyc/*`, `/wallet`, and `/payments/*` requests.
5. Handle `401 Unauthorized` by clearing the token and prompting re-login.

### 6.2 KYC Sequence
1. `POST /api/v1/kyc/sessions` with `{}` (or `{"applicant_ref": "..."}`) → save `session_id`.
2. `POST /api/v1/kyc/sessions/{session_id}/documents` with `document_type`, `front_fixture_ref`, `back_fixture_ref`.
3. `POST /api/v1/kyc/sessions/{session_id}/captures` with `selfie_with_id_ref`, `live_video_ref`, `video_duration_seconds`.
4. `POST /api/v1/kyc/sessions/{session_id}/biometric/verify` → inspect `state` (`MANUAL_REVIEW`) and `verification_result` component statuses.
5. Do **not** expect `POST .../submit` to succeed yet (`409 INVALID_STATE_TRANSITION`).

### 6.3 Wallet & Payments
- **Wallet**: `GET /api/v1/wallet` with Bearer JWT → displays `balance` + `currency` (`"DZD"`).
- **Payments**: `POST /api/v1/payments/authorize` with `amount`, `currency: "DZD"`, `recipient_reference`, `verification_session_id`. Handle `409 BIOMETRIC_VERIFICATION_INSUFFICIENT` explicitly in UI as a blocked/unverified security state.

### 6.4 Network Configuration
- Start FastAPI from `backend/` bound to all interfaces for LAN/device access:
  ```powershell
  .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
  ```
- **Base URL by client environment** (make configurable via `--dart-define=API_BASE_URL=...`; never hardcode an IP):
  - **Android Emulator**: `http://10.0.2.2:8000`
  - **iOS Simulator / Localhost Desktop**: `http://127.0.0.1:8000`
  - **Physical Device or Another Laptop on LAN**: `http://<HOST_LAN_IP>:8000` (ensure Windows Firewall allows inbound TCP `8000` on private network).

---

## 7. Planned / Not Yet Implemented Endpoints
The following endpoints from the initial project plan are **NOT implemented** and must not be called by Flutter:
- `POST /api/v1/auth/login` (biometric login) & `POST /api/v1/auth/login-pin`
- `POST /api/v1/biometric/verify` (post-enrollment verification)
- `GET /api/v1/audit/events` (audit log viewer)
- Multipart binary media upload on `/documents` or `/captures` (or `/liveness`)
