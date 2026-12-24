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
    "title": "A | B",
    "citation_count": 7,
    "doi_resolves": True,
}
TABLE_HEAD = (
    "| # | Fit | Cites | Authors (Year) | Title | DOI | Status |\n"
    "| --- | --- | --- | --- | --- | --- | --- |\n"
)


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
    lines = [table_row(n) for n in range(1, rows + 1)]
    return TABLE_HEAD + "".join(lines) + extra


def table_row(number: int, doi: str | None = None, title: str = "A \\| B") -> str:
    """Return a row that shows what `claims_for` claims, or one with another DOI or title."""
    doi = f"10.1234/P{number}" if doi is None else doi
    return f"| {number} | HIGH | 7 | Ash & Birch (2020) | {title} | {doi} | NEW |\n"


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
    assert draft_problems(draft(extra_row=table_row(4, doi="none"))) == ""


def test_a_table_without_any_doi_cannot_be_verified() -> None:
    text = draft(rows=0, claims=[], extra_row=table_row(1, doi="none"))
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
    rows, problems = check_scout.read_table(TABLE_HEAD + table_row(1, doi=cell))
    assert ([row.doi for row in rows], problems) == ([doi], [])


@pytest.mark.parametrize(
    ("old", "new", "category"),
    [
        ("Ash & Birch (2020)", "Cole et al. (2020)", "authors"),
        ("Ash & Birch (2020)", "Ash & Birch (2021)", "year"),
        ("A \\| B", "Another title", "title"),
        ("| 7 |", "| 70 |", "citation_count"),
    ],
)
def test_the_table_shows_what_is_claimed(old: str, new: str, category: str) -> None:
    """The claims are what gets checked, and the table is what gets read."""
    text = draft().replace(table_row(2), table_row(2).replace(old, new))
    assert f"row 2 doesn't show the {category} that is claimed" in draft_problems(text)


def test_a_row_may_show_the_online_year_beside_the_issues() -> None:
    """The claim is about the first of the two, and nothing but that form is let through."""
    shown = "Ash & Birch (2020; online 2019)"
    assert draft_problems(draft().replace("Ash & Birch (2020) |", f"{shown} |")) == ""
    for wrong in ("(2019; online 2020)", "(2020; 2019)", "(2020; online)", "(2020; print 2019)"):
        text = draft().replace("Ash & Birch (2020) |", f"Ash & Birch {wrong} |")
        assert "year" in draft_problems(text), wrong


def test_formatting_is_not_a_difference() -> None:
    marked = table_row(2).replace("A \\| B", "**A  \\| b**").replace("| 7 |", "| `7` |")
    assert draft_problems(draft().replace(table_row(2), marked)) == ""


def test_thousands_and_missing_counts_compare() -> None:
    claims = claims_for(2)
    claims[3]["value"], claims[8]["value"] = 1414, None
    first, second = (
        table_row(1).replace("| 7 |", "| 1,414 |"),
        table_row(2).replace("| 7 |", "| — |"),
    )
    text = draft(rows=2, claims=claims).replace(table(2), TABLE_HEAD + first + second)
    assert draft_problems(text) == ""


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


def with_tables(original: str, corrected: str, verdicts: list[dict] | None = None) -> str:
    """Return the usual report with other tables in it."""
    text, mark = report(verdicts=verdicts), "## Corrected findings table"
    head, tail = text.split(mark)
    return head.replace(table(3), original) + mark + tail.replace(table(3), corrected)


@pytest.mark.parametrize(
    ("corrected", "expected"),
    [
        (TABLE_HEAD + table_row(1) + table_row(3), "row 2 is missing from the corrected table"),
        (table(3, table_row(4)), "row 4 of the corrected table is not in the draft"),
        (table(3).replace("10.1234/P2", "10.1234/P1"), "row 2 of the corrected table is about"),
        (table(3).replace("| 2 | HIGH |", "| 1 | HIGH |"), "two rows have the number 1"),
        (table(3).replace("| 2 | HIGH |", "|  | HIGH |"), "a row has no number"),
        (table(2) + "\nAnd:\n\n" + TABLE_HEAD + table_row(3), "two tables with a DOI column"),
        (table(2) + "| 3 | HIGH | 10.1234/P3 |\n", "doesn't have 7 cells"),
        ("", "row 1 is missing from the corrected table"),
    ],
)
def test_the_corrected_table_lists_the_same_papers(corrected: str, expected: str) -> None:
    """One paper swapped for another used to pass with the first one's verdicts (GPT's review)."""
    assert expected in report_problems(with_tables(table(3), corrected))


@pytest.mark.parametrize("original", ["", table(2), table(3).replace("| 7 |", "| 8 |", 1)])
def test_the_original_table_is_the_drafts(original: str) -> None:
    assert "the original findings table is not the draft's" in report_problems(
        with_tables(original, table(3))
    )


@pytest.mark.parametrize(
    ("old", "new"),
    [("| Title |", "| Paper title |"), ("| Cites |", "| Citations |"), ("| Status |", "| Title |")],
)
def test_the_corrected_table_has_the_drafts_columns(old: str, new: str) -> None:
    """Under another heading, another paper's title went unnoticed (GPT's third review)."""
    renamed = table(3).replace(old, new, 1).replace("A \\| B", "Another paper", 1)
    problems = report_problems(with_tables(table(3), renamed))
    assert (
        "Corrected findings table: " in problems or "doesn't have the draft's columns" in problems
    )


@pytest.mark.parametrize(
    "heading", ["## Corrected findings table", "## Verification", "## Landscape"]
)
def test_a_section_that_comes_twice_is_refused(heading: str) -> None:
    """The second would be read by the user, and by no check."""
    text = report()
    start = text.index("## Machine-readable")
    twice = text[:start] + f"{heading}\n\n{table(3)}\n" + text[start:]
    assert f"the section '{heading}" in report_problems(twice)


def test_a_column_that_is_missing_shows_nothing() -> None:
    row = check_scout.Row("1", "10.1234/p1", {"#": "1", "doi": "10.1234/p1"})
    assert not check_scout.shows(row, "title", "A | B")
    assert check_scout.shows(row, "doi_resolves", True)  # it has no column of its own


def test_a_draft_with_a_column_twice_is_refused() -> None:
    text = draft().replace("| Status |", "| Title |")
    assert "two columns are named 'title'" in draft_problems(text)


def test_a_paper_without_a_doi_is_known_by_its_title() -> None:
    extra = table_row(4, doi="none", title="One")
    text = draft(extra_row=extra)
    same = with_tables(table(3, extra), table(3, extra))
    other = with_tables(table(3, extra), table(3, extra.replace("One", "Two")))
    assert check_scout.check_report(same, text, claims_for(3))[1] == []
    problems = "\n".join(check_scout.check_report(other, text, claims_for(3))[1])
    assert "row 4 of the corrected table is about another paper" in problems


def _with_status(category: str, status: str) -> list[dict]:
    """Return verdicts that all pass, but for one on row 2."""
    return [
        verdict(of, status if (of["doi"], of["category"]) == ("10.1234/P2", category) else "pass")
        for of in claims_for(3)
    ]


@pytest.mark.parametrize(
    ("category", "old", "new"),
    [
        ("authors", "Ash & Birch (2020)", "Cole et al. (2020)"),
        ("year", "Ash & Birch (2020)", "Ash & Birch (2021)"),
        ("title", "A \\| B", "C"),
        ("citation_count", "| 7 |", "| 1,234 |"),
    ],
)
def test_the_corrected_table_does_what_the_verdicts_say(category: str, old: str, new: str) -> None:
    """A failed value is changed, and only a failed one: that table is what the user reads."""
    fixed = TABLE_HEAD + table_row(1) + table_row(2).replace(old, new) + table_row(3)
    failed = _with_status(category, "fail")
    assert report_problems(with_tables(table(3), fixed, failed)) == ""
    assert f"row 2 still shows the {category} that failed" in report_problems(
        with_tables(table(3), table(3), failed)
    )
    for status in ("pass", "unverifiable"):
        text = with_tables(table(3), fixed, _with_status(category, status))
        assert f"row 2 shows another {category} than the one that was" in report_problems(text)
    for shown in (table(3), fixed):
        text = with_tables(table(3), shown, _with_status(category, "partial"))
        assert report_problems(text) == ""


TWO_YEARS = "Ash & Birch (2020; online 2019)"


@pytest.mark.parametrize(
    ("status", "corrected", "problem"),
    [
        ("pass", TWO_YEARS, ""),
        ("unverifiable", TWO_YEARS, ""),
        ("pass", "Ash & Birch (2020; online 1919)", "shows another year"),
        ("pass", "Ash & Birch (2020)", "shows another year"),
        ("fail", "Ash & Birch (2020; online 2018)", ""),
        ("fail", "Ash & Birch (2020)", ""),
        ("fail", "Ash & Birch (2021; online 2019)", ""),
        ("fail", TWO_YEARS, "still shows the year that failed"),
    ],
)
def test_a_verdict_on_a_row_with_two_years_covers_both(
    status: str, corrected: str, problem: str
) -> None:
    """A wrong online year has to be correctable, and a right one can't change unseen."""
    drafted = draft().replace("| Ash & Birch (2020) |", f"| {TWO_YEARS} |", 1)
    text = report(
        verdicts=[
            verdict(of, status if of["claim_id"] == "10.1234-p1-year" else "pass")
            for of in claims_for(3)
        ]
    )
    first, second = text.split("## Corrected findings table")
    first = first.replace("| Ash & Birch (2020) |", f"| {TWO_YEARS} |", 1)
    second = second.replace("| Ash & Birch (2020) |", f"| {corrected} |", 1)
    text = f"{first}## Corrected findings table{second}"
    found = "\n".join(check_scout.check_report(text, drafted, claims_for(3))[1])
    assert (problem in found) if problem else found == ""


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


def test_a_claims_file_cut_short_does_not_decide_what_was_checked(tmp_path: Path, capsys) -> None:
    """One claim left in the file, and one pass for it, used to be a PASS (GPT's review)."""
    one = claim(1, "authors")
    for name, text in (("draft.md", draft(1)), ("report.md", report(1, [verdict(one)]))):
        (tmp_path / name).write_text(text)
    (tmp_path / "claims.jsonl").write_text(json.dumps(one) + "\n")
    names = ("report.md", "draft.md", "claims.jsonl", "corrections.jsonl")
    status = check_scout.main(["check_scout.py", "report", *(str(tmp_path / n) for n in names)])
    error = capsys.readouterr().err
    assert (status, (tmp_path / "corrections.jsonl").read_text()) == (1, "")
    assert "10.1234-p1-year has no verdict" in error
    assert "doesn't hold the draft's claims" in error


def test_a_claims_file_from_another_draft_is_refused(tmp_path: Path, capsys) -> None:
    assert _run_draft(tmp_path, draft(2))[0] == 0
    (tmp_path / "draft.md").write_text(draft(3))
    (tmp_path / "report.md").write_text(report(3))
    names = ("report.md", "draft.md", "claims.jsonl", "corrections.jsonl")
    assert check_scout.main(["check_scout.py", "report", *(str(tmp_path / n) for n in names)]) == 1
    assert "doesn't hold the draft's claims" in capsys.readouterr().err


def test_an_empty_claims_file_is_not_a_legacy_draft(tmp_path: Path, capsys) -> None:
    """Only a draft without the block is one."""
    (tmp_path / "draft.md").write_text(draft())
    legacy = report(verdicts=[{"claim_id": "_legacy", "status": "unverifiable"}])
    (tmp_path / "report.md").write_text(legacy)
    (tmp_path / "claims.jsonl").write_text("")
    names = ("report.md", "draft.md", "claims.jsonl", "corrections.jsonl")
    assert check_scout.main(["check_scout.py", "report", *(str(tmp_path / n) for n in names)]) == 1
    assert "has no verdict" in capsys.readouterr().err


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
