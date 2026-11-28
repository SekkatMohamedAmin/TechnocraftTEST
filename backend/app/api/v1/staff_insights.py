"""Staff portal API (DEC-026): dashboard, accounts, transactions, attempts and encrypted evidence images.

Permissions (ABAC, see `ROLE_DEFAULT_PERMISSIONS`): dashboard needs `kyc:read` (money figures also need
`transactions:read`, image counts `evidence:read`); accounts need `accounts:read`; transactions and attempts
need `transactions:read`; images need `evidence:read`. Every image view is audited.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.session import get_db
from app.schemas.staff_insights import (
    AccountDetail,
    AccountListResponse,
    AttemptListResponse,
    DashboardResponse,
    EvidenceListResponse,
    StaffTransactionDetail,
    StaffTransactionListResponse,
)
from app.security.deps import AuthenticatedStaff, get_settings, require_staff_permission
from app.services import evidence_service, staff_insights_service as insights

router = APIRouter(prefix="/staff", tags=["staff-portal"])

Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0, le=100_000)]


@router.get("/dashboard", response_model=DashboardResponse)
def get_dashboard(
    days: Annotated[int, Query(ge=1, le=90)] = 14,
    db: Session = Depends(get_db),
    staff: AuthenticatedStaff = Depends(require_staff_permission("kyc:read")),
    cfg: Settings = Depends(get_settings),
) -> DashboardResponse:
    return insights.dashboard(db, days=days, include_transactions=staff.has_permission("transactions:read"),
                              include_evidence=staff.has_permission("evidence:read"), cfg=cfg)


@router.get("/accounts", response_model=AccountListResponse)
def get_accounts(
    q: Annotated[Optional[str], Query(max_length=100)] = None,
    status: Annotated[Optional[str], Query(max_length=32)] = None,
    limit: Limit = 50,
    offset: Offset = 0,
    db: Session = Depends(get_db),
    _: AuthenticatedStaff = Depends(require_staff_permission("accounts:read")),
) -> AccountListResponse:
    return insights.list_accounts(db, q=q, status=status, limit=limit, offset=offset)


@router.get("/accounts/{user_id}", response_model=AccountDetail)
def get_account(
    user_id: str,
    db: Session = Depends(get_db),
    staff: AuthenticatedStaff = Depends(require_staff_permission("accounts:read")),
    cfg: Settings = Depends(get_settings),
) -> AccountDetail:
    if staff.has_permission("evidence:read"):
        evidence_service.sweep_expired_evidence(db, cfg)
    return insights.account_detail(db, user_id, include_transactions=staff.has_permission("transactions:read"),
                                   include_evidence=staff.has_permission("evidence:read"))


@router.get("/transactions", response_model=StaffTransactionListResponse)
def get_transactions(
    q: Annotated[Optional[str], Query(max_length=100)] = None,
    type: Annotated[Optional[Literal["QR_PAYMENT", "TRANSFER"]], Query()] = None,
    min_amount: Annotated[Optional[Decimal], Query(ge=0)] = None,
    max_amount: Annotated[Optional[Decimal], Query(ge=0)] = None,
    since: Optional[datetime] = None,
    limit: Limit = 50,
    offset: Offset = 0,
    db: Session = Depends(get_db),
    _: AuthenticatedStaff = Depends(require_staff_permission("transactions:read")),
) -> StaffTransactionListResponse:
    return insights.list_transactions(db, q=q, type_=type, min_amount=min_amount, max_amount=max_amount,
                                      since=since, limit=limit, offset=offset)


@router.get("/transactions/attempts", response_model=AttemptListResponse)
def get_attempts(
    status: Annotated[Optional[Literal["REJECTED", "CANCELLED", "EXPIRED", "PENDING"]], Query()] = None,
    limit: Limit = 50,
    offset: Offset = 0,
    db: Session = Depends(get_db),
    _: AuthenticatedStaff = Depends(require_staff_permission("transactions:read")),
) -> AttemptListResponse:
    return insights.list_attempts(db, status=status, limit=limit, offset=offset)


@router.get("/transactions/{transaction_id}", response_model=StaffTransactionDetail)
def get_transaction(
    transaction_id: str,
    db: Session = Depends(get_db),
    staff: AuthenticatedStaff = Depends(require_staff_permission("transactions:read")),
) -> StaffTransactionDetail:
    return insights.transaction_detail(db, transaction_id, include_scores=staff.has_permission("ai_scores:read"),
                                       include_evidence=staff.has_permission("evidence:read"))


@router.get("/evidence", response_model=EvidenceListResponse)
def get_evidence_list(
    subject_id: Annotated[str, Query(min_length=3, max_length=64)],
    db: Session = Depends(get_db),
    _: AuthenticatedStaff = Depends(require_staff_permission("evidence:read")),
    cfg: Settings = Depends(get_settings),
) -> EvidenceListResponse:
    """Images kept for one KYC session (`kyc_sess_…`) or payment step-up (`pver_…`)."""
    evidence_service.sweep_expired_evidence(db, cfg)
    return EvidenceListResponse(items=insights._evidence_items(evidence_service.list_evidence(db, [subject_id])),
                                retention_days=cfg.evidence_retention_days)


@router.get("/evidence/{evidence_id}", response_class=Response,
            responses={200: {"content": {"image/jpeg": {}}, "description": "Decrypted JPEG"}})
def get_evidence_image(
    evidence_id: str,
    db: Session = Depends(get_db),
    staff: AuthenticatedStaff = Depends(require_staff_permission("evidence:read")),
    cfg: Settings = Depends(get_settings),
) -> Response:
    data, content_type = evidence_service.read_evidence(db, evidence_id, staff.staff_id, cfg)
    return Response(content=data, media_type=content_type, headers={
        "Cache-Control": "no-store, private", "X-Content-Type-Options": "nosniff",
        "Content-Disposition": "inline", "Referrer-Policy": "no-referrer",
    })
