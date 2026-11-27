# GEMINI.md — Antigravity Workspace Instructions

This workspace uses Antigravity's native root-level instruction discovery (`AGENTS.md` + `GEMINI.md`).

## Primary Contract
Follow **`AGENTS.md`** as the single repository-wide engineering contract. Do not duplicate its rules here.

## Antigravity-Specific Guidance
1. **Context Recovery**: At the start of every session, read `AGENTS.md`, `project_memory/CURRENT_STATE.md`, and `project_memory/NEXT_ACTIONS.md` before taking action.
2. **Documentation & Traceability**: Keep `docs/REQUIREMENTS_TRACEABILITY.md` and `docs/DECISIONS.md` accurate as work progresses.
3. **Workflow**: Follow the 6-phase workflow in `docs/DEVELOPMENT_WORKFLOW.md` (Understand → Plan → Execute → Review → Preserve Context → Report).
4. **Verification**: Only report files, symbols, behaviors, and test results directly observed from tool outputs after your final edit.
5. **Data Safety**: Never place real personal or biometric data in the repository, logs, or artifacts. Use synthetic, public, or consented test fixtures only.
