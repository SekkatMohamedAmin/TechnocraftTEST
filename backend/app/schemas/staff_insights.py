"""Staff portal: dashboard, accounts, transactions and evidence (DEC-026)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel


class SeriesPoint(BaseModel):
    day: date
    value: float


class CountByKey(BaseModel):
    key: str
    count: int
    amount: Optional[str] = None


class DashboardKyc(BaseModel):
    started: int
    approved: int
    rejected: int
    manual_review_backlog: int
    in_progress: int
    expired: int
    approval_rate: Optional[float]  # approved / decided, None when nothing was decided
    started_per_day: list[SeriesPoint]
    decided_per_day: list[SeriesPoint]


class DashboardAccounts(BaseModel):
    total: int
    new_in_period: int
    locked: int
    enrolled: int
    new_per_day: list[SeriesPoint]


class DashboardTransactions(BaseModel):
    count: int
    volume: str
    average: Optional[str]
    by_type: list[CountByKey]
    rejected_attempts: int
    rejection_reasons: list[CountByKey]
    top_merchants: list[CountByKey]
    volume_per_day: list[SeriesPoint]
    count_per_day: list[SeriesPoint]


class DashboardResponse(BaseModel):
    period_days: int
    generated_at: datetime
    currency: str
    kyc: DashboardKyc
    accounts: DashboardAccounts
    transactions: Optional[DashboardTransactions] = None  # needs transactions:read
    evidence_images: Optional[int] = None  # needs evidence:read
    demo_rows: int  # rows created by the dev-only demo seed (shown as a banner)


class AccountListItem(BaseModel):
    user_id: str
    customer_number: str
    full_name: Optional[str]
    phone_masked: Optional[str]
    email: Optional[str]
    status: str
    created_at: datetime
    balance: Optional[str]
    kyc_state: Optional[str]
    enrolled: bool
    failed_biometric_logins: int
    is_demo: bool


class AccountListResponse(BaseModel):
    total: int
    items: list[AccountListItem]


class EvidenceItem(BaseModel):
    evidence_id: str
    subject_type: str
    subject_id: str
    kind: str
    index: int
    width: int
    height: int
    created_at: datetime
    expires_at: datetime


class AccountSession(BaseModel):
    session_id: str
    state: str
    document_type: Optional[str]
    created_at: datetime
    updated_at: datetime


class StaffTransactionItem(BaseModel):
    transaction_id: str
    reference: str
    type: str
    created_at: datetime
    amount: str
    currency: str
    payer_user_id: str
    payer_name: str
    payer_customer_number: Optional[str]
    payee_kind: str
    payee_id: str
    payee_name: str
    note: Optional[str]
    factors: list[str]
    liveness_status: Optional[str]
    face_match_status: Optional[str]
    risk_flags: list[str]
    is_demo: bool


class AccountDetail(BaseModel):
    account: AccountListItem
    phone_number: Optional[str]
    wallet_status: Optional[str]
    template_enrolled_at: Optional[datetime]
    sessions: list[AccountSession]
    transactions: Optional[list[StaffTransactionItem]] = None  # needs transactions:read
    evidence: Optional[list[EvidenceItem]] = None  # needs evidence:read


class StaffTransactionListResponse(BaseModel):
    total: int
    volume: str
    items: list[StaffTransactionItem]


class LedgerLine(BaseModel):
    wallet_id: str
    owner_id: str
    direction: str
    amount: str
    balance_after: str


class StepUpCheck(BaseModel):
    status: str
    method: Optional[str] = None
    score: Optional[float] = None  # only with ai_scores:read


class StaffTransactionDetail(BaseModel):
    transaction: StaffTransactionItem
    intent_id: str
    intent_created_at: Optional[datetime]
    required_factors: list[str]
    otp_verified: bool
    verification_id: str
    verification_status: Optional[str]
    verification_reason: Optional[str]
    verified_at: Optional[datetime]
    checks: dict[str, StepUpCheck]
    ledger: list[LedgerLine]
    evidence: Optional[list[EvidenceItem]] = None


class AttemptItem(BaseModel):
    intent_id: str
    type: str
    status: str  # REJECTED | CANCELLED | EXPIRED | PENDING
    failure_reason: Optional[str]
    amount: str
    currency: str
    owner_user_id: str
    owner_name: str
    counterparty_kind: str
    counterparty_name: str
    risk_flags: list[str]
    required_factors: list[str]
    created_at: datetime


class AttemptListResponse(BaseModel):
    total: int
    items: list[AttemptItem]


class EvidenceListResponse(BaseModel):
    items: list[EvidenceItem]
    retention_days: int

