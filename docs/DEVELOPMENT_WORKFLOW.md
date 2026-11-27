# Agentic Development Workflow

Every substantial task in this repository must follow this 6-phase discipline.

---

## Compute & Environment Strategy (CPU-First + Optional Kaggle)

- **Local Machine**: 16 GB RAM, CPU-first execution. Do **not** require CUDA, PyTorch GPU, or a dedicated GPU locally.
- **Lightweight Dependencies**: Prefer **OpenCV DNN CPU** inference (`cv2.FaceDetectorYN`, `cv2.FaceRecognizerSF`) initially. Avoid `onnxruntime-gpu` or heavy GPU frameworks unless a CPU benchmark demonstrates an actual need.
- **Approval Before Setup**: Do **not** install Python 3.12, Python packages, or model weights without first reporting the planned installation, checking compatibility, and obtaining user approval.
- **Modular & Notebook-Compatible `ai/`**:
  - Keep all reusable detection, recognition, matching, liveness, and evaluation functions inside `ai/`.
  - Place exploratory notebooks in `notebooks/` importing from `ai/`—never trap core application logic inside `.ipynb` files.
- **Kaggle Notebooks (Optional Compute)**:
  - Design evaluation and benchmark scripts in `ai/evaluation/` so they run on **Kaggle CPU** (and local CPU) out of the box.
  - Kaggle is an optional experimental compute environment, never a runtime dependency of the final application.
  - For liveness/video experiments, benchmark CPU performance before recommending GPU.

---

## Phase A — Understand
- Read `AGENTS.md`, `project_memory/CURRENT_STATE.md`, `project_memory/NEXT_ACTIONS.md`, and relevant `docs/`.
- Inspect existing code and tests before proposing changes.
- Identify dependencies, affected components, assumptions, and risks.

## Phase B — Plan
- State a clear, scoped objective.
- Break the work into small, testable vertical slices.
- Define measurable acceptance criteria.
- List the files likely to be created or modified.

## Phase C — Execute
- Implement incrementally; do not generate an entire complex subsystem in one giant step.
- Run commands and tests as you go.
- Investigate errors rather than hiding, bypassing, or weakening tests.
- Continue through independent subtasks autonomously within the boundaries defined in `AGENTS.md`.

## Phase D — Review
- Inspect the actual `git diff`.
- Verify all acceptance criteria and `docs/REQUIREMENTS_TRACEABILITY.md` items are satisfied.
- Check edge cases, error handling, security/privacy rules, and maintainability.
- Confirm tests pass after the final edit.

## Phase E — Preserve Context
- Update `project_memory/CURRENT_STATE.md` (what works, what doesn't, current phase).
- Append a dated entry to `project_memory/PROGRESS_LOG.md`.
- Update `project_memory/NEXT_ACTIONS.md` with the next prioritized task.
- Record any new architectural decisions in `docs/DECISIONS.md` and new bugs/risks in `project_memory/KNOWN_ISSUES.md`.
- Update `docs/REQUIREMENTS_TRACEABILITY.md` statuses and evidence.

## Phase F — Report
Provide a concise final report covering:
1. Objective
2. Work completed
3. Files created or modified
4. Commands executed
5. Tests and their actual results
6. Problems encountered
7. Decisions made
8. Remaining work
9. Recommended next action
