# Biometric Dataset Research & Legal/Privacy Gate

**Date**: 2026-11-27  
**Task**: Task 13A (Research & Evaluation Design — **no datasets downloaded**)  
**Target Pipeline**: YuNet (`MIT`) + `QualityAssessor` + SFace (`Apache 2.0`, 128-D cosine similarity)

---

## 1. Current Baseline
- `data/synthetic/` currently contains **3 MIT-licensed public portraits** (`person_a_1.jpg`, `person_a_2.jpg`, `person_b_1.jpg`) across 2 identities (`1` genuine pair, `2` impostor pairs).
- `ai/evaluation/evaluate.py` reports `calibration_status: PENDING_DATA` and suppresses EER (`eer: null`). No calibrated SFace threshold exists.

---

## 2. Candidate Dataset Comparison

| Dataset | Official Source & Availability | License & Permitted Usage | Commercial-Use Restrictions | Identities & Images | Format & Resolution | Identity Labels & Disjoint Eval | Resemblance to ID-vs-Selfie | Known Biases & Limitations |
|---|---|---|---|---|---|---|---|---|
| **LFW** (*Labeled Faces in the Wild*) | UMass Amherst (`vis-www.cs.umass.edu/lfw`); mirrored on Kaggle/TFDS/OpenDataLab | **No formal license** specified by UMass; mirrors apply non-commercial/research terms | **Restricted / Ambiguous** — scraped web/news photos; third-party copyright & publicity rights not cleared | `5,749` subjects, `13,233` images | JPEG, `250x250` aligned/cropped | Yes (`5,749` named subjects); supports identity-disjoint splits | **Low-Medium** — unconstrained web/news photos, not ID-card portraits vs mobile selfies | Predominantly Western/international public figures; ~77% male; limited extreme pose/age |
| **CFP-FP** (*Celebrities in Frontal-Profile*) | `cfpw.io` / Univ. of Maryland (WACV 2016) | **Non-Commercial Research & Educational Use Only** | **Prohibited** — scraped celebrity web images; no commercial rights | `500` subjects, `7,000` images (`10` frontal, `4` profile each) | JPEG, variable unconstrained web resolution | Yes (`500` subjects); supports identity-disjoint splits | **Low-Medium** — frontal images loosely resemble ID pose, but profile (`90°`) is harsher than guided KYC | Celebrity/web bias; small subject count (`500`); non-commercial only |
| **AgeDB** | Imperial College London (CVPR 2017, `ibug.doc.ic.ac.uk`) | **Non-Commercial Research Only** | **Prohibited** — redistribution & commercial use barred by creators | `568` subjects, `16,488` images (AgeDB-30: `6,000` pairs) | JPEG, variable web-collected resolution | Yes (identity, age `1–101`, gender); supports identity-disjoint splits | **Medium** — tests multi-year age gap (relevant when ID photo is 5–10 years old) | Public figures/celebrities; small subject count (`568`); non-commercial only |
| **CALFW** (*Cross-Age LFW*) | BUPT (`whdeng.cn/CALFW`) | **Academic Research Only** (web-scraped LFW protocol) | **Prohibited / Ambiguous** — same web-scraped media caveats as LFW | `~4,025` subjects, `~12,174` images (`6,000` pairs) | JPEG, LFW-style cropped web images | Yes; supports identity-disjoint splits | **Medium** — cross-age pairs model aged ID photos; negative pairs matched by gender/race | Web-scraped celebrity bias; not genuine ID-card scans or mobile selfies |
| **CPLFW** (*Cross-Pose LFW*) | BUPT (`whdeng.cn/CPLFW`) | **Academic Research Only** (web-scraped LFW protocol) | **Prohibited / Ambiguous** — web-scraped media caveats | LFW-scale (`~12,000+` images, `~5,749` base identities, `6,000` pairs) | JPEG, LFW-style cropped web images | Yes; supports identity-disjoint splits | **Low-Medium** — cross-pose pairs test yaw/pitch tolerance; negative pairs matched by gender/race | Web-scraped celebrity bias; extreme poses beyond typical guided KYC |
| **VGGFace2** | Oxford VGG (`robots.ox.ac.uk/~vgg/data/vgg_face2`) | **Non-Commercial Research & Educational Use Only** | **Prohibited** — Google-scraped images; Oxford disclaims copyright/privacy warranties | `9,131` subjects, `~3.31M` images | JPEG, variable unconstrained resolution | Yes (`9,131` subjects); supports identity-disjoint splits | **Medium** — large sensor/illumination/age/ethnicity diversity, but no ID-card artifacts | Massive size (`>30 GB`, unsuitable for local 16 GB/i5-4310M); scraped web images; GDPR/privacy risk |

> **Rule**: Public download availability never implies commercial or production biometric rights.

---

## 3. Legal & Privacy Gate Classification

| Category | Datasets | Rationale |
|---|---|---|
| **Potentially usable after legal confirmation** | *None of the 6 public web-scraped datasets* | Only **explicitly consented in-house/synthetic data** (with signed biometric waivers) or commercially licensed vendor datasets qualify for production calibration. |
| **Research-only / Non-commercial (Academic Evaluation Only)** | **CFP-FP**, **AgeDB**, **CALFW**, **CPLFW**, **VGGFace2** | Explicitly restricted to non-commercial academic research by creators and/or built from web-scraped celebrity images without subject consent. |
| **Unclear licensing or provenance** | **LFW** | No formal license from UMass Amherst; underlying web/news photos carry third-party copyright and right-of-publicity ambiguity. |
| **Unsuitable for local hackathon scope** | **VGGFace2** | Excessive scale (`~3.31M` images) for local CPU evaluation and high GDPR/privacy sensitivity; unnecessary when pretrained SFace is not being retrained. |

---

## 4. Algerian Banking Use-Case Gap Analysis
Public celebrity/web datasets differ systematically from the **TECHNOCRAFT ENSIA × BEA** mobile KYC scenario:
1. **ID-Card Portrait vs. Mobile Selfie Domain Gap**: National ID / passport photos exhibit print halftones, lamination glare, hologram overlays, and scanner/camera re-capture distortion absent in web photos.
2. **Camera Sensors & Compression**: Front-facing smartphone cameras under indoor lighting introduce JPEG/H.264 compression, motion blur, and dynamic-range clipping.
3. **Demographic & Geographic Representation**: LFW/CFP-FP/AgeDB skew heavily toward Western/East Asian public figures and do **not** represent Algerian banking customers across skin tones, facial hair, or headscarves (*hijab*).
4. **Path Forward (Without Unauthorized Data)**:
   - **Academic Offline Sanity Check (Kaggle CPU / Non-Commercial Eval Only, Pending Team Approval)**: Use **CALFW + AgeDB-30** (cross-age) and **CPLFW** (pose) strictly as *non-commercial academic reference benchmarks* to observe SFace's baseline ROC/AUC/EER behavior—**never** as production BEA calibration.
   - **Hackathon / Production Calibration**: Collect a small **consented synthetic/team-volunteer dataset** (with signed consent, simulated ID-print + mobile selfie pairs) under `data/synthetic/` or an encrypted local folder (never committed to Git).

> **Update 2026-11-28**: the consented in-house route is approved. See `docs/CONSENTED_COLLECTION_PROTOCOL.md` and `ai/evaluation/calibrate.py`.
