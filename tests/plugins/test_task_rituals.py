"""
test_task_rituals.py
====================

Checks for the ``task-rituals`` plugin: the session-start status script, the
plugin's one option, and that every command finds the task folder the same
way.

The status script runs at the start of every session, so its parsing is
tested against the bundled templates and against small hand-written files:
days in focus (with and without weekends), deadline wording, and the inbox
and waiting-for counts.
"""

from __future__ import annotations

import importlib.util
import json
import re
from datetime import date
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[2] / "plugins" / "task-rituals"
COMMANDS = sorted((PLUGIN / "commands").glob("*.md"))


def _load_status():
    """Import the status script as a module, from its path inside the plugin."""
    spec = importlib.util.spec_from_file_location(
        "task_status", PLUGIN / "scripts" / "task_status.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


status = _load_status()

FILLED = """# Current focus

## Slot 1: Send the draft budget to the steering group

- **Project:** programme-setup
- **Started:** 2026-01-12
- **Deadline:** 2026-01-16
- **Done =** the budget sent
- **Next action:** fill in the staffing rows

## Slot 2: [Empty]

## Notes

- **Started:** 2020-01-01
"""


def test_template_focus_has_only_empty_slots() -> None:
    """The commented example in the template is not read as a filled slot."""
    slots = status.parse_slots((PLUGIN / "templates" / "FOCUS.md").read_text())
    assert [slot["name"] for slot in slots] == ["[Empty]", "[Empty]", "[Empty]"]


def test_slots_read_their_own_fields_only() -> None:
    """A slot's fields stop at the next heading."""
    slots = status.parse_slots(FILLED)
    assert slots[0]["started"] == "2026-01-12"
    assert slots[0]["deadline"] == "2026-01-16"
    assert "started" not in slots[1]


@pytest.mark.parametrize(
    ("started", "today", "weekends", "expected"),
    [
        (date(2026, 1, 12), date(2026, 1, 12), False, 1),  # Monday, same day
        (date(2026, 1, 12), date(2026, 1, 16), False, 5),  # Monday to Friday
        (date(2026, 1, 12), date(2026, 1, 19), False, 6),  # across a weekend
        (date(2026, 1, 12), date(2026, 1, 19), True, 8),  # weekends counted
        (date(2026, 1, 10), date(2026, 1, 12), False, 1),  # queued on a Saturday
        (date(2026, 1, 20), date(2026, 1, 12), False, 0),  # starts in the future
    ],
)
def test_days_in_focus(started: date, today: date, weekends: bool, expected: int) -> None:
    """Days in focus count the start day as day 1 and skip weekends unless asked."""
    assert status.days_in_focus(started, today, weekends) == expected


@pytest.mark.parametrize(
    ("deadline", "expected"),
    [
        (date(2026, 1, 16), "in 4 days"),
        (date(2026, 1, 13), "tomorrow"),
        (date(2026, 1, 12), "TODAY"),
        (date(2026, 1, 11), "OVERDUE by 1 day"),
        (date(2026, 1, 9), "OVERDUE by 3 days"),
    ],
)
def test_deadline_status(deadline: date, expected: str) -> None:
    """Deadlines are described relative to today."""
    assert status.deadline_status(deadline, date(2026, 1, 12)) == expected


def test_counts() -> None:
    """Open inbox rows and live waiting-for rows are counted; the rest are not."""
    inbox = "# Inbox\n\n- [ ] 2026-01-12 09:00 | one\n- [x] done\n- [ ] 2026-01-12 10:00 | two\n"
    waiting = (
        "| Item | Waiting on | Since | Last followed up | Next action if no response |\n"
        "|------|------------|-------|------------------|----------------------------|\n"
        "| Budget figures | HR | 2026-01-10 | — | Ask again Friday |\n"
        "| ~~Room booking~~ resolved 2026-01-11 | Facilities | 2026-01-08 | — | — |\n"
    )
    assert status.count_inbox(inbox) == 2
    assert status.count_waiting(waiting) == 1
    assert status.count_waiting((PLUGIN / "templates" / "waiting-for.md").read_text()) == 0


def test_status_text(tmp_path: Path) -> None:
    """The whole status reads a folder and reports slots, deadline, and counts."""
    (tmp_path / "FOCUS.md").write_text(FILLED)
    (tmp_path / "inbox.md").write_text("- [ ] 2026-01-12 09:00 | one\n")
    text = status.status(tmp_path, date(2026, 1, 14))
    assert "Slot 1: Send the draft budget to the steering group (day 3)" in text
    assert "deadline 2026-01-16, in 2 days" in text
    assert "Slot 2: [Empty]" in text
    assert "Inbox: 1 item | Waiting for: 0" in text


def test_no_folder_prints_nothing(tmp_path: Path) -> None:
    """A machine without a task folder sees no output."""
    assert status.status(tmp_path / "absent", date(2026, 1, 14)) == ""


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("", "task-system"),
        ("   ", "task-system"),
        ("${user_config.tasks_dir}", "task-system"),
        ("/srv/tasks", "tasks"),
    ],
)
def test_tasks_dir_falls_back(value: str, expected: str) -> None:
    """An unset, empty, or unfilled option means the default folder."""
    assert status.tasks_dir({status.OPTION_ENV: value}).name == expected


def test_manifest_declares_the_one_option() -> None:
    """The plugin has exactly the option the commands and the hook read."""
    manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())
    assert set(manifest["userConfig"]) == {"tasks_dir"}


@pytest.mark.parametrize("command", COMMANDS, ids=lambda p: p.name)
def test_every_command_finds_the_folder_the_same_way(command: Path) -> None:
    """Each command carries the shared section, word for word, and a description."""
    section = re.search(
        r"## Find the task folder\n.*?Below, \*\*TASKS\*\* means this folder\.",
        (PLUGIN / "commands" / "track.md").read_text(),
        re.DOTALL,
    )
    assert section, "track.md lost its own section"
    text = command.read_text()
    assert section.group(0) in text
    assert re.search(r"^description: \S", text, re.MULTILINE)


def test_templates_cover_the_layout() -> None:
    """Every task file the layout reference names at the top level has a template."""
    layout = (PLUGIN / "reference" / "layout.md").read_text()
    named = set(re.findall(r"^\| `([A-Za-z-]+\.md)` \|", layout, re.MULTILINE))
    present = {p.name for p in (PLUGIN / "templates").glob("*.md")}
    assert named and named == present


def _flat(path: Path) -> str:
    """Return a file's text with every run of white space as one space."""
    return " ".join(path.read_text().split())


def test_reading_calendar_and_mail_is_off_until_chosen() -> None:
    """Both rows start empty, and the stand-up treats an empty or missing row as no.

    A connected account isn't permission: it may have been connected for
    something else, and it may hold messages from HR or a doctor.
    """
    system = (PLUGIN / "templates" / "SYSTEM.md").read_text()
    standup = _flat(PLUGIN / "commands" / "standup.md")
    for name in ("standup_calendars", "standup_mail"):
        assert f"| {name} | — | — |" in system
        assert f"`{name}`" in standup
        assert f"`{name}`" in _flat(PLUGIN / "README.md")
    assert "Where a row is missing, or holds nothing or a dash, don't read that one" in standup
    assert "a connected account isn't permission" in standup


def test_private_senders_stay_out_of_the_saved_stand_up() -> None:
    """The trial's saved file named a clinic. The rule and the template both forbid it."""
    standup = _flat(PLUGIN / "commands" / "standup.md")
    assert "write how many messages, not who sent them" in standup
    assert "a new date for a task already in them, under the name it has there" in standup
    assert "less anything private" in standup
    assert '"N messages left unopened"' in standup


def test_the_readme_does_not_promise_read_only_access() -> None:
    """Only instructions keep the stand-up from changing mail, and the README says so."""
    readme = _flat(PLUGIN / "README.md")
    assert "The plugin can't enforce read-only access" in readme
    assert "it changes nothing in them" not in readme
    assert "never a private sender's name" not in readme


def test_the_retro_leaves_the_users_accounts_alone() -> None:
    """Tuning them would copy account names into the report and the change log."""
    retro = _flat(PLUGIN / "commands" / "retro.md")
    assert "Leave out `standup_calendars` and `standup_mail`" in retro
    assert "without the old or new names" in retro
