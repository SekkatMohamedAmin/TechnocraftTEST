"""Isolated Alembic migration smoke tests (never modifies developer's local DB)."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

_BACKEND_DIR = Path(__file__).resolve().parents[1]


def _make_alembic_config(db_url: str) -> Config:
    cfg = Config(str(_BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(_BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def test_alembic_upgrade_head_and_downgrade_roundtrip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = tmp_path / "migration_smoke.db"
    db_url = f"sqlite:///{db_file}"
    # Ensure alembic/env.py (which reads settings.database_url) targets the isolated temp DB
    monkeypatch.setenv("BEA_DATABASE_URL", db_url)
    from app.core.config import settings

    monkeypatch.setattr(settings, "database_url", db_url)

    cfg = _make_alembic_config(db_url)
    head_rev = ScriptDirectory.from_config(cfg).get_current_head()
    assert head_rev == "0012_biometric_evidence"

    command.upgrade(cfg, "head")

    engine = create_engine(db_url, connect_args={"check_same_thread": False}, future=True)
    try:
        insp = inspect(engine)
        tables = set(insp.get_table_names())
        assert {
            "kyc_sessions",
            "audit_events",
            "wallets",
            "payments",
            "biometric_templates",
            "payment_verifications",
            "users",
            "login_verifications",
            "staff_users",
            "merchants",
            "transaction_intents",
            "transactions",
            "ledger_entries",
            "biometric_evidence",
            "alembic_version",
        }.issubset(tables)

        kyc_cols = {c["name"] for c in insp.get_columns("kyc_sessions")}
        assert {
            "id",
            "owner_user_id",
            "state",
            "payment_consumed_at",
            "payment_consumed_by_payment_id",
            "liveness_challenge",
            "document_media",
            "enrollment_embedding",
            "pipeline_result",
        }.issubset(kyc_cols)

        audit_cols = {c["name"] for c in insp.get_columns("audit_events")}
        assert {"id", "session_id", "actor_user_id", "resource_type", "resource_id", "event_type"}.issubset(audit_cols)

        wallet_cols = {c["name"] for c in insp.get_columns("wallets")}
        assert {"id", "owner_user_id", "currency", "balance", "status"}.issubset(wallet_cols)

        payment_cols = {c["name"] for c in insp.get_columns("payments")}
        assert {"id", "payer_user_id", "wallet_id", "amount", "currency", "status", "verification_session_id"}.issubset(
            payment_cols
        )

        user_cols = {c["name"] for c in insp.get_columns("users")}
        assert "phone_number" in user_cols
        user_indexes = {idx["name"]: idx for idx in insp.get_indexes("users")}
        assert user_indexes["ix_users_phone_number"]["unique"] == 1
        ledger_fks = {fk["referred_table"] for fk in insp.get_foreign_keys("ledger_entries")}
        assert {"transactions", "wallets"}.issubset(ledger_fks)

        # Foreign keys
        audit_fks = insp.get_foreign_keys("audit_events")
        assert any(fk["referred_table"] == "kyc_sessions" for fk in audit_fks)
        payment_fks = insp.get_foreign_keys("payments")
        assert any(fk["referred_table"] == "wallets" for fk in payment_fks)

        # Indexes
        kyc_indexes = {idx["name"] for idx in insp.get_indexes("kyc_sessions")}
        assert "ix_kyc_sessions_owner_user_id" in kyc_indexes
        wallet_indexes = {idx["name"]: idx for idx in insp.get_indexes("wallets")}
        assert "ix_wallets_owner_user_id" in wallet_indexes
        assert wallet_indexes["ix_wallets_owner_user_id"]["unique"] == 1
        payment_indexes = {idx["name"] for idx in insp.get_indexes("payments")}
        assert "ix_payments_verification_session_id" in payment_indexes

        # Check constraint on wallets.balance >= 0
        checks = {ck["name"] for ck in insp.get_check_constraints("wallets")}
        assert "ck_wallets_non_negative_balance" in checks

        with engine.begin() as conn:
            rev = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            assert rev == "0012_biometric_evidence"

        with pytest.raises(IntegrityError):
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO wallets (id, owner_user_id, currency, balance, status, created_at, updated_at) "
                        "VALUES ('w_bad', 'u_bad', 'DZD', -1.00, 'ACTIVE', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                    )
                )
    finally:
        engine.dispose()

    # Verify clean downgrade to base and re-upgrade to head on the isolated DB
    command.downgrade(cfg, "base")
    engine2 = create_engine(db_url, connect_args={"check_same_thread": False}, future=True)
    try:
        remaining = set(inspect(engine2).get_table_names()) - {"alembic_version"}
        assert remaining == set()
    finally:
        engine2.dispose()

    command.upgrade(cfg, "head")
