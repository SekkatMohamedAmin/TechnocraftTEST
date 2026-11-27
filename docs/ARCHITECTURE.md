# System Architecture

## 1. High-Level Overview (PDF Section 4)
The system is organized into three strictly separated layers: **Flutter Mobile App**, **FastAPI Backend**, and **Standalone AI Biometric Module**, backed by a relational **Database**.

```text
Flutter Mobile Application (repository root: lib/)
  Onboarding (Session, ID Front/Back, Selfie-with-ID, 3-5s Video)
  Authentication | Wallet | QR Payment | Payment Authorization
          │
          │ HTTPS / JSON + Multipart Media (API Contract: docs/API_CONTRACT.md)
          ▼
FastAPI Backend (backend/app/)
  Auth | KYC Sessions | Biometric API | Wallet | Payments | Authorization | Audit
          │
    ┌─────┴─────────────┬──────────────────┬────────────────┐
    ▼                   ▼                  ▼                ▼
KYC Module          Database        Biometric Module   Payment Module
(kyc_service)     (SQL models)      (biometric_service) (wallet/payment_service)
                                           │
                                           ▼
                                    AI Pipeline (ai/)
```

## 2. Modularity Principles (PDF Section 5)
1. **Strict Separation of Concerns**:
   - Mobile interface (Flutter app at repository root, `lib/`) handles camera capture (ID front/back, selfie-with-ID, guided 3–5s video), UX, and API calls. It never owns authorization decisions.
   - Backend (`backend/app/`) is authoritative: it manages KYC sessions, temporary raw biometric media lifecycle, business logic, persistence, token issuance, authorization, and audit logging.
   - AI (`ai/`) is a first-class, independently executable and testable Python package.
2. **Inference Location Flexibility (PDF Section 14)**:
   - Because the AI interface is decoupled from the mobile contract, inference can run on the backend for MVP reliability and optionally move preprocessing or selected models on-device later without breaking the mobile/backend contract.
3. **API-First Parallelism (PDF Section 5.2)**:
   - Mobile develops against a mock API client matching `docs/API_CONTRACT.md` while AI and Backend are built.

## 3. Target Repository Layout (PDF Section 31)
```text
bea/
├── AGENTS.md
├── GEMINI.md
├── README.md
├── docs/
├── project_memory/
├── src/
│   └── TECHNOCRAFT ENSIA × BEA.pdf
├── ai/                  # Phase 1-2: Standalone biometric pipeline & evaluation
├── backend/             # Phase 1-3: Single modular FastAPI service
├── lib/ android/ ios/ web/  # Flutter mobile application (repository root, DEC-016)
├── data/synthetic/      # Authorized synthetic/public/consented test data
└── docker-compose.yml   # Local deployment orchestration (when ready)
```

## 4. Integration Checkpoints (PDF Section 35)
1. **Checkpoint 1**: AI works independently (`ID + live capture → detection → liveness → embedding → similarity → APPROVED/REJECTED/REVIEW`).
2. **Checkpoint 2**: Backend works independently (`POST /api/v1/kyc/sessions/{session_id}/biometric/verify → AI → JSON response`).
3. **Checkpoint 3**: Flutter + Backend (`Flutter capture → API → AI → Flutter result screen`).
4. **Checkpoint 4**: Full KYC (`Session → ID Front/Back → Selfie-with-ID → 3-5s Video → Verification → Dossier submission → Account`).
5. **Checkpoint 5**: Full Banking Journey (`Login → Wallet → QR → Biometric authorization → Payment`).
6. **Checkpoint 6**: Attack Demo (`Spoof / wrong person → AI detects failure → Backend rejects → Payment blocked`).
