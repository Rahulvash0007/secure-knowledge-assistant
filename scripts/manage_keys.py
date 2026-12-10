"""Create or revoke an API key. The raw key is printed once and only its hash is stored."""

import argparse

from app.config import get_settings
from app.security.auth import KeyStore


def main() -> None:
    settings = get_settings()
    store = KeyStore(settings.keys_path, settings.key_pepper)
    parser = argparse.ArgumentParser(description="Manage hashed API keys")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    create.add_argument("--key-id", required=True)
    create.add_argument("--team", required=True, choices=["hr", "finance", "general"])
    revoke = commands.add_parser("revoke")
    revoke.add_argument("--key-id", required=True)
    args = parser.parse_args()
    if args.command == "create":
        raw = store.create(args.key_id, args.team)
        print(f"Created {args.key_id} for {args.team}.")
        print("Copy this key now. It will not be shown again:")
        print(raw)
        return
    store.revoke(args.key_id)
    print(f"Revoked {args.key_id}. The next request with that key is rejected.")


if __name__ == "__main__":
    main()
