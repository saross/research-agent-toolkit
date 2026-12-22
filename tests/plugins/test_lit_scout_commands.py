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
    """The option goes to the helper quoted, so that an unset one reaches it whole."""
    text = _command(name)
    run = name.removesuffix(".md")
    assert f"loop_tools.py\" new-run {run} '${{user_config.runs_dir}}'" in text
    assert "/tmp/" not in text


@pytest.mark.parametrize("name", COMMANDS)
def test_every_file_an_agent_wrote_is_checked(name: str) -> None:
    """The verifier's block is extracted, which fails on a report cut short."""
    flat = _flat(_command(name).replace("\\\n", " "))
    assert re.search(r'loop_tools\.py" extract "[^"]*report\.md" "corrections\.jsonl"', flat)
    if name != "lit-scout-verify.md":
        assert re.search(r'loop_tools\.py" extract "[^"]*draft\.md" "claims\.jsonl"', flat)


@pytest.mark.parametrize("name", AGENTS)
def test_the_agents_write_to_the_path_they_are_given(name: str) -> None:
    """Each writes its file with the Write tool, which it must have."""
    text = (PLUGIN / "agents" / name).read_text()
    front_matter = text.split("---")[1]
    assert re.search(r"^tools:.*\bWrite\b", front_matter, re.MULTILINE)
    assert "`output_path`" in text
    assert "return a short message, not the" in _flat(text)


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
