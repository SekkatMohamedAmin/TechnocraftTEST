"""Threshold calibration on consented participant data (docs/CONSENTED_COLLECTION_PROTOCOL.md).

Reads only participants listed in `manifest.json` with signed, non-withdrawn consent, splits *participants*
into disjoint calibration / test halves, chooses thresholds on the calibration half at target error rates, and
scores the test half once at those thresholds, with participant-level bootstrap confidence intervals.

Two stages are calibrated:
- face match (SFace cosine similarity): reference portrait vs selfie, target FAR;
- passive PAD (MiniFASNet live score): bona fide videos vs attack presentations, target APCER.

The threshold math (`threshold_at_target_rate`, `weighted_rates`, `bootstrap_interval`) is pure and model-free;
scoring functions are injectable so the protocol can be tested without biometric data.
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import numpy as np

from ai.evaluation.evaluate import compute_roc_auc_eer, split_identities, summarize_distribution

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".mkv", ".avi"}
DEFAULT_TARGET_FARS = (0.01, 0.001)
DEFAULT_TARGET_APCERS = (0.05, 0.10)
MIN_SUBGROUP_PARTICIPANTS = 10
SUPPORTED_PROTOCOL_VERSIONS = {"1.0"}


class ManifestError(ValueError):
    """The manifest is missing, malformed, or does not authorise the data on disk."""


# --------------------------------------------------------------------------------------------- manifest


@dataclass(frozen=True)
class Participant:
    pid: str
    folder: Path
    scopes: frozenset[str]
    attributes: dict[str, str]
    device: Optional[str] = None


def load_participants(data_dir: Path) -> tuple[list[Participant], list[dict[str, str]]]:
    """Return consented participants and a list of excluded entries/folders with reasons.

    Folders on disk without a consented manifest entry are excluded (never read).
    """
    manifest_path = data_dir / "manifest.json"
    if not manifest_path.is_file():
        raise ManifestError(f"manifest.json not found in {data_dir}")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ManifestError(f"manifest.json is not valid JSON: {exc}") from exc
    if manifest.get("protocol_version") not in SUPPORTED_PROTOCOL_VERSIONS:
        raise ManifestError(f"Unsupported protocol_version: {manifest.get('protocol_version')!r}")
    entries = manifest.get("participants")
    if not isinstance(entries, list):
        raise ManifestError("manifest.participants must be a list")

    included: list[Participant] = []
    excluded: list[dict[str, str]] = []
    seen: set[str] = set()
    for entry in entries:
        pid = str(entry.get("id", "")).strip()
        if not pid or not pid.isalnum():
            raise ManifestError(f"Invalid participant id: {pid!r} (use pseudonymous codes such as P001)")
        if pid in seen:
            raise ManifestError(f"Duplicate participant id: {pid}")
        seen.add(pid)
        consent = entry.get("consent") or {}
        if consent.get("signed") is not True:
            excluded.append({"id": pid, "reason": "CONSENT_NOT_SIGNED"})
            continue
        if consent.get("withdrawn") is True:
            excluded.append({"id": pid, "reason": "CONSENT_WITHDRAWN"})
            continue
        folder = data_dir / pid
        if not folder.is_dir():
            excluded.append({"id": pid, "reason": "FOLDER_MISSING"})
            continue
        scopes = frozenset(str(s) for s in consent.get("scopes") or ())
        if "face_images" not in scopes:
            excluded.append({"id": pid, "reason": "NO_FACE_IMAGE_SCOPE"})
            continue
        attrs = {str(k): str(v) for k, v in (entry.get("attributes") or {}).items()}
        included.append(Participant(pid, folder, scopes, attrs, entry.get("device")))

    for d in sorted(p for p in data_dir.iterdir() if p.is_dir()):
        if d.name not in seen:
            excluded.append({"id": d.name, "reason": "NOT_IN_MANIFEST"})
    return included, excluded


def _files(folder: Path, extensions: set[str], prefix: str = "") -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in extensions and p.name.startswith(prefix))


# --------------------------------------------------------------------------------------------- pure math


def threshold_at_target_rate(negative_scores: Sequence[float], target_rate: float) -> dict[str, Any]:
    """Lowest threshold whose false-accept rate on `negative_scores` (accept if score >= t) is <= target.

    `negative_scores` are impostor similarities (face match) or attack live scores (PAD). Returns
    status INSUFFICIENT_NEGATIVES when fewer than ceil(3 / target) negatives exist (rule of three): such a
    target cannot be demonstrated on this data, so no threshold is proposed.
    """
    if not (0.0 < target_rate < 1.0):
        raise ValueError("target_rate must be in (0, 1)")
    neg = np.sort(np.asarray(negative_scores, dtype=np.float64))[::-1]
    if neg.size == 0 or not np.all(np.isfinite(neg)):
        raise ValueError("negative_scores must be non-empty and finite")
    needed = math.ceil(3.0 / target_rate)
    if neg.size < needed:
        return {"status": "INSUFFICIENT_NEGATIVES", "target": target_rate, "threshold": None,
                "negatives": int(neg.size), "negatives_needed": needed}
    allowed = int(math.floor(target_rate * neg.size))  # false accepts permitted
    # Accepting scores >= t: put t just above the (allowed)-th highest negative score.
    # Round *up* to 6 decimals: rounding to nearest could fall back onto that score and exceed the target.
    threshold = math.ceil(float(np.nextafter(neg[allowed], np.inf)) * 1e6) / 1e6
    achieved = float(np.mean(neg >= threshold))
    return {"status": "OK", "target": target_rate, "threshold": threshold,
            "achieved_rate": round(achieved, 6), "negatives": int(neg.size)}


@dataclass(frozen=True)
class ScoredPair:
    """One comparison. `owners` are the participants whose resampling weight multiplies into the pair."""

    owners: tuple[str, ...]
    score: float
    positive: bool  # genuine pair / bona fide presentation
    label: str = ""  # e.g. attack type, or the probe participant


def weighted_rates(pairs: Sequence[ScoredPair], threshold: float, weights: Optional[dict[str, float]] = None) -> dict[str, Optional[float]]:
    """False-accept rate (negatives accepted) and false-reject rate (positives rejected) at `threshold`."""
    acc = {"pos": 0.0, "pos_rej": 0.0, "neg": 0.0, "neg_acc": 0.0}
    for p in pairs:
        w = 1.0
        if weights is not None:
            for o in p.owners:
                w *= weights.get(o, 0.0)
        if w == 0.0:
            continue
        if p.positive:
            acc["pos"] += w
            acc["pos_rej"] += w * (p.score < threshold)
        else:
            acc["neg"] += w
            acc["neg_acc"] += w * (p.score >= threshold)
    return {
        "false_accept_rate": acc["neg_acc"] / acc["neg"] if acc["neg"] else None,
        "false_reject_rate": acc["pos_rej"] / acc["pos"] if acc["pos"] else None,
    }


def bootstrap_interval(
    pairs: Sequence[ScoredPair], threshold: float, participants: Sequence[str], iterations: int = 1000, seed: int = 42
) -> dict[str, Optional[list[float]]]:
    """95 % participant-level (cluster) bootstrap interval for FAR and FRR at a fixed threshold."""
    ids = sorted(set(participants))
    if len(ids) < 2:
        return {"false_accept_rate": None, "false_reject_rate": None}
    rng = np.random.default_rng(seed)
    far_s: list[float] = []
    frr_s: list[float] = []
    for _ in range(iterations):
        draw = rng.choice(len(ids), size=len(ids), replace=True)
        counts = np.bincount(draw, minlength=len(ids))
        weights = {pid: float(c) for pid, c in zip(ids, counts)}
        r = weighted_rates(pairs, threshold, weights)
        if r["false_accept_rate"] is not None:
            far_s.append(r["false_accept_rate"])
        if r["false_reject_rate"] is not None:
            frr_s.append(r["false_reject_rate"])

    def ci(xs: list[float]) -> Optional[list[float]]:
        return [round(float(np.percentile(xs, 2.5)), 6), round(float(np.percentile(xs, 97.5)), 6)] if xs else None

    return {"false_accept_rate": ci(far_s), "false_reject_rate": ci(frr_s)}


# --------------------------------------------------------------------------------------------- scoring


EmbedFn = Callable[[Path], tuple[Optional[np.ndarray], Optional[str]]]  # (unit embedding, failure reason)
LiveScoreFn = Callable[[Path], tuple[Optional[float], Optional[str]]]  # (median live score, failure reason)


@dataclass
class FailureLog:
    items: list[dict[str, str]] = field(default_factory=list)

    def add(self, pid: str, path: Path, reason: str) -> None:
        self.items.append({"participant": pid, "file": f"{path.parent.name}/{path.name}", "reason": reason})


def face_match_pairs(participants: Sequence[Participant], embed: EmbedFn, failures: FailureLog) -> tuple[list[ScoredPair], dict[str, int]]:
    """Onboarding scenario: reference portrait vs live selfie. Genuine = same participant."""
    refs: dict[str, list[np.ndarray]] = {}
    selfies: dict[str, list[np.ndarray]] = {}
    attempted = 0
    for p in participants:
        for kind, store in (("reference", refs), ("selfie", selfies)):
            for path in _files(p.folder / kind, IMAGE_EXTENSIONS):
                attempted += 1
                emb, err = embed(path)
                if emb is None:
                    failures.add(p.pid, path, err or "EMBEDDING_FAILED")
                    continue
                store.setdefault(p.pid, []).append(emb)
    pairs: list[ScoredPair] = []
    for ref_pid, ref_embs in refs.items():
        for probe_pid, probe_embs in selfies.items():
            genuine = ref_pid == probe_pid
            owners = (ref_pid,) if genuine else (ref_pid, probe_pid)
            for r, s in itertools.product(ref_embs, probe_embs):
                pairs.append(ScoredPair(owners, float(np.dot(r, s)), genuine, probe_pid))
    return pairs, {"files_attempted": attempted, "failed_to_acquire": len(failures.items)}


def pad_presentations(participants: Sequence[Participant], live_score: LiveScoreFn, failures: FailureLog) -> list[ScoredPair]:
    """Bona fide videos (`live_video/`) vs attacks (`attack/print_*`, `attack/replay_*`)."""
    out: list[ScoredPair] = []
    for p in participants:
        sources: list[tuple[Path, bool, str]] = []
        if "videos" in p.scopes:
            sources += [(f, True, "bona_fide") for f in _files(p.folder / "live_video", VIDEO_EXTENSIONS)]
        if "attacks" in p.scopes:
            for kind in ("print", "replay"):
                sources += [(f, False, kind) for f in _files(p.folder / "attack", VIDEO_EXTENSIONS | IMAGE_EXTENSIONS, kind)]
        for path, bona, label in sources:
            score, err = live_score(path)
            if score is None:
                failures.add(p.pid, path, err or "PAD_FAILED")
                continue
            out.append(ScoredPair((p.pid,), float(score), bona, label))
    return out


# --------------------------------------------------------------------------------------------- report


def _split(participants: Sequence[Participant], seed: int) -> tuple[set[str], set[str]]:
    cal, test = split_identities({p.pid: [] for p in participants}, calibration_ratio=0.5, seed=seed)
    return set(cal), set(test)


def _subset(pairs: Sequence[ScoredPair], ids: set[str]) -> list[ScoredPair]:
    return [p for p in pairs if all(o in ids for o in p.owners)]


def _stage_report(
    pairs: list[ScoredPair], cal_ids: set[str], test_ids: set[str], targets: Sequence[float], *, by_label: bool,
    bootstrap_iterations: int, seed: int,
) -> dict[str, Any]:
    cal, test = _subset(pairs, cal_ids), _subset(pairs, test_ids)
    cal_neg = [p.score for p in cal if not p.positive]
    report: dict[str, Any] = {
        "calibration": {"positives": sum(p.positive for p in cal), "negatives": len(cal_neg)},
        "test": {"positives": sum(p.positive for p in test), "negatives": sum(not p.positive for p in test)},
        "positive_distribution": summarize_distribution([p.score for p in pairs if p.positive]),
        "negative_distribution": summarize_distribution([p.score for p in pairs if not p.positive]),
        "operating_points": [],
    }
    pos_all, neg_all = [p.score for p in pairs if p.positive], [p.score for p in pairs if not p.positive]
    if pos_all and neg_all:
        roc = compute_roc_auc_eer(pos_all, neg_all)
        report["eer_all_data"] = {"eer": roc["eer"], "eer_threshold": roc["eer_threshold"], "auc": roc["auc"]}
    if not cal_neg:
        report["status"] = "INSUFFICIENT_DATA"
        return report
    for target in targets:
        point = threshold_at_target_rate(cal_neg, target)
        if point["status"] == "OK" and test:
            thr = point["threshold"]
            rates = weighted_rates(test, thr)
            point["test"] = {k: (round(v, 6) if v is not None else None) for k, v in rates.items()}
            point["test_ci95"] = bootstrap_interval(test, thr, sorted(test_ids), bootstrap_iterations, seed)
            if by_label:
                point["test_by_attack"] = {
                    label: round(weighted_rates([p for p in test if p.positive or p.label == label], thr)["false_accept_rate"] or 0.0, 6)
                    for label in sorted({p.label for p in test if not p.positive})
                }
        report["operating_points"].append(point)
    report["status"] = "OK"
    return report


def _subgroup_report(pairs: list[ScoredPair], participants: Sequence[Participant], threshold: float) -> dict[str, Any]:
    out: dict[str, Any] = {}
    attrs = sorted({k for p in participants for k in p.attributes})
    for attr in attrs:
        groups: dict[str, set[str]] = {}
        for p in participants:
            if attr in p.attributes:
                groups.setdefault(p.attributes[attr], set()).add(p.pid)
        out[attr] = {}
        for value, ids in sorted(groups.items()):
            rates = weighted_rates(_subset(pairs, ids), threshold)
            out[attr][value] = {
                "participants": len(ids),
                "false_reject_rate": round(rates["false_reject_rate"], 6) if rates["false_reject_rate"] is not None else None,
                "false_accept_rate_within_group": round(rates["false_accept_rate"], 6) if rates["false_accept_rate"] is not None else None,
                "indicative_only": len(ids) < MIN_SUBGROUP_PARTICIPANTS,
            }
    return out


def calibrate(
    data_dir: Path,
    embed: EmbedFn,
    live_score: Optional[LiveScoreFn] = None,
    *,
    target_fars: Sequence[float] = DEFAULT_TARGET_FARS,
    target_apcers: Sequence[float] = DEFAULT_TARGET_APCERS,
    seed: int = 42,
    bootstrap_iterations: int = 1000,
) -> dict[str, Any]:
    participants, excluded = load_participants(data_dir)
    if len(participants) < 4:
        return {"status": "INSUFFICIENT_PARTICIPANTS", "participants": len(participants), "excluded": excluded,
                "note": "At least 4 consented participants are needed for a disjoint calibration/test split."}
    cal_ids, test_ids = _split(participants, seed)
    failures = FailureLog()
    match_pairs, acquisition = face_match_pairs(participants, embed, failures)
    face = _stage_report(match_pairs, cal_ids, test_ids, target_fars, by_label=False,
                         bootstrap_iterations=bootstrap_iterations, seed=seed)
    ok_points = [p for p in face["operating_points"] if p["status"] == "OK"]
    if ok_points:
        face["subgroups_at_strictest_ok_target"] = {
            "target_far": ok_points[-1]["target"],
            "groups": _subgroup_report(_subset(match_pairs, test_ids), [p for p in participants if p.pid in test_ids],
                                       ok_points[-1]["threshold"]),
        }
    pad: dict[str, Any] = {"status": "SKIPPED"}
    if live_score is not None:
        presentations = pad_presentations(participants, live_score, failures)
        pad = _stage_report(presentations, cal_ids, test_ids, target_apcers, by_label=True,
                            bootstrap_iterations=bootstrap_iterations, seed=seed)
    return {
        "status": "OK",
        "protocol": "docs/CONSENTED_COLLECTION_PROTOCOL.md v1.0",
        "seed": seed,
        "participants": {"included": len(participants), "calibration": sorted(cal_ids), "test": sorted(test_ids),
                         "excluded": excluded},
        "acquisition": {**acquisition, "failures": failures.items},
        "face_match": face,
        "liveness_pad": pad,
        "notes": [
            "Thresholds were chosen on the calibration participants only; test figures are scored once.",
            "Comparisons sharing a participant are correlated; use the ci95 intervals, not the point values, in reports.",
            "Face-match rule: accept when similarity >= threshold. PAD rule: live when live score >= threshold.",
        ],
    }


# --------------------------------------------------------------------------------------------- CLI


def _model_scorers(models_dir: Path) -> tuple[EmbedFn, LiveScoreFn]:  # pragma: no cover - needs model files
    from ai.detection.face_detector import FaceDetector, load_image
    from ai.liveness.passive_pad import PassiveAntiSpoofing
    from ai.liveness.video_decoder import VideoSamplingConfig, iter_sampled_video_frames
    from ai.recognition.face_recognizer import FaceRecognizer

    detector = FaceDetector(models_dir / "face_detection_yunet_2023mar.onnx")
    recognizer = FaceRecognizer(models_dir / "face_recognition_sface_2021dec.onnx")
    pad = PassiveAntiSpoofing(models_dir)

    def single_face(img: np.ndarray):
        det = detector.detect(img)
        if det.status != "OK" or det.selected_face is None:
            return None, f"{det.status}"
        return det.selected_face, None

    def embed(path: Path):
        img, err = load_image(path)
        if img is None:
            return None, err or "LOAD_FAILED"
        face, err = single_face(img)
        if face is None:
            return None, err
        emb = recognizer.extract_embedding(img, face.raw_row)
        return (emb.embedding, None) if emb.status == "OK" and emb.embedding is not None else (None, emb.status)

    def live_score(path: Path):
        frames = []
        if path.suffix.lower() in IMAGE_EXTENSIONS:
            img, err = load_image(path)
            if img is None:
                return None, err or "LOAD_FAILED"
            imgs = [img]
        else:
            info: dict[str, object] = {}
            cfg = VideoSamplingConfig(sample_interval_seconds=0.25, max_sampled_frames=40, max_duration_seconds=30.0)
            imgs = [f.image for f in iter_sampled_video_frames(path, config=cfg, summary_out=info)]
        for img in imgs:
            face, _ = single_face(img)
            if face is not None:
                frames.append((img, face))
        result = pad.score_frames(frames[:15])
        return (result.live_score, None) if result.status == "OK" else (None, result.status)

    return embed, live_score


def main() -> None:  # pragma: no cover - CLI wrapper
    parser = argparse.ArgumentParser(description="Calibrate face-match and PAD thresholds on consented data")
    parser.add_argument("--data-dir", type=Path, default=Path("data/consented"))
    parser.add_argument("--models-dir", type=Path, default=Path("ai/models"))
    parser.add_argument("--out", type=Path, default=Path("ai/evaluation/results/consented/calibration.json"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--no-pad", action="store_true", help="Skip the liveness (PAD) stage")
    args = parser.parse_args()
    embed, live = _model_scorers(args.models_dir)
    report = calibrate(args.data_dir, embed, None if args.no_pad else live, seed=args.seed)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    summary = {k: report.get(k) for k in ("status", "participants")}
    for stage in ("face_match", "liveness_pad"):
        if isinstance(report.get(stage), dict):
            summary[stage] = report[stage].get("operating_points", report[stage].get("status"))
    print(json.dumps(summary, indent=2, default=str))


if __name__ == "__main__":
    main()
