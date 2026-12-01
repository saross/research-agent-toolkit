#!/usr/bin/env python3
"""
session_status.py
=================

Prints a short continuity status at the start of a Claude Code session: the
project's Git state, the latest entry in its continuity log, the size of its
working notes, and where the scratchpad is. Claude Code adds a SessionStart
hook's standard output to the model's context, so the assistant begins each
session knowing where the last one stopped and what to read first.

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
from datetime import date
from pathlib import Path

DEFAULTS = {
    "CONTINUITY_FILE": "wiki/continuity.md",
    "WORKING_NOTES_FILE": "wiki/working-notes.md",
    "SCRATCHPAD_PATH": "~/notes/scratchpad.md",
}
OPTION_PREFIX = "CLAUDE_PLUGIN_OPTION_"

# Seconds allowed for the fetch, and for each local Git query.
FETCH_TIMEOUT = 5
GIT_TIMEOUT = 3

# A dated heading in the continuity log: "## 2026-01-12 ..." at any level from 2 to 4.
DATED_HEADING = re.compile(r"^(#{2,4})\s+(\d{4})-(\d{2})-(\d{2})\b(.*)$")
# A numbered observation in the working notes: "## Obs 12 ..." or "## Observation 12 ...".
OBSERVATION = re.compile(r"^#{2,4}\s+Obs(?:ervation)?\s+(\d+)\b", re.IGNORECASE)
CODE_FENCE = re.compile(r"^\s*(```|~~~)")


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
    """Return a file's text, or an empty string when it cannot be read."""
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def _outside_fences(text: str) -> list[str]:
    """Return the lines of ``text`` that are not inside a fenced code block."""
    kept: list[str] = []
    fenced = False
    for line in text.splitlines():
        if CODE_FENCE.match(line):
            fenced = not fenced
            continue
        if not fenced:
            kept.append(line)
    return kept


def latest_entry(continuity_text: str) -> tuple[date, str] | None:
    """
    Return the date and heading text of the newest dated entry in a continuity log.

    The newest is the latest date, wherever it sits in the file, so the result
    is right whether the log grows upwards or downwards. Among entries with the
    same date, the first in the file wins.
    """
    best: tuple[date, str] | None = None
    for line in _outside_fences(continuity_text):
        match = DATED_HEADING.match(line)
        if not match:
            continue
        try:
            when = date(int(match.group(2)), int(match.group(3)), int(match.group(4)))
        except ValueError:
            continue
        if best is None or when > best[0]:
            heading = line.lstrip("#").strip()
            best = (when, heading)
    return best


def observation_numbers(notes_text: str) -> list[int]:
    """Return the numbers of the observations in a working-notes file, in file order."""
    numbers: list[int] = []
    for line in _outside_fences(notes_text):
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

    entry = latest_entry(continuity_text)
    if entry:
        when, heading = entry
        lines.append(
            f"Continuity log: {continuity_rel} | latest entry {age(when, today)}: {heading}"
        )
    else:
        lines.append(f"Continuity log: {continuity_rel} | no dated entry yet")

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
            lines.append(f"Working notes: {notes_rel} | no observations yet")

    scratchpad = option("SCRATCHPAD_PATH", environ)
    has_scratchpad = Path(scratchpad).expanduser().is_file()
    if has_scratchpad:
        lines.append(f"Scratchpad: {scratchpad}")

    lines.append("")
    lines.append(
        "Before starting work, read the latest continuity entry"
        + (" and the scratchpad." if has_scratchpad else ".")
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
