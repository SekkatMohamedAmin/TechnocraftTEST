"""KYC session management API v1 endpoints with JWT auth and ownership enforcement."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.ai.verification_adapter import VerificationAdapter
from app.core.config import Settings
from app.db.session import get_db
from app.schemas.kyc import (
    CreateSessionRequest,
    KYCSessionResponse,
    SubmitCapturesRequest,
    SubmitDocumentsRequest,
    SubmitDossierRequest,
    SubmitDossierResponse,
)
from app.security.deps import get_current_user, get_settings
from app.security.users import AuthenticatedUser
from app.services import kyc_service

router = APIRouter(prefix="/kyc", tags=["kyc"])


def get_verification_adapter(request: Request) -> VerificationAdapter:
    return request.app.state.verification_adapter


@router.post("/sessions", response_model=KYCSessionResponse, status_code=status.HTTP_201_CREATED)
def create_kyc_session(
    payload: CreateSessionRequest,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
) -> KYCSessionResponse:
    return kyc_service.create_session(db, payload, owner_user_id=current_user.user_id, cfg=cfg)


@router.get("/sessions/{session_id}", response_model=KYCSessionResponse)
def get_kyc_session(
    session_id: str,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> KYCSessionResponse:
    return kyc_service.get_session(db, session_id, actor_user_id=current_user.user_id)


@router.post("/sessions/{session_id}/documents", response_model=KYCSessionResponse)
def submit_kyc_documents(
    session_id: str,
    payload: SubmitDocumentsRequest,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> KYCSessionResponse:
    return kyc_service.submit_documents(db, session_id, actor_user_id=current_user.user_id, payload=payload)


@router.post("/sessions/{session_id}/captures", response_model=KYCSessionResponse)
def submit_kyc_captures(
    session_id: str,
    payload: SubmitCapturesRequest,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> KYCSessionResponse:
    return kyc_service.submit_captures(db, session_id, actor_user_id=current_user.user_id, payload=payload)


@router.post("/sessions/{session_id}/biometric/verify", response_model=KYCSessionResponse)
def verify_kyc_biometrics(
    session_id: str,
    db: Session = Depends(get_db),
    adapter: VerificationAdapter = Depends(get_verification_adapter),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> KYCSessionResponse:
    return kyc_service.verify_biometrics(
        db, session_id, actor_user_id=current_user.user_id, adapter=adapter
    )


@router.post("/sessions/{session_id}/submit", response_model=SubmitDossierResponse)
def submit_kyc_dossier(
    session_id: str,
    payload: SubmitDossierRequest,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> SubmitDossierResponse:
    return kyc_service.submit_dossier(db, session_id, actor_user_id=current_user.user_id, payload=payload)
