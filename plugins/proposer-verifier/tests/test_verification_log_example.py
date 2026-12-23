"""
Tests for the example verification log (examples/verification-log.py).

The example is published for people to copy, so it has to be right. What
matters most is that a run which tells the reader nothing (an empty file, a
damaged one, or the `_legacy` placeholder) never looks like a clean pass, and
that no claim's text reaches the log or the screen. Most tests run the script
as the plugin does: as a program, with three arguments. Nothing here uses the
network, and every log goes in a temporary folder.
"""

import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

_ROOT = Path(__file__).parent.parent
_PATH = _ROOT / "examples" / "verification-log.py"


def _load(name: str, path: Path):
    """Load a script as a module, since its file name can't be imported."""
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


example = _load("verification_log", _PATH)
loop_tools = _load("loop_tools_for_log", _ROOT / "scripts" / "loop_tools.py")

#: Stands in for a claim's text. It must never appear outside the verdicts file.
SECRET = "Zanzibar"

CELLS = [
    "source",
    "run",
    "iteration",
    "file",
    "reason",
    "checked",
    "pass",
    "fail",
    "partial",
    "unverifiable",
    "documentation_defect",
    "other",
    "confab",
    "kinds",
    "legacy",
    "unreadable",
]


def verdict(claim_id: str, status: str, failure_type: str | None = None) -> str:
    """One line of a verdicts file, with the marker in every field but the two that are counted."""
    text = ("doi", "category", "description", "proposer_value", "true_value", "severity")
    text += ("fix_hint", "source_method", "source_file", "units")
    fields = dict.fromkeys(text, SECRET)
    named = {"claim_id": f"{claim_id}-{SECRET}", "status": status, "failure_type": failure_type}
    return json.dumps({**named, **fields})


PLACEHOLDER = json.dumps({"claim_id": "_legacy", "status": "unverifiable", "fix_hint": SECRET})


def program(folder: Path, *arguments: str, **variables: str) -> subprocess.CompletedProcess:
    """Run the script as the plugin does, with a home folder of the test's own."""
    env = {
        k: v for k, v in os.environ.items() if k not in ("PROPOSER_VERIFIER_LOG", "XDG_STATE_HOME")
    }
    return subprocess.run(
        [sys.executable, str(_PATH), *arguments],
        env={**env, "HOME": str(folder), **variables},
        cwd=folder,
        capture_output=True,
        text=True,
    )


class Run:
    """One run of the script on some verdicts, and what came of it."""

    def __init__(
        self,
        folder: Path,
        text: str | bytes,
        label: str = "run-1",
        source: str = "lit-scout-verifier",
        log: str | None = None,
    ) -> None:
        corrections = folder / "corrections.jsonl"
        corrections.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
        self.log = folder / "logs" / "log.tsv"
        place = log or str(self.log)
        self.result = program(folder, source, str(corrections), label, PROPOSER_VERIFIER_LOG=place)
        self.code = self.result.returncode
        self.err = self.result.stderr
        rows = self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []
        self.rows = [dict(c.split("=", 1) for c in row.split("\t")[1:]) for row in rows]

    @property
    def row(self) -> dict[str, str]:
        """The one row this run wrote, checked to be the only one."""
        assert self.code == 0, self.err
        assert len(self.rows) == 1
        return self.rows[0]


# --- the row -----------------------------------------------------------------


def test_a_run_becomes_one_row_in_the_documented_order(tmp_path: Path) -> None:
    text = "\n".join(
        [verdict(f"p{i}", "pass") for i in range(6)]
        + [verdict(f"f{i}", "fail", "confabulation") for i in range(2)]
        + [verdict("f3", "fail", "stale_count")]
        + [verdict(f"a{i}", "partial") for i in range(4)]
        + [verdict(f"u{i}", "unverifiable") for i in range(5)]
        + [verdict("d1", "documentation_defect", "encoding_artefact")]
        + [verdict("o1", "maybe"), verdict("o2", SECRET)]
    )
    label = "prior-art-scout-iterate-20260102-030405-iter-2"
    run = Run(tmp_path, text + "\n", label=label, source="prior-art-scout-verifier")
    stamp, *cells = run.log.read_text(encoding="utf-8").rstrip("\n").split("\t")
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00", stamp)
    assert [cell.split("=")[0] for cell in cells] == CELLS
    assert run.row == {
        "source": "prior-art-scout-verifier",
        "run": "prior-art-scout-iterate-20260102-030405",
        "iteration": "2",
        "file": "complete",
        "reason": "-",
        "checked": "21",
        "pass": "6",
        "fail": "3",
        "partial": "4",
        "unverifiable": "5",
        "documentation_defect": "1",
        "other": "2",
        "confab": "2",
        "kinds": "confabulation,stale_count",
        "legacy": "0",
        "unreadable": "0",
    }
    assert "1 documentation_defect, 2 other, in " in run.result.stdout
    assert run.err == ""


def test_with_nothing_set_the_row_goes_to_the_default_log(tmp_path: Path) -> None:
    """What a user gets who has set only the option: a new home folder, and a local time zone."""
    lines = [verdict("a", "pass"), "", verdict("b", "fail", "stale_count"), verdict("c", "pass")]
    lines += [verdict("d", "fail", "confabulation"), verdict("e", "fail", "stale_count")]
    corrections = tmp_path / "corrections.jsonl"
    corrections.write_text("\n".join(lines), encoding="utf-8")
    arguments = ("lit-scout-verifier", str(corrections), "lit-scout-20260102-030405-a_b1cd3_")
    result = program(tmp_path, *arguments, TZ="Australia/Melbourne")
    log = tmp_path / ".local" / "state" / "proposer-verifier" / "verification-log.tsv"
    assert (result.returncode, result.stderr) == (0, "")
    assert result.stdout == (
        f"verification log: recorded lit-scout-verifier, verdicts: 2 pass, 3 fail, in {log}\n"
    )
    row = log.read_bytes().decode("utf-8")
    assert row.count("\n") == 1 and row.endswith("\tunreadable=0\n")
    assert "\trun=lit-scout-20260102-030405-a_b1cd3_\titeration=-\t" in row
    assert "\tkinds=confabulation,stale_count\t" in row
    stamp = datetime.fromisoformat(row.split("\t")[0])
    assert abs((datetime.now(UTC) - stamp).total_seconds()) < 60


def test_the_script_documents_every_cell_it_writes() -> None:
    documented = example.__doc__.split("    source  ")[1].split("`file` is the first")[0]
    assert all(re.search(rf"\b{cell}\b", "source " + documented) for cell in CELLS)


def test_a_second_run_adds_a_row_and_keeps_the_first(tmp_path: Path) -> None:
    Run(tmp_path, verdict("a", "pass"), label="loop-iter-0")
    run = Run(tmp_path, verdict("a", "fail", "confabulation"), label="loop-iter-1")
    assert [(r["run"], r["iteration"], r["fail"]) for r in run.rows] == [
        ("loop", "0", "0"),
        ("loop", "1", "1"),
    ]


@pytest.mark.parametrize("loop", sorted(loop_tools.LOOPS))
def test_the_counts_agree_with_the_plugin_s_own_counter(loop: str) -> None:
    """The two scripts parse the same file separately, so check them against each other."""
    lines = [verdict(f"{s}{i}", s) for i, s in enumerate(loop_tools.LOOPS[loop] * 3)]
    text = "\n".join([*lines, verdict("extra", "fail"), " Not JSON", PLACEHOLDER])
    ours, theirs = example.tally(text), loop_tools.count_verdicts(text, loop)
    for status in loop_tools.LOOPS[loop]:
        assert ours[status] == theirs[loop_tools.COUNT_NAMES[status]], status
    assert (ours["legacy"], ours["unreadable"]) == (theirs["LEGACY_CT"], theirs["INVALID_CT"])


def test_a_status_is_read_whatever_its_case_or_spacing() -> None:
    counts = example.tally('{"claim_id" : "a", "status" : " FAIL ", "failure_type": "Stale_Count"}')
    assert (counts["fail"], counts["kinds"]) == (1, "stale_count")


@pytest.mark.parametrize("kind", example.FAILURE_TYPES)
def test_every_failure_type_the_verifiers_use_is_kept(kind: str) -> None:
    assert example.tally(verdict("a", "fail", f" {kind} "))["kinds"] == kind


def test_the_failure_types_are_those_in_the_verifiers_instructions() -> None:
    verifiers = "".join(p.read_text(encoding="utf-8") for p in _ROOT.glob("agents/*-verifier.md"))
    listed = re.search(r'"failure_type": "([a-z_|]+)\|null"', verifiers)
    assert listed is not None
    assert set(listed.group(1).split("|")) == set(example.FAILURE_TYPES)


def test_a_run_with_no_failure_has_no_kinds() -> None:
    assert example.tally(verdict("a", "pass"))["kinds"] == "none"


def test_confabulation_and_kinds_are_taken_from_failed_claims_alone() -> None:
    lines = [verdict("a", "documentation_defect", "confabulation"), verdict("b", "fail")]
    counts = example.tally("\n".join(lines))
    assert (counts["confab"], counts["kinds"]) == (0, "other")


# --- files that tell the reader nothing --------------------------------------


@pytest.mark.parametrize("text", ["", "\n  \n"])
def test_an_empty_file_is_marked_and_not_a_clean_run(tmp_path: Path, text: str) -> None:
    run = Run(tmp_path, text)
    assert (run.row["file"], run.row["checked"], run.row["unreadable"]) == ("empty", "0", "0")
    assert "empty" in run.err


@pytest.mark.parametrize(
    "line",
    [
        f"{SECRET} is not JSON",
        verdict("cut-short", "pass")[:-9],
        f'["{SECRET}"]',
        f'{{"claim_id": "a", "status": "fail", "status": "pass", "x": "{SECRET}"}}',
        f'{{"status": "pass", "x": "{SECRET}"}}',
        f'{{"claim_id": "a", "x": "{SECRET}"}}',
        f'{{"claim_id": "a", "status": ["{SECRET}"]}}',
        f'{{"claim_id": " ", "status": "pass", "x": "{SECRET}"}}',
        f'{{"claim_id": "_legacy", "status": "pass", "x": "{SECRET}"}}',
        "[" * 200_000,
    ],
    ids=[
        "not-json",
        "cut-short",
        "not-an-object",
        "status-twice",
        "no-claim-id",
        "no-status",
        "status-not-text",
        "blank-claim-id",
        "placeholder-with-a-verdict",
        "nested-too-deep",
    ],
)
def test_an_unreadable_line_is_counted_and_reported(tmp_path: Path, line: str) -> None:
    run = Run(tmp_path, "\n".join([verdict("a", "pass"), line, verdict("b", "pass"), line]))
    assert run.row["file"] == "damaged"
    assert (run.row["checked"], run.row["pass"], run.row["unreadable"]) == ("2", "2", "2")
    assert "2 line(s)" in run.err
    assert SECRET not in run.err + run.result.stdout + run.log.read_text(encoding="utf-8")


def test_a_single_unreadable_line_is_reported(tmp_path: Path) -> None:
    assert "1 line(s)" in Run(tmp_path, verdict("a", "pass") + "\nnot JSON").err


def test_the_placeholder_is_not_a_claim(tmp_path: Path) -> None:
    run = Run(tmp_path, PLACEHOLDER)
    assert (run.row["file"], run.row["legacy"]) == ("legacy", "1")
    assert (run.row["checked"], run.row["unverifiable"]) == ("0", "0")
    assert "verdicts: none" in run.result.stdout
    assert run.err == ""


def test_every_placeholder_is_counted() -> None:
    text = PLACEHOLDER + "\n" + PLACEHOLDER.replace("_legacy", " _legacy ")
    assert example.tally(text)["legacy"] == 2


def test_damage_outranks_the_placeholder() -> None:
    assert example.tally(PLACEHOLDER + "\nnot JSON")["file"] == "damaged"


def test_the_placeholder_outranks_real_verdicts() -> None:
    counts = example.tally(PLACEHOLDER + "\n" + verdict("a", "pass"))
    assert (counts["file"], counts["checked"]) == ("legacy", 1)


@pytest.mark.parametrize("reason", ["error", "timeout", "incomplete", "invalid"])
def test_a_failed_verifier_is_recorded_with_the_reason(tmp_path: Path, reason: str) -> None:
    """The plugin gives an empty file, whose name says why, in place of the verdicts."""
    (tmp_path / f"verifier-failed-{reason}.jsonl").touch()
    arguments = ("lit-scout-verifier", f"verifier-failed-{reason}.jsonl", "loop-iter-0")
    log = tmp_path / "log.tsv"
    result = program(tmp_path, *arguments, PROPOSER_VERIFIER_LOG=str(log))
    assert (result.returncode, result.stderr) == (0, "")
    assert f"the verifier failed ({reason})" in result.stdout
    row = log.read_text(encoding="utf-8")
    assert f"\titeration=0\tfile=failed\treason={reason}\tchecked=0\tpass=0\t" in row


def test_a_stand_in_has_to_be_empty_to_the_last_byte(tmp_path: Path) -> None:
    """A byte order mark is dropped from a verdicts file, but here it means that somebody wrote."""
    (tmp_path / "verifier-failed-error.jsonl").write_bytes(b"\xef\xbb\xbf")
    log = tmp_path / "log.tsv"
    arguments = ("lit-scout-verifier", "verifier-failed-error.jsonl", "x")
    assert program(tmp_path, *arguments, PROPOSER_VERIFIER_LOG=str(log)).returncode == 0
    assert "\tfile=damaged\treason=error\t" in log.read_text(encoding="utf-8")


@pytest.mark.parametrize("text", ["\n", verdict("a", "pass"), "not JSON"])
def test_a_stand_in_with_something_in_it_is_never_a_sound_run(text: str) -> None:
    counts = example.tally(text, "verifier-failed-error.jsonl")
    assert (counts["file"], counts["reason"]) == ("damaged", "error")


@pytest.mark.parametrize(
    "name", ["verifier-failed-boredom.jsonl", "verifier-failed-error.jsonl.bak", "empty.jsonl"]
)
def test_only_the_plugins_own_names_give_a_reason(name: str) -> None:
    counts = example.tally("", name)
    assert (counts["file"], counts["reason"]) == ("empty", "-")


@pytest.mark.parametrize("character", ["\u2028", "\u0085", "\x7f"])
def test_a_character_json_allows_does_not_split_a_verdict(character: str) -> None:
    counts = example.tally(f'{{"claim_id": "a{character}b", "status": "pass"}}')
    assert (counts["file"], counts["pass"]) == ("complete", 1)


def test_a_byte_order_mark_and_a_bad_byte_do_not_lose_a_verdict(tmp_path: Path) -> None:
    text = b'\xef\xbb\xbf{"claim_id": "a", "status": "pass", "description": "\xff"}\r\n'
    assert Run(tmp_path, text).row["file"] == "complete"


# --- what must not get out ----------------------------------------------------


def test_no_claim_text_is_logged_or_printed(tmp_path: Path) -> None:
    lines = [verdict("a", "pass"), verdict("b", "fail", SECRET), verdict("c", SECRET, SECRET)]
    run = Run(tmp_path, "\n".join([*lines, SECRET, PLACEHOLDER]))
    assert (run.row["fail"], run.row["other"], run.row["kinds"]) == ("1", "1", "other")
    seen = run.log.read_text(encoding="utf-8") + run.result.stdout + run.err
    assert SECRET.lower() not in seen.lower()


# --- the label ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("lit-scout-20260102-030405-ab12cd34", ("lit-scout-20260102-030405-ab12cd34", "-")),
        ("iterate-20260102-030405-iter-0", ("iterate-20260102-030405", "0")),
        ("loop-iter-12", ("loop", "12")),
        ("a-iter-1-iter-3", ("a-iter-1", "3")),
        ("x-iter-", ("x-iter", "-")),
        ("loop-iter-1-copy", ("loop-iter-1-copy", "-")),
        (" loop-iter-1\n", ("loop", "1")),
        ("x" * 400 + "-iter-4", ("x" * 120, "4")),
        ("tab\there\nfail=9; $(x)-iter-1", ("tab-here-fail-9-x", "1")),
        ("", ("-", "-")),
        ("-iter-2", ("-", "2")),
    ],
)
def test_a_label_gives_a_safe_name_and_the_iteration(label: str, expected: tuple[str, str]) -> None:
    assert example.split_label(label) == expected


# --- exit statuses --------------------------------------------------------------


@pytest.mark.parametrize(
    ("arguments", "reason"),
    [
        ([], "usage"),
        (["lit-scout-verifier", "corrections.jsonl"], "usage"),
        (["lit-scout-verifier", "corrections.jsonl", "x", "extra"], "usage"),
        (["someone-else", "corrections.jsonl", "x"], "must be one of"),
        (["lit-scout-verifier", "missing.jsonl", "x"], "no such file"),
        (["lit-scout-verifier", ".", "x"], "no such file"),
    ],
)
def test_a_bad_argument_is_refused_with_the_reason(
    tmp_path: Path, arguments: list[str], reason: str
) -> None:
    (tmp_path / "corrections.jsonl").write_text(verdict("a", "pass"), encoding="utf-8")
    result = program(tmp_path, *arguments)
    assert (result.returncode, result.stdout) == (2, "")
    assert reason in result.stderr
    assert not (tmp_path / ".local").exists()


@pytest.mark.parametrize("source", example.SOURCES)
def test_every_verifier_the_commands_name_is_accepted(tmp_path: Path, source: str) -> None:
    named = "".join(p.read_text(encoding="utf-8") for p in (_ROOT / "commands").glob("*.md"))
    assert f"<the command, exactly as given> {source} " in named
    assert Run(tmp_path, verdict("a", "pass"), source=source).row["source"] == source


def test_the_commands_name_no_verifier_that_is_refused() -> None:
    named = "".join(p.read_text(encoding="utf-8") for p in (_ROOT / "commands").glob("*.md"))
    found = set(re.findall(r"<the command, exactly as given> ([a-z-]+-verifier) ", named))
    assert found == set(example.SOURCES)


def test_a_log_that_cannot_be_written_is_reported(tmp_path: Path) -> None:
    (tmp_path / "blocker").write_text("a file, where a folder is needed", encoding="utf-8")
    run = Run(tmp_path, verdict("a", "pass"), log=str(tmp_path / "blocker" / "log.tsv"))
    assert run.code == 1
    assert "not recorded" in run.err
    assert run.result.stdout == ""


def test_a_row_that_was_written_is_never_reported_as_an_error(tmp_path: Path) -> None:
    """The message names the log, whose path may hold a letter that the terminal can't show."""
    (tmp_path / "corrections.jsonl").write_text(verdict("a", "pass"), encoding="utf-8")
    log = tmp_path / "jos\u00e9" / "log.tsv"
    arguments = ("lit-scout-verifier", "corrections.jsonl", "x")
    variables = {"PROPOSER_VERIFIER_LOG": str(log), "PYTHONIOENCODING": "ascii"}
    result = program(tmp_path, *arguments, **variables)
    assert (result.returncode, result.stderr) == (0, "")
    assert log.exists()


@pytest.mark.skipif(os.name != "posix", reason="closes standard output through a POSIX shell")
def test_closed_standard_output_does_not_turn_a_written_row_into_an_error(tmp_path: Path) -> None:
    (tmp_path / "corrections.jsonl").write_text(verdict("a", "pass"), encoding="utf-8")
    log = tmp_path / "log.tsv"
    script = [sys.executable, str(_PATH), "lit-scout-verifier", "corrections.jsonl", "x"]
    result = subprocess.run(
        ["sh", "-c", 'exec "$@" >&-', "sh", *script],
        env={**os.environ, "PROPOSER_VERIFIER_LOG": str(log), "HOME": str(tmp_path)},
        cwd=tmp_path,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert (result.returncode, result.stderr) == (0, "")
    assert log.exists()


@pytest.mark.skipif(os.name != "posix", reason="POSIX pipes and devices")
@pytest.mark.parametrize("stream", ["stdout", "stderr"])
@pytest.mark.parametrize("fault", ["nobody reads it", "the device is full"])
def test_output_that_fails_does_not_turn_a_written_row_into_an_error(
    tmp_path: Path, stream: str, fault: str
) -> None:
    """Whoever ran the command would take the error for a lost row, and record the run twice."""
    (tmp_path / "corrections.jsonl").write_text("not JSON", encoding="utf-8")
    if fault == "nobody reads it":
        reader, output = os.pipe()
        os.close(reader)
    elif Path("/dev/full").exists():
        output = os.open("/dev/full", os.O_WRONLY)
    else:
        pytest.skip("no /dev/full here")
    log = tmp_path / "log.tsv"
    streams = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, stream: output}
    result = subprocess.run(
        [sys.executable, str(_PATH), "lit-scout-verifier", "corrections.jsonl", "x"],
        env={**os.environ, "PROPOSER_VERIFIER_LOG": str(log), "HOME": str(tmp_path)},
        cwd=tmp_path,
        **streams,
    )
    os.close(output)
    assert result.returncode == 0
    assert log.read_text(encoding="utf-8").count("\n") == 1


def test_a_claim_with_two_verdicts_is_counted_twice() -> None:
    """As the notes say: the script counts verdicts, and doesn't match them to claims."""
    assert example.tally(verdict("a", "pass") + "\n" + verdict("a", "pass"))["checked"] == 2


def test_a_row_starts_on_a_line_of_its_own(tmp_path: Path) -> None:
    log = tmp_path / "log.tsv"
    example.append_row(log, "first")
    example.append_row(log, "second")
    log.write_text(log.read_text(encoding="utf-8") + "cut sho", encoding="utf-8")
    example.append_row(log, "third")
    assert log.read_text(encoding="utf-8") == "first\nsecond\ncut sho\nthird\n"


def test_a_verdicts_file_that_cannot_be_read_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def refuse(*_: object, **__: object) -> str:
        raise PermissionError("not yours")

    corrections = tmp_path / "corrections.jsonl"
    corrections.write_text(verdict("a", "pass"), encoding="utf-8")
    log = tmp_path / "log.tsv"
    monkeypatch.setenv("PROPOSER_VERIFIER_LOG", str(log))
    monkeypatch.setattr(Path, "read_text", refuse)
    arguments = ["verification-log.py", "lit-scout-verifier", str(corrections), "x"]
    assert example.main(arguments) == 1
    assert not log.exists()
    assert "not recorded" in capsys.readouterr().err


def test_a_row_cut_short_is_not_reported_as_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(example.os, "write", lambda _, data: len(data) - 1)
    with pytest.raises(OSError, match="only part"):
        example.append_row(tmp_path / "log.tsv", "row")


# --- where the log goes ----------------------------------------------------------


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A home folder of the test's own, with neither variable set."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("PROPOSER_VERIFIER_LOG", raising=False)
    monkeypatch.delenv("XDG_STATE_HOME", raising=False)
    return tmp_path


def test_the_default_is_under_the_home_folder(home: Path) -> None:
    default = home / ".local" / "state" / "proposer-verifier" / "verification-log.tsv"
    assert example.log_path() == default


def test_the_state_folder_is_honoured_if_it_is_a_full_path(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XDG_STATE_HOME", str(home / "state"))
    assert example.log_path() == home / "state" / "proposer-verifier" / "verification-log.tsv"
    monkeypatch.setenv("XDG_STATE_HOME", "state")
    assert example.log_path().is_relative_to(home / ".local" / "state")


def test_the_variable_names_the_file_and_may_use_a_tilde(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XDG_STATE_HOME", str(home / "state"))
    monkeypatch.setenv("PROPOSER_VERIFIER_LOG", "~/notes/checks.tsv")
    assert example.log_path() == home / "notes" / "checks.tsv"


def test_a_blank_variable_counts_as_unset(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PROPOSER_VERIFIER_LOG", " ")
    assert example.log_path().is_relative_to(home / ".local" / "state")


@pytest.mark.parametrize("place", ["log.tsv", "~no-such-user-here/log.tsv"])
def test_a_path_that_leads_nowhere_is_refused(tmp_path: Path, place: str) -> None:
    run = Run(tmp_path, verdict("a", "pass"), log=place)
    assert run.code == 1
    assert run.err.startswith("verification log: this run was not recorded")
    assert [p.name for p in tmp_path.iterdir()] == ["corrections.jsonl"]


@pytest.mark.skipif(os.name != "posix", reason="POSIX file modes")
def test_a_new_log_is_private_to_the_user(tmp_path: Path) -> None:
    log = Run(tmp_path, verdict("a", "pass")).log
    assert stat.S_IMODE(log.stat().st_mode) == 0o600
    assert stat.S_IMODE(log.parent.stat().st_mode) == 0o700
