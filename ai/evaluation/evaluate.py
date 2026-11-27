"""Reproducible recognition evaluation framework (ROC, AUC, FAR, FRR, EER).

Designed to run sequentially on local CPU or Kaggle CPU without identity leakage.
Does not invent thresholds or claim accuracy when authorized data is insufficient.
"""

from __future__ import annotations

import argparse
import itertools
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Optional

import numpy as np

from ai.detection.face_detector import FaceDetector, ResizeMode, load_image
from ai.matching.similarity import cosine_similarity
from ai.recognition.face_recognizer import FaceRecognizer

MIN_IDENTITIES_FOR_EER = 3
MIN_PAIRS_PER_CLASS_FOR_EER = 5


@dataclass(frozen=True)
class PairScore:
    identity_a: str
    identity_b: str
    path_a: str
    path_b: str
    is_genuine: bool
    similarity: float


def split_identities(
    identity_map: dict[str, list[Path]],
    calibration_ratio: float = 0.5,
    seed: int = 42,
) -> tuple[dict[str, list[Path]], dict[str, list[Path]]]:
    """Split identities into disjoint calibration and evaluation sets (no identity leakage)."""
    ids = sorted(identity_map.keys())
    rng = np.random.default_rng(seed)
    shuffled = list(rng.permutation(ids))
    split_idx = max(1, int(round(len(shuffled) * calibration_ratio))) if len(shuffled) > 1 else len(shuffled)
    cal_ids = set(shuffled[:split_idx])
    cal_split = {k: identity_map[k] for k in ids if k in cal_ids}
    eval_split = {k: identity_map[k] for k in ids if k not in cal_ids}
    return cal_split, eval_split


def summarize_distribution(scores: list[float]) -> dict[str, float] | None:
    """Return summary statistics for a list of similarity scores."""
    if not scores:
        return None
    arr = np.asarray(scores, dtype=np.float64)
    return {
        "count": int(arr.size),
        "mean": round(float(np.mean(arr)), 4),
        "std": round(float(np.std(arr)), 4),
        "min": round(float(np.min(arr)), 4),
        "p25": round(float(np.percentile(arr, 25)), 4),
        "median": round(float(np.median(arr)), 4),
        "p75": round(float(np.percentile(arr, 75)), 4),
        "max": round(float(np.max(arr)), 4),
    }


def compute_far_frr(
    genuine_scores: list[float],
    impostor_scores: list[float],
    threshold: float,
) -> dict[str, float]:
    """Compute FAR and FRR at a given cosine similarity threshold."""
    if not genuine_scores or not impostor_scores:
        raise ValueError("Both genuine_scores and impostor_scores must be non-empty.")
    gen = np.asarray(genuine_scores, dtype=np.float64)
    imp = np.asarray(impostor_scores, dtype=np.float64)
    far = float(np.mean(imp >= threshold))
    frr = float(np.mean(gen < threshold))
    return {"threshold": round(threshold, 4), "far": round(far, 4), "frr": round(frr, 4)}


def compute_roc_auc_eer(
    genuine_scores: list[float],
    impostor_scores: list[float],
) -> dict[str, Any]:
    """Compute ROC points, trapezoidal AUC, and interpolated EER from score lists."""
    if not genuine_scores or not impostor_scores:
        return {"status": "INSUFFICIENT_DATA", "auc": None, "eer": None, "eer_threshold": None, "roc": []}

    all_scores = np.unique(np.concatenate([genuine_scores, impostor_scores]))
    thresholds = np.concatenate([[all_scores.max() + 1e-6], all_scores[::-1], [all_scores.min() - 1e-6]])

    gen = np.asarray(genuine_scores, dtype=np.float64)
    imp = np.asarray(impostor_scores, dtype=np.float64)

    fprs: list[float] = []
    tprs: list[float] = []
    frrs: list[float] = []
    roc_points: list[dict[str, float]] = []

    for thr in thresholds:
        far = float(np.mean(imp >= thr))
        frr = float(np.mean(gen < thr))
        tpr = 1.0 - frr
        fprs.append(far)
        tprs.append(tpr)
        frrs.append(frr)
        roc_points.append({"threshold": round(float(thr), 4), "far": round(far, 4), "tpr": round(tpr, 4), "frr": round(frr, 4)})

    auc = float(np.trapezoid(tprs, fprs)) if hasattr(np, "trapezoid") else float(np.trapz(tprs, fprs))

    diffs = np.asarray(fprs) - np.asarray(frrs)
    eer: Optional[float] = None
    eer_thr: Optional[float] = None
    for idx in range(len(diffs) - 1):
        if diffs[idx] == 0.0:
            eer = fprs[idx]
            eer_thr = float(thresholds[idx])
            break
        if diffs[idx] * diffs[idx + 1] < 0.0:
            w = abs(diffs[idx]) / (abs(diffs[idx]) + abs(diffs[idx + 1]))
            eer = float(fprs[idx] + w * (fprs[idx + 1] - fprs[idx]))
            eer_thr = float(thresholds[idx] + w * (thresholds[idx + 1] - thresholds[idx]))
            break

    return {
        "status": "OK",
        "auc": round(auc, 4),
        "eer": round(eer, 4) if eer is not None else None,
        "eer_threshold": round(eer_thr, 4) if eer_thr is not None else None,
        "roc": roc_points,
    }


def evaluate_identity_dataset(
    identity_map: dict[str, list[Path]],
    detector: FaceDetector,
    recognizer: FaceRecognizer,
    target_size: tuple[int, int] = (640, 640),
    resize_mode: ResizeMode = "aspect_dynamic",
    thresholds: tuple[float, ...] = (0.3, 0.4, 0.5, 0.6, 0.7),
) -> dict[str, Any]:
    """Extract embeddings once per image and evaluate all genuine and impostor pairs."""
    embeddings: dict[str, list[tuple[Path, np.ndarray]]] = {}
    failed_images: list[dict[str, str]] = []

    for identity, paths in sorted(identity_map.items()):
        for path in paths:
            img, err = load_image(path)
            if img is None:
                failed_images.append({"path": str(path), "reason": err or "load_failed"})
                continue
            det = detector.detect(img, target_size=target_size, resize_mode=resize_mode)
            if det.status != "OK" or det.selected_face is None:
                failed_images.append({"path": str(path), "reason": f"{det.status}: {det.error}"})
                continue
            emb = recognizer.extract_embedding(img, det.selected_face.raw_row)
            if emb.status != "OK" or emb.embedding is None:
                failed_images.append({"path": str(path), "reason": f"{emb.status}: {emb.error}"})
                continue
            embeddings.setdefault(identity, []).append((path, emb.embedding))

    pairs: list[PairScore] = []
    for identity, items in sorted(embeddings.items()):
        for (p1, e1), (p2, e2) in itertools.combinations(items, 2):
            pairs.append(PairScore(identity, identity, str(p1), str(p2), True, cosine_similarity(e1, e2)))

    id_list = sorted(embeddings.keys())
    for id_a, id_b in itertools.combinations(id_list, 2):
        for p1, e1 in embeddings[id_a]:
            for p2, e2 in embeddings[id_b]:
                pairs.append(PairScore(id_a, id_b, str(p1), str(p2), False, cosine_similarity(e1, e2)))

    gen_scores = [p.similarity for p in pairs if p.is_genuine]
    imp_scores = [p.similarity for p in pairs if not p.is_genuine]

    sufficient_for_eer = (
        len(embeddings) >= MIN_IDENTITIES_FOR_EER
        and len(gen_scores) >= MIN_PAIRS_PER_CLASS_FOR_EER
        and len(imp_scores) >= MIN_PAIRS_PER_CLASS_FOR_EER
    )

    roc_info = (
        compute_roc_auc_eer(gen_scores, imp_scores)
        if gen_scores and imp_scores
        else {"status": "INSUFFICIENT_DATA", "auc": None, "eer": None, "eer_threshold": None, "roc": []}
    )
    threshold_metrics = (
        [compute_far_frr(gen_scores, imp_scores, t) for t in thresholds]
        if gen_scores and imp_scores
        else []
    )

    return {
        "identities_evaluated": len(embeddings),
        "failed_images": failed_images,
        "genuine_distribution": summarize_distribution(gen_scores),
        "impostor_distribution": summarize_distribution(imp_scores),
        "sufficient_for_calibration": sufficient_for_eer,
        "calibration_status": (
            "READY"
            if sufficient_for_eer
            else f"PENDING_DATA (need >= {MIN_IDENTITIES_FOR_EER} identities and >= {MIN_PAIRS_PER_CLASS_FOR_EER} pairs/class)"
        ),
        "roc_auc_eer": roc_info if sufficient_for_eer else {
            "status": "INSUFFICIENT_DATA",
            "auc": roc_info["auc"],
            "eer": None,
            "eer_threshold": None,
            "note": "EER suppressed because sample size is below minimum statistical threshold.",
        },
        "threshold_sweep": threshold_metrics,
        "pairs": [asdict(p) for p in pairs],
    }


def discover_identity_folder(root: Path) -> dict[str, list[Path]]:
    """Discover subject subdirectories (root/<identity>/*.jpg) or flat person_* fixtures."""
    identity_map: dict[str, list[Path]] = {}
    subdirs = [d for d in sorted(root.iterdir()) if d.is_dir()]
    if subdirs:
        for d in subdirs:
            imgs = sorted(p for p in d.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"})
            if imgs:
                identity_map[d.name] = imgs
        return identity_map

    for p in sorted(root.iterdir()):
        if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"}:
            parts = p.stem.split("_")
            identity = "_".join(parts[:2]) if len(parts) >= 2 else p.stem
            identity_map.setdefault(identity, []).append(p)
    return identity_map


def main() -> None:
    parser = argparse.ArgumentParser(description="CPU-first recognition evaluation")
    parser.add_argument("--data-dir", type=Path, default=Path("data/synthetic"))
    parser.add_argument("--out", type=Path, default=Path("ai/evaluation/results/eval_milestone1_5.json"))
    args = parser.parse_args()

    detector = FaceDetector("ai/models/face_detection_yunet_2023mar.onnx")
    recognizer = FaceRecognizer("ai/models/face_recognition_sface_2021dec.onnx")
    identities = discover_identity_folder(args.data_dir)
    report = evaluate_identity_dataset(identities, detector, recognizer)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "pairs"}, indent=2))


if __name__ == "__main__":
    main()
