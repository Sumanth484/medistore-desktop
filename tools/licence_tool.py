"""Vendor tool to make offline licence files and update packages.

Run it with the backend environment:

    cd backend
    uv run python ../tools/licence_tool.py keygen
    uv run python ../tools/licence_tool.py licence --private-key HEX \
        --licence-id LIC-1001 --licensee "Shop Name" --days 365
    uv run python ../tools/licence_tool.py update --private-key HEX --version 0.2.0 \
        --notes "Faster billing."

Keep the private key secret. The app holds only the public key.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.common.signing import encode_signed_json  # noqa: E402


def _keygen() -> None:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    private = Ed25519PrivateKey.generate()
    private_hex = private.private_bytes(
        serialization.Encoding.Raw,
        serialization.PrivateFormat.Raw,
        serialization.NoEncryption(),
    ).hex()
    public_hex = (
        private.public_key()
        .public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        .hex()
    )
    print(f"private_key_hex={private_hex}")
    print(f"public_key_hex={public_hex}")
    print("Keep the private key secret. Put the public key in the app settings.")


def _licence(args: argparse.Namespace) -> None:
    today = date.today()
    payload: dict[str, object] = {
        "version": 1,
        "licence_id": args.licence_id,
        "licensee": args.licensee,
        "issued_at": today.isoformat(),
        "expires_at": (today + timedelta(days=args.days)).isoformat(),
        "features": [item.strip() for item in args.features.split(",") if item.strip()],
    }
    if args.machine_code:
        payload["machine_code"] = args.machine_code
    print(encode_signed_json(payload, args.private_key, "MDS1"))


def _update(args: argparse.Namespace) -> None:
    payload: dict[str, object] = {
        "version": args.version,
        "released_at": args.released_at or date.today().isoformat(),
        "notes": args.notes,
        "sha256": args.sha256,
        "url": args.url,
    }
    print(encode_signed_json(payload, args.private_key, "MDU1"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Medistore licence and update signing tool.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("keygen", help="Create a new Ed25519 key pair.")

    licence = commands.add_parser("licence", help="Create a signed licence file.")
    licence.add_argument("--private-key", required=True)
    licence.add_argument("--licence-id", required=True)
    licence.add_argument("--licensee", required=True)
    licence.add_argument("--days", type=int, default=365)
    licence.add_argument("--machine-code", default=None)
    licence.add_argument("--features", default="")
    licence.set_defaults(handler=_licence)

    update = commands.add_parser("update", help="Create a signed update package file.")
    update.add_argument("--private-key", required=True)
    update.add_argument("--version", required=True)
    update.add_argument("--notes", default="")
    update.add_argument("--released-at", default=None)
    update.add_argument("--sha256", default="")
    update.add_argument("--url", default="")
    update.set_defaults(handler=_update)

    args = parser.parse_args()
    if args.command == "keygen":
        _keygen()
    else:
        args.handler(args)


if __name__ == "__main__":
    main()
