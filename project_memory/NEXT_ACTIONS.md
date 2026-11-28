# Next Actions

Prioritized tasks with measurable acceptance criteria.

## 0a. [P0] Run the consented calibration collection (KI-04, KI-12, KI-26)
- Clear the legal gate in `docs/CONSENTED_COLLECTION_PROTOCOL.md` section 2 (ENSIA / ANPDP answer filed), name the
  data custodian, prepare the encrypted folder, print consent forms.
- Collect >= 50 participants (balanced gender and hijab / no hijab), then run
  `python -m ai.evaluation.calibrate --data-dir data/consented`.
- **Acceptance**: report with test FAR/FRR at FAR 1 % (and 0.1 % if >= 3 000 test impostors), APCER per attack type
  and BPCER, with 95 % intervals; chosen thresholds recorded in `docs/DECISIONS.md` and set via env vars.

## 0. [P0] Run the connected app & staff portal end-to-end on a real phone (KI-24)
- Start backend (`uvicorn app.main:app --host 0.0.0.0 --port 8000`), seed a staff admin (`python -m app.cli.seed_staff`), and start `staff_portal` (`npm run dev`). On a real Android/iOS device, run `flutter run --dart-define=API_BASE_URL=http://<PC LAN IP>:8000` and walk through: onboarding with synthetic/consented ID photos → head-turn challenge → enrollment / manual review in staff portal → biometric login → QR payment step-up → receipt.
- Verify on-device details: mirroring constant, codec, size and timing; confirm accepted recto, verso, and passport captures replace their samples in the review screen; confirm the live card-edge polygon and face oval track the real camera image and reacquire after the document/face leaves the frame. iOS: the same on a Mac with Xcode.

During the same device walkthrough, check that dragging each handle on a tilted card produces a crop at the four selected edges, the accepted front and back replace their samples, and missing or misread address fields can be corrected before the challenge.

Pause on a requested head turn and verify that the prompt stays on that pose. Confirm the correct turn advances the prompt and an incomplete recording at the overall limit returns to retry without uploading.

## 1. [P0] Validate the active challenge on real, consented recordings (`KI-12`)
- Record team-volunteer head-turn videos on the target phones (mp4). Measure the yaw ranges, the identity cosine at about 30° yaw, and whether the files are mirrored. Adjust the `ActiveChallengeConfig` thresholds only from those measurements.
- **Acceptance**: at least 10 consented clips per person pass the correct challenge, and the same clips fail mismatched challenges. Results are recorded in `ai/evaluation/results/`.

## 2. [P0] Server-side hardening from the security review
- **Default environment**: `app_env` defaults to `"development"`, which opens CORS and dev-login too easily.
- **Audit durability**: some payment audit events are lost on rollback.
- **Backend parity**: mirror the deployed biometric login challenge/video/verify routes in the checked-in FastAPI source before running the app against a locally launched backend.
- **Scores**: stop returning raw similarity scores to clients.
- **Media sweeper**: purge challenge videos from sessions that are never revisited.
- **Acceptance**: each item has a negative test, and the full suite passes.

## 3. [P0] Separate payment step-up from KYC onboarding
- Add a post-enrollment verification for payments (a challenge plus a match against the enrolled template), so a payment no longer has to happen inside the KYC session before `/submit`. This needs users/accounts and enrollment (`biometric_templates`).

## 4. [P0] Flutter golden path against the real API (owner: Boukhari Abdallah Yasser, app at repo root)
- Coordinate with the owner: add the challenge UI, video recording and raw-body `PUT` upload, then verify and pay (`docs/API_CONTRACT.md` §2.6a, 2.6b, 6.2; `KI-21`). Confirm `assets/face.jpg` provenance (`KI-20`). `dart analyze lib` now runs without errors; run Flutter tests and build/device validation on Android/iOS.

## 5. [Governance] PAD licensing (`KI-08`) and evaluation dataset (`KI-04`)

During the planned physical-phone walkthrough, check the +213 field with the native keyboard open and verify that a revealed balance and demo card number are masked after switching apps.
