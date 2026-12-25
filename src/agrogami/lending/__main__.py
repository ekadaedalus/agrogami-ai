"""Owner commands. Run from the repository root: python -m agrogami.lending --help"""
import argparse
import base64
import secrets
from uuid import UUID

from agrogami.config import Settings
from agrogami.lending.settings import DEMO_LENDER_ID
from agrogami.lending.sharing import Sharing
from agrogami.storage import Store


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m agrogami.lending", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("passport-key", help="print a new passport signing key; nothing is saved")
    issue = commands.add_parser("lender-key", help="print a new key for a lender; its previous key stops working")
    withdraw = commands.add_parser("withdraw-key", help="stop a lender's key")
    for command in (issue, withdraw):
        command.add_argument("--lender", type=UUID, default=DEMO_LENDER_ID, help="default: the Demo Lender")
    issue.add_argument("--days", type=int, help="default: no end date")
    args = parser.parse_args(argv)
    if args.command == "passport-key":
        print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())
        return
    store = Store(Settings().database_url)
    try:
        sharing = Sharing(store.engine)
        if args.command == "lender-key":
            print(sharing.issue_key(args.lender, days=args.days))
        else:
            sharing.withdraw_key(args.lender)
            print("Key withdrawn.")
    finally:
        store.engine.dispose()


if __name__ == "__main__":
    main()
