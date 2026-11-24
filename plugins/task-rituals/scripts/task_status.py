#!/usr/bin/env python3
"""
task_status.py
==============

Prints a short task status at the start of a Claude Code session: each focus
slot with its days in focus and deadline, and the size of the inbox and the
waiting-for list. Claude Code adds a SessionStart hook's standard output to
the model's context, so the assistant begins each session knowing what is in
hand.

The task folder is read from the plugin option ``tasks_dir``, which Claude
Code exports to hook processes as ``CLAUDE_PLUGIN_OPTION_TASKS_DIR``. When the
option is unset or empty, the folder is ``~/task-system``. When the folder has
no ``FOCUS.md``, the script prints nothing, so a machine that has not run the
plugin's ``init`` command sees no noise.

The script never fails a session: any error is swallowed and it exits 0.
Standard library only.
"""

from __future__ import annotations

import os
import re
import sys
from datetime import date, timedelta
from pathlib import Path

DEFAULT_DIR = "~/task-system"
OPTION_ENV = "CLAUDE_PLUGIN_OPTION_TASKS_DIR"

SLOT_HEADING = re.compile(r"^##\s+Slot\s+(\d+):\s*(.*?)\s*$")
FIELD = re.compile(r"^-\s+\*\*(Started|Deadline):\*\*\s*(.*?)\s*$")
ISO_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)


def tasks_dir(environ: dict[str, str] | None = None) -> Path:
    """Return the task folder: the plugin option if set, else the default."""
    env = os.environ if environ is None else environ
    value = env.get(OPTION_ENV, "").strip()
    # An unset option can arrive as an unfilled placeholder; treat it as unset.
    if not value or value.startswith("${"):
        value = DEFAULT_DIR
    return Path(value).expanduser()


def parse_date(text: str) -> date | None:
    """Return the first ISO date in ``text``, or None when there is none."""
    match = ISO_DATE.search(text)
    if not match:
        return None
    try:
        return date(*(int(part) for part in match.groups()))
    except ValueError:
        return None


def days_in_focus(started: date, today: date, count_weekends: bool) -> int:
    """
    Count days in focus, with the start day as day 1.

    Weekend days are skipped unless ``count_weekends`` is true, so a task
    queued on a Saturday reads as day 1 on the Monday.
    """
    if started > today:
        return 0
    if count_weekends:
        return (today - started).days + 1
    days = 0
    current = started
    while current <= today:
        if current.weekday() < 5:
            days += 1
        current += timedelta(days=1)
    return max(days, 1)


def parse_slots(focus_text: str) -> list[dict[str, str]]:
    """
    Read the focus slots from the text of ``FOCUS.md``.

    Each slot is a ``## Slot N: <task>`` heading; the ``Started`` and
    ``Deadline`` fields are read from the lines up to the next heading.
    HTML comments are removed first, so the commented example in the
    template is not read as a slot.
    """
    slots: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    for line in COMMENT.sub("", focus_text).splitlines():
        heading = SLOT_HEADING.match(line)
        if heading:
            current = {"number": heading.group(1), "name": heading.group(2)}
            slots.append(current)
            continue
        if line.startswith("## "):
            current = None
            continue
        if current is not None:
            field = FIELD.match(line)
            if field and field.group(1).lower() not in current:
                current[field.group(1).lower()] = field.group(2)
    return slots


def read_setting(system_text: str, name: str, default: str) -> str:
    """Return the Current value of a parameter row in ``SYSTEM.md``."""
    for line in system_text.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) >= 2 and cells[0] == name:
            return cells[1] or default
    return default


def deadline_status(deadline: date, today: date) -> str:
    """Describe a deadline relative to today."""
    delta = (deadline - today).days
    if delta > 1:
        return f"in {delta} days"
    if delta == 1:
        return "tomorrow"
    if delta == 0:
        return "TODAY"
    return f"OVERDUE by {-delta} day{'s' if delta < -1 else ''}"


def count_inbox(text: str) -> int:
    """Count open inbox rows."""
    return sum(1 for line in text.splitlines() if line.lstrip().startswith("- [ ]"))


def count_waiting(text: str) -> int:
    """Count waiting-for rows that are neither header, separator, nor struck through."""
    count = 0
    for line in COMMENT.sub("", text).splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        first = stripped.strip("|").split("|")[0].strip()
        if not first or first == "Item" or set(first) <= set("-: "):
            continue
        if first.startswith("~~"):
            continue
        count += 1
    return count


def read(path: Path) -> str:
    """Return a file's text, or an empty string when it cannot be read."""
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def status(folder: Path, today: date) -> str:
    """Build the status text for a task folder, or an empty string when there is none."""
    focus_text = read(folder / "FOCUS.md")
    if not focus_text:
        return ""
    weekends = read_setting(read(folder / "SYSTEM.md"), "count_weekends", "no").lower()
    lines = ["# Task status", "", "Focus:"]
    slots = parse_slots(focus_text)
    if not slots:
        lines.append("  No slots found in FOCUS.md.")
    for slot in slots:
        name = slot["name"] or "[Empty]"
        entry = f"  Slot {slot['number']}: {name}"
        if name != "[Empty]":
            started = parse_date(slot.get("started", ""))
            if started:
                entry += f" (day {days_in_focus(started, today, weekends == 'yes')})"
            deadline = parse_date(slot.get("deadline", ""))
            if deadline:
                entry += f"; deadline {deadline.isoformat()}, {deadline_status(deadline, today)}"
        lines.append(entry)
    inbox = count_inbox(read(folder / "inbox.md"))
    waiting = count_waiting(read(folder / "waiting-for.md"))
    lines.append(f"Inbox: {inbox} item{'s' if inbox != 1 else ''} | Waiting for: {waiting}")
    lines.append("")
    lines.append("Run the stand-up command for the full check.")
    return "\n".join(lines)


def main() -> int:
    """Print the status; never fail the session."""
    try:
        text = status(tasks_dir(), date.today())
        if text:
            print(text)
    except Exception:  # noqa: BLE001 - a status line must never break session start
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
