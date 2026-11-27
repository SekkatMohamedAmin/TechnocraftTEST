# Next Actions

Prioritized tasks with measurable acceptance criteria.

## 1. [P0] Validate the active challenge on real, consented recordings (`KI-12`)
- Record team-volunteer head-turn videos on the target phones (mp4). Measure the yaw ranges, the identity cosine at about 30° yaw, and whether the files are mirrored. Adjust the `ActiveChallengeConfig` thresholds only from those measurements.
- **Acceptance**: at least 10 consented clips per person pass the correct challenge, and the same clips fail mismatched challenges. Results are recorded in `ai/evaluation/results/`.

## 2. [P0] Server-side hardening from the security review
- **Default environment**: `app_env` defaults to `"development"`, which opens CORS and dev-login too easily.
- **Audit durability**: some payment audit events are lost on rollback.
- **Scores**: stop returning raw similarity scores to clients.
- **Media sweeper**: purge challenge videos from sessions that are never revisited.
- **Acceptance**: each item has a negative test, and the full suite passes.

## 3. [P0] Separate payment step-up from KYC onboarding
- Add a post-enrollment verification for payments (a challenge plus a match against the enrolled template), so a payment no longer has to happen inside the KYC session before `/submit`. This needs users/accounts and enrollment (`biometric_templates`).

## 4. [P0] Flutter golden path against the real API
- Blocked until the app's location and owner are confirmed. Integrate the challenge → record → `PUT` video → verify → pay flow, following `docs/API_CONTRACT.md` sections 2.6a, 2.6b and 6.2.

## 5. [Governance] PAD licensing (`KI-08`) and evaluation dataset (`KI-04`)
