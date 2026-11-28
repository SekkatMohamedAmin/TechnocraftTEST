"""CLI: register a merchant and print its bank-signed payment QR payload (DEC-025).

    python -m app.cli.merchant --name "Supermarché El Amir" --city Alger [--amount 2500]

Encode the printed payload in any QR generator (or show it in the demo). Without --amount the customer
enters the amount; with it, the amount is fixed and signed. Requires BEA_QR_SIGNING_KEY outside development.
"""

from __future__ import annotations

import argparse
from decimal import Decimal

from app.core.config import settings
from app.db.session import SessionLocal
from app.services.transaction_service import create_merchant, merchant_qr


def main() -> None:
    parser = argparse.ArgumentParser(description="Register a merchant and print its signed QR payload")
    parser.add_argument("--name", required=True)
    parser.add_argument("--city", default=None)
    parser.add_argument("--amount", default=None, help="Optional fixed amount, e.g. 2500.00")
    args = parser.parse_args()
    amount = Decimal(args.amount).quantize(Decimal("0.01")) if args.amount else None
    if amount is not None and amount <= 0:
        parser.error("--amount must be positive")
    with SessionLocal() as db:
        merchant = create_merchant(db, args.name, args.city, cfg=settings)
        print(f"merchant_id={merchant.id} name={merchant.display_name}")
        print(merchant_qr(merchant, amount, cfg=settings))


if __name__ == "__main__":
    main()
