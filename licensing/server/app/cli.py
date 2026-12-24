"""Command line bootstrap for the licensing service.

Usage (from licensing/server):

    uv run python -m app.cli create-admin --username admin
    uv run python -m app.cli generate-signing-key
    uv run python -m app.cli show-public-key
"""

from __future__ import annotations

import argparse
import contextlib
import getpass
import secrets
import sys
from pathlib import Path

from sqlalchemy import select

from app.common.signing import load_private_key_hex, public_key_from_private
from app.config import get_settings
from app.db.models import AdminUser
from app.db.session import create_engine_for, create_session_factory
from app.domain.admin_auth import create_admin
from app.domain.errors import DomainError
from app.domain.security import hash_password


def _generate_signing_key(args: argparse.Namespace) -> int:
    output = Path(args.output)
    if output.exists():
        print(f"Key file already exists: {output}", file=sys.stderr)
        return 1
    private_hex = secrets.token_bytes(32).hex()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(private_hex + "\n", encoding="ascii")
    with contextlib.suppress(OSError):
        output.chmod(0o600)
    print(f"private_key_hex={private_hex}")
    print(f"public_key_hex={public_key_from_private(private_hex)}")
    print(f"Saved the private key to {output}. Keep it secret and outside git.")
    return 0


def _show_public_key(_args: argparse.Namespace) -> int:
    settings = get_settings()
    private_hex = load_private_key_hex(settings.signing_key_file, settings.signing_key_hex)
    print(f"kid={settings.signing_kid}")
    print(f"public_key_hex={public_key_from_private(private_hex)}")
    return 0


def _create_admin(args: argparse.Namespace) -> int:
    settings = get_settings()
    password = args.password or getpass.getpass("Admin password: ")
    engine = create_engine_for(settings)
    try:
        factory = create_session_factory(engine)
        with factory() as session:
            admin = create_admin(
                session,
                username=args.username,
                password=password,
                full_name=args.full_name,
            )
            print(f"Created admin {admin.username} ({admin.id})")
    except DomainError as exc:
        print(exc.message, file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    return 0


def _reset_admin_password(args: argparse.Namespace) -> int:
    settings = get_settings()
    password = args.password or getpass.getpass("New admin password: ")
    if len(password) < 10:
        print("Password must be at least 10 characters.", file=sys.stderr)
        return 1
    engine = create_engine_for(settings)
    try:
        factory = create_session_factory(engine)
        with factory() as session:
            admin = session.scalar(
                select(AdminUser).where(AdminUser.username == args.username.strip().lower())
            )
            if admin is None:
                print(f"Admin not found: {args.username}", file=sys.stderr)
                return 1
            admin.password_hash = hash_password(password)
            admin.failed_login_count = 0
            admin.locked_until = None
            admin.is_active = True
            session.commit()
            print(f"Reset password for admin {admin.username}")
    finally:
        engine.dispose()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Medistore licensing service admin tool.")
    commands = parser.add_subparsers(dest="command", required=True)

    create = commands.add_parser("create-admin", help="Create a licensing admin account.")
    create.add_argument("--username", required=True)
    create.add_argument("--full-name", default="Administrator")
    create.add_argument("--password", default=None)
    create.set_defaults(handler=_create_admin)

    reset = commands.add_parser(
        "reset-admin-password",
        help="Reset an existing licensing admin password.",
    )
    reset.add_argument("--username", required=True)
    reset.add_argument("--password", default=None)
    reset.set_defaults(handler=_reset_admin_password)

    keygen = commands.add_parser("generate-signing-key", help="Write a new Ed25519 signing key.")
    keygen.add_argument("--output", default="signing.key")
    keygen.set_defaults(handler=_generate_signing_key)

    show = commands.add_parser("show-public-key", help="Print the public key for the app build.")
    show.set_defaults(handler=_show_public_key)

    args = parser.parse_args()
    handler = getattr(args, "handler", None)
    if handler is None:
        parser.print_help()
        return 1
    result: int = handler(args)
    return result


if __name__ == "__main__":
    raise SystemExit(main())
