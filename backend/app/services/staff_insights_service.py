"""Read models for the staff portal: dashboard, accounts, transactions, attempts (DEC-026).

Everything is computed from real database rows. Rows created by the dev-only demo seed are flagged
(`is_demo`) so the portal can label them; nothing here fabricates numbers or AI scores.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Iterable, Optional

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings, settings as default_settings
from app.core.errors import BackendError
from app.models.biometric_template import BiometricTemplate
from app.models.evidence import BiometricEvidence
from app.models.kyc_session import KYCSession, KYCState
from app.models.payment_verification import PaymentVerification
from app.models.transaction import LedgerEntry, Merchant, Transaction, TransactionIntent
from app.models.user import User
from app.models.wallet import Wallet
from app.schemas.staff_insights import (
    AccountDetail,
    AccountListItem,
    AccountListResponse,
    AccountSession,
    AttemptItem,
    AttemptListResponse,
    CountByKey,
    DashboardAccounts,
    DashboardKyc,
    DashboardResponse,
    DashboardTransactions,
    EvidenceItem,
    LedgerLine,
    SeriesPoint,
    StaffTransactionDetail,
    StaffTransactionItem,
    StaffTransactionListResponse,
    StepUpCheck,
)
from app.services.evidence_service import list_evidence
from app.services.transaction_service import mask_phone, reference_code

DEMO_APPLICANT_REF = "DEMO_SEED"
DEMO_CUSTOMER_PREFIX = "BEA-DEMO"
DEMO_MERCHANT_PREFIX = "mrc_demo_"
_CENT = Decimal("0.01")
_DECIDED = {KYCState.BIOMETRIC_APPROVED.value, KYCState.SUBMITTED.value, KYCState.BIOMETRIC_REJECTED.value}
_APPROVED = {KYCState.BIOMETRIC_APPROVED.value, KYCState.SUBMITTED.value}
_IN_PROGRESS = {KYCState.CREATED.value, KYCState.DOCUMENTS_SUBMITTED.value, KYCState.BIOMETRIC_PENDING.value,
                KYCState.VERIFYING.value}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _money(v) -> str:
    return f"{Decimal(str(v)).quantize(_CENT):.2f}"


def _series(days: list[date], values: dict[date, float]) -> list[SeriesPoint]:
    return [SeriesPoint(day=d, value=round(values.get(d, 0.0), 2)) for d in days]


def _is_demo_user(u: User) -> bool:
    return u.customer_number.startswith(DEMO_CUSTOMER_PREFIX)


def _is_demo_txn(t: Transaction) -> bool:
    return bool((t.security or {}).get("seeded"))


# ----------------------------------------------------------------------------------------- dashboard


def dashboard(db: Session, *, days: int, include_transactions: bool, include_evidence: bool,
              cfg: Settings = default_settings) -> DashboardResponse:
    now = _utcnow()
    start = (now - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    day_list = [(start + timedelta(days=i)).date() for i in range(days)]

    sessions = db.scalars(select(KYCSession).where(KYCSession.created_at >= start)).all()
    started_per_day: dict[date, float] = defaultdict(float)
    decided_per_day: dict[date, float] = defaultdict(float)
    for s in sessions:
        started_per_day[_utc(s.created_at).date()] += 1  # type: ignore[union-attr]
        if s.state in _DECIDED:
            decided_per_day[_utc(s.updated_at).date()] += 1  # type: ignore[union-attr]
    states = Counter(s.state for s in sessions)
    approved = sum(states[x] for x in _APPROVED)
    rejected = states[KYCState.BIOMETRIC_REJECTED.value]
    backlog = int(db.scalar(select(func.count(KYCSession.id)).where(KYCSession.state == KYCState.MANUAL_REVIEW.value)) or 0)
    kyc = DashboardKyc(
        started=len(sessions), approved=approved, rejected=rejected, manual_review_backlog=backlog,
        in_progress=sum(states[x] for x in _IN_PROGRESS), expired=states[KYCState.EXPIRED.value],
        approval_rate=round(approved / (approved + rejected), 4) if approved + rejected else None,
        started_per_day=_series(day_list, started_per_day), decided_per_day=_series(day_list, decided_per_day),
    )

    users = db.scalars(select(User)).all()
    new_per_day: dict[date, float] = defaultdict(float)
    for u in users:
        created = _utc(u.created_at)
        if created is not None and created >= start:
            new_per_day[created.date()] += 1
    enrolled = int(db.scalar(select(func.count(func.distinct(BiometricTemplate.owner_user_id)))
                             .where(BiometricTemplate.active.is_(True))) or 0)
    accounts = DashboardAccounts(
        total=len(users), new_in_period=int(sum(new_per_day.values())),
        locked=sum(1 for u in users if u.status != "ACTIVE"), enrolled=enrolled,
        new_per_day=_series(day_list, new_per_day),
    )

    txn_block = None
    demo_txns = 0
    if include_transactions:
        txns = db.scalars(select(Transaction).where(Transaction.created_at >= start)).all()
        volume = sum((Decimal(str(t.amount)) for t in txns), Decimal("0"))
        vol_day: dict[date, float] = defaultdict(float)
        cnt_day: dict[date, float] = defaultdict(float)
        by_type: dict[str, list[Decimal]] = defaultdict(list)
        merchants: dict[str, list[Decimal]] = defaultdict(list)
        for t in txns:
            d = _utc(t.created_at).date()  # type: ignore[union-attr]
            vol_day[d] += float(t.amount)
            cnt_day[d] += 1
            by_type[t.type].append(Decimal(str(t.amount)))
            if t.payee_kind == "MERCHANT":
                merchants[t.payee_display].append(Decimal(str(t.amount)))
            demo_txns += _is_demo_txn(t)
        attempts = db.scalars(select(TransactionIntent).where(
            TransactionIntent.created_at >= start, TransactionIntent.status == "REJECTED")).all()
        reasons = Counter(a.failure_reason or "UNKNOWN" for a in attempts)
        txn_block = DashboardTransactions(
            count=len(txns), volume=_money(volume), average=_money(volume / len(txns)) if txns else None,
            by_type=[CountByKey(key=k, count=len(v), amount=_money(sum(v))) for k, v in sorted(by_type.items())],
            rejected_attempts=len(attempts),
            rejection_reasons=[CountByKey(key=k, count=c) for k, c in reasons.most_common(6)],
            top_merchants=[CountByKey(key=k, count=len(v), amount=_money(sum(v)))
                           for k, v in sorted(merchants.items(), key=lambda kv: -sum(kv[1]))[:5]],
            volume_per_day=_series(day_list, vol_day), count_per_day=_series(day_list, cnt_day),
        )
    evidence_count = None
    if include_evidence:
        evidence_count = int(db.scalar(select(func.count(BiometricEvidence.id))
                                       .where(BiometricEvidence.expires_at > now)) or 0)
    demo_rows = (sum(1 for u in users if _is_demo_user(u))
                 + sum(1 for s in sessions if s.applicant_ref == DEMO_APPLICANT_REF) + demo_txns)
    return DashboardResponse(period_days=days, generated_at=now, currency=cfg.supported_currency, kyc=kyc,
                             accounts=accounts, transactions=txn_block, evidence_images=evidence_count,
                             demo_rows=demo_rows)


# ----------------------------------------------------------------------------------------- accounts


def _latest_sessions(db: Session, user_ids: Iterable[str]) -> dict[str, KYCSession]:
    ids = list(user_ids)
    if not ids:
        return {}
    latest: dict[str, KYCSession] = {}
    for s in db.scalars(select(KYCSession).where(KYCSession.owner_user_id.in_(ids)).order_by(KYCSession.created_at)):
        latest[s.owner_user_id] = s
    return latest


def _account_item(u: User, wallet: Optional[Wallet], session: Optional[KYCSession], enrolled: bool) -> AccountListItem:
    return AccountListItem(
        user_id=u.id, customer_number=u.customer_number, full_name=u.full_name, phone_masked=mask_phone(u.phone_number),
        email=u.email, status=u.status, created_at=_utc(u.created_at),  # type: ignore[arg-type]
        balance=_money(wallet.balance) if wallet is not None else None,
        kyc_state=session.state if session is not None else None, enrolled=enrolled,
        failed_biometric_logins=int(u.failed_biometric_logins or 0), is_demo=_is_demo_user(u),
    )


def list_accounts(db: Session, *, q: Optional[str], status: Optional[str], limit: int, offset: int) -> AccountListResponse:
    stmt = select(User)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(User.full_name.ilike(like), User.customer_number.ilike(like), User.email.ilike(like),
                              User.phone_number.ilike(like), User.id == q.strip()))
    if status:
        stmt = stmt.where(User.status == status)
    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    users = db.scalars(stmt.order_by(User.created_at.desc()).limit(limit).offset(offset)).all()
    ids = [u.id for u in users]
    wallets = {w.owner_user_id: w for w in db.scalars(select(Wallet).where(Wallet.owner_user_id.in_(ids)))} if ids else {}
    enrolled = set(db.scalars(select(BiometricTemplate.owner_user_id).where(
        BiometricTemplate.owner_user_id.in_(ids), BiometricTemplate.active.is_(True)))) if ids else set()
    latest = _latest_sessions(db, ids)
    return AccountListResponse(total=total, items=[
        _account_item(u, wallets.get(u.id), latest.get(u.id), u.id in enrolled) for u in users])


def _evidence_items(rows: list[BiometricEvidence]) -> list[EvidenceItem]:
    return [EvidenceItem(evidence_id=r.id, subject_type=r.subject_type, subject_id=r.subject_id, kind=r.kind, index=r.index,
                         width=r.width, height=r.height, created_at=_utc(r.created_at),  # type: ignore[arg-type]
                         expires_at=_utc(r.expires_at)) for r in rows]  # type: ignore[arg-type]


def account_detail(db: Session, user_id: str, *, include_transactions: bool, include_evidence: bool) -> AccountDetail:
    user = db.get(User, user_id)
    if user is None:
        raise BackendError("ACCOUNT_NOT_FOUND", "Account not found.", 404)
    wallet = db.scalar(select(Wallet).where(Wallet.owner_user_id == user.id))
    template = db.scalar(select(BiometricTemplate).where(BiometricTemplate.owner_user_id == user.id,
                                                         BiometricTemplate.active.is_(True)).limit(1))
    sessions = db.scalars(select(KYCSession).where(KYCSession.owner_user_id == user.id)
                          .order_by(KYCSession.created_at.desc())).all()
    detail = AccountDetail(
        account=_account_item(user, wallet, sessions[0] if sessions else None, template is not None),
        phone_number=user.phone_number, wallet_status=wallet.status if wallet is not None else None,
        template_enrolled_at=_utc(template.created_at) if template is not None else None,
        sessions=[AccountSession(session_id=s.id, state=s.state,
                                 document_type=(s.document_metadata or {}).get("document_type"),
                                 created_at=_utc(s.created_at), updated_at=_utc(s.updated_at))  # type: ignore[arg-type]
                  for s in sessions],
    )
    if include_transactions:
        rows = db.scalars(select(Transaction).where(or_(Transaction.payer_user_id == user.id,
                                                        Transaction.payee_id == user.id))
                          .order_by(Transaction.created_at.desc()).limit(25)).all()
        detail.transactions = _txn_items(db, rows)
    if include_evidence:
        step_ups = list(db.scalars(select(PaymentVerification.id).where(PaymentVerification.owner_user_id == user.id)))
        detail.evidence = _evidence_items(list_evidence(db, [s.id for s in sessions] + step_ups))
    return detail


# ----------------------------------------------------------------------------------------- transactions


def _txn_items(db: Session, rows: list[Transaction]) -> list[StaffTransactionItem]:
    payer_ids = {t.payer_user_id for t in rows}
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(payer_ids)))} if payer_ids else {}
    intent_ids = [t.intent_id for t in rows]
    intents = {i.id: i for i in db.scalars(select(TransactionIntent).where(TransactionIntent.id.in_(intent_ids)))} if rows else {}
    items = []
    for t in rows:
        sec = t.security or {}
        payer = users.get(t.payer_user_id)
        intent = intents.get(t.intent_id)
        items.append(StaffTransactionItem(
            transaction_id=t.id, reference=reference_code(t.id), type=t.type, created_at=_utc(t.created_at),  # type: ignore[arg-type]
            amount=_money(t.amount), currency=t.currency, payer_user_id=t.payer_user_id,
            payer_name=(payer.full_name if payer is not None and payer.full_name else t.payer_display),
            payer_customer_number=payer.customer_number if payer is not None else None,
            payee_kind=t.payee_kind, payee_id=t.payee_id, payee_name=t.payee_display, note=t.note,
            factors=list(sec.get("factors") or []),
            liveness_status=(sec.get("liveness") or {}).get("status"),
            face_match_status=(sec.get("face_match") or {}).get("status"),
            risk_flags=list(intent.risk_flags) if intent is not None else [], is_demo=_is_demo_txn(t),
        ))
    return items


def list_transactions(db: Session, *, q: Optional[str], type_: Optional[str], min_amount: Optional[Decimal],
                      max_amount: Optional[Decimal], since: Optional[datetime], limit: int, offset: int
                      ) -> StaffTransactionListResponse:
    stmt = select(Transaction)
    if type_:
        stmt = stmt.where(Transaction.type == type_)
    if min_amount is not None:
        stmt = stmt.where(Transaction.amount >= min_amount)
    if max_amount is not None:
        stmt = stmt.where(Transaction.amount <= max_amount)
    if since is not None:
        stmt = stmt.where(Transaction.created_at >= since)
    if q:
        term = q.strip()
        like = f"%{term}%"
        matching_users = select(User.id).where(or_(User.full_name.ilike(like), User.customer_number.ilike(like),
                                                   User.phone_number.ilike(like)))
        stmt = stmt.where(or_(Transaction.id == term, Transaction.id.ilike(f"txn_{term.removeprefix('BEA-').lower()}%"),
                              Transaction.payee_display.ilike(like), Transaction.payer_display.ilike(like),
                              Transaction.note.ilike(like), Transaction.payer_user_id.in_(matching_users),
                              Transaction.payee_id.in_(matching_users)))
    sub = stmt.subquery()
    total, volume = db.execute(select(func.count(), func.coalesce(func.sum(sub.c.amount), 0))).one()
    rows = db.scalars(stmt.order_by(Transaction.created_at.desc()).limit(limit).offset(offset)).all()
    return StaffTransactionListResponse(total=int(total), volume=_money(volume), items=_txn_items(db, list(rows)))


def transaction_detail(db: Session, txn_id: str, *, include_scores: bool, include_evidence: bool) -> StaffTransactionDetail:
    txn = db.get(Transaction, txn_id)
    if txn is None:
        raise BackendError("TRANSACTION_NOT_FOUND", "Transaction not found.", 404)
    intent = db.get(TransactionIntent, txn.intent_id)
    verification = db.get(PaymentVerification, txn.verification_id)
    result = (verification.result or {}) if verification is not None else {}
    sec = txn.security or {}
    checks: dict[str, StepUpCheck] = {}
    for name, key in (("liveness", "temporal_liveness"), ("face_match", "identity_match"),
                      ("anti_spoofing", "passive_anti_spoofing")):
        part = result.get(key) or sec.get(name) or {}
        if part:
            score = part.get("score") if include_scores else None
            checks[name] = StepUpCheck(status=str(part.get("status", "UNKNOWN")), method=part.get("method"),
                                       score=float(score) if isinstance(score, (int, float)) else None)
    ledger = []
    for e, w in db.execute(select(LedgerEntry, Wallet).join(Wallet, Wallet.id == LedgerEntry.wallet_id)
                           .where(LedgerEntry.transaction_id == txn.id).order_by(LedgerEntry.direction.desc())):
        ledger.append(LedgerLine(wallet_id=w.id, owner_id=w.owner_user_id, direction=e.direction, amount=_money(e.amount),
                                 balance_after=_money(e.balance_after)))
    return StaffTransactionDetail(
        transaction=_txn_items(db, [txn])[0], intent_id=txn.intent_id,
        intent_created_at=_utc(intent.created_at) if intent is not None else None,
        required_factors=list(intent.required_factors) if intent is not None else [],
        otp_verified=bool(sec.get("otp_verified")), verification_id=txn.verification_id,
        verification_status=verification.status if verification is not None else None,
        verification_reason=result.get("reason") if result else None,
        verified_at=_utc(verification.executed_at) if verification is not None else None,
        checks=checks, ledger=ledger,
        evidence=_evidence_items(list_evidence(db, [txn.verification_id])) if include_evidence else None,
    )


def list_attempts(db: Session, *, status: Optional[str], limit: int, offset: int) -> AttemptListResponse:
    """Operations that did not complete: rejected, cancelled, or left to expire."""
    now = _utcnow()
    stmt = select(TransactionIntent).where(TransactionIntent.status != "COMPLETED")
    if status == "EXPIRED":
        stmt = stmt.where(TransactionIntent.status == "PENDING", TransactionIntent.expires_at <= now)
    elif status == "PENDING":
        stmt = stmt.where(TransactionIntent.status == "PENDING", TransactionIntent.expires_at > now)
    elif status:
        stmt = stmt.where(TransactionIntent.status == status)
    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = db.scalars(stmt.order_by(TransactionIntent.created_at.desc()).limit(limit).offset(offset)).all()
    owners = {u.id: u for u in db.scalars(select(User).where(User.id.in_({r.owner_user_id for r in rows})))} if rows else {}
    items = []
    for r in rows:
        effective = r.status
        if r.status == "PENDING" and _utc(r.expires_at) <= now:  # type: ignore[operator]
            effective = "EXPIRED"
        owner = owners.get(r.owner_user_id)
        items.append(AttemptItem(
            intent_id=r.id, type=r.type, status=effective, failure_reason=r.failure_reason, amount=_money(r.amount),
            currency=r.currency, owner_user_id=r.owner_user_id,
            owner_name=(owner.full_name or owner.customer_number) if owner is not None else r.owner_user_id,
            counterparty_kind=r.counterparty_kind, counterparty_name=r.counterparty_display,
            risk_flags=list(r.risk_flags or []), required_factors=list(r.required_factors or []),
            created_at=_utc(r.created_at),  # type: ignore[arg-type]
        ))
    return AttemptListResponse(total=total, items=items)


def demo_merchant_ids(db: Session) -> list[str]:
    return list(db.scalars(select(Merchant.id).where(Merchant.id.like(f"{DEMO_MERCHANT_PREFIX}%"))))
