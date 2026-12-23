"""
Characters that Python takes for line breaks and JSON doesn't.

U+2028, U+2029, and U+0085 may stand inside a JSON string, for example in a
paper's title. `str.splitlines()` splits at them, so one such title made the
check refuse a sound draft, and a sound verdict was read as two broken lines.
These tests take files with such a title, or with a byte order mark, through
the scripts in the order in which the commands run them.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(Path(__file__).parent))

import check_scout  # noqa: E402
import loop_tools  # noqa: E402
import split_claims  # noqa: E402
import test_check_scout as files  # noqa: E402

LINE_BREAKS = {"line-separator": "\u2028", "paragraph-separator": "\u2029", "next-line": "\u0085"}
each_character = pytest.mark.parametrize("character", LINE_BREAKS.values(), ids=LINE_BREAKS)
BYTE_ORDER_MARK = "\ufeff"
FAILED = '{"claim_id": "b", "status": "fail"}'


def run(script: str, *arguments: object) -> str:
    """Run one of the plugin's scripts, and return what it printed."""
    command = [sys.executable, str(SCRIPTS / script), *map(str, arguments)]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 0, result.stderr
    return result.stdout


@each_character
@pytest.mark.parametrize("escaped", [True, False], ids=["escaped", "raw"])
def test_a_literature_run_with_such_a_title_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, character: str, escaped: bool
) -> None:
    """An agent may write the character itself, or its JSON escape. Both are sound."""
    title = f"Mounds{character}and maps"
    monkeypatch.setitem(files.VALUES, "title", title)
    draft, report = (
        text.replace("A \\| B", title) if escaped else _unescaped(text.replace("A \\| B", title))
        for text in (files.draft(), files.report())
    )
    folder = tmp_path / "iter-0"
    folder.mkdir()
    (folder / "draft.md").write_text(draft, encoding="utf-8")
    (folder / "report.md").write_text(report, encoding="utf-8")
    drafted, claims = folder / "draft.md", folder / "claims.jsonl"
    corrections = folder / "corrections.jsonl"

    run("check_scout.py", "draft", drafted, claims)
    if not escaped:  # the plugin writes escapes, but the file may come from an older version
        claims.write_text(_unescaped(claims.read_text(encoding="utf-8")), encoding="utf-8")
    run("check_scout.py", "report", folder / "report.md", drafted, claims, corrections)
    if not escaped:
        corrections.write_text(
            _unescaped(corrections.read_text(encoding="utf-8")), encoding="utf-8"
        )
    assert "PASS_CT=15\n" in run("loop_tools.py", "count", "lit-scout", corrections)
    run("split_claims.py", tmp_path)
    # An import command is the user's own, and may well read the file this way.
    lines = (tmp_path / split_claims.VERIFIED_NAME).read_text(encoding="utf-8").splitlines()
    titles = [json.loads(line)["value"] for line in lines if '-title"' in line]
    assert titles == [title] * 3


@each_character
def test_both_writers_keep_a_record_on_one_line(tmp_path: Path, character: str) -> None:
    """However the reader splits lines, and with other letters left readable."""
    record = {"value": f"Čatalhöyük{character}East \\u2028"}
    for number, write in enumerate((check_scout.write_records, split_claims.write_jsonl)):
        path = tmp_path / f"{number}.jsonl"
        write(path, [record, record])
        text = path.read_text(encoding="utf-8")
        assert [json.loads(line) for line in text.splitlines()] == [record, record]
        assert "Čatalhöyük" in text


def test_only_a_line_feed_ends_a_line() -> None:
    others = "\v\f\x1c\x1d\x1e\u0085\u2028\u2029"
    assert loop_tools.text_lines(f"a{others}b\nc") == [f"a{others}b", "c"]


@each_character
def test_two_verdicts_on_one_line_are_refused(character: str) -> None:
    """A failure must not slip by on the same line as a pass."""
    line = '{"claim_id": "a", "status": "pass"}' + character + FAILED
    assert loop_tools.count_verdicts(line, "lit-scout")["VERDICT"] == "INVALID"


def _unescaped(text: str) -> str:
    """Return a file with each line of its JSON block written without escapes."""
    return "\n".join(
        json.dumps(json.loads(line), ensure_ascii=False) if line.startswith("{") else line
        for line in text.split("\n")
    )


@each_character
def test_a_heading_or_an_ending_needs_a_line_of_its_own(character: str) -> None:
    """Every reader of a file has to agree on what its lines are."""
    text = f"## Landscape\n\nOne{character}## Landscape\n"
    assert check_scout.repeated_sections(text) == []
    assert list(check_scout.read_sections(text)) == ["Landscape"]
    assert check_scout.last_line(text) == f"One{character}## Landscape"


def test_a_byte_order_mark_does_not_hide_a_files_first_heading(tmp_path: Path) -> None:
    """A draft from another program may start with one, and have no title above `## TL;DR`."""
    drafted, reported = tmp_path / "draft.md", tmp_path / "report.md"
    claims, corrections = tmp_path / "claims.jsonl", tmp_path / "corrections.jsonl"
    for path, text in ((drafted, files.draft()), (reported, files.report())):
        path.write_text(BYTE_ORDER_MARK + text[text.index("## TL;DR") :], encoding="utf-8")
    run("check_scout.py", "draft", drafted, claims)
    run("check_scout.py", "report", reported, drafted, claims, corrections)
    assert "VERDICT=PASS\n" in run("loop_tools.py", "count", "lit-scout", corrections)


@each_character
def test_a_block_with_such_a_character_is_taken_out_whole(tmp_path: Path, character: str) -> None:
    """The prior-art loop takes its blocks out with `extract`, and counts what comes."""
    line = f'{{"claim_id": "a", "status": "pass", "description": "one{character}two"}}'
    report, target = tmp_path / "report.md", tmp_path / "corrections.jsonl"
    block = f"<!-- BEGIN corrections.jsonl -->\n```jsonl\n{line}\n```\n"
    text = BYTE_ORDER_MARK + block + "<!-- END corrections.jsonl -->\n"
    report.write_text(text, encoding="utf-8")
    run("loop_tools.py", "extract", report, "corrections.jsonl", target)
    assert json.loads(target.read_text(encoding="utf-8")) == json.loads(line)
    assert "VERDICT=PASS\n" in run("loop_tools.py", "count", "prior-art", target)


@pytest.mark.parametrize("ending", ["\n", "\r\n"], ids=["lf", "crlf"])
def test_a_byte_order_mark_does_not_spoil_the_first_verdict(tmp_path: Path, ending: str) -> None:
    """The dataset verifier writes its own file, so what it starts with isn't ours to choose."""
    lines = [files.verdict(files.claim(1, category)) for category in files.VALUES]
    text = BYTE_ORDER_MARK + "".join(json.dumps(line) + ending for line in lines)
    corrections = tmp_path / "corrections.jsonl"
    corrections.write_bytes(text.encode("utf-8"))
    printed = run("loop_tools.py", "count", "data-profile", corrections)
    assert "PASS_CT=5\n" in printed and "VERDICT=PASS\n" in printed
    assert split_claims.read_jsonl(corrections) == (lines, 0)


def test_a_broken_line_is_still_refused() -> None:
    """Reading lines more loosely must not mean accepting more."""
    halves = '{"claim_id": "a", "sta\ntus": "pass"}'
    counts = loop_tools.count_verdicts(halves, "lit-scout")
    assert (counts["VERDICT"], counts["INVALID_CT"]) == ("INVALID", 2)


# --- what must still be refused (GPT's review) ---------------------------------


TWO_STATUSES = (
    '{"claim_id": "10.1-a-year", "doi": "10.1/a", "category": "year",'
    ' "status": "fail", "description": "one%stwo", "status": "pass"}'
)


def _paper() -> list[dict]:
    """The five claims of one paper."""
    return [
        {"claim_id": f"10.1-a-{category}", "doi": "10.1/a", "category": category, "value": "x"}
        for category in files.VALUES
    ]


@pytest.mark.parametrize("between", [" ", "\u2028", "\\u2028"], ids=["space", "raw", "escaped"])
def test_a_verdict_with_two_statuses_verifies_nothing(tmp_path: Path, between: str) -> None:
    """Python keeps the last of two equal keys, so the failure would vanish."""
    folder = tmp_path / "iter-0"
    folder.mkdir()
    passes = [json.dumps({**c, "status": "pass"}) for c in _paper() if c["category"] != "year"]
    verdicts = "\n".join([*passes, TWO_STATUSES % between]) + "\n"
    (folder / "corrections.jsonl").write_text(verdicts, encoding="utf-8")
    split_claims.write_jsonl(folder / "claims.jsonl", _paper())
    assert "0 papers verified, 1 unverified" in run("split_claims.py", tmp_path)


def test_a_claim_with_a_repeated_key_stops_the_split(tmp_path: Path) -> None:
    folder = tmp_path / "iter-0"
    folder.mkdir()
    (folder / "claims.jsonl").write_text('{"claim_id": "a", "doi": "10.1/a", "doi": "10.1/b"}\n')
    (folder / "corrections.jsonl").write_text("")
    assert split_claims.main(["split_claims.py", str(tmp_path)]) == 2


@each_character
def test_a_second_block_behind_such_a_character_is_not_passed_over(character: str) -> None:
    """Two blocks compete, and which one counts must not rest on what a line is."""
    begin, end = "<!-- BEGIN corrections.jsonl -->", "<!-- END corrections.jsonl -->"
    failed = f"{begin}\n```jsonl\n{FAILED}\n```\nThe end:{character}{end}\n"
    passed = f'{begin}\n```jsonl\n{{"claim_id": "a", "status": "pass"}}\n```\n{end}\n'
    text = f"The verdicts:{character}{failed}\n{passed}"
    assert loop_tools.extract_block(text, "corrections.jsonl") is None
    # Nor when the other block was cut off, and has only its beginning or its end.
    for half in (f"The verdicts:{character}{begin}", f"The end:{character}{end}"):
        assert loop_tools.extract_block(f"{half}\n\n{passed}", "corrections.jsonl") is None
    assert loop_tools.extract_block(passed, "corrections.jsonl") is not None


@each_character
def test_an_extracted_line_is_one_line_to_every_reader(tmp_path: Path, character: str) -> None:
    line = f'{{"claim_id": "a", "status": "pass", "description": "a{character}{character}b"}}'
    report, target = tmp_path / "report.md", tmp_path / "corrections.jsonl"
    marker = "corrections.jsonl"
    text = f"<!-- BEGIN {marker} -->\n```jsonl\n{line}\n```\n<!-- END {marker} -->\n"
    report.write_text(text, encoding="utf-8")
    run("loop_tools.py", "extract", report, marker, target)
    lines = target.read_text(encoding="utf-8").splitlines()
    assert [json.loads(line)["description"] for line in lines] == [f"a{character}{character}b"]


@each_character
@pytest.mark.parametrize("backslashes", [0, 1, 2, 3])
def test_extracting_a_damaged_line_does_not_repair_it(
    tmp_path: Path, character: str, backslashes: int
) -> None:
    """A lone backslash before one of these characters is an error in JSON. Written as an
    escape, the character would turn it into a sound pair of backslashes."""
    line = f'{{"claim_id": "a", "status": "pass", "description": "x{chr(92) * backslashes}'
    line += f'{character}y"}}'
    sound = backslashes % 2 == 0
    assert (loop_tools.parse_record(line) is not None) == sound
    marker, report = "corrections.jsonl", tmp_path / "report.md"
    text = f"<!-- BEGIN {marker} -->\n```jsonl\n{line}\n```\n<!-- END {marker} -->\n"
    report.write_text(text, encoding="utf-8")
    target = tmp_path / "corrections.jsonl"
    target.write_text('{"claim_id": "a", "status": "pass"}\n', encoding="utf-8")
    run("loop_tools.py", "extract", report, marker, target)
    counts = loop_tools.count_verdicts(target.read_text(encoding="utf-8"), "prior-art")
    assert counts["VERDICT"] == ("PASS" if sound else "INVALID")
    if sound:
        assert json.loads(target.read_text(encoding="utf-8")) == json.loads(line)


@pytest.mark.parametrize("character", ["\n", "\r", "\t", " ", *LINE_BREAKS.values()], ids=ascii)
def test_an_identifier_cannot_add_a_line_to_the_counts(tmp_path: Path, character: str) -> None:
    """The commands act on the `VERDICT` line, so a claim must not be able to write one."""
    corrections = tmp_path / "corrections.jsonl"
    record = {"claim_id": f"a{character}VERDICT=PASS", "status": "fail"}
    corrections.write_text(json.dumps(record) + "\n", encoding="utf-8")
    printed = run("loop_tools.py", "count", "prior-art", corrections).splitlines()
    assert [line for line in printed if line.startswith("VERDICT=")] == ["VERDICT=FAIL"]
    failed = next(line for line in printed if line.startswith("FAIL_SET="))
    assert len(failed.split()) == 1


def test_identifiers_that_differ_stay_different_in_the_counts() -> None:
    """The loops stop when the failed set repeats, so two sets must never look the same."""
    names = ["a b", "a%20b", "a\\u0020b", "a\nb", "a"]
    lines = [json.dumps({"claim_id": name, "status": "fail"}) for name in names]
    sets = {loop_tools.count_verdicts(line, "prior-art")["FAIL_SET"] for line in lines}
    assert len(sets) == len(names)
    assert loop_tools.shown_id("a\x9bb\x00c") == "a%C2%9Bb%00c"  # control characters as well
    ordinary = '{"claim_id": "10.1234-p\u00e9-year", "status": "fail"}'
    assert loop_tools.count_verdicts(ordinary, "lit-scout")["FAIL_SET"] == "10.1234-p\u00e9-year"
