# Next Actions

Prioritized tasks with measurable acceptance criteria.

## 1. [NEXT — P0] Coordinate Flutter Integration (`feature/flutter-app`) & Backend Hardening (Milestone 3E-B)
- **Objective**: Support the Flutter developer integrating against `docs/API_CONTRACT.md` (`--host 0.0.0.0 --port 8000`), and prepare for mobile camera integration:
  - Add CORS configuration if Flutter Web is used.
  - Coordinate multipart media ingestion contract (`/documents`, `/captures`) when Flutter camera capture is ready.
- **Acceptance Criteria**: All backend tests (including OpenAPI contract tests) pass; no undocumented breaking schema changes.

## 2. [PARALLEL / GOVERNANCE] Multi-Subject Consented Data & PAD Legal/Training Path
- Collect/prepare authorized multi-subject synthetic/consented evaluation data for `ai/evaluation/evaluate.py` (FAR/FRR/EER calibration) and resolve commercial PAD licensing or consented in-house model training (`KI-08`).
