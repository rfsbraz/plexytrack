"""Entry point for `python -m simklarr`. It never starts the web app or a sync."""

import argparse
import json
from typing import List, Optional

from simklarr import validate


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m simklarr",
        description="Check a Simklarr setup without syncing anything.",
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="check settings.json, env vars, credentials, token state and the Plex and Simkl connections",
    )
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    parser.add_argument("--offline", action="store_true", help="skip the Plex and Simkl connection checks")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.validate:
        parser.error("choose an action: --validate")
    report = validate.run(offline=args.offline)
    print(json.dumps(report, indent=2) if args.json else validate.format_text(report))
    return 0 if report["ok"] else 1
