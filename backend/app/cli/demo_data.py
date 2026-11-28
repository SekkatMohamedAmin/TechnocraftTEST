"""CLI: seed or purge synthetic staff-portal demo data (development/demo only, DEC-026).

    python -m app.cli.demo_data seed [--customers 40] [--days 30] [--seed 7]
    python -m app.cli.demo_data purge
    python -m app.cli.demo_data sweep-evidence   # delete expired encrypted evidence now
"""

from __future__ import annotations

import argparse
import json

from app.core.config import settings
from app.db.session import SessionLocal
from app.services.demo_seed import purge_demo, seed_demo
from app.services.evidence_service import sweep_expired_evidence


def main() -> None:
    parser = argparse.ArgumentParser(description="Staff portal demo data (development/demo only)")
    sub = parser.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("seed")
    s.add_argument("--customers", type=int, default=40)
    s.add_argument("--days", type=int, default=30)
    s.add_argument("--seed", type=int, default=7)
    sub.add_parser("purge")
    sub.add_parser("sweep-evidence")
    args = parser.parse_args()
    with SessionLocal() as db:
        if args.cmd == "seed":
            print(json.dumps(seed_demo(db, settings, customers=args.customers, days=args.days, seed=args.seed), indent=2))
        elif args.cmd == "purge":
            print(json.dumps(purge_demo(db, settings), indent=2))
        else:
            print(json.dumps({"expired_evidence_deleted": sweep_expired_evidence(db, settings)}))


if __name__ == "__main__":
    main()
