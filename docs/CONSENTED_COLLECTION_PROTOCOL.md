# Consented Biometric Collection Protocol (Threshold Calibration)

**Status**: Approved by the team lead on 2026-11-28 (consented collection at ENSIA). Collection not started.
**Purpose**: Measure, on Algerian participants and phones, the error rates of the face-match (SFace) and
liveness (MiniFASNet PAD) stages, and choose the thresholds `BEA_IDENTITY_MATCH_THRESHOLD` and
`BEA_LIVENESS_SCORE_THRESHOLD` from measurements instead of defaults (KI-04, KI-12, KI-26).
**Tooling**: `ai/evaluation/calibrate.py` (see section 6). Consent form: `docs/forms/CONSENT_FORM_FR.md`.

---

## 1. Why in-house data

No public dataset is both lawful for this use and representative of Algerian customers
(`docs/DATASET_RESEARCH.md`). Web-scraped sets (LFW, VGGFace2, CALFW, FAGE) lack subject consent; none covers
the ID-portrait-vs-phone-selfie domain, Algerian phones, or participants wearing a hijab.

## 2. Legal and ethical gate (before the first participant)

1. **Law 18-07** (Algeria, 2018) on the protection of natural persons in the processing of personal data treats
   biometric data as sensitive. Ask ENSIA administration whether a declaration to or authorisation from the
   national authority (ANPDP) is required for this research collection, and keep the answer with the forms.
2. **Adults only** (18+). Participation is voluntary, unpaid or equally paid, and refusing has no consequence
   (no grades, no team standing).
3. **Written consent** with the form in `docs/forms/CONSENT_FORM_FR.md`, one copy for the participant. Separate
   tick boxes for: face images, head-turn videos, attack artefacts (printed photo, screen replay), optional ID card
   photo, optional self-declared attributes.
4. **Purpose limitation**: data is used only to evaluate and calibrate this project's biometric pipeline. Never
   for training models, never shared outside the named data custodians, never in slides or reports (only
   aggregate numbers).
5. **Withdrawal**: a participant can withdraw at any time by giving their participant code. Their folder is deleted
   within 7 days and they are excluded from every later run (`consent.withdrawn: true` in the manifest).
6. **Retention**: raw data is deleted at the end of the evaluation, and at the latest **2027-03-31**. Aggregate
   results (no images, no names) may be kept.

## 3. Data handling

- **Pseudonymous codes** (`P001`, `P002`, …). The code ↔ name list exists **only on paper**, kept with the signed
  forms by the data custodian; it is never typed into the repository, the manifest or a file name.
- **Storage**: `data/consented/` on one designated laptop, inside an encrypted volume (BitLocker or VeraCrypt),
  never synced to cloud drives, never committed (`data/consented/` and `ai/evaluation/results/consented/` are in
  `.gitignore`). Results JSON contains participant codes and file names only.
- **No real ID numbers**: if a participant agrees to an ID-card photo, the national identification number (NIN)
  and the MRZ lines are covered with paper before the photo is taken.
- Attack artefacts (prints) are shredded after capture; replay videos live only in the encrypted folder.

## 4. What to capture per participant (≈ 10 minutes)

Use the participant's own phone where possible (record the model in the manifest), front camera, indoor light.
Capture at least two lighting conditions across the session (window light, ceiling light).

| Folder | Content | How | Count |
|---|---|---|---|
| `reference/` | ID-style portrait | Print a passport-style photo of the participant (or use the optional ID card with NIN/MRZ covered), lay it flat, photograph it with the phone as the app's ID-front step does | 1–2 |
| `selfie/` | Live selfies | Front camera, arm's length, neutral face; vary distance slightly; with and without glasses if the participant wears them | 4–6 |
| `live_video/` | Bona fide head-turn videos | Front camera video, 4–8 s: centre → left → centre → right → centre, face fully in frame | 2–3 |
| `attack/print_*` | Print attack | Hold the printed portrait in front of another phone's front camera and record 4–8 s (move it slightly) | 1–2 |
| `attack/replay_*` | Screen replay attack | Play one of the participant's `live_video` clips full-screen on a second phone or laptop and record it with the capture phone | 1–2 |

File types: `.jpg`/`.png` for images, `.mp4`/`.mov`/`.webm` for videos. Do not rename files after capture other
than to the folder layout below.

## 5. Folder layout and manifest

```
data/consented/
  manifest.json
  P001/
    reference/ ref_1.jpg
    selfie/    selfie_1.jpg ... selfie_5.jpg
    live_video/ live_1.mp4 live_2.mp4
    attack/    print_1.mp4 replay_1.mp4
  P002/ ...
```

`manifest.json` (only participants listed here **with signed, non-withdrawn consent** are ever read; any other
folder is refused):

```json
{
  "protocol_version": "1.0",
  "participants": [
    {
      "id": "P001",
      "consent": {"signed": true, "form_version": "1.0", "date": "2026-12-01", "withdrawn": false,
                   "scopes": ["face_images", "videos", "attacks"]},
      "device": "Samsung Galaxy A54",
      "attributes": {"hijab": "yes", "glasses": "no", "age_band": "18-24", "gender": "F"}
    }
  ]
}
```

`attributes` are optional and **self-declared**; they are used only to report error rates per subgroup.
`scopes` limits what is read: without `"attacks"` the attack folder is skipped, without `"videos"` the videos are.

## 6. Running the calibration

```
ai/.venv/Scripts/python -m ai.evaluation.calibrate --data-dir data/consented \
    --out ai/evaluation/results/consented/calibration.json
```

The script splits **participants** (not pairs) 50/50 into calibration and test sets (seed 42), so nobody appears in
both. Thresholds are chosen on the calibration half only; the test half is scored once at those thresholds.

- **Face match**: onboarding scenario = reference portrait vs selfie (genuine: same participant; impostor:
  different participants). Thresholds are chosen for target FAR 1 % and 0.1 % and reported with test FAR/FRR,
  EER and 95 % confidence intervals from a participant-level bootstrap.
- **Liveness (PAD)**: median MiniFASNet live score per video/image. Threshold chosen for target APCER 5 % and 10 %;
  test APCER per attack type (print, replay) and BPCER are reported.
- **Failure to acquire**: files where no single face is detected are counted, not silently dropped.
- **Subgroups**: FRR (and FAR within the subgroup) per self-declared attribute value, flagged as indicative when a
  subgroup has fewer than 10 participants.

## 7. Sample size and what we may claim

| Participants | Test impostor comparisons (≈) | Lowest FAR we can claim |
|---|---|---|
| 30 | 15 × 14 × 5 ≈ 1 000 | ≈ 0.3 % (rule of three) |
| 50 | 25 × 24 × 5 ≈ 3 000 | ≈ 0.1 % |
| 100 | 50 × 49 × 5 ≈ 12 000 | ≈ 0.025 % |

Comparisons that share a participant are correlated, so these are optimistic; the bootstrap interval is the honest
figure. Report the operating point with its interval and the participant count, never a bare "99 % accuracy".
Target: **≥ 50 participants**, balanced as far as possible across gender and hijab / no hijab.

## 8. After the run

1. Record the chosen thresholds, the data size and the intervals in `docs/DECISIONS.md` and set them through
   `BEA_IDENTITY_MATCH_THRESHOLD` / `BEA_LIVENESS_SCORE_THRESHOLD` (no code change).
2. Update KI-04 / KI-12 / KI-26 in `project_memory/KNOWN_ISSUES.md`.
3. If PAD fails the target on either attack type, say so; MiniFASNet stays demo-only (DEC-018) regardless.
