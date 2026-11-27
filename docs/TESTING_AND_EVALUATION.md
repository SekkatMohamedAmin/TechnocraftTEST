# Testing & Evaluation Strategy

Source: PDF Sections 22 (Phase 6), 27, 28, 33.

## 1. Engineering Testing Pyramid
- **AI Unit & Pipeline Tests (`ai/tests/`)**:
  - Test preprocessing, face detection (valid face, no face, multiple faces, aspect ratios, blur), image quality assessment (`ACCEPTABLE`, `RETAKE_REQUIRED`, `REVIEW`), alignment, embedding shape/normalization, cosine similarity math, liveness scoring, and decision engine policy thresholds.
  - Must run on **standard CPU** (no GPU required) using deterministic synthetic/public fixtures.
- **Backend Tests (`backend/tests/`)**:
  - Test API schema validation, database persistence, isolated Alembic migrations (`0001..0004` upgrade/downgrade roundtrip + constraints in `test_migrations.py`), OpenAPI contract alignment (`test_api_contract.py`), JWT auth (`401`), dev-login gating (`404`), cross-user KYC/wallet/payment ownership (`403` IDOR prevention), custom injected `kyc_session_ttl_minutes`, `BEA_BIOMETRIC_FIXTURES_ENABLED` gating, `FixtureRegistry` path-traversal guards, `RealAIVerificationAdapter` integration, Decimal amount/currency validation, freshness expiry, high-similarity biometric payment blocking (`409 BIOMETRIC_VERIFICATION_INSUFFICIENT`), one-time verification session replay protection (`409 VERIFICATION_SESSION_ALREADY_CONSUMED`, non-consumption on failed/insufficient-balance attempts), and concurrent double-spending/replay protection (`ThreadPoolExecutor`).
  - **40-Request Sequential Latency Investigation (i5-4310M, warm model reuse)**: `model_load_ms=123.59 ms`; RSS `80.99 → 122.17 MB (load) → 191.12 MB (40 reqs)`; Fixture decode (2x): med `22.27 ms`, p95 `32.61 ms`, std `4.72 ms`; AI pipeline: med `167.74 ms`, p95 `338.35 ms`, p99 `647.16 ms`, std `113.01 ms`; Full `POST /biometric/verify`: med `203.76 ms`, p95 `765.79 ms`, p99 `1028.54 ms`, std `195.83 ms`. Confirms prior 10-request `p95=1077 ms` was small-sample/OS CPU scheduling tail variability, not a code regression.
  - **100-Request RSS Stabilization Diagnostic (`0 → 1 → 10 → 25 → 50 → 100`, Task 10)**: `81.34 MB` (before load) → `122.49 MB` (after model load) → `183.90 MB` (1 req) → `185.65 MB` (10 reqs) → `185.71 MB` (25 reqs) → `186.06 MB` (50 reqs) → `186.28 MB` (100 reqs). RSS stabilizes flat at ~185–186 MB after the first inference buffer allocation; **no memory leak established**.
  - **Video Temporal Evidence CPU Benchmark (`ai/evaluation/benchmark_video_cpu.py`, Task 12)**: 3.0s @ 30fps `480x480` synthetic clip, `max_sampled_frames=6`, `2` warm-up + `10` sequential runs on i5-4310M: YuNet load `11.078 ms`, RSS `34.39 → 36.63 → 70.38 MB` peak; Decode avg `96.541 ms` (med `82.314 ms`, p95 `157.651 ms`), Sampling avg `0.189 ms`, Detection avg `428.71 ms` (med `295.549 ms`, p95 `1003.845 ms`), Quality avg `3.876 ms`, Temporal analysis avg `0.359 ms`, End-to-end avg `533.662 ms` (med `382.644 ms`, p95 `1171.458 ms`). Does not assume real-time capability.
- **Integration & Golden Path Verification**:
  - Verify Checkpoints 1–6 (PDF Section 35) end-to-end.

## 2. Reproducible CPU Benchmark (Required Before GPU Consideration)
**Target Local Hardware**: Intel Core i5-4310M (2 cores / 4 threads, 2.70 GHz), 16 GB RAM.

Every AI stage (starting with YuNet + SFace, and later video liveness) must include a reproducible CPU benchmark script (`ai/evaluation/benchmark_cpu.py`, importable from `notebooks/`) following these rules:
- **Sequential inference first**: Avoid excessive parallel workers (no multiprocessing fan-out on 2 cores / 4 threads).
- **Separate initialization from inference**: Measure model loading / initialization time independently from per-inference latency.
- **Warm-up + Latency percentiles**: Run warm-up pass(es) first (`>= 2`), then measure **average, median, p95, and std** inference latency over `>= 100` sequential runs per stage (detection, alignment/embedding, total pair time).
- **Resolution comparison**: Test multiple input resolutions (e.g., `320x320` and `640x640`) to quantify speed-vs-detection trade-offs.
- **RAM usage**: Record process RSS memory (`psutil`) before/after model load and during inference.
- **Small local batches**: Validate on a small batch of images locally; use **Kaggle CPU** as the fallback for larger dataset evaluations.
- **Video liveness sampling**: Benchmark **sampled frames** (not every frame of a 3–5s video).
- **No real-time assumptions**: Do not assume real-time performance until actually measured on this CPU.

GPU acceleration is considered **only** if CPU benchmarks demonstrate a concrete latency/throughput bottleneck.

## 3. Biometric Evaluation Pipeline (`ai/evaluation/`)
Structure (PDF Section 22 Phase 6):
```text
ai/evaluation/
├── genuine/         # Same person: ID face <-> selfie (Expected: APPROVED)
├── impostor/        # Different people: Person A ID <-> Person B selfie (Expected: REJECTED)
├── spoof/           # Printed face, screen replay, photograph (Expected: Liveness REJECTED)
├── benchmark_cpu.py # Reproducible CPU latency & RAM benchmark
├── evaluate.py      # Automated evaluation runner (local CPU & Kaggle CPU compatible)
└── results/         # Measured metrics, plots, threshold calibration output
```
*Note: Actual test images must be authorized synthetic, public, or consented data only. `evaluate.py` must be importable from Kaggle CPU notebooks without modification.*

## 4. Required Metrics (Measured, Never Invented)
- **FAR** (False Acceptance Rate)
- **FRR** (False Rejection Rate)
- **EER** (Equal Error Rate) — *Note: `evaluate.py`'s `MIN_IDENTITIES_FOR_EER = 3` and `MIN_PAIRS_PER_CLASS_FOR_EER = 5` are minimal structural guards to avoid division/sample degeneracy, NOT statistical significance. Reliable FAR/FRR/EER calibration requires a substantially larger multi-subject dataset.*
- **Latency & RAM** (CPU model load time, per-image time, RSS memory)
- **Similarity distributions** (genuine vs. impostor separation)
- **Liveness performance** (real vs. spoof detection accuracy + CPU video processing time)
- **Documented limitations** (lighting, camera quality, ID glare, occlusion, single-frame/CPU liveness limits)

## 5. Definition of Done (PDF Section 33)
A feature is complete **only** when:
1. It works.
2. It integrates with the rest of the system.
3. It handles errors explicitly.
4. It has been tested (and tests pass after final edits).
5. It does not break the Golden Path.
6. Another team member can run it on standard CPU hardware.
