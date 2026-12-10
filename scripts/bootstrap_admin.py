"""Protected CLI script to bootstrap the initial store administrator account."""

import argparse
import getpass
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.config import settings
from app.database import SessionLocal
from app.services.auth_service import create_initial_admin


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Securely create the initial Apna Market administrator account."
    )
    parser.add_argument("--name", default=settings.BOOTSTRAP_ADMIN_NAME)
    parser.add_argument("--email", default=settings.BOOTSTRAP_ADMIN_EMAIL)
    args = parser.parse_args()

    email = args.email.strip()
    if not email:
        email = input("Admin Email: ").strip()

    password = settings.BOOTSTRAP_ADMIN_PASSWORD.strip()
    if not password:
        password = getpass.getpass("Admin Password (min 10 chars): ").strip()

    if not email or not password:
        print("Error: Admin email and password are required.", file=sys.stderr)
        return 1

    with SessionLocal() as db:
        admin = create_initial_admin(
            db,
            full_name=args.name or "Apna Market Admin",
            email=email,
            password=password,
        )
        print(f"Administrator ready: id={admin.id}, email={admin.email}, role={admin.role}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
