"""Staged biometric pipeline (spec section 7) with real YuNet / SFace / MiniFASNet.

The head-turn evaluator is replaced by a stub that returns real fixture frames, because no real
head-turn recording exists yet (KI-12). Every other stage runs the real models.
"""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
import pytest

import ai.pipeline.biometric_pipeline as bp
from ai.detection.face_detector import DetectedFace, DetectionResult
from ai.liveness.active_challenge import ActiveChallengeResult, CenterFrame
from ai.pipeline.decision_engine import DecisionPolicy

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "ai" / "models"
FIXTURES = ROOT / "data" / "synthetic"
HAVE_ALL = all((MODELS / f).is_file() for f in (
    "face_detection_yunet_2023mar.onnx", "face_recognition_sface_2021dec.onnx", "MiniFASNetV2.onnx", "MiniFASNetV1SE.onnx"))
pytestmark = pytest.mark.skipif(not HAVE_ALL, reason="model weights not downloaded (gitignored)")


@pytest.fixture(scope="module")
def models() -> bp.BiometricModels:
    return bp.BiometricModels.load(MODELS)


def _img(name: str) -> np.ndarray:
    img = cv2.imread(str(FIXTURES / name))
    assert img is not None
    return img


def _stub_challenge(monkeypatch, models, status: str, selfie: str | None, reasons=None) -> None:
    def fake(video_path, expected, detector, recognizer, quality, config=None):
        centers = []
        if status == "PASS" and selfie:
            img = _img(selfie)
            face = detector.detect(img, target_size=(640, 640)).selected_face
            emb = recognizer.extract_embedding(img, face.raw_row).embedding
            centers = [CenterFrame(img, face, emb, "ACCEPTABLE")]
        return ActiveChallengeResult(
            status=status, reason_codes=reasons or (["ACTIVE_CHALLENGE_COMPLETED"] if status == "PASS" else ["X"]),
            expected_sequence=list(expected), observed_sequence=["CENTER", *expected], sampled_frames=40,
            usable_frames=40, min_identity_consistency=0.9, reference_frame=centers[0].image if centers else None,
            latency_ms=1.0, center_frames=centers)
    monkeypatch.setattr(bp, "evaluate_active_challenge", fake)


STEPS = ["LEFT", "CENTER", "RIGHT", "CENTER", "LEFT"]
STAGE_ORDER_LIVE = ["active_challenge", "face_detection", "image_quality", "face_crop", "face_alignment",
                    "liveness", "face_embedding"]


def test_id_branch_runs_spec_stages_in_order(models) -> None:
    branch = bp.process_id_image(_img("person_a_1.jpg"), models)
    assert [s.stage for s in branch.stages] == ["face_detection", "image_quality", "face_crop", "face_alignment",
                                                "face_embedding"]
    assert branch.blocking_reason is None and branch.embedding.shape == (128,)
    assert branch.aligned.shape[:2] == (112, 112)
    assert np.linalg.norm(branch.embedding) == pytest.approx(1.0, abs=1e-5)


def test_genuine_pair_passes_with_scores(monkeypatch, models) -> None:
    _stub_challenge(monkeypatch, models, "PASS", "person_a_2.jpg")
    res = bp.run_kyc_pipeline(_img("person_a_1.jpg"), "unused.mp4", STEPS, models)
    d = res.decision
    assert d.decision == "PASS" and d.reason == "MATCH", res.to_dict()
    assert d.face_similarity > 0.363 and d.liveness_score > 0.5 and d.quality_score >= 0.5
    live_stages = [s.stage for s in res.stages if s.branch == "live"]
    assert live_stages == STAGE_ORDER_LIVE
    assert res.stages[-1].stage == "decision_engine"
    assert res.live_embedding.shape == (128,)


def test_impostor_fails_face_mismatch(monkeypatch, models) -> None:
    _stub_challenge(monkeypatch, models, "PASS", "person_b_1.jpg")
    res = bp.run_kyc_pipeline(_img("person_a_1.jpg"), "unused.mp4", STEPS, models)
    assert (res.decision.decision, res.decision.reason) == ("FAIL", "FACE_MISMATCH")


def test_failed_challenge_is_liveness_fail(monkeypatch, models) -> None:
    _stub_challenge(monkeypatch, models, "FAIL", None, ["CHALLENGE_INCOMPLETE"])
    res = bp.run_kyc_pipeline(_img("person_a_1.jpg"), "unused.mp4", STEPS, models)
    assert res.decision.decision == "FAIL"
    assert res.decision.reason == "LIVENESS_FAIL:CHALLENGE_CHALLENGE_INCOMPLETE"
    assert res.live_embedding is None


def test_low_passive_score_is_liveness_fail(monkeypatch, models) -> None:
    _stub_challenge(monkeypatch, models, "PASS", "person_a_2.jpg")
    from ai.liveness.passive_pad import PadResult

    monkeypatch.setattr(models.pad, "score_frames",
                        lambda frames: PadResult("OK", 0.1, [0.1], "stub-low-score", 0.0))
    res = bp.run_kyc_pipeline(_img("person_a_1.jpg"), "unused.mp4", STEPS, models)
    assert (res.decision.decision, res.decision.reason) == ("FAIL", "LIVENESS_FAIL")


def test_insufficient_video_and_no_face_id_are_retry(monkeypatch, models) -> None:
    _stub_challenge(monkeypatch, models, "INSUFFICIENT_EVIDENCE", None, ["VIDEO_TOO_SHORT"])
    res = bp.run_kyc_pipeline(_img("person_a_1.jpg"), "unused.mp4", STEPS, models)
    assert (res.decision.decision, res.decision.reason) == ("RETRY", "LIVE_VIDEO_TOO_SHORT")

    _stub_challenge(monkeypatch, models, "PASS", "person_a_2.jpg")
    blank = np.full((600, 900, 3), 200, np.uint8)
    res = bp.run_kyc_pipeline(blank, "unused.mp4", STEPS, models)
    assert (res.decision.decision, res.decision.reason) == ("RETRY", "ID_NO_FACE")


def test_missing_pad_model_fails_closed(monkeypatch, models) -> None:
    _stub_challenge(monkeypatch, models, "PASS", "person_a_2.jpg")
    no_pad = bp.BiometricModels(models.detector, models.recognizer, models.selfie_quality, models.document_quality, None)
    res = bp.run_kyc_pipeline(_img("person_a_1.jpg"), "unused.mp4", STEPS, no_pad)
    assert (res.decision.decision, res.decision.reason) == ("RETRY", "PAD_UNAVAILABLE")


def test_step_up_against_template(monkeypatch, models) -> None:
    template = bp.process_id_image(_img("person_a_2.jpg"), models).embedding
    _stub_challenge(monkeypatch, models, "PASS", "person_a_1.jpg")
    assert bp.run_step_up_pipeline(template, "unused.mp4", STEPS, models).decision.decision == "PASS"
    _stub_challenge(monkeypatch, models, "PASS", "person_b_1.jpg")
    res = bp.run_step_up_pipeline(template, "unused.mp4", STEPS, models)
    assert (res.decision.decision, res.decision.reason) == ("FAIL", "FACE_MISMATCH")


def test_serialised_result_has_no_images_or_embeddings(monkeypatch, models) -> None:
    _stub_challenge(monkeypatch, models, "PASS", "person_a_2.jpg")
    out = bp.run_kyc_pipeline(_img("person_a_1.jpg"), "unused.mp4", STEPS, models).to_dict()
    text = json.dumps(out)  # must be JSON-serialisable
    assert "embedding\":" not in text.replace("face_embedding", "")
    assert len(text) < 20_000


def test_strict_policy_threshold_is_applied(monkeypatch, models) -> None:
    _stub_challenge(monkeypatch, models, "PASS", "person_a_2.jpg")
    res = bp.run_kyc_pipeline(_img("person_a_1.jpg"), "unused.mp4", STEPS, models,
                              DecisionPolicy(match_threshold=0.99))
    assert res.decision.reason == "FACE_MISMATCH"


def _face_region(models, name: str, margin: float = 0.6) -> np.ndarray:
    img = _img(name)
    f = models.detector.detect(img, target_size=(640, 640)).selected_face
    x, y, w, h = (int(v) for v in f.bbox)
    mx, my = int(w * margin), int(h * margin)
    return img[max(0, y - my): y + h + my, max(0, x - mx): x + w + mx].copy()


def _card(models, main: str, ghost: str | None) -> np.ndarray:
    """Synthetic 'ID card' photo: a main portrait plus an optional small secondary face (~29% area)."""
    canvas = np.full((900, 1400, 3), 235, np.uint8)
    canvas[300:780, 80:440] = cv2.resize(_img(main), (360, 480))
    if ghost:
        canvas[560:710, 1150:1270] = cv2.resize(_face_region(models, ghost), (120, 150))
    return canvas


def test_ghost_portrait_accepted_only_when_same_person(models) -> None:
    det = models.detector
    same = _card(models, "person_a_1.jpg", "person_a_2.jpg")
    face, note = bp.select_document_face(det.detect(same, target_size=(640, 640)), same, models.recognizer)
    assert note == "GHOST_IMAGE_SAME_PERSON" and face is not None

    # H1 regression: a victim's small portrait next to an attacker's big face must be rejected.
    other = _card(models, "person_a_1.jpg", "person_b_1.jpg")
    face, note = bp.select_document_face(det.detect(other, target_size=(640, 640)), other, models.recognizer)
    assert face is None and note == "AMBIGUOUS_MULTIPLE_FACES"


def test_two_similar_sized_faces_are_ambiguous_without_identity_check() -> None:
    def face(w: float) -> DetectedFace:
        return DetectedFace((0.0, 0.0, w, w), 0.95, np.zeros((5, 2), np.float32), np.zeros(15, np.float32))

    detection = DetectionResult("MULTIPLE_FACES", 2, [face(200), face(150)], None, (640, 640), "aspect_dynamic", 1.0)
    assert bp.select_document_face(detection) == (None, "AMBIGUOUS_MULTIPLE_FACES")


def test_close_up_face_is_not_accepted_as_an_id_document(monkeypatch, models) -> None:
    close_up = _face_region(models, "person_a_1.jpg", margin=0.6)  # face ~24% of the image
    _stub_challenge(monkeypatch, models, "PASS", "person_a_2.jpg")
    res = bp.run_kyc_pipeline(close_up, "unused.mp4", STEPS, models)
    assert (res.decision.decision, res.decision.reason) == ("RETRY", "ID_FACE_TOO_LARGE_FOR_DOCUMENT")


def test_failed_passive_liveness_skips_matching(monkeypatch, models) -> None:
    """H2 regression: a frame judged not live is never compared (no match oracle)."""
    from ai.liveness.passive_pad import PadResult

    _stub_challenge(monkeypatch, models, "PASS", "person_a_2.jpg")
    monkeypatch.setattr(models.pad, "score_frames", lambda frames: PadResult("OK", 0.1, [0.1], "stub", 0.0))
    res = bp.run_kyc_pipeline(_img("person_a_1.jpg"), "unused.mp4", STEPS, models)
    assert res.decision.reason == "LIVENESS_FAIL"
    assert res.decision.face_similarity is None and res.live_embedding is None
    skipped = [s for s in res.stages if s.stage == "face_embedding" and s.branch == "live"]
    assert skipped and skipped[0].detail == "LIVENESS_BELOW_THRESHOLD"


def test_alignment_consumes_the_crop(models) -> None:
    img = _img("person_a_1.jpg")
    face = models.detector.detect(img, target_size=(640, 640)).selected_face
    crop, offset = bp.crop_face(img, face.bbox)
    from_crop = models.recognizer.embed_aligned(models.recognizer.align(crop, bp.shift_face_row(face.raw_row, offset)))
    from_full = models.recognizer.extract_embedding(img, face.raw_row)
    assert float(np.dot(from_crop.embedding, from_full.embedding)) > 0.99


def test_quality_score_mapping() -> None:
    from ai.quality.quality_assessor import QualityMetric, QualityResult

    def q(decision, *statuses):
        return QualityResult(decision, {f"m{i}": QualityMetric(f"m{i}", 1.0, s, True, "") for i, s in enumerate(statuses)}, [], 0.0)

    assert bp.quality_score(q("ACCEPTABLE", "PASS", "PASS")) == 1.0
    assert bp.quality_score(q("REVIEW", "PASS", "WARNING")) == 0.6
    assert bp.quality_score(q("RETAKE_REQUIRED", "PASS", "FAIL")) == 0.0
