# TECHNOCRAFT ENSIA × BEA — AI-Powered Biometric Mobile Banking

> **Core Message**: A modular AI-powered identity and security layer integrated into a digital banking journey.

This repository houses the solution for the **TECHNOCRAFT ENSIA × BEA Hackathon**: a remote KYC onboarding, biometric authentication, and biometrically authorized QR payment system centered on an explainable, testable AI facial verification pipeline.

## Status
**Current Phase**: Integration of the Flutter app (`front`) with the backend/AI work (`feature/backend-ai`).

- **Backend and AI:** JWT auth, KYC sessions, a simulated wallet and payments, and the CPU-first `ai/` pipeline (YuNet, quality checks, SFace).
- **Active head-turn challenge (DEC-015):** weak liveness, not presentation-attack detection.
- **Default stays fail-closed:** `BEA_LIVENESS_POLICY=strict_pad` blocks approval and payment. `active_challenge` allows them in development/demo only.
- **Flutter app:** at the repository root. Its connected KYC flow still uses the legacy fixture `/captures` endpoint.

See [project_memory/CURRENT_STATE.md](project_memory/CURRENT_STATE.md) for live status and [project_memory/NEXT_ACTIONS.md](project_memory/NEXT_ACTIONS.md) for the next milestone.

## Repository Structure

```text
├── AGENTS.md                   # Repository-wide engineering contract
├── GEMINI.md                   # Antigravity workspace instructions
├── src/TECHNOCRAFT ENSIA × BEA.pdf  # Team development plan (internal spec)
├── docs/                       # Architecture, requirements, API contract & decisions
├── project_memory/             # Persistent cross-session agent memory
├── ai/                         # Standalone AI biometric pipeline, liveness & evaluation
├── backend/                    # FastAPI backend, Alembic migrations & pytest suite
├── data/synthetic/             # Authorized MIT-licensed public test portraits (3 images)
├── lib/  test/  assets/        # Flutter app (Dart sources, tests, assets)
├── android/  ios/  web/        # Flutter platform targets
└── pubspec.yaml                # Flutter project manifest
```

## Backend & AI quick start (Windows, Python 3.12 or 3.13)

1. Create the venvs and install the requirements:
   ```powershell
   py -3.13 -m venv backend\.venv; backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
   ```
   ```powershell
   py -3.13 -m venv ai\.venv; ai\.venv\Scripts\python -m pip install -r ai\requirements.txt
   ```
2. Download the YuNet and SFace ONNX models into `ai/models/` (URLs and SHA-256 in [ai/README.md](ai/README.md)).
3. Run the backend tests from `backend/`. They need the repo root on `PYTHONPATH`:
   ```powershell
   $env:PYTHONPATH="..;."; .\.venv\Scripts\python.exe -m pytest tests -q
   ```

See [backend/README.md](backend/README.md) for running the server.

## Mobile app (Flutter)

A French-language Flutter demo based on the Premium BEA Banking Figma Make prototype, with Android, iOS and web targets.

```sh
flutter pub get
flutter run
```

Select an available device, or run `flutter run -d chrome` for web.

### Demo flows (offline preview)
- Select **J’ai déjà un compte**, then enter any six digits or tap the Face ID icon to open the sample dashboard.
- Select **Commencer** to explore onboarding. The simulated verification code is **123456**. Use fictitious details in the form.
- The dashboard includes accounts, card controls, searchable transaction history, a profile, and simulated QR payments and transfers.

The offline preview uses local sample data. Document and selfie buttons open the device camera. You can review a photo, retake it or cancel. Captures are local and do not verify identity. The QR payment screen reads the rear camera or a selected QR image on Android/iOS. The supported demo merchant payload is `BEA-DEMO:EL-AMIR:2500`. You can also tap **Essayer le QR de démo**. Entering the scanner does not create a payment.

Interface icons are from [Flaticon Uicons, Regular Rounded](https://www.flaticon.com/uicons). Credits appear in the demo profile and the license is bundled with the assets.

### Checks
```sh
flutter analyze
flutter test
flutter build web
```

### Connect to the team backend
The app connects to `http://10.80.32.133:8000` by default. Your phone or simulator must be able to reach that host over the network. Override it at build/run time with `--dart-define=API_BASE_URL=...` when using another backend. Both welcome buttons lead to login: **Commencer** opens KYC after login, and **J’ai déjà un compte** opens the wallet.

```sh
# Run against the configured team server
flutter run
# For an Android emulator using a backend hosted on the development computer:
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000
# For the local design preview without a server:
flutter run --dart-define=API_BASE_URL=
```

- **Address:** for a physical device or another computer, use the development server's LAN address.
- **iOS:** the HTTP exception for this IP literal is supported on iOS 17+; use HTTPS on iOS 15/16.
- **Web:** the server must allow the app origin through CORS, and secure storage requires HTTPS or localhost.
- **Release builds:** require an HTTPS service.
- **Offline preview:** use the empty `API_BASE_URL` override above.

What the connected workflow does:
- **Existing-account login:** the app requests a biometric challenge, records the guided live video, uploads it, and stores the bearer token returned after server verification. A session 401 returns the user to login.
- **Wallet:** reads the server's DZD balance.
- **KYC:** follows the server's permitted next actions. It submits allowlisted fixture references, runs verification, and displays the component results.
- **Payments:** sends amount, currency, recipient reference and verification session ID, and displays the server's rejection when biometric evidence is insufficient.

## Key Documentation
- [Engineering Contract](AGENTS.md)
- [Project Overview](docs/PROJECT_OVERVIEW.md)
- [Requirements Traceability](docs/REQUIREMENTS_TRACEABILITY.md)
- [Architecture](docs/ARCHITECTURE.md)
- [AI Pipeline](docs/AI_PIPELINE.md)
- [Backend Design](docs/BACKEND_DESIGN.md)
- [API Contract](docs/API_CONTRACT.md)
- [Security & Privacy](docs/SECURITY_AND_PRIVACY.md)
- [Testing & Evaluation](docs/TESTING_AND_EVALUATION.md)
- [Development Workflow](docs/DEVELOPMENT_WORKFLOW.md)
- [Decisions](docs/DECISIONS.md)
- [Open Questions](docs/OPEN_QUESTIONS.md)
