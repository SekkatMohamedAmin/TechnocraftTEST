# Open Questions & Ambiguities

Track unresolved questions, ambiguities, and assumptions requiring team or organizer confirmation.

## 1. Unresolved Questions

| ID | Question / Ambiguity | Impact | Owner | Status |
|---|---|---|---|---|
| OQ-01 | **External BEA Official Cahier des Charges**: `src/TECHNOCRAFT ENSIA × BEA.pdf` is our team's internal v1.0 plan referencing "The BEA specification". Is there a separate official BEA organizer PDF to cross-check? | High (Requirements completeness) | Team / Tech Lead | OPEN |
| OQ-03 | **ID Card Format & Cropping**: Will Algerian national ID / passport images be full-card photos (requiring face detection on the card) or pre-cropped? What lighting/glare constraints exist for the live demo? | Medium (AI Detection & Preprocessing) | Tech Lead | OPEN |
| OQ-04 | **AI Inference Location for MVP**: Confirm that Phase 2–3 MVP runs AI inference on the FastAPI backend for reliability (while keeping `ai/` decoupled). | High (Architecture & Latency) | Tech Lead | OPEN |
| OQ-06 | **Database Engine for Hackathon**: SQLite (zero-config, fast local/Docker setup) vs. PostgreSQL in `docker-compose.yml`? | Low-Medium (Backend Setup) | Tech Lead | OPEN |
| OQ-07 | **Biometric Template & Session Media Protection**: Should `biometric_templates.embedding` be encrypted at rest (e.g., Fernet/AES), and what is the exact TTL (e.g., 15 min) for purging temporary KYC session media? | Medium (Security & Privacy) | Tech Lead | OPEN |
| OQ-09 | **Wallet Currency & Merchant QR Payload Format**: Confirm currency (e.g., DZD) and exact JSON/string format encoded in the merchant QR code. | Low (Payment Flow) | Tech Lead & Flutter Dev | RESOLVED 2026-11-28 (DEC-025): DZD; `BEAQR1.<base64url JSON>.<HMAC-SHA256>` signed by the bank (API_CONTRACT §12.2) |
| OQ-10 | **Guided Video Format & Frame Sampling**: Confirm mobile video encoding (e.g., MP4/H.264, max file size, target FPS) and whether `REVIEW` triggers a retry or manual review queue in the demo. | Medium (API & AI Liveness) | Tech Lead & Flutter Dev | OPEN |

## 2. Resolved Questions

| ID | Question | Resolution | Resolved In |
|---|---|---|---|
| OQ-02 | Selfie-with-ID vs. Separate ID + Selfie | Resolved: ID front/back + selfie-with-ID (supporting evidence only) + 3–5s guided live video (liveness + frame extraction for ID portrait comparison). | Task 01 (`DEC-007`, `DEC-008`) |
| OQ-05 | Liveness Strategy | Resolved: 3–5s live video is the liveness source; investigate pretrained passive anti-spoofing + basic temporal/head-pose checks. Still selfie is NOT sufficient liveness. | Task 01 (`DEC-008`, `DEC-010`) |
| OQ-08 | Registration vs. Enrollment Order | Resolved: Session-based KYC flow (`POST /api/v1/kyc/sessions` → `.../documents` → `.../liveness` → `.../biometric/verify` → `.../submit`). | Task 01 (`DEC-012`) |
