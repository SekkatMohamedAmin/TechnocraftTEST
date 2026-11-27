# Biometric Evaluation Plan (YuNet + QualityAssessor + SFace)

**Date**: 2026-11-27  
**Task**: Task 13A (Evaluation Protocol Design — **no thresholds selected yet**)  
**Implementation Target**: [ai/evaluation/evaluate.py](file:///c:/Users/btwist/Documents/bea/ai/evaluation/evaluate.py)

---

## 1. Existing Pipeline & Evaluation Foundation
- **Detection**: `FaceDetector` (YuNet ONNX CPU, `aspect_dynamic`, `640x640` default). Rejects `NO_FACE`, `MULTIPLE_FACES`, and `INVALID_IMAGE`.
- **Quality Gate**: `QualityAssessor` (`ACCEPTABLE`, `REVIEW`, `RETAKE_REQUIRED`) checking bbox dimensions, relative face area, `112x112` Laplacian sharpness, brightness, 5-pt roll/yaw proxy, and boundary clipping.
- **Embedding & Matching**: `FaceRecognizer` (`SFace` ONNX CPU, `alignCrop` → 128-D L2-normalized) + `cosine_similarity()`.
- **Existing Evaluator**: `ai/evaluation/evaluate.py` implements `split_identities()`, `evaluate_identity_dataset()`, `compute_roc_auc_eer()`, `compute_far_frr()`, and `summarize_distribution()`.

---

## 2. Pair-Disjoint vs. Identity-Disjoint Evaluation
- **Pair-Disjoint (Flawed)**: Splitting `(img_a, img_b)` pairs across calibration and test sets allows the **same identity** to appear in both splits. The threshold overfits to specific subjects' intra-class variance and yields artificially optimistic FAR/FRR.
- **Identity-Disjoint (Mandatory)**: All images of a subject belong exclusively to **one** split (`calibration` or `test`, or `train/calibration/test` if tuning hyperparameters). `split_identities(..., seed=42)` enforces zero identity overlap between splits.

---

## 3. Proposed Evaluation Protocol

### 3.1 Splits & Reproducibility
- Partition identities into **Calibration (50%)** and **Final Test (50%)** using deterministic `seed=42` (or 3-way `20% dev / 40% calibration / 40% test` if quality thresholds are also tuned).
- **Strict Isolation**: Threshold selection (`FAR`/`FRR` operating point or `EER` threshold) MUST occur on the **Calibration** split only. The **Test** split is evaluated **once** at the chosen threshold to report unbiased generalization.

### 3.2 Genuine & Impostor Pair Construction
- **Genuine pairs**: All $\binom{n_i}{2}$ distinct image pairs within each identity $i$ (or capped per identity if $n_i$ varies widely, to prevent high-image-count subjects from dominating).
- **Impostor pairs**: Cross-identity pairs $(i, j)$ with $i < j$. For larger datasets ($N > 100$ identities), sample a reproducible balanced subset (e.g., `1:1` or `1:5` genuine-to-impostor ratio with fixed `seed`) to avoid quadratic memory/CPU growth while keeping all identities represented.

### 3.3 Core Metrics
- **ROC & Trapezoidal AUC** (`compute_roc_auc_eer`).
- **FAR, FRR, and EER** across threshold sweeps (`0.20` to `0.80`). For banking KYC, report **FRR at target low FAR** (e.g., `FAR <= 0.01` and `FAR <= 0.001` where sample size permits) in addition to EER.
- **Similarity Score Distributions**: Mean, std, min, p25, median, p75, max for genuine vs. impostor classes (`summarize_distribution`).

### 3.4 Quality-Stratified Evaluation
- Run `QualityAssessor.assess()` on every image and report metrics stratified by pair quality tier:
  1. **Both `ACCEPTABLE`** (expected clean operating regime)
  2. **At least one `REVIEW`** (borderline blur/brightness/pose)
  3. **At least one `RETAKE_REQUIRED`** (quantifies failure rate when quality gate is bypassed)
- Track detection/quality rejection rates (`failed_images`) alongside biometric accuracy so usability is not hidden.

### 3.5 Confidence Intervals & Sample-Size Limitations
- **Minimum Statistical Guard**: `evaluate.py`'s `MIN_IDENTITIES_FOR_EER = 3` and `MIN_PAIRS_PER_CLASS_FOR_EER = 5` only prevent division/interpolation degeneracy—they do **not** confer statistical significance.
- **Bootstrap Confidence Intervals**: Because pairs sharing an identity are correlated, compute **95% confidence intervals via identity-level cluster bootstrapping** (resampling *identities* with replacement, not individual pairs).
- **Rule of 30 / Low-FAR Floor**: Measuring `FAR = 0.001` (`0.1%`) reliably requires $\ge 3,000$ independent impostor comparisons across diverse identities; small datasets cannot justify tight banking FAR claims.

---

## 4. CPU-First Execution Plan
- **Local (`i5-4310M`, 16 GB RAM)**: Run smoke tests and consented small-batch evaluations (`<= 200` images, ~`15–30s` sequential CPU).
- **Kaggle CPU**: Use Kaggle CPU notebooks importing `ai.evaluation.evaluate` for larger academic reference runs (e.g., `6,000`-pair CALFW/AgeDB-30/CPLFW benchmarks) without modifying `ai/` core code.
