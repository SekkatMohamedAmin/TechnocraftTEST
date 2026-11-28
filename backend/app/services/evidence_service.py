"""Capture, serve and expire encrypted staff-visible biometric evidence (DEC-026).

Capture runs just before raw media is deleted. It never decides anything and never blocks a verification:
a capture failure is logged and audited (`EVIDENCE_CAPTURE_FAILED`), and the raw media is deleted anyway.
Images are re-encoded to JPEG (EXIF and other metadata dropped) and downscaled before encryption.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import cv2
import numpy as np
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, settings as default_settings
from app.core.errors import BackendError
from app.models.evidence import BiometricEvidence
from app.services.audit_service import record_audit_event

log = logging.getLogger(__name__)

DOCUMENT_MAX_SIDE = 1600
FRAME_MAX_SIDE = 720
LIVE_FRAMES = 3
EVIDENCE_DIR = "evidence"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _fernet(cfg: Settings) -> Fernet:
    return Fernet(cfg.resolve_evidence_key())


def _encode(image: np.ndarray, max_side: int) -> Optional[tuple[bytes, int, int]]:
    if image is None or image.ndim != 3 or image.size == 0:
        return None
    h, w = image.shape[:2]
    scale = min(1.0, max_side / float(max(h, w)))
    if scale < 1.0:
        image = cv2.resize(image, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
    if not ok:
        return None
    return buf.tobytes(), int(image.shape[1]), int(image.shape[0])


def _store(
    db: Session, cfg: Settings, *, subject_type: str, subject_id: str, kind: str, index: int, image: np.ndarray,
    max_side: int,
) -> Optional[BiometricEvidence]:
    encoded = _encode(image, max_side)
    if encoded is None:
        return None
    data, width, height = encoded
    evidence_id = f"evd_{uuid.uuid4().hex}"
    key = f"{EVIDENCE_DIR}/{evidence_id}.bin"
    path = Path(cfg.biometric_storage_dir) / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(_fernet(cfg).encrypt(data))
    now = _utcnow()
    row = BiometricEvidence(
        id=evidence_id, subject_type=subject_type, subject_id=subject_id, kind=kind, index=index, storage_key=key,
        content_type="image/jpeg", width=width, height=height, created_at=now,
        expires_at=now + timedelta(days=cfg.evidence_retention_days),
    )
    db.add(row)
    return row


def _already_captured(db: Session, subject_id: str, kind: str) -> bool:
    return db.scalar(
        select(BiometricEvidence.id).where(BiometricEvidence.subject_id == subject_id, BiometricEvidence.kind == kind).limit(1)
    ) is not None


def _failed(db: Session, subject_id: str, what: str, exc: BaseException) -> None:
    log.warning("evidence capture failed for %s (%s): %s", subject_id, what, exc)
    record_audit_event(db, None, "EVIDENCE_CAPTURE_FAILED", resource_type="evidence", resource_id=subject_id,
                       details={"what": what, "error": type(exc).__name__})


def capture_document_images(db: Session, session_id: str, side_paths: dict[str, Path], cfg: Settings = default_settings) -> int:
    """Keep ID recto/verso before the uploads are deleted. Returns the number of images stored."""
    stored = 0
    for side, path in sorted(side_paths.items()):
        kind = "ID_FRONT" if side == "front" else "ID_BACK"
        try:
            if _already_captured(db, session_id, kind):
                continue
            image = cv2.imread(str(path), cv2.IMREAD_COLOR)
            if _store(db, cfg, subject_type="kyc_session", subject_id=session_id, kind=kind, index=0, image=image,
                      max_side=DOCUMENT_MAX_SIDE) is not None:
                stored += 1
        except Exception as exc:  # noqa: BLE001 - capture must never block the KYC flow; failure is audited
            _failed(db, session_id, kind, exc)
    return stored


def _video_frames(path: Path, count: int) -> list[np.ndarray]:
    """`count` frames spread over the video, decoded with the bounded AI decoder (size/time caps)."""
    from ai.liveness.video_decoder import VideoSamplingConfig, iter_sampled_video_frames

    cfg = VideoSamplingConfig(sample_interval_seconds=0.5, max_sampled_frames=60, min_duration_seconds=0.0)
    frames = [f.image for f in iter_sampled_video_frames(path, config=cfg)]
    if len(frames) <= count:
        return frames
    picks = np.linspace(0, len(frames) - 1, count).round().astype(int)
    return [frames[i] for i in sorted(set(picks.tolist()))]


def capture_video_frames(
    db: Session, *, subject_type: str, subject_id: str, kind: str, video_path: Path, count: int,
    cfg: Settings = default_settings,
) -> int:
    """Keep a few frames from a liveness / step-up video before it is deleted."""
    try:
        if _already_captured(db, subject_id, kind):
            return 0
        stored = 0
        for i, frame in enumerate(_video_frames(Path(video_path), count)):
            if _store(db, cfg, subject_type=subject_type, subject_id=subject_id, kind=kind, index=i, image=frame,
                      max_side=FRAME_MAX_SIDE) is not None:
                stored += 1
        return stored
    except Exception as exc:  # noqa: BLE001 - capture must never block verification; failure is audited
        _failed(db, subject_id, kind, exc)
        return 0


def list_evidence(db: Session, subject_ids: list[str]) -> list[BiometricEvidence]:
    if not subject_ids:
        return []
    now = _utcnow()
    return list(db.scalars(
        select(BiometricEvidence)
        .where(BiometricEvidence.subject_id.in_(subject_ids), BiometricEvidence.expires_at > now)
        .order_by(BiometricEvidence.created_at, BiometricEvidence.kind, BiometricEvidence.index)
    ))


def read_evidence(db: Session, evidence_id: str, staff_id: str, cfg: Settings = default_settings) -> tuple[bytes, str]:
    """Decrypt one image for an authorised staff member; every view is audited."""
    row = db.get(BiometricEvidence, evidence_id)
    if row is None:
        raise BackendError("EVIDENCE_NOT_FOUND", "Evidence not found or expired.", 404)
    expires = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
    if expires <= _utcnow():
        raise BackendError("EVIDENCE_NOT_FOUND", "Evidence not found or expired.", 404)
    path = Path(cfg.biometric_storage_dir) / row.storage_key
    try:
        data = _fernet(cfg).decrypt(path.read_bytes())
    except FileNotFoundError as exc:
        raise BackendError("EVIDENCE_NOT_FOUND", "Evidence file is missing.", 404) from exc
    except InvalidToken as exc:
        raise BackendError("EVIDENCE_UNREADABLE", "Evidence cannot be decrypted with the configured key.", 500) from exc
    record_audit_event(db, None, "EVIDENCE_VIEWED", actor_user_id=staff_id, resource_type=row.subject_type,
                       resource_id=row.subject_id, details={"evidence_id": row.id, "kind": row.kind})
    db.commit()
    return data, row.content_type


def sweep_expired_evidence(db: Session, cfg: Settings = default_settings) -> int:
    """Delete expired evidence files and rows. Safe to call often (cheap indexed query)."""
    now = _utcnow()
    rows = list(db.scalars(select(BiometricEvidence).where(BiometricEvidence.expires_at <= now)))
    for row in rows:
        try:
            (Path(cfg.biometric_storage_dir) / row.storage_key).unlink(missing_ok=True)
        except OSError as exc:
            log.warning("could not delete evidence file %s: %s", row.storage_key, exc)
            continue
        db.delete(row)
    if rows:
        record_audit_event(db, None, "EVIDENCE_SWEPT", resource_type="evidence", details={"count": len(rows)})
        db.commit()
    return len(rows)
