"""
Unit tests for the completeness check (scripts/check_scout.py).

A run's verdict is only as good as the file it is counted from. These tests
start from a complete draft and a complete report, damage one thing in each,
and require the check to notice. The files are invented.
"""

import json
import sys
from pathlib import Path

import pytest

# The script lives in the plugin's scripts folder.
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

import check_scout  # noqa: E402

VALUES = {
    "authors": "Ash & Birch (2020)",
    "year": 2020,
    "title": "A title",
    "citation_count": 7,
    "doi_resolves": True,
}
TABLE_HEAD = "| # | Fit | Title | DOI | Status |\n| --- | --- | --- | --- | --- |\n"


def claim(number: int, category: str) -> dict:
    """Return the claim that row `number` makes in one category."""
    return {
        "claim_id": f"10.1234-p{number}-{category}",
        "doi": f"10.1234/P{number}",
        "category": category,
        "value": VALUES[category],
    }


def claims_for(rows: int) -> list[dict]:
    """Return all five claims for each of `rows` rows."""
    return [claim(n, category) for n in range(1, rows + 1) for category in VALUES]


def verdict(of: dict, status: str = "pass") -> dict:
    """Return the verifier's line on a claim."""
    return {
        "claim_id": of["claim_id"],
        "doi": of["doi"],
        "category": of["category"],
        "status": status,
        "proposer_value": of["value"],
    }


def block(marker: str, records: list[dict]) -> str:
    """Return a machine-readable block as an agent writes it."""
    lines = "\n".join(json.dumps(record) for record in records)
    return f"<!-- BEGIN {marker} -->\n```jsonl\n{lines}\n```\n<!-- END {marker} -->\n"


def table(rows: int, extra: str = "") -> str:
    """Return a findings table of `rows` rows, and any `extra` row."""
    lines = [f"| {n} | HIGH | A \\| B {n} | 10.1234/P{n} | NEW |\n" for n in range(1, rows + 1)]
    return TABLE_HEAD + "".join(lines) + extra


def draft(rows: int = 3, claims: list[dict] | None = None, extra_row: str = "") -> str:
    """Return a complete draft, or one with other claims or an extra row."""
    return (
        "# Lit-scout draft: a query\n\n## TL;DR\n\nShort.\n\n## Findings table\n\n"
        + table(rows, extra_row)
        + "\n## Proposer self-check\n\nFine.\n\n## Landscape\n\nA & B, <so to speak>.\n\n"
        "## Thematic clusters\n\nTwo.\n\n## Suggested reading (tiered)\n\nRow 1.\n\n"
        "## Gaps noticed\n\nMany.\n\n## Library actions\n\nNone.\n\n"
        "## Machine-readable claims (for orchestrator extraction)\n\n"
        + block("claims.jsonl", claims_for(rows) if claims is None else claims)
    )


def report(rows: int = 3, verdicts: list[dict] | None = None) -> str:
    """Return a complete report on `draft(rows)`, or one with other verdicts."""
    if verdicts is None:
        verdicts = [verdict(of) for of in claims_for(rows)]
    return (
        "# Lit-scout report: a query\n\n## TL;DR\n\nShort.\n\n## Verification\n\nDone.\n\n"
        "## Original findings table (as proposed)\n\n"
        + table(rows)
        + "\n## Corrected findings table (final)\n\n(No values changed.)\n\n"
        + table(rows)
        + "\n## Proposer self-check\n\nFine.\n\n## Landscape\n\nA & B, <so to speak>.\n\n"
        "## Thematic clusters\n\nTwo.\n\n## Suggested reading (tiered)\n\nRow 1.\n\n"
        "## Gaps noticed\n\nMany.\n\n## Library actions\n\nNone.\n\n"
        "## Machine-readable corrections (for orchestrator extraction)\n\n"
        + block("corrections.jsonl", verdicts)
    )


def draft_problems(text: str) -> str:
    """Return the problems found in a draft, as one text."""
    return "\n".join(check_scout.check_draft(text)[1])


def report_problems(text: str, rows: int = 3) -> str:
    """Return the problems found in a report on `draft(rows)`, as one text."""
    return "\n".join(check_scout.check_report(text, draft(rows), claims_for(rows))[1])


@pytest.mark.parametrize("rows", [1, 3, 150])
def test_complete_files_pass(rows: int) -> None:
    """Including a table far longer than any that passed through a message whole."""
    assert draft_problems(draft(rows)) == ""
    assert report_problems(report(rows), rows) == ""


# ---------------------------------------------------------------------------
# The draft
# ---------------------------------------------------------------------------


def test_a_row_short_of_a_claim_is_found() -> None:
    kept = [c for c in claims_for(3) if c["claim_id"] != "10.1234-p2-year"]
    assert "row 2 (10.1234/p2) has no year claim" in draft_problems(draft(claims=kept))


def test_a_claim_about_no_row_is_found() -> None:
    more = [*claims_for(3), claim(9, "year")]
    assert "10.1234-p9-year is not about any row" in draft_problems(draft(claims=more))


def test_a_claim_made_twice_is_found() -> None:
    """Whether it comes back under the same identifier or another."""
    twice = [*claims_for(3), claim(1, "year")]
    assert "two claims have the claim_id 10.1234-p1-year" in draft_problems(draft(claims=twice))
    renamed = [*claims_for(3), {**claim(1, "year"), "claim_id": "other"}]
    assert "two claims give the year of 10.1234/p1" in draft_problems(draft(claims=renamed))


def test_a_row_without_a_doi_needs_no_claims() -> None:
    assert draft_problems(draft(extra_row="| 4 | LOW | No DOI here | none | NEW |\n")) == ""


def test_a_table_without_any_doi_cannot_be_verified() -> None:
    text = draft(rows=0, claims=[], extra_row="| 1 | LOW | No DOI here | none | NEW |\n")
    assert "no row of the Findings table has a DOI" in draft_problems(text)


@pytest.mark.parametrize("section", check_scout.DRAFT_SECTIONS)
def test_a_missing_section_is_found(section: str) -> None:
    text = draft().replace(f"## {section}", "Something else")
    assert f"there is no '## {section}' section" in draft_problems(text)


@pytest.mark.parametrize(
    ("damage", "expected"),
    [
        (lambda text: text + "\nThat is all.\n", "doesn't end with"),
        (lambda text: text[: len(text) - 200], "no complete claims.jsonl block"),
        (lambda text: text.replace('{"claim_id": "10.1234-p2-year"', "{oops", 1), "line 7"),
    ],
)
def test_a_damaged_ending_is_found(damage, expected: str) -> None:
    assert expected in draft_problems(damage(draft()))


@pytest.mark.parametrize(
    ("cell", "doi"),
    [
        ("10.1234/Abc.5", "10.1234/abc.5"),
        ("`10.1234/abc`", "10.1234/abc"),
        ("[10.1234/abc](https://doi.org/10.1234/abc)", "10.1234/abc"),
        ("https://doi.org/10.1234/abc", "10.1234/abc"),
        ("(10.1234/abc)", "10.1234/abc"),
        ("10.1016/S0140-6736(05)67489-0", "10.1016/s0140-6736(05)67489-0"),
        ("10.1002/(SICI)1097(199)1:1(1)", "10.1002/(sici)1097(199)1:1(1)"),
        ("none", ""),
    ],
)
def test_a_doi_is_read_however_the_cell_writes_it(cell: str, doi: str) -> None:
    rows = check_scout.table_rows(TABLE_HEAD + f"| 1 | HIGH | T | {cell} | NEW |\n")
    assert rows == [("1", doi)]


# ---------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------


def test_one_pass_repeated_does_not_stand_for_five_claims() -> None:
    """Five lines, five passes, and four claims that nobody checked (GPT's review, 0.5.0)."""
    problems = report_problems(report(1, [verdict(claim(1, "authors"))] * 5), 1)
    assert "10.1234-p1-authors has more than one verdict" in problems
    for category in ("year", "title", "citation_count", "doi_resolves"):
        assert f"10.1234-p1-{category} has no verdict" in problems


def test_a_verdict_on_a_claim_nobody_made_is_found() -> None:
    more = [*(verdict(of) for of in claims_for(3)), verdict(claim(9, "year"))]
    assert "a claim that nobody made" in report_problems(report(verdicts=more))


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"doi": "10.1234/P2"}, "names another DOI or category"),
        ({"category": "title"}, "names another DOI or category"),
        ({"proposer_value": 1999}, "on another value than the draft's"),
    ],
)
def test_a_verdict_must_be_on_the_claim_as_made(change: dict, expected: str) -> None:
    verdicts = [verdict(of) for of in claims_for(3)]
    verdicts[1] = {**verdicts[1], **change}
    assert expected in report_problems(report(verdicts=verdicts))


def test_a_number_written_as_text_is_the_same_value() -> None:
    verdicts = [verdict(of) for of in claims_for(3)]
    verdicts[1] = {**verdicts[1], "proposer_value": "2020"}
    assert report_problems(report(verdicts=verdicts)) == ""


def test_a_report_that_lost_its_middle_is_found() -> None:
    """Its block is whole, which was all that used to be looked at."""
    text = report()
    start, end = text.index("## Landscape"), text.index("## Gaps noticed")
    problems = report_problems(text[:start] + text[end:])
    assert "the draft's '## Landscape' section is missing" in problems
    assert "the draft's '## Thematic clusters' section is missing" in problems


def test_a_row_lost_from_the_corrected_table_is_found() -> None:
    head, corrected = report().split("## Corrected findings table")
    text = head + "## Corrected findings table" + corrected.replace("| 2 | HIGH |", "| 1 | HIGH |")
    assert "row 2 is missing from the corrected table" in report_problems(text)


def test_a_reworded_section_is_mentioned_but_does_not_fail(tmp_path: Path, capsys) -> None:
    text = report().replace("Two.", "Three.")
    status, _ = _run_report(tmp_path, text)
    assert status == 0
    assert "CHANGED: '## Thematic clusters'" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# The command line
# ---------------------------------------------------------------------------


def _run_draft(folder: Path, text: str) -> tuple[int, str]:
    """Check a draft; return the exit status and what was written."""
    (folder / "draft.md").write_text(text)
    out = folder / "claims.jsonl"
    out.write_text("left over from before")
    status = check_scout.main(["check_scout.py", "draft", str(folder / "draft.md"), str(out)])
    return status, out.read_text()


def _run_report(folder: Path, text: str, on: str | None = None) -> tuple[int, str]:
    """Check a report on the usual draft, or on another; return the same two things."""
    draft_status, _ = _run_draft(folder, draft() if on is None else on)
    assert draft_status in (0, 3)
    (folder / "report.md").write_text(text)
    names = ("report.md", "draft.md", "claims.jsonl", "corrections.jsonl")
    status = check_scout.main(["check_scout.py", "report", *(str(folder / n) for n in names)])
    return status, (folder / "corrections.jsonl").read_text()


def test_the_records_are_written_only_when_the_file_is_complete(tmp_path: Path) -> None:
    """A later step that ignored the exit status would find nothing to count."""
    status, written = _run_draft(tmp_path, draft())
    assert (status, len(written.splitlines())) == (0, 15)
    assert _run_draft(tmp_path, draft() + "\nmore\n") == (1, "")
    status, written = _run_report(tmp_path, report())
    assert (status, len(written.splitlines())) == (0, 15)
    assert _run_report(tmp_path, report() + "\nmore\n") == (1, "")


def test_a_draft_from_before_the_block_is_told_apart(tmp_path: Path, capsys) -> None:
    """It can still be verified: the report then holds one `_legacy` line."""
    old = draft().split("## Machine-readable")[0]
    legacy = report(verdicts=[{"claim_id": "_legacy", "status": "unverifiable"}])
    assert _run_draft(tmp_path, old) == (3, "")
    assert _run_report(tmp_path, legacy, on=old)[0] == 0
    assert _run_report(tmp_path, report(), on=old)[0] == 1
    assert "one _legacy line" in capsys.readouterr().err


def test_a_missing_file_and_wrong_arguments_are_errors(tmp_path: Path) -> None:
    missing = str(tmp_path / "nothing.md")
    assert check_scout.main(["check_scout.py", "draft", missing, str(tmp_path / "c")]) == 1
    assert check_scout.main(["check_scout.py", "draft", missing]) == 2
    assert check_scout.main(["check_scout.py", "other", missing, "x"]) == 2


def test_a_long_list_of_problems_is_cut_short(tmp_path: Path, capsys) -> None:
    _run_draft(tmp_path, draft(rows=50, claims=claims_for(1)))
    error = capsys.readouterr().err
    assert len(error.splitlines()) == check_scout.MOST_PROBLEMS + 2
    assert "and 225 more" in error
