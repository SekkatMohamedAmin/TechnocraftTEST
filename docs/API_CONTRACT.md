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
- **Business Rules**: If the session is past `expires_at`, `GET` transitions its persisted state to `"EXPIRED"` with `permitted_next_actions: []` and still returns `200 OK` (subsequent mutating calls return `410 SESSION_EXPIRED`). Exceptions (review H1): `SUBMITTED` sessions never expire, and `MANUAL_REVIEW` sessions ignore `expires_at` and expire only `BEA_MANUAL_REVIEW_RETENTION_DAYS` (default 7) after their last update. A reviewer APPROVE resets `expires_at` to now + the onboarding TTL so the applicant can submit the dossier; a REJECT deletes the session's remaining media and enrollment template.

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

### 2.6a Issue Active Liveness Challenge (DEC-015)
- **Method & Path**: `POST /api/v1/kyc/sessions/{session_id}/liveness/challenge`
- **Authentication**: Bearer JWT required (must be session owner)
- **Request Body**: None
- **Response Schema (`LivenessChallengeResponse`)**: `session_id`, `challenge_id` (`lch_` + 32 hex), `steps` (array of `"LEFT" | "RIGHT" | "CENTER"`, length `BEA_LIVENESS_CHALLENGE_LENGTH`, default 5), `issued_at`, `expires_at` (default +120 s), `attempt`, `max_attempts` (default 3), `max_video_bytes` (default 15 MB), `accepted_content_types`, `liveness_method: "ACTIVE_CHALLENGE"`, `limitations`
- **Success Status**: `201 Created`
- **Error Status Codes**: `401`, `403`, `404`, `409` (`INVALID_STATE_TRANSITION`, `LIVENESS_ATTEMPTS_EXHAUSTED`), `410`
- **Business Rules**:
  - Only permitted when `state == "DOCUMENTS_SUBMITTED"`. Steps are generated server-side with a CSPRNG: no consecutive repeats, first step is never `CENTER`, at least one `LEFT` and one `RIGHT`.
  - Issuing a new challenge replaces any unanswered one and consumes one attempt. Once `max_attempts` is reached, the next request moves the session to `MANUAL_REVIEW` and returns `409 LIVENESS_ATTEMPTS_EXHAUSTED`.
  - **Step semantics are in image coordinates of the uploaded, non-mirrored video**: `LEFT` = nose moves toward the image's left edge, `RIGHT` = toward the right edge, `CENTER` = facing the camera. The recording must **start** facing the camera. The mobile app maps these to user-facing instructions (front cameras often mirror the preview, not the file; verify per platform). Ask for a moderate turn (~30°); turns beyond ~48° make frames unusable.
  - This is **weak liveness evidence**, NOT presentation-attack detection.

---

### 2.6b Upload Liveness Challenge Video (DEC-015)
- **Method & Path**: `PUT /api/v1/kyc/sessions/{session_id}/liveness/video?challenge_id=<challenge_id>`
- **Authentication**: Bearer JWT required (must be session owner)
- **Request Headers**: `Authorization: Bearer <token>`, `Content-Type: video/mp4 | video/quicktime | video/webm | video/x-msvideo`, `Content-Length` recommended
- **Request Body**: the raw video bytes (not multipart, not JSON)
- **Response Schema**: `KYCSessionResponse` (`state: "BIOMETRIC_PENDING"`, `capture_metadata.capture_mode: "active_challenge_video"`)
- **Success Status**: `200 OK`
- **Error Status Codes**: `401`, `403`, `404`, `409` (`INVALID_STATE_TRANSITION`, `LIVENESS_CHALLENGE_NOT_ISSUED`, `LIVENESS_CHALLENGE_MISMATCH`, `LIVENESS_CHALLENGE_ALREADY_USED`, `LIVENESS_CHALLENGE_EXPIRED`), `410`, `413` (`MEDIA_TOO_LARGE`), `415` (`UNSUPPORTED_MEDIA_TYPE`), `422` (`EMPTY_MEDIA`, `MEDIA_SIGNATURE_MISMATCH`, invalid `challenge_id`)
- **Business Rules**:
  - Ownership, state and challenge validity are checked **before** any bytes are stored. The body is streamed to private server storage (`BEA_BIOMETRIC_STORAGE_DIR`) under a server-generated name, with a hard byte cap and a container-signature check.
  - A challenge can be answered once. The stored video is **deleted** after `/biometric/verify` runs, or when the session expires. Storage paths are never returned.
  - The selfie used for face matching is taken from this video, so the client cannot choose the comparison image.
- **Example**:
  ```powershell
  curl.exe -X PUT "http://127.0.0.1:8000/api/v1/kyc/sessions/$SID/liveness/video?challenge_id=$CID" `
    -H "Authorization: Bearer $TOKEN" -H "Content-Type: video/mp4" --data-binary "@challenge.mp4"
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
  - **Fixture path** (`/captures`): all real AI outcomes (`EVIDENCE_COLLECTED`, `INSUFFICIENT_EVIDENCE`, `PROCESSING_ERROR`) route to `state: "MANUAL_REVIEW"`; this path never approves.
  - **Active-challenge path** (`/liveness/video`): evaluates the head-turn challenge, then matches the ID fixture (`front_fixture_ref`) against a frontal frame from the video using the SFace vendor-default cosine threshold `BEA_IDENTITY_MATCH_THRESHOLD` (`0.363`, **not calibrated**).
    - Challenge FAIL → `REJECTED` (`LIVENESS_CHALLENGE_FAILED`) → `BIOMETRIC_REJECTED`.
    - Challenge `INSUFFICIENT_EVIDENCE` / `PROCESSING_ERROR` → back to `DOCUMENTS_SUBMITTED` for a new challenge while attempts remain, otherwise `MANUAL_REVIEW`.
    - With `BEA_LIVENESS_POLICY=active_challenge`: similarity below threshold → `REJECTED` (`IDENTITY_MISMATCH`); quality `WARNING` → `EVIDENCE_COLLECTED` (`MANUAL_REVIEW`); otherwise `APPROVED` (`APPROVED_ACTIVE_CHALLENGE_POLICY`) → `BIOMETRIC_APPROVED`.
    - With `BEA_LIVENESS_POLICY=strict_pad` (default): `EVIDENCE_COLLECTED` (`EVIDENCE_COLLECTED_PAD_UNAVAILABLE`) → `MANUAL_REVIEW`.
  - `passive_anti_spoofing.status` is always `UNAVAILABLE`. `temporal_liveness.method == "ACTIVE_CHALLENGE"` identifies challenge evidence. The observed pose sequence is not returned (only coarse reason codes).
  - `BEA_LIVENESS_POLICY=active_challenge` is refused at startup unless `BEA_APP_ENV` is `development` or `demo`.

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
| `DOCUMENTS_SUBMITTED` | `submit_captures`, `issue_liveness_challenge`, `upload_liveness_video` | Yes | After `POST /documents`; also re-entered after a retryable challenge result |
| `BIOMETRIC_PENDING` | `verify_biometrics` | Yes | After `POST /captures` or `PUT /liveness/video` |
| `VERIFYING` | `[]` | Transient | Set atomically while AI runs; a concurrent second `verify` gets `409 INVALID_STATE_TRANSITION` |
| `MANUAL_REVIEW` | `[]` (terminal for client) | Yes | Fixture path outcomes; `strict_pad` challenge outcomes; exhausted attempts |
| `BIOMETRIC_APPROVED` | `submit_dossier` | **Only with `BEA_LIVENESS_POLICY=active_challenge`** | Challenge PASS + identity PASS + quality PASS |
| `BIOMETRIC_REJECTED` | `[]` | Yes (challenge path) | Challenge FAIL, or identity mismatch under `active_challenge` |
| `SUBMITTED` | `[]` | Only with `active_challenge` policy | Requires `BIOMETRIC_APPROVED` |
| `EXPIRED` | `[]` | Yes | Triggered when `expires_at <= now` (not for `SUBMITTED`; `MANUAL_REVIEW` after the review retention period) |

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
  - Requires `state == "BIOMETRIC_APPROVED"` and `overall_status == "APPROVED"`, plus liveness according to `BEA_LIVENESS_POLICY`:
    - `strict_pad` (default): `passive_anti_spoofing.status == "PASS"` and `temporal_liveness.status == "PASS"`. PAD is `UNAVAILABLE`, so payments **always reject with `409 BIOMETRIC_VERIFICATION_INSUFFICIENT`**.
    - `active_challenge` (prototype demo, DEC-015): `temporal_liveness.status == "PASS"` with `method == "ACTIVE_CHALLENGE"`, and `passive_anti_spoofing.status` in `PASS | UNAVAILABLE` (a PAD `FAIL` still blocks). This accepts **weak** liveness and must never be described as anti-spoofing.
  - Known coupling (open): the payment must use the same KYC session, before `/submit`, within 10 minutes of verification, once per session.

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
3. **Preferred (camera)**: `POST .../liveness/challenge` → show `steps` to the user → record one video performing them, starting centered → `PUT .../liveness/video?challenge_id=...` with the raw video bytes before `expires_at`.
   **Legacy (fixtures)**: `POST .../captures` with `selfie_with_id_ref`, `live_video_ref`, `video_duration_seconds` (always ends in `MANUAL_REVIEW`).
4. `POST /api/v1/kyc/sessions/{session_id}/biometric/verify` → branch on `state`: `BIOMETRIC_APPROVED` (continue), `BIOMETRIC_REJECTED` (show reason), `DOCUMENTS_SUBMITTED` (retry: request a new challenge), `MANUAL_REVIEW` (stop).
5. `POST .../submit` succeeds only from `BIOMETRIC_APPROVED`.

### 6.3 Wallet & Payments
- **Wallet**: `GET /api/v1/wallet` with Bearer JWT → displays `balance` + `currency` (`"DZD"`).
- **Payments**: `POST /api/v1/payments/authorize` with `amount`, `currency: "DZD"`, `recipient_reference`, `verification_session_id`. Handle `409 BIOMETRIC_VERIFICATION_INSUFFICIENT` explicitly in UI as a blocked/unverified security state.

### 6.4 Network Configuration
- Start FastAPI from `backend/` bound to all interfaces for LAN/device access:
  ```powershell
  .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
  ```
- **Base URL by client environment** (configurable via `--dart-define=API_BASE_URL=...`; Flutter currently defaults to the connected BEA server at `http://10.80.32.133:8000`):
  - **Android Emulator**: `http://10.0.2.2:8000`
  - **iOS Simulator / Localhost Desktop**: `http://127.0.0.1:8000`
  - **Physical Device or Another Laptop on LAN**: `http://<HOST_LAN_IP>:8000` (ensure Windows Firewall allows inbound TCP `8000` on private network).

---

## 7. Planned / Not Yet Implemented Endpoints & Phase 2 Auth Endpoints
The following endpoints from the initial project plan remain **NOT implemented** on the customer API and must not be called by Flutter:
- `POST /api/v1/auth/login-pin`
- `POST /api/v1/biometric/verify` (replaced by the payment step-up flow in Section 8)
- `GET /api/v1/audit/events` (customer-facing audit log viewer; staff audit logs are served via `/api/v1/staff/audit/events` per Section 9)

### Phase 2 Accounts & Biometric Login Endpoints (DEC-020 — Implemented)
- `POST /api/v1/auth/onboarding-session` — issues an anonymous onboarding JWT (`token_use="onboarding"`), scoped strictly to `/api/v1/kyc/sessions*` (rejected `403` on `/wallet`, `/payments/*`, `/biometric/*`, `/auth/me`). On `POST /api/v1/kyc/sessions/{session_id}/submit`, creates the `User` account, `BEA-XXXXXXXX` `customer_number`, and `10000.00 DZD` wallet, and returns `user_id`, `customer_number`, and `access_token`.
- `POST /api/v1/auth/login/challenge` (`{"identifier": "<email or customer_number>"}`) — issues a one-time head-turn challenge (`lver_...`). Locked after 3 failed attempts (`403 ACCOUNT_LOCKED_REVERIFY`).
- `PUT /api/v1/auth/login/{login_verification_id}/video` — streams raw challenge video bytes.
- `POST /api/v1/auth/login/verify` (`{"login_verification_id": "lver_..."}`) — verifies challenge + PAD + SFace template match and returns `TokenResponse` (with `customer_number`).
- `GET /api/v1/auth/me` — returns `UserProfileResponse` for the authenticated customer.

---

## 8. Design-Connected Flow Endpoints (DEC-017)

These endpoints let the designed Flutter screens run against the real backend: real ID document photos, biometric enrollment at account opening, and a fresh biometric step-up for every payment. All of them require `Authorization: Bearer <token>` and use the error format in Section 1.3. All biometric decisions stay on the server.

### 8.1 Upload ID Document Image
- **Method & Path**: `PUT /api/v1/kyc/sessions/{session_id}/documents/{side}?document_type=<national_id|passport>`
  - `side`: `front` or `back` (`back` is rejected for `passport`)
- **Request Headers**: `Content-Type: image/jpeg | image/png`
- **Request Body**: the raw image bytes (not multipart, not JSON). Max `BEA_MAX_DOCUMENT_IMAGE_BYTES` (default 8 MB).
- **Response Schema**: `KYCSessionResponse`
- **Business Rules**:
  - Only permitted when `state == "CREATED"`. Ownership is checked before any bytes are stored.
  - The image header must declare 200–8000 px per side and at most 16 megapixels (checked before decoding). Re-uploading a side replaces it.
  - All sides must share one `document_type`; a different type for the second side gives `409 DOCUMENT_TYPE_MISMATCH`.
  - When all required sides are present (`national_id`: front + back; `passport`: front), the session moves to `DOCUMENTS_SUBMITTED` with `document_metadata = {document_type, document_country: "DZ", source: "upload", sides_received, recorded_at, mrz_data?}`. When Tesseract 5 is available on the host, `mrz_data` contains `{status: "PARSED" | "NOT_FOUND" | "UNAVAILABLE" | "ERROR", detail, fields}` from ICAO 9303 TD1/TD3 parsing (best-effort, non-blocking). Storage paths are never returned.
  - The front image is the ID portrait used for face matching. Images are deleted when the session reaches a final state (approved, rejected, manual review) or expires.
- **Errors**: `401`, `403`, `404`, `409` (`INVALID_STATE_TRANSITION`, `DOCUMENT_TYPE_MISMATCH`), `410`, `413` (`MEDIA_TOO_LARGE`), `415` (`UNSUPPORTED_MEDIA_TYPE`), `422` (`EMPTY_MEDIA`, `MEDIA_SIGNATURE_MISMATCH`, `INVALID_IMAGE`, `DOCUMENT_SIDE_NOT_ALLOWED`, invalid `document_type`/`side`)
- `permitted_next_actions` in `CREATED`: `["submit_documents", "upload_document_image"]`.
- The liveness challenge flow (Sections 2.6a, 2.6b, 2.7) then works with uploaded documents **without** `BEA_BIOMETRIC_FIXTURES_ENABLED`.

### 8.2 Biometric Enrollment on Dossier Submission
- `POST /api/v1/kyc/sessions/{session_id}/submit` is unchanged, except that the response gains `biometric_enrolled: bool`.
- When the session was approved through the active challenge, the server stores the user's face template (SFace embedding of the frontal video frame, never returned) in `biometric_templates`. A newer enrollment replaces the older one.
- `GET /api/v1/biometric/enrollment` → `{"enrolled": bool, "enrolled_at": datetime | null, "model": "sface_2021dec" | null}`.

### 8.3 Create Payment Step-Up Verification
- **Method & Path**: `POST /api/v1/payments/verifications`
- **Request Schema (`PaymentVerificationCreateRequest`, `additionalProperties: false`)**: `amount`, `currency`, `recipient_reference` (same rules as `PaymentAuthorizeRequest`)
- **Response Schema (`PaymentVerificationChallengeResponse`)**: `verification_id` (`pver_` + 32 hex), `steps` (same semantics as Section 2.6a), `issued_at`, `expires_at` (default +120 s), `amount`, `currency`, `recipient_reference`, `max_video_bytes`, `accepted_content_types`, `liveness_method: "ACTIVE_CHALLENGE"`, `limitations`
- **Success Status**: `201 Created`
- **Errors**: `401`, `409` (`BIOMETRIC_NOT_ENROLLED`), `422` (validation, `UNSUPPORTED_CURRENCY`)

### 8.4 Upload Payment Step-Up Video (verifies synchronously)
- **Method & Path**: `PUT /api/v1/payments/verifications/{verification_id}/video`
- **Request Headers / Body**: as Section 2.6b (raw video bytes; `video/mp4 | video/quicktime | video/webm | video/x-msvideo`)
- **Response Schema (`PaymentVerificationResultResponse`)**: `verification_id`, `status` (`APPROVED | REJECTED | RETRY`), `reason`, `temporal_liveness` (`ComponentCheckResult`, `method: "ACTIVE_CHALLENGE"`), `identity_match` (`{status: PASS | FAIL | NOT_MEASURABLE, detail}`, **no score**), `passive_anti_spoofing` (always `UNAVAILABLE`), `executed_at`, `valid_until` (`null` unless `APPROVED`)
- **Business Rules**:
  - The challenge is evaluated, then a frontal frame is matched against the enrolled template with `BEA_IDENTITY_MATCH_THRESHOLD` (uncalibrated vendor default).
  - `RETRY` = the video was unusable (too short, poor quality, decode error); create a new verification.
  - One video per verification. The video is deleted after evaluation.
  - `APPROVED` only under `BEA_LIVENESS_POLICY=active_challenge`. Under `strict_pad`, the result is `REJECTED` with `PAD_REQUIRED`.
- **Errors**: `401`, `403`, `404`, `409` (`VERIFICATION_ALREADY_USED`, `VERIFICATION_EXPIRED`, `BIOMETRIC_NOT_ENROLLED`), `413`, `415`, `422`

### 8.5 Authorize Payment with a Step-Up Verification
- `POST /api/v1/payments/authorize` (Section 2.10) takes a `pver_…` id in `verification_session_id`. **A step-up is required for every payment**: a KYC session id is rejected with `409 STEP_UP_REQUIRED` unless `BEA_ALLOW_KYC_SESSION_PAYMENTS=true` (legacy DEC-014 path, off by default).
- **Rules for `pver_` ids**:
  - The verification must belong to the payer, have `status == APPROVED`, and be unused.
  - `executed_at` must be within `BEA_PAYMENT_VERIFICATION_MAX_AGE_MINUTES`.
  - `amount`, `currency` and `recipient_reference` must equal the verified ones (`409 VERIFICATION_PAYMENT_MISMATCH`).
  - Consumption and debit are atomic, as for KYC sessions.
- `BEA_LIVENESS_POLICY` is re-checked at authorisation: an approved step-up is refused (`409 BIOMETRIC_VERIFICATION_INSUFFICIENT`) after switching to `strict_pad`.
- Additional errors: `409` (`STEP_UP_REQUIRED`, `VERIFICATION_NOT_APPROVED`, `VERIFICATION_PAYMENT_MISMATCH`, `VERIFICATION_SESSION_ALREADY_CONSUMED`, `VERIFICATION_EXPIRED_STALE`, `BIOMETRIC_VERIFICATION_INSUFFICIENT`, `INSUFFICIENT_BALANCE`, `WALLET_INACTIVE`). Amounts above 1,000,000,000 are rejected with `422`.

### 8.6 Payment History
- **Method & Path**: `GET /api/v1/payments?limit=<1..100, default 50>`
- **Response Schema (`PaymentHistoryResponse`)**: `{"items": [{"payment_id", "amount", "currency", "recipient_reference", "status", "failure_reason", "created_at", "authorized_at"}]}`, newest first. Only the caller's own payments are listed.

---

## 9. Staged Pipeline Changes (DEC-018 / DEC-019)
- **Scores are no longer returned to clients.**
  - Every `ComponentCheckResult.score` in `verification_result` (KYC) and in step-up responses is `null`.
  - The full record (spec §6.1 JSON: `decision`, `face_similarity`, `liveness_score`, `quality_score`, `reason`, `thresholds`, `stages`) is stored server-side only, for the staff portal.
- **`passive_anti_spoofing`** is now produced by the MiniFASNet ensemble (`method: "MINIFASNET_V2_V1SE"`):
  - `PASS`/`FAIL` against `BEA_LIVENESS_SCORE_THRESHOLD`.
  - `NOT_MEASURABLE` when the challenge failed first.
  - `UNAVAILABLE` when the weights are missing (the decision then fails closed).
  - Demo licence only; not validated.
- **New public reason codes**:
  - `PASSIVE_LIVENESS_FAILED`: REJECTED, the passive score is below the threshold.
  - `PAD_UNAVAILABLE`: PROCESSING_ERROR for KYC, RETRY for step-up.
  - `EVIDENCE_COLLECTED_AUTO_DECISION_DISABLED`: `strict_pad`; replaces `EVIDENCE_COLLECTED_PAD_UNAVAILABLE`.
- **Unchanged codes**: `APPROVED_ACTIVE_CHALLENGE_POLICY`, `STEP_UP_APPROVED_ACTIVE_CHALLENGE_POLICY`, `IDENTITY_MISMATCH`, `LIVENESS_CHALLENGE_FAILED`, `LIVENESS_EVIDENCE_INSUFFICIENT`, `QUALITY_RETAKE_REQUIRED`, `DETECTION_FAILED`, `PAD_REQUIRED`.
- **Quality**: `image_quality` is `WARNING` when a metric warns (score 0.6). Onboarding then goes to `EVIDENCE_COLLECTED` / `QUALITY_REVIEW_REQUIRED` (manual review). `FAIL` (< `BEA_MINIMUM_QUALITY_SCORE`) gives `QUALITY_RETAKE_REQUIRED`.
- **Liveness gates matching**: when `passive_anti_spoofing` is `FAIL`, `identity_similarity` is `NOT_MEASURABLE` (never computed).
- **`strict_pad`**: a passive FAIL gives `EVIDENCE_COLLECTED_AUTO_DECISION_DISABLED` (KYC) or `PAD_REQUIRED` (step-up), never an automatic rejection.
- **ID image rules**: a second face is accepted only as a same-person ghost portrait. A face larger than 20% of the "ID" image is refused. Both give `DETECTION_FAILED`.
- **Errors**: alignment, embedding and model errors give `PROCESSING_ERROR` / `AI_PROCESSING_ERROR` (step-up: `RETRY`).
- **Removed codes**: `LIVENESS_VIDEO_PROCESSING_ERROR` (now `LIVENESS_EVIDENCE_INSUFFICIENT`) and `EVIDENCE_COLLECTED_PAD_UNAVAILABLE` (now `EVIDENCE_COLLECTED_AUTO_DECISION_DISABLED`).

---

## 10. Phase 3 — Staff Review Portal Endpoints (DEC-020)

Staff accounts (`ADMIN` or `REVIEWER`) are CLI-seeded (`python -m app.cli.seed_staff`) using `scrypt` password hashing and RFC 6238 TOTP. Staff JWTs carry `token_use="staff"` and are rejected (`403`) on customer endpoints; customer/onboarding JWTs are rejected (`403`) on `/api/v1/staff/*`.

- `POST /api/v1/staff/login` (`StaffLoginRequest`: `username`, `password`, `totp_code`) → `StaffTokenResponse` (`access_token`, `token_type`, `expires_in`, `staff_id`, `username`, `role`).
- `GET /api/v1/staff/me` → `StaffProfileResponse` (`staff_id`, `username`, `role`).
- `GET /api/v1/staff/kyc/queue?state=MANUAL_REVIEW&limit=50` → `list[StaffKYCQueueItem]` (includes server-side `pipeline_result` and `verification_result`).
- `GET /api/v1/staff/kyc/queue/stream?state=MANUAL_REVIEW&once=false` → Server-Sent Events (`text/event-stream`, `event: queue_update`) pushing queue updates.
- `GET /api/v1/staff/kyc/sessions/{session_id}` → `StaffKYCSessionDetail` (queue fields plus `document_metadata`, `capture_metadata`, `dossier_id`, `audit_events`).
- `POST /api/v1/staff/kyc/sessions/{session_id}/decision` (`StaffDecisionRequest`: `decision` in `APPROVE | REJECT`, `note`) → `StaffDecisionResponse`. Transitions `MANUAL_REVIEW` to `BIOMETRIC_APPROVED` or `BIOMETRIC_REJECTED` and records a `STAFF_KYC_APPROVED` / `STAFF_KYC_REJECTED` audit event.
- `GET /api/v1/staff/audit/events?limit=100` → `list[StaffAuditEventItem]` (supports `q`, `event_type`, `session_id`, `sort_dir`, `offset`).
- `POST /api/v1/staff/users/{user_id}/unlock` (`users:unlock` + clearance ≥ 3) → `{"user_id": "...", "status": "ACTIVE"}`; resets `failed_biometric_logins` for `LOCKED_REVERIFY` accounts.
- `GET /api/v1/staff/agents`, `POST /api/v1/staff/agents` (`CreateStaffAgentRequest`), `PATCH /api/v1/staff/agents/{staff_id}` (`UpdateStaffAgentRequest`) — ABAC staff agent provisioning & management (`staff:manage`).
- `GET /api/v1/staff/logins` — searchable/filterable biometric login tracking (`logins:read`).
- `GET /api/v1/staff/telemetry/summary` & `GET /api/v1/staff/telemetry/stream` (SSE `telemetry_update`) — real-time onboarding + login tracking (`kyc:read`).

---

## 11. Real-Time Active-Challenge Guidance (UX Coaching Only)

- `POST /api/v1/kyc/sessions/{session_id}/liveness/guide?target_step=<CENTER|LEFT|RIGHT>` — accepts a raw `image/jpeg` or `image/png` preview frame (max 2 MB) and returns `LiveGuidanceResponse` (`face_detected`, `face_count`, `quality_status`, `yaw_ratio`, `detected_pose`, `target_step`, `step_satisfied`, `hint`, `message`, `pose_progress`).
- `WS /api/v1/kyc/sessions/{session_id}/liveness/guide?token=<jwt>` — WebSocket streaming equivalent accepting binary `STEP:<LEFT|RIGHT|CENTER>\n<bytes>`, plain binary image frames, or JSON `{"target_step": "...", "image_base64": "..."}` and emitting `LiveGuidanceResponse` JSON frames.
- `POST /api/v1/auth/login/{login_verification_id}/guide?target_step=<CENTER|LEFT|RIGHT>` & `WS /api/v1/auth/login/{login_verification_id}/guide` — real-time coaching for active biometric login challenges (authenticated by an active `ISSUED` non-expired `login_verification_id`; never issues tokens).
- `POST /api/v1/payments/verifications/{verification_id}/guide?target_step=<CENTER|LEFT|RIGHT>` & `WS /api/v1/payments/verifications/{verification_id}/guide?token=<jwt>` — real-time coaching for payment step-up challenges (owner JWT + active `ISSUED` non-expired `pver_...` verification required).
- **Security rule (`REQ-SEC-01`)**: These endpoints provide **UX coaching only** (e.g., *"Approchez-vous"*, *"Tournez encore un peu la tête"*, *"Parfait ! Maintenez cette position…"*). They never return `verified: true` or replace final video verification (`PUT .../video`).

---

## 12. Transaction Security Pipeline — QR Payments, Transfers, Wallet (DEC-025)

All routes need `Authorization: Bearer <access token>` of an **ACTIVE customer** (onboarding tokens get `403`).
Amounts are decimal strings with 2 decimals, currency `DZD`. Every money movement goes through the same server-side pipeline:

1. **Session** (access token) → 2. **validation** → 3. **counterparty resolution** (bank-signed QR or phone number in the
bank's customer directory; names come from the server) → 4. **risk policy** (max per operation, rolling 24 h limit,
velocity, balance) → 5. **strong authentication**: face step-up bound to this intent, plus OTP when `HIGH_VALUE` →
6. **atomic execution** (claim intent, consume step-up once, debit if funds suffice, credit payee, double-entry ledger) →
7. **audit + receipt**.

Wallet consultation (balance, history, own QR) needs the session only; the app additionally gates it behind the device's
Face ID / Touch ID (client-side). The AI face step-up is required for **every** payment and transfer.

### 12.1 Wallet consultation
- `GET /api/v1/wallet` → `{"currency": "DZD", "balance": "8500.00", "status": "ACTIVE"}`.
- `GET /api/v1/wallet/transactions?limit=50` → `{"items": [WalletTransactionItem]}`, newest first. Item:
  `transaction_id`, `reference` (`BEA-XXXXXXXX`), `type` (`QR_PAYMENT` | `TRANSFER`), `direction` (`DEBIT` | `CREDIT`),
  `amount`, `currency`, `counterparty_display` (e.g. `"Bob K."`, merchant name), `note`, `created_at`, `balance_after`.
- `GET /api/v1/wallet/qr?amount=300` (amount optional) → `ReceiveQrResponse`: `qr_payload` (encode as a QR code),
  `expires_at` (default +15 min), `display_name`, `phone_masked` (`"+213 7•• •• 22 33"`), `amount`, `currency`.

### 12.2 QR payloads
`BEAQR1.<base64url(JSON)>.<base64url(HMAC-SHA256)>`, ≤ 512 chars, signed with `BEA_QR_SIGNING_KEY` (required outside
development/demo). JSON: `v` (1), `t` (`M` merchant | `U` personal), `id`, `a` (fixed amount or `null`), `c`, `n` (nonce),
`e` (expiry unix seconds or `null`). The server rejects tampered (`QR_SIGNATURE_INVALID`), malformed (`QR_INVALID`) and
expired (`QR_EXPIRED`) codes, all `422`. Merchant codes are issued with `python -m app.cli.merchant --name ... [--amount ...]`.

### 12.3 Create an intent — `POST /api/v1/transactions/intents` → `201 IntentResponse`
Request (`extra="forbid"`):
- QR payment: `{"type": "QR_PAYMENT", "qr_payload": "BEAQR1...", "amount": "2500.00"?}` (amount required unless signed in the QR).
- Transfer by phone: `{"type": "TRANSFER", "recipient_phone": "0770 11 22 33", "amount": "1500.00", "note": "Loyer"?}`.
- Transfer by personal QR: `{"type": "TRANSFER", "qr_payload": "BEAQR1...", "amount": ...?}`.

Response: `intent_id` (`txi_…`), `type`, `status` (`PENDING`), `amount`, `currency`,
`counterparty` `{kind: MERCHANT|USER, display_name, reference (masked phone or city), verified_by_bank: true}`, `note`,
`required_factors` (`["FACE_VERIFICATION"]` or `["FACE_VERIFICATION", "OTP"]`), `completed_factors`,
`risk_flags` (`HIGH_VALUE`, `NEW_RECIPIENT`, `FIXED_AMOUNT_QR`), `expires_at` (default +5 min), `failure_reason`, `transaction_id`.

Errors: `INVALID_PHONE_NUMBER` 422, `RECIPIENT_NOT_FOUND` 404, `TOO_MANY_RECIPIENT_LOOKUPS` 429 (10 failed lookups/hour),
`SELF_TRANSFER_NOT_ALLOWED` 422, `RECIPIENT_UNAVAILABLE` / `MERCHANT_UNAVAILABLE` 409, `QR_TYPE_MISMATCH` 422,
`AMOUNT_MISMATCH` / `AMOUNT_REQUIRED` / `AMOUNT_ABOVE_LIMIT` (200 000) / `DAILY_LIMIT_EXCEEDED` (300 000 / 24 h) 422,
`VELOCITY_LIMIT_EXCEEDED` 429 (10 / 10 min), `INSUFFICIENT_BALANCE` / `BIOMETRIC_NOT_ENROLLED` / `WALLET_INACTIVE` 409,
`ACCOUNT_NOT_ACTIVE` 403.

- `GET /api/v1/transactions/intents/{intent_id}` → `IntentResponse` (owner only; others get `404 INTENT_NOT_FOUND`).
- `POST /api/v1/transactions/intents/{intent_id}/cancel` → `IntentResponse` with `status: CANCELLED`.

### 12.4 Face verification — `POST /api/v1/transactions/intents/{intent_id}/face-verification` → `201`
Returns `PaymentVerificationChallengeResponse` (§ payment step-up): `verification_id` (`pver_…`), `steps`, `expires_at`, …,
with `recipient_reference` = the intent id. Record the head-turn video and upload it to
`PUT /api/v1/payments/verifications/{verification_id}/video` (unchanged); its response shows the verification result
(`status` APPROVED/REJECTED/RETRY, `reason`, liveness / identity / anti-spoofing checks).

### 12.5 OTP for high-value operations — `POST /api/v1/transactions/intents/{intent_id}/otp` → `OtpIssueResponse`
`intent_id`, `expires_at` (+5 min), `attempts_remaining` (3 in total across re-sends), `delivery: "SIMULATED_DEV_CHANNEL"`,
`dev_code`. **No SMS gateway is integrated**: the code is returned only when `BEA_APP_ENV` is `development` or `demo`;
otherwise `503 OTP_DELIVERY_UNAVAILABLE` (fail closed). `OTP_NOT_REQUIRED` 409 when the intent has no OTP factor.

### 12.6 Confirm — `POST /api/v1/transactions/intents/{intent_id}/confirm` → `200 ReceiptResponse`
Request: `{"verification_id": "pver_…", "otp": "123456"?}`. The step-up must be APPROVED, unused, fresh (10 min) and
issued for **this** intent and amount. Errors: `INTENT_NOT_PENDING` / `INTENT_EXPIRED` 409, `OTP_REQUIRED` / `OTP_EXPIRED` /
`OTP_ATTEMPTS_EXCEEDED` 409, `OTP_INVALID` 422, `VERIFICATION_SESSION_NOT_FOUND` 404, `VERIFICATION_NOT_APPROVED` /
`VERIFICATION_PAYMENT_MISMATCH` / `VERIFICATION_EXPIRED_STALE` / `VERIFICATION_SESSION_ALREADY_CONSUMED` 409,
`INSUFFICIENT_BALANCE` 409 (intent becomes `REJECTED`).

### 12.7 Receipt — `GET /api/v1/transactions/{transaction_id}/receipt` → `ReceiptResponse`
Visible to the payer and the payee only (`404 TRANSACTION_NOT_FOUND` otherwise). Fields: `transaction_id`, `reference`,
`type`, `status` (`COMPLETED`), `direction` (from the viewer's side), `amount`, `currency`, `payer_display`, `payee_display`,
`note`, `created_at`, `balance_after` (viewer's wallet), and for the **payer only** `security`:
`{factors: ["SESSION", "FACE_VERIFICATION", "OTP"?], verification_id, verified_at, liveness {status, method},
face_match {status}, anti_spoofing {status}, otp_verified}`. Statuses only: raw biometric scores are never returned here.

### 12.8 Account data used by transfers
At account opening, `personal_information.mobile` is normalised to E.164 (`+213XXXXXXXXX`, mobiles starting 5/6/7) and
stored as `users.phone_number` (unique: `409 PHONE_ALREADY_REGISTERED`; invalid: `422 INVALID_PHONE_NUMBER`);
`first_name` + `last_name` become `full_name`, shown to others only as `"Prénom N."`.

---

## 13. Staff Portal — Dashboard, Accounts, Transactions, Evidence Images (DEC-026)

All routes need a staff bearer token (`POST /api/v1/staff/login`). ABAC permissions (ADMIN has all; defaults in
`ROLE_DEFAULT_PERMISSIONS`): SUPERVISOR `evidence:read` + `accounts:read` + `transactions:read`; REVIEWER
`evidence:read` + `accounts:read`; AUDITOR `accounts:read` + `transactions:read`. Missing permission → `403`.

- `GET /api/v1/staff/dashboard?days=14` (`kyc:read`, 1–90 days) → `DashboardResponse`: `kyc` (started, approved, rejected,
  `manual_review_backlog`, in_progress, expired, `approval_rate`, `started_per_day`, `decided_per_day`), `accounts` (total,
  new_in_period, locked, enrolled, `new_per_day`), `transactions` (count, volume, average, by_type, rejected_attempts,
  rejection_reasons, top_merchants, `volume_per_day`, `count_per_day`; **only with `transactions:read`**, else `null`),
  `evidence_images` (only with `evidence:read`), `demo_rows` (rows created by the dev demo seed). Series are one point per day.
- `GET /api/v1/staff/accounts?q=&status=&limit=50&offset=0` (`accounts:read`) → `{total, items: [AccountListItem]}`; `q`
  matches name, customer number, email, phone or user id. Items: `user_id`, `customer_number`, `full_name`, `phone_masked`,
  `email`, `status`, `created_at`, `balance`, `kyc_state`, `enrolled`, `failed_biometric_logins`, `is_demo`.
- `GET /api/v1/staff/accounts/{user_id}` (`accounts:read`) → `AccountDetail`: `account`, full `phone_number`, `wallet_status`,
  `template_enrolled_at`, `sessions` (KYC dossiers), `transactions` (25 latest, with `transactions:read`), `evidence`
  (images of the account's dossiers and step-ups, with `evidence:read`).
- `GET /api/v1/staff/transactions?q=&type=QR_PAYMENT|TRANSFER&min_amount=&max_amount=&since=&limit=&offset=`
  (`transactions:read`) → `{total, volume, items: [StaffTransactionItem]}`; `q` matches reference (`BEA-XXXXXXXX`), id,
  payer/payee name, phone, customer number or note. Items include factors, liveness / face-match status, risk flags, `is_demo`.
- `GET /api/v1/staff/transactions/attempts?status=REJECTED|CANCELLED|EXPIRED|PENDING` (`transactions:read`) → intents that did
  not complete, with `failure_reason`, risk flags and required factors.
- `GET /api/v1/staff/transactions/{transaction_id}` (`transactions:read`) → `StaffTransactionDetail`: ledger lines (debit and
  credit with balance after), intent factors, OTP, step-up `verification_status` / `reason` / `verified_at`, `checks`
  (liveness, face_match, anti_spoofing statuses; `score` only with `ai_scores:read`), `evidence` (with `evidence:read`).
- `GET /api/v1/staff/evidence?subject_id=kyc_sess_…|pver_…` (`evidence:read`) → `{items: [EvidenceItem], retention_days}`.
  Kinds: `ID_FRONT`, `ID_BACK` (document uploads), `LIVE_FRAME` (3 frames of the KYC head-turn video), `STEP_UP_FRAME`
  (1 frame of each payment step-up video).
- `GET /api/v1/staff/evidence/{evidence_id}` (`evidence:read`) → decrypted `image/jpeg`, `Cache-Control: no-store, private`;
  every view writes an `EVIDENCE_VIEWED` audit event. Expired or missing → `404 EVIDENCE_NOT_FOUND`.

**Evidence retention**: raw uploads (ID images, videos) are still deleted after the AI decision. Just before deletion, a
re-encoded JPEG copy (EXIF dropped, max 1600 px for documents, 720 px for frames) is Fernet-encrypted with
`BEA_EVIDENCE_ENCRYPTION_KEY` (required outside development/demo) and kept for `BEA_EVIDENCE_RETENTION_DAYS` (default 30);
expired evidence is swept when staff read evidence and by `python -m app.cli.demo_data sweep-evidence`.

**Demo data** (development/demo only): `python -m app.cli.demo_data seed|purge` creates/removes synthetic customers
(`BEA-DEMO-…`), dossiers (`applicant_ref = DEMO_SEED`), merchants (`mrc_demo_…`) and double-entry transactions
(`security.seeded = true`, check statuses `DEMO`). No images, templates or AI scores are generated.

