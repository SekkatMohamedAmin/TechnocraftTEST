# TECHNOCRAFT ENSIA × BEA — AI-Powered Biometric Mobile Banking

> **Core Message**: A modular AI-powered identity and security layer integrated into a digital banking journey.

This repository houses the solution for the **TECHNOCRAFT ENSIA × BEA Hackathon**: a remote KYC onboarding, biometric authentication, and biometrically authorized QR payment system centered on an explainable, testable AI facial verification pipeline.

## Status
**Current Phase**: Milestone 3D — Simulated Wallet & Secure Payment Authorization Foundation implemented alongside JWT auth, KYC session ownership, and CPU-first `ai/` (YuNet + Quality + SFace). Biometric payment authorization is **intentionally blocked** until PAD/liveness is cleared; Flutter app is not implemented yet.

See [project_memory/CURRENT_STATE.md](project_memory/CURRENT_STATE.md) for live status and [project_memory/NEXT_ACTIONS.md](project_memory/NEXT_ACTIONS.md) for the next milestone.

## Planned Repository Structure

```text
bea/
├── AGENTS.md                   # Repository-wide engineering contract
├── GEMINI.md                   # Antigravity workspace instructions
├── README.md                   # Project overview & entry point
├── src/
│   └── TECHNOCRAFT ENSIA × BEA.pdf  # Source specification & development plan
├── docs/                       # Architecture, requirements, API contracts & decisions
├── project_memory/             # Persistent cross-session agent memory
├── ai/                         # Standalone AI biometric pipeline, liveness framework & evaluation
├── backend/                    # Modular FastAPI backend, Alembic migrations & pytest suite
├── mobile/flutter_app/         # (Planned — feature/flutter-app) Flutter mobile application
└── data/synthetic/             # Authorized MIT-licensed public test portraits (3 images)
```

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
