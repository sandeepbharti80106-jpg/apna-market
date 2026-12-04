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
    parser.add_argument(
        "--non-interactive",
        action="store_true",
        help="Read admin credentials strictly from environment variables without prompting.",
    )
    parser.add_argument(
        "--skip-if-unset",
        action="store_true",
        help="In non-interactive mode, exit 0 cleanly if bootstrap env vars are unset.",
    )
    args = parser.parse_args()

    non_interactive = args.non_interactive or not sys.stdin.isatty()
    email = (args.email or "").strip()
    password = settings.BOOTSTRAP_ADMIN_PASSWORD.strip()

    if non_interactive:
        if not email or not password:
            if args.skip_if_unset:
                print("Admin bootstrap skipped: BOOTSTRAP_ADMIN_EMAIL/PASSWORD not set.")
                return 0
            print(
                "Error: BOOTSTRAP_ADMIN_EMAIL and BOOTSTRAP_ADMIN_PASSWORD must be set in non-interactive mode.",
                file=sys.stderr,
            )
            return 1
    else:
        if not email:
            email = input("Admin Email: ").strip()
        if not password:
            password = getpass.getpass("Admin Password (min 10 chars): ").strip()
        if not email or not password:
            print("Error: Admin email and password are required.", file=sys.stderr)
            return 1

    try:
        with SessionLocal() as db:
            admin = create_initial_admin(
                db,
                full_name=(args.name or "Apna Market Admin").strip(),
                email=email,
                password=password,
                role="super_admin",
            )
            print(f"Administrator ready: id={admin.id}, email={admin.email}, role={admin.role}")
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
