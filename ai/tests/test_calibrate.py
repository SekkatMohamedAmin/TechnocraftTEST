"""Calibration protocol tests: consent gate, disjoint split, threshold math, intervals (no biometric data)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import numpy as np
import pytest

from ai.evaluation.calibrate import (
    ManifestError,
    ScoredPair,
    bootstrap_interval,
    calibrate,
    load_participants,
    threshold_at_target_rate,
    weighted_rates,
)


# ------------------------------------------------------------------------------------------ fixtures


def _consent(scopes=("face_images", "videos", "attacks"), signed=True, withdrawn=False) -> dict:
    return {"signed": signed, "form_version": "1.0", "date": "2026-12-01", "withdrawn": withdrawn, "scopes": list(scopes)}


def _make_dataset(root: Path, n: int = 12, extra_entries: Optional[list[dict]] = None, stray_folder: bool = False) -> Path:
    """Placeholder files only; the injected scorers derive scores from the file path."""
    entries = []
    for i in range(1, n + 1):
        pid = f"P{i:03d}"
        for sub, names in {
            "reference": ["ref_1.jpg"],
            "selfie": [f"selfie_{k}.jpg" for k in range(1, 5)],
            "live_video": ["live_1.mp4", "live_2.mp4"],
            "attack": ["print_1.mp4", "replay_1.mp4"],
        }.items():
            d = root / pid / sub
            d.mkdir(parents=True, exist_ok=True)
            for name in names:
                (d / name).write_bytes(b"x")
        entries.append({"id": pid, "consent": _consent(),
                        "attributes": {"hijab": "yes" if i % 2 else "no"}})
    entries += extra_entries or []
    if stray_folder:
        (root / "STRAY").mkdir()
        (root / "STRAY" / "selfie").mkdir()
    (root / "manifest.json").write_text(json.dumps({"protocol_version": "1.0", "participants": entries}), encoding="utf-8")
    return root


def _fake_embed(path: Path):
    """Same-participant images are close; different participants are far apart."""
    pid = path.parent.parent.name
    rng = np.random.default_rng(int(pid[1:]))
    base = rng.normal(size=128)
    noise = np.random.default_rng(abs(hash(path.name)) % (2**32)).normal(scale=0.35, size=128)
    v = base + noise
    return v / np.linalg.norm(v), None


def _fake_live(path: Path):
    name = path.name
    if name.startswith("live"):
        return 0.9 - 0.003 * int(path.parent.parent.name[1:]), None  # stays above 0.7 for <= 64 participants
    if name.startswith("print"):
        return 0.2, None
    return 0.4, None  # replay


# ------------------------------------------------------------------------------------------ consent gate


def test_only_signed_non_withdrawn_listed_participants_are_read(tmp_path: Path) -> None:
    root = _make_dataset(tmp_path, n=4, stray_folder=True, extra_entries=[
        {"id": "P900", "consent": _consent(signed=False)},
        {"id": "P901", "consent": _consent(withdrawn=True)},
    ])
    for pid in ("P900", "P901"):
        (root / pid).mkdir()
    included, excluded = load_participants(root)
    assert [p.pid for p in included] == ["P001", "P002", "P003", "P004"]
    reasons = {e["id"]: e["reason"] for e in excluded}
    assert reasons == {"P900": "CONSENT_NOT_SIGNED", "P901": "CONSENT_WITHDRAWN", "STRAY": "NOT_IN_MANIFEST"}


def test_scopes_limit_what_is_read(tmp_path: Path) -> None:
    root = _make_dataset(tmp_path, n=6)
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    manifest["participants"][0]["consent"]["scopes"] = ["face_images"]  # no videos, no attacks
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    read: list[str] = []

    def live(path: Path):
        read.append(f"{path.parent.parent.name}/{path.name}")
        return _fake_live(path)

    calibrate(root, _fake_embed, live, bootstrap_iterations=20)
    assert not any(r.startswith("P001/") for r in read)


@pytest.mark.parametrize("manifest", [
    None,
    {"protocol_version": "9.9", "participants": []},
    {"protocol_version": "1.0", "participants": [{"id": "Ali Benali", "consent": _consent()}]},
    {"protocol_version": "1.0", "participants": [{"id": "P001", "consent": _consent()}, {"id": "P001", "consent": _consent()}]},
])
def test_bad_manifests_are_refused(tmp_path: Path, manifest) -> None:
    if manifest is not None:
        (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ManifestError):
        load_participants(tmp_path)


# ------------------------------------------------------------------------------------------ threshold math


def test_threshold_meets_target_rate_exactly() -> None:
    negatives = [i / 1000.0 for i in range(1000)]  # 0.000 .. 0.999
    point = threshold_at_target_rate(negatives, 0.01)
    assert point["status"] == "OK"
    assert point["achieved_rate"] <= 0.01
    assert np.mean(np.asarray(negatives) >= point["threshold"]) == pytest.approx(0.01)
    # Lowest such threshold: one step lower would exceed the target.
    assert np.mean(np.asarray(negatives) >= 0.989) > 0.01


def test_rule_of_three_refuses_unsupported_targets() -> None:
    point = threshold_at_target_rate([0.1] * 500, 0.001)
    assert point["status"] == "INSUFFICIENT_NEGATIVES"
    assert point["threshold"] is None
    assert point["negatives_needed"] == 3000


def test_weighted_rates_and_bootstrap_interval() -> None:
    pairs = [ScoredPair(("A",), 0.8, True), ScoredPair(("B",), 0.3, True),
             ScoredPair(("A", "B"), 0.6, False), ScoredPair(("B", "A"), 0.1, False)]
    rates = weighted_rates(pairs, 0.5)
    assert rates == {"false_accept_rate": 0.5, "false_reject_rate": 0.5}
    ci = bootstrap_interval(pairs, 0.5, ["A", "B"], iterations=200)
    lo, hi = ci["false_reject_rate"]
    assert 0.0 <= lo <= 0.5 <= hi <= 1.0


# ------------------------------------------------------------------------------------------ end to end


def test_calibration_split_is_participant_disjoint_and_reports_operating_points(tmp_path: Path) -> None:
    root = _make_dataset(tmp_path, n=20)
    report = calibrate(root, _fake_embed, _fake_live, bootstrap_iterations=50)
    assert report["status"] == "OK"
    cal, test = set(report["participants"]["calibration"]), set(report["participants"]["test"])
    assert cal and test and not (cal & test) and len(cal | test) == 20

    face = report["face_match"]
    assert face["status"] == "OK"
    # 10 calibration participants -> 10 refs x 9 others x 4 selfies = 360 impostors:
    # 1 % needs >= 300 (rule of three) and is testable; 0.1 % needs 3 000 and is not.
    statuses = {p["target"]: p["status"] for p in face["operating_points"]}
    assert statuses == {0.01: "OK", 0.001: "INSUFFICIENT_NEGATIVES"}
    ok = face["operating_points"][0]
    assert ok["test"]["false_accept_rate"] is not None and ok["test_ci95"]["false_reject_rate"] is not None
    hijab = face["subgroups_at_strictest_ok_target"]["groups"]["hijab"]
    assert set(hijab) == {"yes", "no"} and all(g["indicative_only"] for g in hijab.values())

    pad = report["liveness_pad"]
    assert pad["status"] == "OK"
    assert pad["calibration"]["negatives"] == 20  # 10 participants x (print + replay)
    # 20 attacks < ceil(3 / 0.05) = 60: no APCER target can be demonstrated on this little data.
    assert all(p["status"] == "INSUFFICIENT_NEGATIVES" for p in pad["operating_points"])


def test_pad_targets_become_testable_with_enough_attacks(tmp_path: Path) -> None:
    root = _make_dataset(tmp_path, n=64)
    report = calibrate(root, _fake_embed, _fake_live, target_fars=(0.01,), bootstrap_iterations=20)
    point = report["liveness_pad"]["operating_points"][0]  # APCER 5 %, 64 calibration attacks
    assert point["status"] == "OK"
    assert point["test_by_attack"] == {"print": 0.0, "replay": 0.0}
    assert point["test"]["false_reject_rate"] == 0.0


def test_failures_to_acquire_are_counted_not_dropped(tmp_path: Path) -> None:
    root = _make_dataset(tmp_path, n=6)

    def flaky(path: Path):
        if path.name == "selfie_1.jpg":
            return None, "NO_FACE"
        return _fake_embed(path)

    report = calibrate(root, flaky, None, bootstrap_iterations=10)
    assert report["acquisition"]["failed_to_acquire"] == 6
    assert {f["reason"] for f in report["acquisition"]["failures"]} == {"NO_FACE"}
    assert report["liveness_pad"] == {"status": "SKIPPED"}


def test_too_few_participants_is_reported_not_calibrated(tmp_path: Path) -> None:
    report = calibrate(_make_dataset(tmp_path, n=3), _fake_embed, None)
    assert report["status"] == "INSUFFICIENT_PARTICIPANTS"
