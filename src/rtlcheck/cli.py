"""The rtlcheck command: plan, fetch, check, show."""

from __future__ import annotations

import argparse
import io
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from rtlcheck.budget import Refused
from rtlcheck.client import ApiError, SerpApi
from rtlcheck.config import ConfigError, load_settings, load_targets, pick
from rtlcheck.fetch import FetchRequest, run_fetch, utc_now
from rtlcheck.findings import run_check
from rtlcheck.ledger import LedgerError
from rtlcheck.plan import plan
from rtlcheck.secret import MissingKey, Redactor, load_key
from rtlcheck.show import ShowError, show
from rtlcheck.store import Store


def _at_least_one(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rtlcheck", description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."), help="the project folder")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("plan", help="targets, searches needed and stored, this month's count")
    fetch = commands.add_parser("fetch", help="search what is not stored yet (spends searches)")
    fetch.add_argument("--max", type=_at_least_one, required=True, help="hard stop on searches")
    fetch.add_argument("--only", metavar="ID", help="one target")
    fetch.add_argument("--refetch", metavar="ID", action="append", default=[],
                       help="search a stored target again")  # fmt: skip
    check = commands.add_parser("check", help="run the checks on stored data (no network)")
    check.add_argument("--only", metavar="ID", help="one target")
    view = commands.add_parser("show", help="a JSON value and the page text around it")
    view.add_argument("id")
    view.add_argument("lang")
    view.add_argument("path", help="e.g. answer_box.temperature or organic_results[0].title")
    return parser


def _run(args: argparse.Namespace) -> int:
    root: Path = args.root
    if args.command == "show":
        print(show(Store(root), args.id, args.lang, args.path))
        return 0
    settings = load_settings(root)
    targets = load_targets(root)
    only = [pick(targets, args.only)] if getattr(args, "only", None) else targets
    if args.command == "plan":
        print(plan(only, settings, Store(root), utc_now()))
        return 0
    if args.command == "check":
        print(run_check(only, Store(root)))
        return 0
    for target_id in args.refetch:
        pick(targets, target_id)
    key = load_key(root, os.environ)
    api = SerpApi(key, settings.timeout_seconds, settings.max_page_bytes)
    request = FetchRequest(args.max, args.only, frozenset(args.refetch))
    return run_fetch(targets, settings, Store(root, Redactor(key)), api, request, print)


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    args = _parser().parse_args(argv)
    try:
        return _run(args)
    except (ConfigError, LedgerError, MissingKey, Refused, ApiError, ShowError) as exc:
        print(f"rtlcheck {args.command}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
