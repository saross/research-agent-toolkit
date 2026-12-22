"""
test_session_continuity.py
==========================

Checks for the ``session-continuity`` plugin: the session-start status script,
the plugin's options, and that every command finds its files the same way.

The status script runs at the start of every session, so its parsing is tested
against the bundled templates and against small hand-written files: the latest
dated entry in a continuity log, the observation numbers in working notes, the
wording for a date's age, and the Git line for a real temporary repository.

The observations register is an instruction to the model, not code, so its
tests check the text: the option's declaration, the rules the handoff command
states, the wording that keeps the third-party rule off the user, the escape
to the full register, the README, and the version.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
from datetime import date
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[2] / "plugins" / "session-continuity"
MARKETPLACE = PLUGIN.parents[1] / ".claude-plugin" / "marketplace.json"
COMMANDS = sorted((PLUGIN / "commands").glob("*.md"))
OPTIONS = {
    "continuity_file",
    "working_notes_file",
    "scratchpad_path",
    "observations_dir",
    "observations_register",
}

# The professional register's rules, as the handoff command states them. Each phrase is
# checked with line breaks folded to spaces, so rewrapping the command does not break the test.
PROFESSIONAL_RULES = (
    "Write the pattern and the lesson in general terms.",
    "Do not retell which document, meeting, or decision the incident was.",
    "Name no third party (anyone other than the user and you); use a role only where one is "
    "needed.",
    "Do not assess any third party's competence, temperament, or conduct, named or not.",
    "No security detail: findings, hostnames, account names, access arrangements, or where "
    "credentials live.",
    "No confidential substance: figures, prices, contract or funding terms, client or partner "
    "status, or unpublished decisions.",
    "Nothing about the user's state beyond a generic energy level",
    "No mood, stress, confidence, health, or life outside the work. Working preferences are fine.",
    "A lesson that cannot be written within these rules stays out of the files. Say it in your "
    "closing message instead",
)


def _flat(path: Path) -> str:
    """Return a file's text with every run of whitespace folded to one space."""
    return " ".join(path.read_text().split())


def _load_status():
    """Import the status script as a module, from its path inside the plugin."""
    spec = importlib.util.spec_from_file_location(
        "session_status", PLUGIN / "scripts" / "session_status.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


status = _load_status()

LOG = """# Continuity log

## 2026-01-12 (Mon): budget draft sent; staffing rows still open

- **Done:** the draft went out.

```markdown
## 2030-01-01 an example inside a code block, not an entry
```

### 2026-01-09 (Fri): first pass

- **Next:** ask finance.

## Not a dated heading
"""

NOTES = """# Working notes

## Obs 1 (2026-01-08): first

## Obs 2 (2026-01-09): second

### Observation 7 (2026-01-12): numbered out of step

```markdown
## Obs 99 an example inside a code block
```
"""


def _git(folder: Path, *args: str) -> None:
    """Run a Git command in a test repository, with a fixed identity."""
    subprocess.run(
        [
            "git",
            "-C",
            str(folder),
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "-c",
            "commit.gpgsign=false",
            *args,
        ],
        check=True,
        capture_output=True,
    )


def _latest(text: str):
    """Return the newest dated entry of a continuity log given as text."""
    return status.latest_entry(status.sections(text), date(2026, 3, 1))


def _start(text: str):
    """Return the START HERE section of a continuity log given as text."""
    return status.start_here(status.sections(text))


def test_latest_entry_is_the_newest_date_outside_code_blocks() -> None:
    """The newest dated heading wins; headings inside fenced examples are ignored."""
    when, section = _latest(LOG)
    assert when == date(2026, 1, 12)
    assert section.heading == "2026-01-12 (Mon): budget draft sent; staffing rows still open"


def test_a_section_runs_to_the_next_heading_as_high() -> None:
    """The line numbers are the file's own, and a deeper heading does not end a section."""
    text = "# Log\n\n## 2026-01-12: a\n\n### detail\n\ntext\n\n## 2026-01-09: b\n\nend\n"
    newest = _latest(text).section
    assert (newest.first, newest.last) == (3, 8)
    assert text.splitlines()[newest.first - 1] == "## 2026-01-12: a"
    # The last section ends with the file.
    assert status.sections(text)[-1][2:] == (9, 11)


@pytest.mark.parametrize(
    ("text", "first", "last"),
    [
        ("## 2026-01-12: a\n\nx\n\n# Archive\n\n## 2025-01-01: b\n", 1, 4),
        ("## 2026-01-12: a\n#42 is fixed\nmore\n", 1, 3),
        # Line feeds only, as editors and sed count: not form feeds or Unicode separators.
        ("one\x0ctwo\u2028three\n## 2026-01-12: a\r\nx\r\n", 2, 3),
    ],
)
def test_where_a_section_ends(text: str, first: int, last: int) -> None:
    """A higher heading ends a section, a line that only looks like one does not."""
    newest = _latest(text).section
    assert (newest.heading, newest.first, newest.last) == ("2026-01-12: a", first, last)


@pytest.mark.parametrize(
    "block",
    [
        "````markdown\n```text\n```\n## 2026-02-01: shown\n````",
        "~~~\n## 2026-02-01: shown\n~~~",
        "  ```markdown\n## 2026-02-01: shown\n  ```",
        "```markdown\n```python\n## 2026-02-01: shown\n```",
    ],
)
def test_headings_in_a_code_block_are_not_entries(block: str) -> None:
    """Every kind of fence hides what it shows, and closes only on its own kind."""
    assert _latest(f"{block}\n\n## 2026-01-12: real\n").when == date(2026, 1, 12)


@pytest.mark.parametrize("line", ["```x``` is inline code", "    ```"])
def test_a_line_that_is_not_a_fence_hides_nothing(line: str) -> None:
    """Inline code and an indented block do not swallow the entries below them."""
    assert _latest(f"{line}\n\n## 2026-01-12: real\n").when == date(2026, 1, 12)


def test_only_headings_of_levels_two_to_four_are_entries() -> None:
    """A dated title, or a dated heading deep inside an entry, is not an entry."""
    text = "# 2026-02-01 title\n\n## 2026-01-12: real\n\n##### 2026-02-02 detail\n"
    assert _latest(text).when == date(2026, 1, 12)


@pytest.mark.parametrize(
    ("heading", "ended"),
    [
        ("2026-01-10→12 (Sat): a", date(2026, 1, 12)),
        ("2026-01-10→01-12 (Sat): a", date(2026, 1, 12)),
        ("2026-01-30 → 02-02 — a", date(2026, 2, 2)),
        ("2026-01-10 -> 2026-01-12: a", date(2026, 1, 12)),
        ("2026-01-10 (late) to 2026-01-12: a", date(2026, 1, 12)),
        ("2026-01-10/12: a", date(2026, 1, 12)),
        ("2026-01-10–12: a", date(2026, 1, 12)),
        ("2026-01-10–01-12: a", date(2026, 1, 12)),
        ("2026-01-10/01-12: a", date(2026, 1, 12)),
        ("2025-12-30→01-02: over the new year", date(2026, 1, 2)),
        # Not ranges: a title that starts with a number, and dates that cannot be.
        ("2026-01-10 – 14 rows filled", date(2026, 1, 10)),
        ("2026-01-10 – 01-14 rows filled", date(2026, 1, 10)),
        ("2026-01-10 / 01-14 rows filled", date(2026, 1, 10)),
        ("2026-01-10 to 01-14 people", date(2026, 1, 10)),
        ("2026-01-10→01-10: a", date(2026, 1, 10)),
        # Slips: an end before the start, and an end still to come.
        ("2026-01-10 → 01-08: a", date(2026, 1, 10)),
        ("2026-01-10→12-14: a", date(2026, 1, 10)),
        ("2026-01-10: to 2026-01-20 and beyond", date(2026, 1, 10)),
        ("2026-01-10→99: a", date(2026, 1, 10)),
        ("2026-01-10→04: a", date(2026, 1, 10)),
    ],
)
def test_an_entry_is_dated_by_the_day_its_session_ended(heading: str, ended: date) -> None:
    """A session that ran over several days counts from its last day."""
    assert _latest(f"## {heading}\n").when == ended


def test_the_entry_that_ended_last_is_the_newest() -> None:
    """A long session that closed today beats a later start that closed earlier."""
    text = "## 2026-01-11: short\n\n## 2026-01-08→12: long\n"
    assert _latest(text).section.heading == "2026-01-08→12: long"


def test_the_first_of_two_entries_on_one_day_wins() -> None:
    """The newest goes at the top, so the first in the file is the later session."""
    text = "## 2026-01-12 (late): b\n\n## 2026-01-12: a\n"
    assert _latest(text).section.heading == "2026-01-12 (late): b"


def test_a_date_to_come_is_not_the_latest_entry() -> None:
    """A planned date is passed over; tomorrow's is allowed, for another time zone."""
    found = status.sections("## 2026-02-01: board\n\n## 2026-01-12: real\n")
    assert status.latest_entry(found, date(2026, 1, 12)).when == date(2026, 1, 12)
    assert status.latest_entry(found, date(2026, 1, 31)).when == date(2026, 2, 1)


def test_start_here_skips_spent_sections() -> None:
    """A section marked done or superseded is history, though its heading keeps the words."""
    text = (
        "## [x] 2026-01-09: was START HERE\n\n"
        "## Superseded: START HERE (2026-01-10)\n\n"
        "## START HERE (2026-01-11) [x]\n\n"
        "## RESTART HERE after a crash\n\n"
        "## Where things stand: START HERE (2026-01-12)\n\n"
        "## START HERE, an older one\n"
    )
    assert _start(text).heading == "Where things stand: START HERE (2026-01-12)"
    assert _start("## 2026-01-12: start here tomorrow\n") is None


def test_status_names_the_start_here_section_first(tmp_path: Path) -> None:
    """Both sections are given by line number, and the last line says which to read first."""
    (tmp_path / "wiki").mkdir()
    (tmp_path / "wiki" / "continuity.md").write_text(
        "# Log\n\n## START HERE (2026-01-12)\n\nNext.\n\n## 2026-01-09: first pass\n\nDone.\n"
    )
    env = {"CLAUDE_PLUGIN_OPTION_SCRATCHPAD_PATH": str(tmp_path / "absent.md")}
    text = status.status(tmp_path, date(2026, 1, 13), environ=env, fetch=False)
    assert "latest entry 4 days ago, lines 7 to 9: 2026-01-09: first pass" in text
    assert "Start here: wiki/continuity.md, lines 3 to 6: START HERE (2026-01-12)" in text
    assert "read the START HERE section, then the latest continuity entry." in text
    assert text.endswith("Where the first two differ, the newer one holds.")


def test_status_with_a_start_here_section_and_no_entry(tmp_path: Path) -> None:
    """Only what exists is asked for, and nothing is compared with a missing entry."""
    (tmp_path / "wiki").mkdir()
    (tmp_path / "wiki" / "continuity.md").write_text("# Log\n\n## START HERE\n\nNext.\n")
    env = {"CLAUDE_PLUGIN_OPTION_SCRATCHPAD_PATH": str(tmp_path / "absent.md")}
    text = status.status(tmp_path, date(2026, 1, 13), environ=env, fetch=False)
    assert "no dated entry yet" in text
    assert text.endswith("Before starting work, read the START HERE section.")


def test_a_stray_byte_does_not_cost_the_status(tmp_path: Path) -> None:
    """A byte-order mark, or a byte that is not UTF-8, in either file is survivable."""
    (tmp_path / "wiki").mkdir()
    (tmp_path / "wiki" / "continuity.md").write_bytes(b"\xef\xbb\xbf## 2026-01-12: caf\xe9\n")
    (tmp_path / "wiki" / "working-notes.md").write_bytes(b"## Obs 1 caf\xe9\n")
    text = status.status(tmp_path, date(2026, 1, 13), environ={}, fetch=False)
    assert "latest entry yesterday, lines 1 to 1: 2026-01-12: caf" in text
    assert "1 observation, highest number 1" in text


def test_status_names_a_section_that_is_both_only_once(tmp_path: Path) -> None:
    """A dated START HERE heading is the latest entry, not a second thing to read."""
    (tmp_path / "wiki").mkdir()
    (tmp_path / "wiki" / "continuity.md").write_text("## 2026-01-12: START HERE\n\nNext.\n")
    text = status.status(tmp_path, date(2026, 1, 13), environ={}, fetch=False)
    assert text.count("START HERE") == 1
    assert "read the latest continuity entry" in text


def test_a_long_section_is_read_from_its_opening() -> None:
    """A section too long to read at every start gives its opening lines and says so."""
    edge = status.LONG_SECTION
    assert status.where(status.Section(2, "a", 11, 10 + edge)) == f"lines 11 to {10 + edge}"
    long = status.where(status.Section(2, "a", 11, 11 + edge))
    assert long.startswith(f"lines 11 to {10 + status.OPENING} (the opening")
    assert f"ends at line {11 + edge}" in long


def test_latest_entry_does_not_depend_on_order() -> None:
    """A log that grows downwards gives the same answer as one that grows upwards."""
    reordered = "## 2026-01-09: older\n\n## 2026-01-12: newer\n"
    assert _latest(reordered).when == date(2026, 1, 12)


@pytest.mark.parametrize("text", ["", "# Continuity log\n\nNo entries.\n", "## 2026-13-45 bad\n"])
def test_latest_entry_none_when_no_valid_date(text: str) -> None:
    """No dated heading, or an impossible date, gives no entry."""
    assert _latest(text) is None


def test_observation_numbers() -> None:
    """Both spellings count, at any heading level; fenced examples do not."""
    assert status.observation_numbers(NOTES) == [1, 2, 7]


@pytest.mark.parametrize(
    ("when", "expected"),
    [
        (date(2026, 1, 12), "today"),
        (date(2026, 1, 11), "yesterday"),
        (date(2026, 1, 5), "7 days ago"),
        (date(2026, 1, 20), "today"),
    ],
)
def test_age(when: date, expected: str) -> None:
    """A date's age is worded plainly; a date in the future reads as today."""
    assert status.age(when, date(2026, 1, 12)) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("", "wiki/continuity.md"),
        ("   ", "wiki/continuity.md"),
        ("${user_config.continuity_file}", "wiki/continuity.md"),
        ("docs/log.md", "docs/log.md"),
    ],
)
def test_option_falls_back(value: str, expected: str) -> None:
    """An empty option, or an unfilled placeholder, gives the default."""
    env = {"CLAUDE_PLUGIN_OPTION_CONTINUITY_FILE": value}
    assert status.option("CONTINUITY_FILE", env) == expected


def test_no_continuity_log_prints_nothing(tmp_path: Path) -> None:
    """A project that has not been set up sees no status at all."""
    assert status.status(tmp_path, date(2026, 1, 12), environ={}, fetch=False) == ""


def test_status_text_without_git(tmp_path: Path) -> None:
    """The status names the latest entry, counts the notes, and points at the scratchpad."""
    (tmp_path / "wiki").mkdir()
    (tmp_path / "wiki" / "continuity.md").write_text(LOG)
    (tmp_path / "wiki" / "working-notes.md").write_text(NOTES)
    scratchpad = tmp_path / "scratchpad.md"
    scratchpad.write_text("# Scratchpad\n")
    env = {"CLAUDE_PLUGIN_OPTION_SCRATCHPAD_PATH": str(scratchpad)}

    text = status.status(tmp_path, date(2026, 1, 13), environ=env, fetch=False)

    assert f"Project: {tmp_path.name} | not a Git repository" in text
    assert "latest entry yesterday, lines 3 to 14: 2026-01-12 (Mon): budget draft sent" in text
    assert "Working notes: wiki/working-notes.md | 3 observations, highest number 7" in text
    assert f"Scratchpad: {scratchpad}" in text
    assert text.endswith("read the latest continuity entry, then the scratchpad.")


def test_status_text_from_the_templates(tmp_path: Path) -> None:
    """The empty templates give a status that says nothing has been written yet."""
    (tmp_path / "wiki").mkdir()
    for name in ("continuity.md", "working-notes.md"):
        (tmp_path / "wiki" / name).write_text((PLUGIN / "templates" / name).read_text())
    env = {"CLAUDE_PLUGIN_OPTION_SCRATCHPAD_PATH": str(tmp_path / "absent.md")}

    text = status.status(tmp_path, date(2026, 1, 13), environ=env, fetch=False)

    assert "Continuity log: wiki/continuity.md | no dated entry yet" in text
    assert "Working notes: wiki/working-notes.md | no numbered observations" in text
    assert "Scratchpad:" not in text
    assert text.endswith("read the continuity log.")


def test_git_state_of_a_repository_without_a_remote(tmp_path: Path) -> None:
    """A fresh repository reports its branch and its uncommitted paths, and no remote."""
    _git(tmp_path, "init", "--quiet", "--initial-branch=main")
    (tmp_path / "a.txt").write_text("one\n")
    assert (
        status.git_state(tmp_path, fetch=False) == "branch main | 1 uncommitted | no remote branch"
    )

    _git(tmp_path, "add", "a.txt")
    _git(tmp_path, "commit", "--quiet", "-m", "first")
    assert status.git_state(tmp_path, fetch=False) == "branch main | clean | no remote branch"


def test_git_state_against_a_remote(tmp_path: Path) -> None:
    """Ahead and behind are counted against the tracked branch after a fetch."""
    remote = tmp_path / "remote.git"
    work = tmp_path / "work"
    other = tmp_path / "other"
    subprocess.run(
        ["git", "init", "--quiet", "--bare", "--initial-branch=main", str(remote)], check=True
    )
    subprocess.run(
        ["git", "clone", "--quiet", str(remote), str(work)], check=True, capture_output=True
    )
    (work / "a.txt").write_text("one\n")
    _git(work, "add", "a.txt")
    _git(work, "commit", "--quiet", "-m", "first")
    _git(work, "push", "--quiet", "-u", "origin", "HEAD:main")
    assert status.git_state(work) == "branch main | clean | level with origin/main"

    # A second clone pushes a commit, so the first is now one behind.
    subprocess.run(
        ["git", "clone", "--quiet", str(remote), str(other)], check=True, capture_output=True
    )
    (other / "b.txt").write_text("two\n")
    _git(other, "add", "b.txt")
    _git(other, "commit", "--quiet", "-m", "second")
    _git(other, "push", "--quiet", "origin", "HEAD:main")
    assert status.git_state(work) == "branch main | clean | 1 behind origin/main"

    # Without a fetch the count is stale, and the line says so.
    (work / "c.txt").write_text("three\n")
    _git(work, "add", "c.txt")
    _git(work, "commit", "--quiet", "-m", "third")
    assert status.git_state(work, fetch=False) == (
        "branch main | clean | 1 behind and 1 ahead of origin/main (remote not checked just now)"
    )


def test_git_state_is_empty_outside_a_repository(tmp_path: Path) -> None:
    """A plain folder has no Git line."""
    assert status.git_state(tmp_path, fetch=False) == ""


def _run_hook(project: Path, cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run the command in hooks.json as Claude Code does, for a project folder."""
    hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text())
    return subprocess.run(
        ["bash", "-c", hooks["hooks"]["SessionStart"][0]["hooks"][0]["command"]],
        env={
            "PATH": os.environ["PATH"],
            "HOME": str(cwd),
            "CLAUDE_PLUGIN_ROOT": str(PLUGIN),
            "CLAUDE_PROJECT_DIR": str(project),
        },
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def test_the_hook_prints_the_status_of_the_project(tmp_path: Path) -> None:
    """The real command, run from elsewhere, prints the named project's status."""
    project = tmp_path / "project"
    (project / "wiki").mkdir(parents=True)
    (project / "wiki" / "continuity.md").write_text("## 2026-01-12 (Mon): a\n")
    done = _run_hook(project, tmp_path)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.startswith("# Session continuity\n\nProject: project | ")
    assert "lines 1 to 1: 2026-01-12 (Mon): a" in done.stdout


def test_the_hook_prints_nothing_without_a_log(tmp_path: Path) -> None:
    """Not even a blank line, in a project that has not been set up."""
    done = _run_hook(tmp_path, tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")


def test_main_fetches_and_never_fails(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The hook checks the remote by default, and an error costs the status, not the session."""

    def failing(_project: Path, _today: date, environ: object = None, fetch: bool = True) -> str:
        assert fetch, "the hook must check the remote"
        print("reached")
        raise RuntimeError("broken")

    monkeypatch.setattr(status, "status", failing)
    assert status.main() == 0
    assert capsys.readouterr().out == "reached\n"


def test_manifest_declares_the_options() -> None:
    """The plugin has exactly the options the commands and the hook read."""
    manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())
    assert set(manifest["userConfig"]) == OPTIONS


def test_script_defaults_match_the_manifest_and_the_commands() -> None:
    """The defaults in the script are the ones the manifest and the commands state."""
    manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())
    handoff = (PLUGIN / "commands" / "handoff.md").read_text()
    for name, default in status.DEFAULTS.items():
        assert default in manifest["userConfig"][name.lower()]["description"]
        assert f"`{default}`" in handoff


@pytest.mark.parametrize("command", COMMANDS, ids=lambda p: p.name)
def test_every_command_finds_the_files_the_same_way(command: Path) -> None:
    """Each command carries the shared section, word for word, and a description."""
    section = re.search(
        r"## Find the files\n.*?mean these four\.",
        (PLUGIN / "commands" / "handoff.md").read_text(),
        re.DOTALL,
    )
    assert section, "handoff.md lost its own section"
    text = command.read_text()
    assert section.group(0) in text
    assert re.search(r"^description: \S", text, re.MULTILINE)


def test_templates_cover_the_files_init_creates() -> None:
    """Every template the init command names exists, and no template goes unnamed."""
    init = (PLUGIN / "commands" / "init.md").read_text()
    named = set(re.findall(r"`([a-z-]+\.md)`", init))
    present = {p.name for p in (PLUGIN / "templates").glob("*.md")}
    assert present and present <= named
    assert {"continuity.md", "working-notes.md", "scratchpad.md"} <= present


def test_hook_runs_the_script_that_exists() -> None:
    """The session-start hook names the status script by its real path."""
    hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text())
    command = hooks["hooks"]["SessionStart"][0]["hooks"][0]["command"]
    relative = re.search(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w/.-]+)", command).group(1)
    assert (PLUGIN / relative).is_file()


def test_register_option_offers_two_values_and_defaults_to_professional() -> None:
    """The register is a choice of professional or full, and professional when not chosen."""
    manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())
    spec = manifest["userConfig"]["observations_register"]
    assert spec["type"] == "string"
    assert spec["options"] == ["professional", "full"]
    assert spec["default"] == "professional"
    assert "professional, the default" in spec["description"]


def test_only_handoff_writes_observation_entries() -> None:
    """The register governs the commands that write entries into the observation files.

    `init` copies the empty templates and writes no entries; `observe` writes to the
    working notes. A command that starts writing observation entries must carry the
    register, and this test names it so that it is not missed.
    """
    writers = [
        c.name
        for c in COMMANDS
        if c.name != "init.md" and "assistant-observations.md" in c.read_text()
    ]
    assert writers == ["handoff.md"]


def test_handoff_saves_before_it_asks_and_ends_with_the_prompt() -> None:
    """The continuity entry is safe before the wait, and the resume prompt comes last."""
    handoff = (PLUGIN / "commands" / "handoff.md").read_text()
    steps = re.findall(r"^(\d)\. \*\*(.+?)\*\*", handoff.split("\n## Steps\n")[1], re.MULTILINE)
    titles = [title for _, title in steps][:7]
    assert [number for number, _ in steps][:7] == list("1234567")
    assert titles[1].startswith("Save the continuity entry")
    assert titles[2].startswith("Ask everything at once, then wait")
    assert titles[3].startswith("Record the answers")
    assert titles[4].startswith("Record observations")
    assert titles[6].startswith("Write the resume prompt")


def test_handoff_reads_the_register_and_falls_back_to_professional() -> None:
    """The handoff names the option, and reads any value but `full` as `professional`."""
    handoff = _flat(PLUGIN / "commands" / "handoff.md")
    assert "${user_config.observations_register}" in handoff
    assert (
        "The value is `professional` or `full`. Anything else, including an empty line or an "
        "unfilled placeholder, means `professional`, the default."
    ) in handoff
    assert "Write them in REGISTER" in handoff


@pytest.mark.parametrize("rule", PROFESSIONAL_RULES)
def test_handoff_states_each_professional_rule(rule: str) -> None:
    """Each of the six rules is in the handoff command, word for word."""
    assert rule in _flat(PLUGIN / "commands" / "handoff.md")


def test_third_party_rule_leaves_the_users_own_habits_in() -> None:
    """The naming and assessment rule covers other people, not the user.

    The wording it was adapted from ("No named people", "anyone's competence")
    would also bar the user's own working habits, which the register exists to
    record. Neither phrase may come back.
    """
    handoff = _flat(PLUGIN / "commands" / "handoff.md")
    assert "This rule is about other people" in handoff
    assert "it does not stop you describing the user's own working habits and decisions" in handoff
    assert "No named people" not in handoff
    assert "anyone's competence" not in handoff


def test_handoff_keeps_the_full_register_and_quotes_follow_the_rules() -> None:
    """`full` keeps the earlier behaviour; quoted remarks follow the professional rules."""
    handoff = _flat(PLUGIN / "commands" / "handoff.md")
    assert "**Full.** Write the entries as step 5 describes" in handoff
    assert "This register is for a folder that only the user reads." in handoff
    assert "The rules hold for quotes in `user-observations.md` too" in handoff


def test_readme_documents_every_option_and_the_register() -> None:
    """The README's table lists each option, and the register's default and fallback."""
    readme = _flat(PLUGIN / "README.md")
    for name in OPTIONS:
        assert f"| `{name}` |" in readme
    assert "| `observations_register` | `professional` |" in readme
    assert "Any value other than `full` is read as `professional`." in readme
    assert "record its client and partner relationships by name" in readme


def test_version_agrees_and_includes_the_register() -> None:
    """The manifest's version is the one the marketplace gives, if it gives one.

    The register option arrived in 0.2.0, so the version is at least that.
    """
    version = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())["version"]
    assert tuple(int(n) for n in version.split(".")) >= (0, 2, 0)
    listing = json.loads(MARKETPLACE.read_text())
    entry = next(p for p in listing["plugins"] if p["name"] == "session-continuity")
    assert entry.get("version", version) == version


def test_unanswered_how_to_work_questions_are_never_dropped() -> None:
    """An unanswered how-to-work question is held, as a candidate note is, until answered.

    Version 0.3.0 dropped such a question after a second handoff with no reply.
    Silence is not a no, so neither the handoff nor the protocol may drop a
    question the user has not answered. The fix arrived in 0.3.1.
    """
    handoff = _flat(PLUGIN / "commands" / "handoff.md")
    protocol = _flat(PLUGIN / "reference" / "protocol.md")
    for text in (handoff, protocol):
        assert "Unanswered a second time, it is dropped" not in text
        assert "dropped if that gets no answer" not in text
        assert "is asked again at every handoff until the user answers" in text
    assert "nothing is dropped without a no" in handoff
    version = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())["version"]
    assert tuple(int(n) for n in version.split(".")) >= (0, 3, 1)
