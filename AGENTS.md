# AGENTS.md — Repository Engineering Contract

This file is the primary engineering contract for all human and AI contributors working in this repository (**TECHNOCRAFT ENSIA × BEA — AI-Powered Biometric Mobile Banking**).

Antigravity automatically discovers `AGENTS.md` and `GEMINI.md` at the repository root. Do not create duplicate or competing rule systems elsewhere.

---

## 1. Before Working (Mandatory Context Recovery)

Every agent session MUST complete these steps before proposing or making changes:

1. Read `AGENTS.md` (this file).
2. Read `GEMINI.md` for Antigravity-specific workspace conventions.
3. Read `project_memory/CURRENT_STATE.md` to know what works, what does not, and the current phase.
4. Read `project_memory/NEXT_ACTIONS.md` to see prioritized tasks and acceptance criteria.
5. Read `docs/REQUIREMENTS_TRACEABILITY.md` and the relevant design docs (`docs/ARCHITECTURE.md`, `docs/AI_PIPELINE.md`, `docs/BACKEND_DESIGN.md`, `docs/API_CONTRACT.md`, `docs/SECURITY_AND_PRIVACY.md`).
6. Inspect the actual code and files in the repository before proposing modifications.

---

## 2. Core Product & Priority Rules

- **Source of Truth**: `src/TECHNOCRAFT ENSIA × BEA.pdf` is the authoritative project specification in this repository. Never invent requirements or silently replace its specifications with assumptions.
- **Core Differentiator (P0)**: A real, explainable, testable AI biometric verification pipeline integrated into a secure banking workflow. Using native OS biometric prompts (`local_auth`, Android `BiometricPrompt`, iOS `LocalAuthentication`) alone does **NOT** satisfy the AI requirement.
- **Optimization Order**:
  1. AI biometric pipeline (`ai/`)
  2. Reliable end-to-end KYC pipeline
  3. Backend security and authorization (`backend/`)
  4. Mobile integration (Flutter app at repository root: `lib/`, `pubspec.yaml`)
  5. Evaluation and technical evidence (`ai/evaluation/`)
  6. Professional UX, business presentation, and P1/P2 features (only after P0 is stable)
- **Team Rule**: If a proposed feature does not improve the core biometric/KYC pipeline, security, golden demo, or explicit requirements—or risks P0—**cut it**.

---

## 3. Engineering Standards (During Work)

### General Discipline
- Understand before modifying.
- Prefer small, focused, incremental vertical slices.
- Avoid unnecessary abstractions, premature infrastructure, and overengineering (e.g., no unnecessary microservices, no MLflow/DVC unless P0 is complete).
- Never introduce a new dependency without explaining why it is needed; do not install multiple competing libraries for the same responsibility.
- Never replace a working implementation without a demonstrated reason.
- Keep **AI**, **Backend**, and **Mobile** responsibilities strictly separated behind clear interfaces and contracts.
- Write readable, typed, maintainable code.
- Handle errors explicitly; never swallow exceptions.
- Validate all inputs at system boundaries.
- Add tests for meaningful functionality; never weaken tests to make them pass.
- Do not modify unrelated files or duplicate existing functionality.

### AI & Biometric Standards
- Clearly separate:
  1. Model inference
  2. Preprocessing
  3. Postprocessing & alignment
  4. Matching & decision logic
  5. Evaluation
  6. Security controls (liveness/anti-spoofing)
- Use pretrained models (no training from scratch) and justify every model choice against: inference speed, accuracy, ONNX/TFLite/mobile compatibility, model size, licensing, ease of integration, and reliability on test data.
- Never invent benchmark results or claim model accuracy without actual measurements.
- Thresholds must be determined experimentally during evaluation, not chosen arbitrarily.

### Backend & Security Standards
- Clearly separate: API layer, business logic (`services/`), AI integration, data persistence (`models/`, `database/`), and authentication/authorization (`security/`).
- **Never trust client-side Boolean verification** (e.g., `{"verified": true}`). The backend must validate biometric scores/decisions and remain responsible for authorization.
- Avoid hardcoded secrets, credentials, and personal data.
- **Biometric & Data Privacy**:
  - Never commit real personal data, confidential BEA data, or unauthorized biometric images.
  - Evaluation and testing must use authorized synthetic, public, or consented data only (`data/synthetic/`).
  - Minimize raw biometric data transmission and avoid unnecessary retention of raw selfies.
  - Protect biometric templates (embeddings) and log verification events (`verification_events`).
- Do not pretend mock implementations are production implementations.
- Do not silently change API contracts (`docs/API_CONTRACT.md`); document and coordinate any contract changes first.

---

## 4. Agentic Development Workflow

Follow the 6-phase workflow defined in `docs/DEVELOPMENT_WORKFLOW.md` for every substantial task:
- **Phase A — Understand**: Read requirements, code, dependencies, assumptions, and risks.
- **Phase B — Plan**: Define objective, small steps, measurable acceptance criteria, and target files.
- **Phase C — Execute**: Implement incrementally, run commands/tests, investigate errors rather than hiding them.
- **Phase D — Review**: Verify requirements, edge cases, security, maintainability, and test coverage.
- **Phase E — Preserve Context**: Update `project_memory/` and `docs/` (including `DECISIONS.md` and `REQUIREMENTS_TRACEABILITY.md`).
- **Phase F — Report**: Summarize objective, work done, files changed, commands run, actual test results, issues, decisions, remaining work, and next action.

### Autonomy & Approval Boundaries
**Autonomous**: Inspecting repo, reading docs, analyzing code, creating docs/scaffolding, implementing scoped tasks, running tests/linters/safe local commands, fixing issues introduced by your own changes.

**Ask Before**: Deleting significant files/data, destructive database operations, changing major architectural decisions or API contracts, introducing costly external services, using real personal/biometric data, publishing/deploying/exposing services publicly, or committing/pushing to remote repositories.

---

## 5. After Working (Mandatory Verification & Memory Sync)

1. Run relevant tests.
2. Run formatting, linting, and type checks where configured.
3. Inspect the actual diff (`git status`, `git diff`).
4. Check for regressions and security/privacy issues.
5. Update `project_memory/` (`CURRENT_STATE.md`, `PROGRESS_LOG.md`, `NEXT_ACTIONS.md`, and `TECHNICAL_CONTEXT.md` / `KNOWN_ISSUES.md` if changed) and affected `docs/`.
6. Never claim something works unless implemented and verified in this session.
7. Never delete historical decisions in `docs/DECISIONS.md`; mark superseded decisions clearly and explain why.
