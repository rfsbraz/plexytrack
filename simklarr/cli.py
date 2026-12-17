"""Entry point for `python -m simklarr`. It never starts the web app or a sync."""

import argparse
import contextlib
import errno
import os
import tempfile
import json
from typing import List, Optional

from simklarr import validate


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m simklarr",
        description="Check a Simklarr setup, or preview a sync, without syncing anything.",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--validate",
        action="store_true",
        help="check settings.json, env vars, credentials, token state and the Plex and Simkl connections",
    )
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="read Plex and Simkl and show what one sync would add on each side, without changing anything",
    )
    parser.add_argument("--json", action="store_true", help="with --validate: print the result as JSON")
    parser.add_argument("--offline", action="store_true", help="with --validate: skip the Plex and Simkl connection checks")
    parser.add_argument(
        "--report-json",
        metavar="PATH",
        help="with --dry-run: write the report as JSON to PATH, or to stdout when PATH is -",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not (args.validate or args.dry_run):
        parser.error("choose an action: --validate or --dry-run")
    if args.dry_run and (args.json or args.offline):
        parser.error("--json and --offline belong to --validate")
    if args.validate and args.report_json:
        parser.error("--report-json belongs to --dry-run")

    if args.validate:
        report = validate.run(offline=args.offline)
        print(json.dumps(report, indent=2) if args.json else validate.format_text(report))
        return 0 if report["ok"] else 1

    from simklarr import preview

    report_path = args.report_json if args.report_json and args.report_json != "-" else None
    if report_path:
        folder = os.path.dirname(os.path.abspath(report_path))
        if not os.path.isdir(folder):
            parser.error(f"cannot write the report to {report_path}: {os.strerror(errno.ENOENT)}")
        if os.path.isdir(report_path):
            parser.error(f"cannot write the report to {report_path}: {os.strerror(errno.EISDIR)}")
    report = preview.run()
    text = json.dumps(report, indent=2)
    if report_path:
        # Write beside the target and move it into place, so a preview that
        # fails leaves an existing report as it was.
        tmp = None
        try:
            fd, tmp = tempfile.mkstemp(prefix=".", suffix=".tmp", dir=os.path.dirname(os.path.abspath(report_path)))
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                out.write(text + "\n")
            os.replace(tmp, report_path)
        except OSError as exc:
            if tmp:
                with contextlib.suppress(OSError):
                    os.unlink(tmp)
            parser.error(f"cannot write the report to {report_path}: {exc.strerror}")
    print(text if args.report_json == "-" else preview.format_summary(report))
    return 1 if report["blocked"] or report["errors"] else 0
