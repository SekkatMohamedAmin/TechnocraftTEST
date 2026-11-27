# Project Overview — TECHNOCRAFT ENSIA × BEA

## 1. Hackathon Context & Objective
This project is our team's solution for the **TECHNOCRAFT ENSIA × BEA Hackathon**, titled **AI-Powered Biometric Mobile Banking**.

- **Core Product Journey**:
  `Remote KYC → AI facial verification → Account creation → Biometric authentication → Wallet → QR payment → Biometric payment authorization`
- **Core Message**: *"A modular AI-powered identity and security layer integrated into a digital banking journey."*
- **Core Differentiator**: A real, explainable, testable AI biometric verification pipeline integrated into a secure banking workflow. Native phone biometric prompts (`local_auth`, Android `BiometricPrompt`, iOS `LocalAuthentication`) alone do **not** satisfy the BEA AI requirement.

## 2. Source of Truth & Distinction of Requirements
The authoritative specification currently in the repository is [src/TECHNOCRAFT ENSIA × BEA.pdf](../src/TECHNOCRAFT%20ENSIA%20%C3%97%20BEA.pdf) (*Technical Architecture, Development Plan & Team Responsibilities, Version 1.0*).

Throughout our documentation, we explicitly distinguish between:
1. **Requirements Stated in the Repository PDF (BEA-referenced & Team Plan)**:
   - Real AI-based facial verification (ID document photo vs. live face), not just native OS `local_auth`.
   - Basic liveness / anti-spoofing checks.
   - Pretrained models, existing libraries, and on-device inference are permitted.
   - Privacy & security constraints: local processing where feasible, protection of biometric references, no client-side Boolean trust, and use of authorized/synthetic/anonymized data only.
   - Priority tiers (**P0**, **P1**, **P2**) and explicit non-goals (no training from scratch, no unnecessary microservices, no real BEA integration or real money movement).
2. **Approved Team Product & Architecture Decisions (Task 01)**:
   - **Session-based KYC capture journey**:
     1. Create a KYC session and obtain a `session_id`.
     2. Capture/upload identity card front and back.
     3. Capture a selfie of the customer holding the identity card (supporting evidence, **not** sufficient liveness).
     4. Capture a short guided selfie video (~3–5 seconds) as the source for liveness assessment and live frame extraction.
     5. Compare the portrait extracted from the ID document against a suitable face frame from the live video.
     6. Assess image quality, face similarity, liveness, and supporting evidence.
     7. Submit the dossier only after backend-side verification.
   - **Three-way decision outcome**: `APPROVED`, `REJECTED`, `REVIEW` (extending the initial `PASS`/`FAIL` concept).
   - **Proposed KYC Session API flow**: `/api/v1/kyc/sessions` → `.../documents` → `.../liveness` → `.../biometric/verify` → `.../submit`.
3. **Recommendations Under Investigation**:
   - Python 3.12 for `ai/.venv` (pending installation; only Python 3.14.4 is currently installed).
   - Specific pretrained model stack in [docs/MODEL_SELECTION.md](MODEL_SELECTION.md) (e.g., YuNet + SFace + MiniFASNetV2 ONNX + optional temporal/head-pose checks).

## 3. Team Roles (from PDF Section 21)
- **Member 1 — Tech Lead / AI / Backend** (Owner: Mohamed Amin): AI pipeline (`ai/`), FastAPI backend (`backend/`), database, security, audit logs, integration, Docker/deployment, technical architecture & presentation. *(Priority: P0)*
- **Member 2 — Flutter / UI / UX**: Design system, navigation, all mobile screens, mock API layer initially, then real API integration. *(Priority: P0)*
- **Member 3 — Business / Product**: Problem statement, target users, BEA value proposition, competitor analysis, PESTEL, SWOT, Business Model Canvas, adoption/marketing strategy, pitch narrative (`docs/business/`). *(Priority: P1 → P2)*

## 4. Golden Demo & Success Criteria
The final demonstration must run end-to-end without manual developer intervention across two scenarios:
- **Scenario A (Legitimate User)**: Session-based Remote KYC (ID front/back + selfie-with-ID + 3–5s live video) → AI pipeline `APPROVED` → KYC dossier submitted & account created → Biometric login → Wallet → Scan Merchant QR → Biometric payment authorization → Payment successful.
- **Scenario B (Attack / Spoof / Wrong Person)**: Spoof (printed photo / screen replay) or wrong person → Liveness `REJECTED` or Face Similarity below threshold → Verification `REJECTED` → Transaction blocked by backend.
