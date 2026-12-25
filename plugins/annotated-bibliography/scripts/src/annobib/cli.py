"""The command line: `annobib COMMAND`. See `annobib --help`."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from .pages import about, is_pdf
from .project import STEPS, Project, State
from .scan import read_scan, tesseract_version
from .server import serve
from .settings import ProblemError


def _show(states: list[State], as_json: bool = False) -> None:
    """Print how far each source has got, and the totals."""
    if as_json:
        names = ("citekey", "step", "problems", "remarks")
        shown = [{name: getattr(state, name) for name in names} for state in states]
        print(json.dumps(shown, ensure_ascii=False, indent=1))
        return
    width = max((len(state.citekey) for state in states), default=0)
    for state in states:
        print(f"{state.citekey:<{width}}  {state.step}")
        for line in (*state.problems, *state.remarks):
            print(f"{'':<{width}}    - {line}")
    counts = Counter(state.step for state in states)
    listed = ", ".join(f"{counts[step]} {step}" for step in STEPS if counts[step])
    print(f"-- {len(states)} source(s): {listed}")


def _turns(texts: list[str]) -> dict[int, int]:
    """Read `PAGE:DEGREES` arguments."""
    try:
        turns = {int(page): int(degrees) for page, degrees in (t.split(":") for t in texts)}
    except ValueError:
        turns = {-1: 0}
    if any(page < 0 or degrees % 90 for page, degrees in turns.items()):
        raise ProblemError("--rotate takes a page_index and a quarter turn, such as 12:90")
    return turns


def _scan(project: Project, citekey: str, language: str, rotate: dict[int, int]) -> State:
    """Read a source's scan, keep the result, and say how far it has got."""
    source = project.sources[0].get(citekey)
    project.path(citekey, "")
    if source is None or not is_pdf(source):
        raise ProblemError(f"{citekey} has no PDF to read")
    made = {"tool": tesseract_version(), "language": language, "rotated": rotate}
    project.keep_snapshot(
        citekey,
        {
            "file": about(source),
            "on": date.today().isoformat(),
            "pages": read_scan(source, language, rotate),
            "fault": "",
            "scan": made,
        },
    )
    return project.advance(citekey)


def _parser() -> argparse.ArgumentParser:
    """Build the argument parser."""
    parser = argparse.ArgumentParser(prog="annobib", description=__doc__)
    parser.add_argument("--project", type=Path, default=Path(), help="the project's folder")
    commands = parser.add_subparsers(dest="command", required=True)
    status = commands.add_parser("status", help="say how far every source has got")
    status.add_argument("--json", action="store_true", help="print JSON")
    prepare = commands.add_parser("prepare", help="find sources and take their text out")
    prepare.add_argument("citekeys", nargs="*", help="which ones (default: all)")
    prepare.add_argument("--again", action="store_true", help="take out text that is there already")
    check = commands.add_parser("check", help="say what comes next for a source")
    check.add_argument("citekeys", nargs="+")
    scan = commands.add_parser("scan", help="read a scanned PDF with Tesseract")
    scan.add_argument("citekey")
    scan.add_argument("--language", default="eng", help="Tesseract's language code")
    scan.add_argument("--rotate", action="append", default=[], metavar="PAGE:DEGREES")
    redo = commands.add_parser(
        "redo", help="have finished entries written again, from the draft on"
    )
    redo.add_argument("citekeys", nargs="+")
    commands.add_parser("index", help="write the list of entries")
    commands.add_parser("serve", help="serve the agents' tools; Claude Code starts this")
    return parser


def main(argv: list[str] | None = None) -> int:
    """
    Run a command.

    Returns:
        0 when it did what was asked. 1 when something needs putting right,
        or, for `check`, when an agent's answer was turned down. 2 for a usage error.
    """
    args = _parser().parse_args(argv)
    if args.command == "serve":
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
        serve(sys.stdin, sys.stdout)
        return 0
    try:
        project = Project(args.project)
        if args.command == "status":
            _show(project.states(), args.json)
        elif args.command == "prepare":
            _show(
                [project.prepare(key, args.again) for key in args.citekeys or project.bibliography]
            )
        elif args.command == "check":
            states = [project.advance(citekey) for citekey in args.citekeys]
            _show(states)
            return int(any(state.problems for state in states))
        elif args.command == "scan":
            _show([_scan(project, args.citekey, args.language, _turns(args.rotate))])
        elif args.command == "redo":
            _show([project.redo(citekey) for citekey in args.citekeys])
        else:
            print(project.write_index(project.states()))
    except ProblemError as error:
        print(f"annobib: {error}", file=sys.stderr)
        return 1
    return 0
