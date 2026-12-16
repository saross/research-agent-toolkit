#!/usr/bin/env python3
"""
session_status.py
=================

Prints a short continuity status at the start of a Claude Code session: the
project's Git state, the latest entry in its continuity log, the size of its
working notes, and where the scratchpad is. Claude Code adds a SessionStart
hook's standard output to the model's context, so the assistant begins each
session knowing where the last one stopped and what to read first.

A long-lived log can be far too big to read whole, so the status gives line
numbers: those of the latest entry and, when the log keeps a section whose
heading says START HERE, those of that section.

The project is the folder Claude Code was started in (``CLAUDE_PROJECT_DIR``,
else the current folder). When that project has no continuity log, the script
prints nothing, so a project that has not run the plugin's ``init`` command
sees no noise.

Three plugin options change where it looks. Claude Code exports each to hook
processes as an environment variable:

    continuity_file      CLAUDE_PLUGIN_OPTION_CONTINUITY_FILE      wiki/continuity.md
    working_notes_file   CLAUDE_PLUGIN_OPTION_WORKING_NOTES_FILE   wiki/working-notes.md
    scratchpad_path      CLAUDE_PLUGIN_OPTION_SCRATCHPAD_PATH      ~/notes/scratchpad.md

The first two are relative to the project; the third is a full path.

To say whether the project is behind its remote, the script runs ``git fetch``
with a short time limit and no prompts. A slow or absent network costs at most
that limit, and the line then says the remote was not checked.

The script never fails a session: any error is swallowed and it exits 0.
Standard library only.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import NamedTuple

DEFAULTS = {
    "CONTINUITY_FILE": "wiki/continuity.md",
    "WORKING_NOTES_FILE": "wiki/working-notes.md",
    "SCRATCHPAD_PATH": "~/notes/scratchpad.md",
}
OPTION_PREFIX = "CLAUDE_PLUGIN_OPTION_"

# Seconds allowed for the fetch, and for each local Git query.
FETCH_TIMEOUT = 5
GIT_TIMEOUT = 3

# A section longer than this many lines is too much to read at every start, so the status
# asks for its opening lines only.
LONG_SECTION = 250
OPENING = 100

HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
# A dated entry's heading, without its hashes: "2026-01-12 ...".
DATED = re.compile(r"(\d{4})-(\d{2})-(\d{2})\b(.*)$")
# The end of a session that ran over several days, as it follows the first date:
# "→01-14", " → 2026-01-14", " (late) to 2026-01-14", or, with no space, "→14" or "/14".
# Only an arrow may have spaces round it, and "to" needs a full date, since a title can
# start " – 12-14 rows" or " to 12-14 people". A day on its own is in the same month; a
# range into the next month names the month.
RANGE_END = re.compile(
    r"(?:\s*\([^)]*\))?"
    r"(?:(?:\s*(?:→|->)\s*|[–/])(?:(\d{4})-)?|\s+to\s+(\d{4})-)"
    r"(\d{2})-(\d{2})(?![\d-])"
)
RANGE_END_DAY = re.compile(r"(?:→|->|–|/)(\d{2})(?![\d-])")
# The section a log keeps for the next session, unless its heading says it is spent.
START_HERE = re.compile(r"\bSTART HERE\b")
SPENT = re.compile(r"\[x\]|\bsuperseded\b", re.IGNORECASE)
# A numbered observation in the working notes: "## Obs 12 ..." or "## Observation 12 ...".
OBSERVATION = re.compile(r"^#{2,4}\s+Obs(?:ervation)?\s+(\d+)\b", re.IGNORECASE)
# A fence is indented by three spaces at most, and text after backticks holds no backtick.
CODE_FENCE = re.compile(r"^ {0,3}(`{3,}(?=[^`]*$)|~{3,})(.*)$")


class Section(NamedTuple):
    """A heading in a Markdown file, with the lines (from 1) that its section covers."""

    level: int
    heading: str
    first: int
    last: int


class Entry(NamedTuple):
    """A dated entry in the continuity log: the day its session ended, and its section."""

    when: date
    section: Section


def option(name: str, environ: dict[str, str] | None = None) -> str:
    """Return a plugin option's value, or its default when unset."""
    env = os.environ if environ is None else environ
    value = env.get(OPTION_PREFIX + name, "").strip()
    # An unset option can arrive as an unfilled placeholder; treat it as unset.
    if not value or value.startswith("${"):
        value = DEFAULTS[name]
    return value


def project_dir(environ: dict[str, str] | None = None) -> Path:
    """Return the project folder: where Claude Code was started."""
    env = os.environ if environ is None else environ
    value = env.get("CLAUDE_PROJECT_DIR", "").strip()
    return Path(value) if value else Path.cwd()


def read(path: Path) -> str:
    """
    Return a file's text, or an empty string when it cannot be read.

    Bytes that are not UTF-8 are replaced, so one stray character does not cost the status.
    """
    try:
        return path.read_bytes().decode("utf-8-sig", errors="replace")
    except OSError:
        return ""


def _lines(text: str) -> list[str]:
    """
    Split a text into lines as editors and ``sed`` count them, at line feeds only.

    ``str.splitlines`` also splits at form feeds and other rare characters, which would
    put every later line number out.
    """
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    return [line.rstrip("\r") for line in lines]


def _outside_fences(text: str) -> list[tuple[int, str]]:
    """
    Return the numbered lines of ``text`` that are not inside a fenced code block.

    A fence is closed only by a bare fence of the same character that is at least as
    long, so a block that shows another block inside it is skipped whole.
    """
    kept: list[tuple[int, str]] = []
    fence = ""
    for number, line in enumerate(_lines(text), start=1):
        match = CODE_FENCE.match(line)
        if match and not fence:
            fence = match.group(1)
        elif match and match.group(1).startswith(fence) and not match.group(2).strip():
            fence = ""
        elif not fence:
            kept.append((number, line))
    return kept


def sections(text: str) -> list[Section]:
    """Return every section of a Markdown text: each runs to the next heading as high."""
    found: list[tuple[int, int, str]] = []
    for number, line in _outside_fences(text):
        match = HEADING.match(line)
        if match:
            found.append((number, len(match.group(1)), match.group(2)))
    total = len(_lines(text))
    return [
        Section(
            level,
            heading,
            first,
            next((n - 1 for n, other, _ in found[i + 1 :] if other <= level), total),
        )
        for i, (first, level, heading) in enumerate(found)
    ]


def _end_date(start: date, rest: str) -> date:
    """Return the last day named in a dated heading, given its first day and what follows."""
    try:
        match = RANGE_END.match(rest)
        if match:
            year = match.group(1) or match.group(2)
            month, day = int(match.group(3)), int(match.group(4))
            if year:
                end = date(int(year), month, day)
            else:
                new_year = (start.month, month) == (12, 1)
                end = date(start.year + new_year, month, day)
        else:
            match = RANGE_END_DAY.match(rest)
            end = start.replace(day=int(match.group(1))) if match else start
    except ValueError:
        return start
    return max(start, end)


def latest_entry(found: list[Section], today: date) -> Entry | None:
    """
    Return the newest dated entry among a continuity log's sections.

    The newest is the one whose session ended last, wherever it sits in the file. Among
    entries that ended on the same day the first in the file wins, as the newest goes at
    the top. A date still to come is a plan or a slip, not a session; one day of grace
    covers a log written in a time zone ahead of this machine's.
    """
    limit = today + timedelta(days=1)
    best: Entry | None = None
    for section in found:
        match = DATED.match(section.heading)
        if not match or not 2 <= section.level <= 4:
            continue
        try:
            start = date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except ValueError:
            continue
        when = _end_date(start, match.group(4))
        if when > limit:
            when = start
        if when > limit:
            continue
        if best is None or when > best.when:
            best = Entry(when, section)
    return best


def where(section: Section) -> str:
    """Say which lines to read for a section: all of them, or the opening of a long one."""
    if section.last - section.first < LONG_SECTION:
        return f"lines {section.first} to {section.last}"
    opening = section.first + OPENING - 1
    return (
        f"lines {section.first} to {opening} "
        f"(the opening of a long section that ends at line {section.last})"
    )


def start_here(found: list[Section]) -> Section | None:
    """Return the first section headed START HERE that is not marked done or superseded."""
    for section in found:
        if START_HERE.search(section.heading) and not SPENT.search(section.heading):
            return section
    return None


def observation_numbers(notes_text: str) -> list[int]:
    """Return the numbers of the observations in a working-notes file, in file order."""
    numbers: list[int] = []
    for _, line in _outside_fences(notes_text):
        match = OBSERVATION.match(line)
        if match:
            numbers.append(int(match.group(1)))
    return numbers


def age(when: date, today: date) -> str:
    """Describe how long ago a date was."""
    days = (today - when).days
    if days <= 0:
        return "today"
    if days == 1:
        return "yesterday"
    return f"{days} days ago"


def _git(folder: Path, *args: str, timeout: int = GIT_TIMEOUT) -> str | None:
    """
    Run a Git command in ``folder`` and return its trimmed output.

    Returns None when Git is missing, the command fails, or it runs out of
    time. Git is told never to prompt, so a remote that wants a password
    fails at once and does not hold the session.
    """
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env.setdefault("GIT_SSH_COMMAND", "ssh -o BatchMode=yes -o ConnectTimeout=4")
    try:
        done = subprocess.run(
            ["git", "-C", str(folder), *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    return done.stdout.strip()


def git_state(folder: Path, fetch: bool = True) -> str:
    """
    Describe a project's Git state in one phrase, or return an empty string.

    Covers the branch, the number of uncommitted paths, and, when the branch
    tracks a remote one, how far it is ahead and behind after a fetch.
    """
    if _git(folder, "rev-parse", "--is-inside-work-tree") != "true":
        return ""
    branch = _git(folder, "branch", "--show-current") or "detached HEAD"
    parts = [f"branch {branch}"]

    changed = _git(folder, "status", "--porcelain")
    if changed is not None:
        count = len([line for line in changed.splitlines() if line.strip()])
        parts.append("clean" if count == 0 else f"{count} uncommitted")

    upstream = _git(folder, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
    if not upstream:
        parts.append("no remote branch")
        return " | ".join(parts)

    fetched = fetch and _git(folder, "fetch", "--quiet", timeout=FETCH_TIMEOUT) is not None
    counts = _git(folder, "rev-list", "--left-right", "--count", f"HEAD...{upstream}")
    if counts and len(counts.split()) == 2:
        ahead, behind = (int(n) for n in counts.split())
        if ahead == 0 and behind == 0:
            position = f"level with {upstream}"
        elif ahead and behind:
            position = f"{behind} behind and {ahead} ahead of {upstream}"
        elif behind:
            position = f"{behind} behind {upstream}"
        else:
            position = f"{ahead} ahead of {upstream}"
        if not fetched:
            position += " (remote not checked just now)"
        parts.append(position)
    return " | ".join(parts)


def status(
    project: Path,
    today: date,
    environ: dict[str, str] | None = None,
    fetch: bool = True,
) -> str:
    """Build the status text for a project, or an empty string when it has no continuity log."""
    continuity_rel = option("CONTINUITY_FILE", environ)
    continuity_text = read(project / continuity_rel)
    if not continuity_text:
        return ""

    lines = ["# Session continuity", ""]
    state = git_state(project, fetch=fetch)
    lines.append(f"Project: {project.name} | {state or 'not a Git repository'}")

    found = sections(continuity_text)
    entry = latest_entry(found, today)
    beacon = start_here(found)
    if entry and beacon == entry.section:
        beacon = None  # one section is both; naming it once is enough
    if entry:
        section = entry.section
        lines.append(
            f"Continuity log: {continuity_rel} | latest entry {age(entry.when, today)}, "
            f"{where(section)}: {section.heading}"
        )
    else:
        lines.append(f"Continuity log: {continuity_rel} | no dated entry yet")
    if beacon:
        lines.append(f"Start here: {continuity_rel}, {where(beacon)}: {beacon.heading}")

    notes_rel = option("WORKING_NOTES_FILE", environ)
    notes_text = read(project / notes_rel)
    if notes_text:
        numbers = observation_numbers(notes_text)
        if numbers:
            count = len(numbers)
            lines.append(
                f"Working notes: {notes_rel} | {count} observation{'s' if count != 1 else ''}, "
                f"highest number {max(numbers)}"
            )
        else:
            lines.append(f"Working notes: {notes_rel} | no numbered observations")

    scratchpad = option("SCRATCHPAD_PATH", environ)
    has_scratchpad = Path(scratchpad).expanduser().is_file()
    if has_scratchpad:
        lines.append(f"Scratchpad: {scratchpad}")

    first = ["the START HERE section"] if beacon else []
    if entry:
        first.append("the latest continuity entry")
    elif not beacon:
        first.append("the continuity log")
    if has_scratchpad:
        first.append("the scratchpad")
    lines.append("")
    lines.append(
        "Before starting work, read "
        + ", then ".join(first)
        + "."
        + (" Where the first two differ, the newer one holds." if beacon and entry else "")
    )
    return "\n".join(lines)


def main() -> int:
    """Print the status; never fail the session."""
    try:
        text = status(project_dir(), date.today())
        if text:
            print(text)
    except Exception:  # noqa: BLE001 - a status line must never break session start
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
