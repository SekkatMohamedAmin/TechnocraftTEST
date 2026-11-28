"""Dev-only synthetic demo data for the staff portal (DEC-026).

Creates clearly-labelled synthetic customers, KYC dossiers, merchants and transactions so the dashboard is
meaningful in a demo. Refused outside development/demo. Every row is marked (customer numbers `BEA-DEMO-…`,
`applicant_ref = DEMO_SEED`, merchant ids `mrc_demo_…`, `security.seeded = true`) and can be purged.

No face images, no AI scores and no biometric templates are generated: demo dossiers carry states only, and
check statuses read `DEMO` so nothing can be mistaken for a measurement.
"""

from __future__ import annotations

import random
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import BackendError
from app.models.audit_event import AuditEvent
from app.models.kyc_session import KYCSession, KYCState
from app.models.transaction import LedgerEntry, Merchant, Transaction, TransactionIntent
from app.models.user import User
from app.models.wallet import Wallet
from app.services.staff_insights_service import DEMO_APPLICANT_REF, DEMO_CUSTOMER_PREFIX, DEMO_MERCHANT_PREFIX
from app.services.transaction_service import display_user

_FIRST = ["Amine", "Yasmine", "Karim", "Lina", "Sofiane", "Meriem", "Walid", "Imane", "Nassim", "Sara", "Riad",
          "Amel", "Bilal", "Nour", "Hichem", "Selma", "Yacine", "Rania", "Mehdi", "Ines", "Anis", "Kenza", "Farid",
          "Hiba", "Samir", "Lydia", "Zakaria", "Asma", "Omar", "Chahinez"]
_LAST = ["Benali", "Kaci", "Bouzid", "Haddad", "Mansouri", "Cherif", "Belkacem", "Saidi", "Ziani", "Rahmani",
         "Brahimi", "Amrani", "Meziane", "Bensalem", "Djebbar", "Khelifi", "Ouali", "Hamidi", "Slimani", "Toumi"]
_MERCHANTS = [("Supermarché El Amir", "Alger"), ("Pharmacie Ibn Sina", "Oran"), ("Café Le Tassili", "Constantine"),
              ("Librairie du Savoir", "Annaba"), ("Boulangerie Ennour", "Blida"), ("Station Naftal Hydra", "Alger")]
_REJECT_REASONS = ["INSUFFICIENT_BALANCE", "VERIFICATION_NOT_APPROVED", "OTP_ATTEMPTS_EXCEEDED",
                   "DAILY_LIMIT_EXCEEDED", "INTENT_EXPIRED"]
_CENT = Decimal("0.01")


def _require_dev(cfg: Settings) -> None:
    if not cfg.dev_channels_enabled:
        raise BackendError("DEMO_SEED_FORBIDDEN", "Demo data can only be seeded in development or demo.", 403)


def _demo_user_ids(db: Session) -> list[str]:
    return list(db.scalars(select(User.id).where(User.customer_number.like(f"{DEMO_CUSTOMER_PREFIX}%"))))


def purge_demo(db: Session, cfg: Settings) -> dict[str, int]:
    _require_dev(cfg)
    users = _demo_user_ids(db)
    merchants = list(db.scalars(select(Merchant.id).where(Merchant.id.like(f"{DEMO_MERCHANT_PREFIX}%"))))
    owners = users + merchants
    txn_ids = list(db.scalars(select(Transaction.id).where(or_(Transaction.payer_user_id.in_(users),
                                                               Transaction.payee_id.in_(owners)))))
    counts = {
        "ledger_entries": db.execute(delete(LedgerEntry).where(LedgerEntry.transaction_id.in_(txn_ids))).rowcount,
        "transactions": db.execute(delete(Transaction).where(Transaction.id.in_(txn_ids))).rowcount,
        "intents": db.execute(delete(TransactionIntent).where(TransactionIntent.owner_user_id.in_(users))).rowcount,
        "kyc_sessions": 0,
        "wallets": db.execute(delete(Wallet).where(Wallet.owner_user_id.in_(owners))).rowcount,
        "users": db.execute(delete(User).where(User.id.in_(users))).rowcount,
        "merchants": db.execute(delete(Merchant).where(Merchant.id.in_(merchants))).rowcount,
    }
    demo_sessions = list(db.scalars(select(KYCSession.id).where(KYCSession.applicant_ref == DEMO_APPLICANT_REF)))
    db.execute(delete(AuditEvent).where(AuditEvent.session_id.in_(demo_sessions)))
    counts["kyc_sessions"] = db.execute(delete(KYCSession).where(KYCSession.id.in_(demo_sessions))).rowcount
    db.commit()
    return counts


def seed_demo(db: Session, cfg: Settings, *, customers: int = 40, days: int = 30, seed: int = 7) -> dict[str, int]:
    _require_dev(cfg)
    if _demo_user_ids(db):
        raise BackendError("DEMO_ALREADY_SEEDED", "Demo data already exists; purge it first.", 409)
    rng = random.Random(seed)
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=days)

    def at(day_offset: float) -> datetime:
        return start + timedelta(days=day_offset, hours=rng.uniform(8, 21) - 12)

    # Merchants (settlement wallets start empty).
    merchants: list[tuple[Merchant, Wallet]] = []
    for i, (name, city) in enumerate(_MERCHANTS):
        m = Merchant(id=f"{DEMO_MERCHANT_PREFIX}{i + 1:02d}", display_name=name, city=city, status="ACTIVE", created_at=start)
        w = Wallet(id=f"wal_demo_m{i + 1:02d}", owner_user_id=m.id, currency=cfg.supported_currency,
                   balance=Decimal("0.00"), status="ACTIVE", created_at=start, updated_at=start)
        db.add_all([m, w])
        merchants.append((m, w))

    # Customers with an opened account (dossier SUBMITTED) spread over the period.
    phones: set[str] = set()
    people: list[tuple[User, Wallet]] = []
    sessions = 0
    for i in range(customers):
        while True:
            phone = f"+213{rng.choice('567')}{rng.randrange(10**8):08d}"
            if phone not in phones:
                phones.add(phone)
                break
        first, last = rng.choice(_FIRST), rng.choice(_LAST)
        opened = at(rng.uniform(0, days * 0.9))
        u = User(id=f"usr_demo_{i + 1:03d}", customer_number=f"{DEMO_CUSTOMER_PREFIX}-{i + 1:04d}",
                 email=f"{first.lower()}.{last.lower()}{i + 1}@demo.bea.test", full_name=f"{first} {last}",
                 phone_number=phone, status="LOCKED_REVERIFY" if rng.random() < 0.05 else "ACTIVE",
                 failed_biometric_logins=rng.choice([0, 0, 0, 1, 2]), created_at=opened, updated_at=opened)
        w = Wallet(id=f"wal_demo_u{i + 1:03d}", owner_user_id=u.id, currency=cfg.supported_currency,
                   balance=Decimal(cfg.default_simulated_wallet_balance).quantize(_CENT), status="ACTIVE",
                   created_at=opened, updated_at=opened)
        db.add_all([u, w])
        db.add(KYCSession(
            id=f"kyc_sess_demo{i + 1:04d}", owner_user_id=u.id, applicant_ref=DEMO_APPLICANT_REF,
            state=KYCState.SUBMITTED.value, dossier_id=f"kyc_dos_demo{i + 1:04d}",
            document_metadata={"document_type": rng.choice(["national_id"] * 4 + ["passport"]), "source": "demo_seed"},
            created_at=opened - timedelta(minutes=rng.uniform(4, 15)), updated_at=opened,
            expires_at=opened + timedelta(minutes=30)))
        people.append((u, w))
        sessions += 1

    # Dossiers that did not open an account (anonymous onboarding owners).
    other_states = ([KYCState.MANUAL_REVIEW.value] * 4 + [KYCState.BIOMETRIC_REJECTED.value] * 5
                    + [KYCState.EXPIRED.value] * 6 + [KYCState.DOCUMENTS_SUBMITTED.value] * 2)
    for j, state in enumerate(other_states):
        created = at(rng.uniform(days * 0.4, days)) if state != KYCState.EXPIRED.value else at(rng.uniform(0, days))
        db.add(KYCSession(
            id=f"kyc_sess_demo_x{j + 1:03d}", owner_user_id=f"onb_demo_{j + 1:03d}", applicant_ref=DEMO_APPLICANT_REF,
            state=state, document_metadata={"document_type": "national_id", "source": "demo_seed"},
            created_at=created, updated_at=created + timedelta(minutes=rng.uniform(2, 20)),
            expires_at=created + timedelta(minutes=30)))
        sessions += 1
    db.flush()

    # Transactions in time order so balances stay consistent (balance_after is exact).
    balances = {w.id: Decimal(w.balance) for _, w in people} | {w.id: Decimal("0.00") for _, w in merchants}
    events = sorted(at(rng.uniform(days * 0.1, days)) for _ in range(customers * 6))
    created_txns = rejected = 0
    for k, when in enumerate(events):
        payer, payer_wallet = rng.choice(people)
        if _utc(payer.created_at) > when or payer.status != "ACTIVE":
            continue
        if rng.random() < 0.62:
            merchant, payee_wallet = rng.choice(merchants)
            kind, payee_kind, payee_id, payee_name = "QR_PAYMENT", "MERCHANT", merchant.id, merchant.display_name
            amount = Decimal(rng.choice([180, 250, 320, 450, 600, 850, 1200, 1750, 2500, 3900, 6200])).quantize(_CENT)
        else:
            payee, payee_wallet = rng.choice(people)
            if payee.id == payer.id or _utc(payee.created_at) > when:
                continue
            kind, payee_kind, payee_id, payee_name = "TRANSFER", "USER", payee.id, display_user(payee)
            amount = Decimal(rng.choice([500, 1000, 1500, 2000, 3000, 5000, 8000, 12000])).quantize(_CENT)
        intent_id = f"txi_demo_{k:05d}"
        if rng.random() < 0.08 or balances[payer_wallet.id] < amount:
            reason = "INSUFFICIENT_BALANCE" if balances[payer_wallet.id] < amount else rng.choice(_REJECT_REASONS)
            db.add(TransactionIntent(
                id=intent_id, owner_user_id=payer.id, type=kind, amount=amount, currency=cfg.supported_currency,
                counterparty_kind=payee_kind, counterparty_id=payee_id, counterparty_display=payee_name,
                required_factors=["FACE_VERIFICATION"], risk_flags=["NEW_RECIPIENT"], status="REJECTED",
                failure_reason=reason, otp_attempts=0, created_at=when, expires_at=when + timedelta(minutes=5)))
            rejected += 1
            continue
        balances[payer_wallet.id] -= amount
        balances[payee_wallet.id] += amount
        # Same id shape as real transactions so receipt references (BEA-XXXXXXXX) stay unique;
        # the row is flagged as demo by `security.seeded`.
        txn_id = f"txn_{uuid.uuid4().hex[:20]}"
        db.add(TransactionIntent(
            id=intent_id, owner_user_id=payer.id, type=kind, amount=amount, currency=cfg.supported_currency,
            counterparty_kind=payee_kind, counterparty_id=payee_id, counterparty_display=payee_name,
            required_factors=["FACE_VERIFICATION"], risk_flags=[], status="COMPLETED", otp_attempts=0,
            verification_id=f"pver_demo_{k:05d}", transaction_id=txn_id, created_at=when,
            expires_at=when + timedelta(minutes=5), completed_at=when + timedelta(seconds=40)))
        db.add(Transaction(
            id=txn_id, intent_id=intent_id, type=kind, payer_user_id=payer.id, payee_kind=payee_kind, payee_id=payee_id,
            payee_display=payee_name, payer_display=display_user(payer), amount=amount, currency=cfg.supported_currency,
            note=rng.choice([None, None, "Courses", "Loyer", "Remboursement", "Cadeau"]) if kind == "TRANSFER" else None,
            status="COMPLETED", verification_id=f"pver_demo_{k:05d}", created_at=when + timedelta(seconds=40),
            security={"seeded": True, "factors": ["SESSION", "FACE_VERIFICATION"], "verification_id": f"pver_demo_{k:05d}",
                      "liveness": {"status": "DEMO", "method": None}, "face_match": {"status": "DEMO"},
                      "anti_spoofing": {"status": "DEMO"}, "otp_verified": False}))
        db.flush()
        stamp = when + timedelta(seconds=40)
        db.add_all([
            LedgerEntry(id=f"led_demo{k:05d}d", transaction_id=txn_id, wallet_id=payer_wallet.id, direction="DEBIT",
                        amount=amount, balance_after=balances[payer_wallet.id], created_at=stamp),
            LedgerEntry(id=f"led_demo{k:05d}c", transaction_id=txn_id, wallet_id=payee_wallet.id, direction="CREDIT",
                        amount=amount, balance_after=balances[payee_wallet.id], created_at=stamp),
        ])
        created_txns += 1
    for _, w in people + merchants:
        w.balance = balances[w.id]
    db.commit()
    return {"customers": customers, "merchants": len(merchants), "kyc_sessions": sessions,
            "transactions": created_txns, "rejected_attempts": rejected}


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
