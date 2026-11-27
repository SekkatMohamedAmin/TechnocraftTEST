# API Contract (v1)

> **Status**: Proposed team contract (refined in Task 01 from the initial PDF Section 20 sketch). These endpoints are our proposed API contracts, not requirements quoted from BEA. Do not change schemas without coordinating between Backend and Mobile.

Base prefix: `/api/v1`

---

## 1. KYC Onboarding Session Flow (Approved Team Flow — Task 01)

### 1.1 Implementation Status (Milestone 3C)
- **Implemented (Authenticated, Server-Owned)**:
  - `GET /health`
  - `POST /api/v1/auth/dev-login` *(Development-only: enabled only when `BEA_DEV_AUTH_ENABLED=true` and `BEA_APP_ENV!=production`; issues 15-min HS256 JWT for `user_a` / `user_b`)*
  - `POST /api/v1/kyc/sessions` *(derives `owner_user_id` from Bearer JWT; `applicant_ref` is non-authoritative metadata)*
  - `GET /api/v1/kyc/sessions/{session_id}` *(401 unauthenticated, 403 non-owner, 404 missing)*
  - `POST /api/v1/kyc/sessions/{session_id}/documents` *(fixture refs; ownership enforced)*
  - `POST /api/v1/kyc/sessions/{session_id}/captures` *(fixture refs; `liveness_verified: false`; ownership enforced)*
  - `POST /api/v1/kyc/sessions/{session_id}/biometric/verify` *(requires `BEA_BIOMETRIC_FIXTURES_ENABLED=true` in dev/test; runs YuNet + Quality + SFace; reports `passive_anti_spoofing: UNAVAILABLE`, `temporal_liveness: NOT_IMPLEMENTED`, routes to `MANUAL_REVIEW`)*
  - `POST /api/v1/kyc/sessions/{session_id}/submit` *(enforces `BIOMETRIC_APPROVED` + ownership)*
  - `GET /api/v1/wallet` *(simulated `DZD` Decimal balance; ownership derived from JWT)*
  - `POST /api/v1/payments/authorize` *(simulated atomic debit + `PaymentAuthorizationPolicy`; **intentionally rejects** with `409 BIOMETRIC_VERIFICATION_INSUFFICIENT` while PAD/liveness is unavailable)*
- **Not Implemented / Not Production-Ready**:
  - Production user authentication, multipart binary media ingestion (fixture-based verification is not production media ingestion), real BEA banking or money movement, and cleared PAD/liveness enabling biometric payment approval.

### 1.2 Create KYC Session
**`POST /api/v1/kyc/sessions`**

Creates a new KYC onboarding session and returns a `session_id`.

**Request**
```json
{
  "phone": "+213555000000",
  "full_name": "Test User"
}
```
**Response (`201 Created`)**
```json
{
  "session_id": "kyc_sess_123",
  "status": "CREATED",
  "expires_at": "2026-11-26T23:59:00Z"
}
```

### 1.2 Upload Identity Documents & Supporting Selfie-with-ID
**`POST /api/v1/kyc/sessions/{session_id}/documents`**

Uploads identity card front/back images and the selfie-with-ID (supporting evidence that the user holds the document; not sufficient for liveness).

**Request** (`multipart/form-data` or base64 JSON — to be finalized with Flutter dev)
- `id_front`: image file
- `id_back`: image file
- `selfie_with_id`: image file

**Response (`200 OK`)**
```json
{
  "session_id": "kyc_sess_123",
  "document_status": "CAPTURED",
  "id_face_detected": true,
  "supporting_evidence_captured": true
}
```

### 1.3 Upload Guided Live Selfie Video for Liveness
**`POST /api/v1/kyc/sessions/{session_id}/liveness`**

Uploads the short guided selfie video (~3–5 seconds) for liveness assessment and best-frame extraction.

**Request** (`multipart/form-data`)
- `live_video`: video file (3–5s)

**Response (`200 OK`)**
```json
{
  "session_id": "kyc_sess_123",
  "liveness_status": "CAPTURED",
  "liveness_score": 0.981,
  "quality_score": 0.94,
  "frames_analyzed": 15
}
```

### 1.4 Run Biometric Verification
**`POST /api/v1/kyc/sessions/{session_id}/biometric/verify`**

Authoritatively evaluates the ID portrait against the suitable face frame from the live video, combines similarity, liveness, quality, and supporting evidence, persists a `verification_events` audit record, and returns one of `APPROVED`, `REJECTED`, or `REVIEW`.

**Request**
```json
{
  "session_id": "kyc_sess_123"
}
```

**Response (`200 OK`)**
```json
{
  "verification_id": "ver_123",
  "decision": "APPROVED",
  "face_similarity": 0.973,
  "liveness_score": 0.981,
  "quality_score": 0.94,
  "reason": "MATCH"
}
```
*`decision` values: `"APPROVED"` | `"REJECTED"` | `"REVIEW"`.*

### 1.5 Submit KYC Dossier
**`POST /api/v1/kyc/sessions/{session_id}/submit`**

Submits the KYC dossier **only after backend-side verification**. Backend validates that the session has an `APPROVED` (or `REVIEW` if manual review queue is enabled) `verification_id` in `verification_events`. Never trusts a client-supplied `verified: true`.

**Request**
```json
{
  "verification_id": "ver_123",
  "personal_information": {}
}
```

**Response (`200 OK` / `201 Created`)**
```json
{
  "dossier_id": "kyc_123",
  "user_id": "user_123",
  "status": "SUBMITTED"
}
```

---

## 2. Authentication & Payment Endpoints (PDF Section 20)

### 2.1 Biometric Login
**`POST /api/v1/auth/login`**
```json
// Request
{ "user_id": "user_123", "biometric_verification_id": "ver_456" }
// Response
{ "access_token": "<token>", "expires_in": 900 }
```
*(Plus `POST /api/v1/auth/login-pin` for PIN fallback.)*

### 2.2 Biometric Verification (Post-Enrollment / Payment)
**`POST /api/v1/biometric/verify`**
Used after onboarding (for login or payment authorization) to verify a live capture against the user's enrolled `biometric_templates` embedding.

### 2.3 Payment Authorization
**`POST /api/v1/payments/authorize`**
```json
// Request
{ "merchant_id": "merchant_123", "amount": 18500, "biometric_verification_id": "ver_789" }
// Response
{ "transaction_id": "txn_123", "status": "AUTHORIZED" }
```

### 2.4 Supporting Endpoints (To Be Finalized Before Phase 3)
- `GET /api/v1/wallet` (wallet balance & simulated funding)
- `GET /api/v1/audit/events` (verification audit log for P1 technical/security view)
