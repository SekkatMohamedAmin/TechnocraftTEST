"""CLI to seed a bank staff reviewer/admin account (DEC-020)."""

from __future__ import annotations

import argparse

from app.db.session import SessionLocal
from app.services.staff_service import seed_staff_user


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed a staff account with scrypt password + TOTP")
    parser.add_argument("--username", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--role", choices=["ADMIN", "REVIEWER"], default="ADMIN")
    parser.add_argument("--totp-secret", default=None)
    args = parser.parse_args()

    with SessionLocal() as db:
        staff, secret = seed_staff_user(
            db, username=args.username, password=args.password, role=args.role, totp_secret=args.totp_secret
        )
        print(f"Created staff_id={staff.id} username={staff.username} role={staff.role}")
        print(f"TOTP base32 secret: {secret}")
        print(f"otpauth://totp/BEA-Staff:{staff.username}?secret={secret}&issuer=BEA-Staff")


if __name__ == "__main__":
    main()
