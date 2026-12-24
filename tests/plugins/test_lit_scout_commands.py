"""
test_lit_scout_commands.py
==========================

Checks on the literature scout's instructions that a slip would break
without any error.

The commands are text that Claude follows, so nothing runs them here. These
tests hold the few parts whose loss goes unnoticed until a long run is
spoilt: files are handed over by path, each run has a folder of its own, and
the slow steps are given time.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[2] / "plugins" / "proposer-verifier"
COMMANDS = ["lit-scout.md", "lit-scout-iterate.md", "lit-scout-verify.md"]
AGENTS = ["lit-scout.md", "lit-scout-verifier.md"]


def _command(name: str) -> str:
    """Return a command file's text."""
    return (PLUGIN / "commands" / name).read_text()


def _flat(text: str) -> str:
    """Return the text with every run of white space as one space."""
    return " ".join(text.split())


@pytest.mark.parametrize("name", COMMANDS)
def test_the_verifier_is_given_paths_not_text(name: str) -> None:
    """A long draft pasted into a prompt or a message loses its middle."""
    text = _command(name)
    prompt = text[text.index("Verify this lit-scout draft for confabulation") :]
    prompt = prompt[: prompt.index("```")]
    assert "draft_path: " in prompt
    assert "output_path: " in prompt
    assert "verbatim" not in prompt


@pytest.mark.parametrize("name", COMMANDS)
def test_each_run_gets_a_folder_from_the_helper(name: str) -> None:
    """The option goes in through a quoted here-document, never as an argument.

    Claude Code puts the user's text in before the shell reads the line, so a
    path with an apostrophe would end a pair of single quotes.
    """
    text = _command(name)
    run = name.removesuffix(".md")
    here = f"loop_tools.py\" new-run {run} <<'RUNS_DIR'\n${{user_config.runs_dir}}\nRUNS_DIR\n"
    assert here in text
    assert text.count("${user_config.runs_dir}") == 1
    assert "/tmp/" not in text


@pytest.mark.parametrize("name", COMMANDS)
def test_every_file_an_agent_wrote_is_checked(name: str) -> None:
    """Draft and report both go through the strict check, and the verdict is counted."""
    flat = _flat(_command(name).replace("\\\n", " "))
    draft = r'check_scout\.py" draft "[^"]*draft[^"]*" "[^"]*claims\.jsonl"'
    report = (
        r'check_scout\.py" report "[^"]*report\.md" "[^"]*draft[^"]*" '
        r'"[^"]*claims\.jsonl" "[^"]*corrections\.jsonl"'
    )
    assert re.search(draft, flat)
    assert re.search(report, flat)
    assert re.search(r'loop_tools\.py" count lit-scout "[^"]*corrections\.jsonl"', flat)
    assert 'loop_tools.py" extract' not in flat


def test_an_imports_output_survives_a_timeout() -> None:
    """It goes straight to files, not through a pipe that closes with the command."""
    flat = _flat(_command("lit-scout-iterate.md").replace("\\\n", " "))
    assert '> "${ITERATE_ROOT}/library-import.md" 2> "${ITERATE_ROOT}/library-import.err"' in flat


@pytest.mark.parametrize("name", AGENTS)
def test_the_agents_write_to_the_path_they_are_given(name: str) -> None:
    """Each writes its file with the Write tool, which it must have."""
    text = (PLUGIN / "agents" / name).read_text()
    front_matter = text.split("---")[1]
    assert re.search(r"^tools:.*\bWrite\b", front_matter, re.MULTILINE)
    assert "`output_path`" in text
    assert "return a short message, not the" in _flat(text)


@pytest.mark.parametrize(
    ("name", "folder"), [("lit-scout.md", "scout-work"), ("lit-scout-verifier.md", "verifier-work")]
)
def test_the_agents_keep_working_files_in_the_run_folder(name: str, folder: str) -> None:
    """Not under /tmp, which a restart clears, and one folder per run, never shared."""
    text = _flat((PLUGIN / "agents" / name).read_text())
    assert "/tmp/" not in text
    assert f"folder named `{folder}` inside the folder that holds `output_path`" in text


@pytest.mark.parametrize(
    ("name", "rule"),
    [
        ("lit-scout-verifier.md", "**Read no other file of the run,** apart from your own working"),
        ("lit-scout-verifier.md", "not the proposer's in `scout-work`, and nothing from another"),
        ("lit-scout-verifier.md", "matches `year`, `year_print`, or `year_online` exactly"),
        (
            "lit-scout-verifier.md",
            "| Exact match with `year`, `year_print`, or `year_online`. Where",
        ),
        ("lit-scout-verifier.md", "Where the row shows two years, both have to be right |"),
        ("lit-scout-verifier.md", "| More than one year from all three, or a wrong online year"),
        ("lit-scout-verifier.md", "`sources_unanswered` names `crossref`, the claim is `unverifi"),
        (
            "lit-scout-verifier.md",
            "if `sources_unanswered` names a source and the claim is **above** every count you "
            "have, and outside the PASS band, the claim is `unverifiable`",
        ),
        ("lit-scout-verifier.md", "**Neither this nor PARTIAL** if the claim is above every count"),
        (
            "prior-art-scout-verifier.md",
            "The year may match `year`, `year_print`, or `year_online`",
        ),
        ("lit-scout.md", "Don't query those three services directly with `curl` or WebFetch"),
        ("lit-scout.md", "`Smith & Jones (2025; online 2024)`"),
        ("lit-scout.md", "The `year` claim's `value` is still `year` alone"),
    ],
)
def test_the_agents_keep_the_rules_that_the_scripts_rely_on(name: str, rule: str) -> None:
    """Only the agents apply these. A slip here makes sound claims fail, or bad ones pass."""
    assert rule in _flat((PLUGIN / "agents" / name).read_text())


@pytest.mark.parametrize("name", COMMANDS)
def test_unchecked_years_in_the_bibliography_are_passed_on(name: str) -> None:
    """The helper says so once, on standard error, and someone cites from the file."""
    assert "says that years were not checked" in _flat(_command(name))


def test_the_users_library_commands_are_given_ten_minutes() -> None:
    """The default of two minutes can stop an import after it has created items."""
    scout = _flat((PLUGIN / "agents" / "lit-scout.md").read_text())
    check = scout[scout.index("If it is set, run it once, after discovery") :][:300]
    iterate = _flat(_command("lit-scout-iterate.md"))
    split = iterate.index("Run the two steps as one command")
    for passage in (check, iterate[split : split + 400]):
        assert "timeout" in passage
        assert "600000 milliseconds" in passage


def test_a_failed_import_keeps_what_it_printed() -> None:
    """An import that stops part-way says which papers it had already created."""
    flat = _flat(_command("lit-scout-iterate.md"))
    failed = flat[flat.index("Library import failed:") :][:300]
    assert "standard output as well" in failed
