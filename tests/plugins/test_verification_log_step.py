"""
test_verification_log_step.py
=============================

Checks on the step that keeps the user's verification log.

The commands are text that Claude follows, so nothing here can show that it
does. What can be checked is what they tell it to run, and that no way out of
a command goes round the step. A run whose verifier failed used to leave no
record, so a log could not show how often that happens. The shell lines are
taken out of each command and run, with the plugin's example as the user's
command.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[2] / "plugins" / "proposer-verifier"
EXAMPLE = PLUGIN / "examples" / "verification-log.py"
LOOPS = ["lit-scout-iterate.md", "prior-art-scout-iterate.md", "data-profile-iterate.md"]
SINGLE = ["lit-scout.md", "lit-scout-verify.md"]
PASS = '{"claim_id": "a", "status": "pass"}\n'
REASONS = ["error", "timeout", "incomplete", "invalid"]

#: The verifier each command starts, which is the name its record must carry.
VERIFIERS = {
    "lit-scout.md": "lit-scout-verifier",
    "lit-scout-verify.md": "lit-scout-verifier",
    "lit-scout-iterate.md": "lit-scout-verifier",
    "prior-art-scout-iterate.md": "prior-art-scout-verifier",
    "data-profile-iterate.md": "data-profile-verifier",
}


def _command(name: str) -> str:
    """Return a command file's text."""
    return (PLUGIN / "commands" / name).read_text(encoding="utf-8")


def _flat(text: str) -> str:
    """Return the text with every run of white space as one space."""
    return " ".join(text.split())


def _step(name: str) -> str:
    """Return the log step: from its heading to the next one."""
    match = re.search(
        r"^#{3,4} [^\n]*verification log \(optional\)\n(.*?)^#{3,4} ",
        _command(name),
        flags=re.DOTALL | re.IGNORECASE | re.MULTILINE,
    )
    assert match is not None
    return match.group(1)


def _run_step(
    name: str, folder: Path, reason: str | None = None
) -> tuple[subprocess.CompletedProcess, list[str]]:
    """
    Run one of the step's two shell blocks as Claude would, with the example as the command.

    Args:
        name: The command file.
        folder: The run's folder. A loop's verdicts file is in `iter-1` there.
        reason: Why the verifier failed, or None if it gave verdicts.

    Returns:
        The finished process, and the log's rows.
    """
    blocks = re.findall(r"```bash\n(.*?)```", _step(name), flags=re.DOTALL)
    assert len(blocks) == 2
    assert ["verifier-failed-REASON" in block for block in blocks] == [False, True]
    # The commands tell Claude to write these out, since variables don't last between calls.
    lines = blocks[reason is not None].replace("REASON", reason or "")
    lines = lines.replace("${ITERATE_ROOT}", str(folder)).replace("${N}", "1")
    lines = re.sub(r"\bRUN\b", str(folder), lines)
    lines = lines.replace("<the command, exactly as given>", f'"{sys.executable}" "{EXAMPLE}"')
    log = folder.parent / "log.tsv"
    result = subprocess.run(
        ["bash", "-c", lines],
        env={**os.environ, "HOME": str(folder.parent), "PROPOSER_VERIFIER_LOG": str(log)},
        capture_output=True,
        text=True,
    )
    return result, log.read_text(encoding="utf-8").splitlines() if log.exists() else []


def _make_run(name: str, parent: Path) -> tuple[Path, Path]:
    """Make a run's folder as the command would. Return it and the verdicts file's path."""
    folder = parent / "some-run"
    inner = folder / "iter-1" if name in LOOPS else folder
    inner.mkdir(parents=True)
    return folder, inner / "corrections.jsonl"


@pytest.mark.parametrize("name", LOOPS + SINGLE)
@pytest.mark.parametrize("reason", REASONS)
@pytest.mark.parametrize("left", ["", PASS], ids=["nothing-left", "sound-looking-verdicts-left"])
def test_a_failed_verifier_is_recorded_as_failed(
    name: str, reason: str, left: str, tmp_path: Path
) -> None:
    """Whatever it left behind, and without touching that."""
    folder, corrections = _make_run(name, tmp_path)
    if left:
        corrections.write_text(left, encoding="utf-8")
    result, rows = _run_step(name, folder, reason)
    assert result.returncode == 0, result.stderr
    assert len(rows) == 1
    assert f"\tsource={VERIFIERS[name]}\trun=some-run\t" in rows[0]
    assert f"\titeration={'1' if name in LOOPS else '-'}\t" in rows[0]
    assert f"\tfile=failed\treason={reason}\tchecked=0\t" in rows[0]
    assert corrections.exists() == bool(left)
    assert not left or corrections.read_text(encoding="utf-8") == left


@pytest.mark.parametrize("name", LOOPS + SINGLE)
def test_the_same_failure_is_not_recorded_twice(name: str, tmp_path: Path) -> None:
    """More than one passage leads to the step, so a second visit must do nothing."""
    folder, _ = _make_run(name, tmp_path)
    _run_step(name, folder, "timeout")
    result, rows = _run_step(name, folder, "timeout")
    assert result.returncode != 0
    assert len(rows) == 1


@pytest.mark.parametrize("name", LOOPS + SINGLE)
def test_a_stand_in_that_cannot_be_made_records_nothing(name: str, tmp_path: Path) -> None:
    """The verifier's own file is never given in its place."""
    folder, corrections = _make_run(name, tmp_path)
    corrections.write_text(PASS, encoding="utf-8")
    (corrections.parent / "verifier-failed-error.jsonl").mkdir()
    result, rows = _run_step(name, folder, "error")
    assert result.returncode != 0
    assert rows == []


@pytest.mark.parametrize("name", LOOPS + SINGLE)
def test_verdicts_are_recorded_and_left_as_they_were(name: str, tmp_path: Path) -> None:
    """A verifier that found a fault did its work, so this is no failed run."""
    folder, corrections = _make_run(name, tmp_path)
    text = PASS + '{"claim_id": "b", "status": "fail"}\n'
    corrections.write_text(text, encoding="utf-8")
    result, rows = _run_step(name, folder)
    assert result.returncode == 0, result.stderr
    assert corrections.read_text(encoding="utf-8") == text
    assert f"\tsource={VERIFIERS[name]}\t" in rows[0]
    assert "\tfile=complete\treason=-\tchecked=2\tpass=1\tfail=1\t" in rows[0]


@pytest.mark.parametrize("name", LOOPS + SINGLE)
def test_the_reasons_are_those_the_example_knows(name: str) -> None:
    assert re.findall(r"^- `([a-z]+)`: ", _step(name), flags=re.MULTILINE) == REASONS
    known = re.search(r'"verifier-failed-\(([a-z|]+)\)', EXAMPLE.read_text(encoding="utf-8"))
    assert known is not None and known.group(1).split("|") == REASONS


def test_a_missing_summary_is_no_failed_run() -> None:
    """The dataset loop's verdict is counted, and `verdict.md` only explains it."""
    text = _flat(_command("data-profile-iterate.md"))
    assert (
        "If there is no `verdict.md`, say so in the final report. That alone is no failed" in text
    )


@pytest.mark.parametrize("name", LOOPS[1:])
def test_two_runs_never_share_a_folder(name: str) -> None:
    """These two loops name the folder by the second, so making it must fail if it is there."""
    text = _command(name)
    assert re.search(r'(^|&& )mkdir "\$ITERATE_ROOT"$', text, flags=re.MULTILINE)
    assert 'mkdir -p "$ITERATE_ROOT"' not in text


def test_the_dataset_loop_can_record_a_run_that_left_no_folder(tmp_path: Path) -> None:
    """That command leaves the iteration's folder to its agents, who may have failed before it."""
    folder = tmp_path / "some-run"
    folder.mkdir()
    result, rows = _run_step("data-profile-iterate.md", folder, "error")
    assert result.returncode == 0, result.stderr
    assert len(rows) == 1


@pytest.mark.parametrize(
    ("name", "usable"),
    [
        ("lit-scout-iterate.md", "(any `VERDICT` but `INVALID`)"),
        ("prior-art-scout-iterate.md", "(any `VERDICT` but `INVALID`)"),
        ("data-profile-iterate.md", "(`VERDICT` is `PASS`, `PARTIAL`, or `FAIL`)"),
    ],
)
def test_a_loop_records_every_verdict_and_every_failed_verifier(name: str, usable: str) -> None:
    step = _flat(_step(name))
    assert "run it **once** in each iteration, straight after the count" in step
    assert "**before acting on the verdict**, whether the verifier succeeded or failed" in step
    assert (
        f"**If the verifier gave verdicts that you can act on**, whatever they say {usable}" in step
    )
    assert "**If the verifier failed**, run this instead, before you stop" in step


@pytest.mark.parametrize("name", LOOPS + SINGLE)
def test_a_failed_run_never_gets_the_verifiers_own_file(name: str) -> None:
    step = _flat(_step(name))
    assert "Never give the command the verifier's file for a failed run" in step
    assert "it is there already, someone has begun to record this run, so skip the step" in step


@pytest.mark.parametrize("name", LOOPS)
def test_a_loop_records_the_run_before_it_acts(name: str) -> None:
    """The case that stops at `INVALID` comes after the step, not before it."""
    text = _command(name)
    case = re.search(r"^##### [CG]\.0\b.*`VERDICT=INVALID`", text, flags=re.MULTILINE)
    assert case is not None
    assert text.index(_step(name)) < case.start()


@pytest.mark.parametrize("name", SINGLE)
def test_a_single_round_records_a_failure_too(name: str) -> None:
    assert "run it once, whether verification succeeded or failed" in _flat(_step(name))
    assert re.search(
        r"\*\*If verification failed\*\* \(Step (4b|3)\), run this instead:", _flat(_step(name))
    )


@pytest.mark.parametrize(
    ("name", "passage"),
    [
        ("lit-scout.md", "- the analysis sections, passed through. Go on to Step 5."),
        ("lit-scout.md", "End there, without Steps 6 and 7:"),
        ("lit-scout-verify.md", "- **Success**: go on to Step 4."),
        ("lit-scout-verify.md", "End there, without Steps 5 and 6."),
        ("lit-scout-verify.md", "go on to Step 3 here, not to the main command's steps"),
    ],
)
def test_a_single_round_is_led_to_the_step_and_not_past_it(name: str, passage: str) -> None:
    assert _flat(_command(name)).count(passage) == 1


@pytest.mark.parametrize(
    ("name", "way_out", "record"),
    [
        ("lit-scout.md", "### Step 4b: if verification fails", "Do Step 5 first"),
        ("lit-scout.md", "`VERDICT` line, verification has failed.", "Do Step 5 first"),
        ("lit-scout.md", "| The verifier errors |", "Step 4b, above, which records the run"),
        (
            "prior-art-scout-iterate.md",
            "If it exits with an error, the verifier's run has failed",
            "Skip Step G: go straight to Step G2 with the reason `incomplete`",
        ),
        (
            "data-profile-iterate.md",
            "If it returns an error, or doesn't return in time",
            "skip Step C: go straight to Step C2",
        ),
        ("lit-scout-verify.md", "- **Failure**:", "do Step 4 first"),
        ("lit-scout-iterate.md", "- **It fails again.**", "record the run first (Step G2)"),
        ("lit-scout-iterate.md", "If it still fails, treat that", "go from here to Step G2"),
        ("lit-scout-iterate.md", "| The verifier errors |", "record the run (Step G2)"),
        ("lit-scout-iterate.md", "| An incomplete file |", "record the run (Step G2)"),
        ("lit-scout-iterate.md", "| Unreadable verdicts |", "has recorded the run already"),
        ("prior-art-scout-iterate.md", "| Verifier errors |", "Record the run (Step G2)"),
        ("prior-art-scout-iterate.md", "| Corrections block missing |", "Record the run (Step G2)"),
        ("data-profile-iterate.md", "- On any agent failure", "run first (Step C2), unless"),
        ("data-profile-iterate.md", "| Verifier errors |", "Record the run (Step C2)"),
    ],
)
def test_every_way_out_for_a_failed_verifier_records_it_first(
    name: str, way_out: str, record: str
) -> None:
    """Claude follows the passage it is in, so each one has to name the step."""
    text = _command(name)
    assert text.count(way_out) == 1
    rest = text[text.index(way_out) :]
    # A table row ends with its line. Anything else is given a few lines.
    passage = rest.split("\n")[0] if way_out.startswith("|") else _flat(rest)[:420]
    assert record in passage


@pytest.mark.parametrize(
    ("name", "heading"),
    [
        ("lit-scout.md", "### Step 5: verification log"),
        ("lit-scout-verify.md", "### Step 4: verification log"),
        ("lit-scout-iterate.md", "#### Step G2: verification log"),
        ("prior-art-scout-iterate.md", "#### Step G2 — Verification log"),
        ("data-profile-iterate.md", "#### Step C2 — Verification log"),
    ],
)
def test_the_step_has_the_name_the_other_passages_use(name: str, heading: str) -> None:
    assert _command(name).count(heading) == 1
