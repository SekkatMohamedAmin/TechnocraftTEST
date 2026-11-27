# Next Actions

Prioritized tasks with measurable acceptance criteria.

## 1. [NEXT — P0] Milestone 4A: Flutter Mobile App Skeleton & API-First Integration
- **Objective**: Scaffold `mobile/flutter_app/` (`Flutter 3.47.0` / `Dart 3.13.0`) with clean design system, navigation, and screens for Onboarding/KYC, Biometric Verification status, Wallet, and QR Payment connected to the FastAPI backend contracts (or mock-first toggle).
- **Acceptance Criteria**: App builds cleanly (`flutter analyze` / `flutter test`) and exercises `/api/v1/auth/dev-login`, `/api/v1/kyc/sessions`, `/api/v1/wallet`, and `/api/v1/payments/authorize` (showing explicit `MANUAL_REVIEW` / `BIOMETRIC_VERIFICATION_INSUFFICIENT` states honestly).

## 2. [PARALLEL / GOVERNANCE] Multi-Subject Consented Data & PAD Legal/Training Path
- Collect/prepare authorized multi-subject synthetic/consented evaluation data for `ai/evaluation/evaluate.py` (FAR/FRR/EER calibration) and resolve commercial PAD licensing or consented in-house model training (`KI-08`).
