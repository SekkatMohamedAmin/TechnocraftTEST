"""Manual-review sessions must survive the onboarding TTL until a reviewer decides (review H1).

Before the fix, the applicant's app polling a session in MANUAL_REVIEW after the 30-minute TTL
flipped it to EXPIRED and purged its media and enrollment template, so the reviewer could no
longer decide. Review retention is still bounded (`manual_review_retention_days`).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.core.config import Settings
from app.models.kyc_session import KYCSession, KYCState
from app.schemas.kyc import CreateSessionRequest
from app.schemas.staff import StaffDecisionRequest
from app.services import kyc_service, staff_service

OWNER = "usr_review_owner"
STAFF_ID = "stf_reviewer"


def _cfg() -> Settings:
    return Settings(app_env="development", manual_review_retention_days=7)


def _session_in(db, state: str, *, ttl_passed: bool = True, review_age_days: float = 0.0) -> str:
    created = kyc_service.create_session(db, CreateSessionRequest(), OWNER, cfg=_cfg())
    row = db.get(KYCSession, created.session_id)
    now = datetime.now(timezone.utc)
    row.state = state
    row.enrollment_embedding = b"\x01" * 512
    row.expires_at = now - timedelta(minutes=1) if ttl_passed else now + timedelta(minutes=30)
    row.updated_at = now - timedelta(days=review_age_days)
    db.commit()
    return row.id


def test_manual_review_survives_the_onboarding_ttl(db_session_factory) -> None:
    with db_session_factory() as db:
        sid = _session_in(db, KYCState.MANUAL_REVIEW.value)
        resp = kyc_service.get_session(db, sid, OWNER, cfg=_cfg())
        assert resp.state == KYCState.MANUAL_REVIEW.value
        assert db.get(KYCSession, sid).enrollment_embedding is not None


def test_submitted_session_is_not_flipped_to_expired(db_session_factory) -> None:
    with db_session_factory() as db:
        sid = _session_in(db, KYCState.SUBMITTED.value)
        resp = kyc_service.get_session(db, sid, OWNER, cfg=_cfg())
        assert resp.state == KYCState.SUBMITTED.value


def test_manual_review_older_than_retention_expires_and_is_purged(db_session_factory) -> None:
    with db_session_factory() as db:
        sid = _session_in(db, KYCState.MANUAL_REVIEW.value, review_age_days=8)
        resp = kyc_service.get_session(db, sid, OWNER, cfg=_cfg())
        assert resp.state == KYCState.EXPIRED.value
        assert db.get(KYCSession, sid).enrollment_embedding is None


def test_other_states_still_expire_after_ttl(db_session_factory) -> None:
    with db_session_factory() as db:
        sid = _session_in(db, KYCState.DOCUMENTS_SUBMITTED.value)
        resp = kyc_service.get_session(db, sid, OWNER, cfg=_cfg())
        assert resp.state == KYCState.EXPIRED.value


def test_reviewer_can_decide_after_the_applicant_polled_past_the_ttl(db_session_factory) -> None:
    with db_session_factory() as db:
        sid = _session_in(db, KYCState.MANUAL_REVIEW.value)
        kyc_service.get_session(db, sid, OWNER, cfg=_cfg())  # applicant's app polls
        out = staff_service.decide_kyc_session(
            db, sid, STAFF_ID, "REVIEWER", StaffDecisionRequest(decision="APPROVE", note="ID and face match."),
            cfg=_cfg(),
        )
        assert out.state == KYCState.BIOMETRIC_APPROVED.value


def test_approval_opens_a_fresh_window_for_the_dossier_step(db_session_factory) -> None:
    with db_session_factory() as db:
        sid = _session_in(db, KYCState.MANUAL_REVIEW.value)
        staff_service.decide_kyc_session(
            db, sid, STAFF_ID, "REVIEWER", StaffDecisionRequest(decision="APPROVE", note="Looks genuine."), cfg=_cfg(),
        )
        # The applicant's next call must not expire the freshly approved session.
        resp = kyc_service.get_session(db, sid, OWNER, cfg=_cfg())
        assert resp.state == KYCState.BIOMETRIC_APPROVED.value
        assert db.get(KYCSession, sid).enrollment_embedding is not None


def test_rejection_purges_the_enrollment_template(db_session_factory) -> None:
    with db_session_factory() as db:
        sid = _session_in(db, KYCState.MANUAL_REVIEW.value)
        out = staff_service.decide_kyc_session(
            db, sid, STAFF_ID, "REVIEWER", StaffDecisionRequest(decision="REJECT", note="Different person."), cfg=_cfg(),
        )
        assert out.state == KYCState.BIOMETRIC_REJECTED.value
        assert db.get(KYCSession, sid).enrollment_embedding is None


def test_retention_setting_must_be_positive() -> None:
    with pytest.raises(ValueError):
        Settings(manual_review_retention_days=0)
