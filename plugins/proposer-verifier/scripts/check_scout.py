#!/usr/bin/env python3
"""
check_scout.py
==============

Is a literature scout's file complete? Run on each agent's file before
anything relies on it.

    check_scout.py draft DRAFT CLAIMS
        Check the proposer's draft, and write its claims to CLAIMS.

    check_scout.py report REPORT DRAFT CLAIMS CORRECTIONS
        Check the verifier's report against the draft and its claims, and
        write the verdicts to CORRECTIONS.

Why: a run's verdict is counted from the verifier's lines, and a count can't
see what isn't there. One claim passed five times, with the row's other four
never checked, counted as five passes. A report that had lost its middle
passed too, since only the block at its end was looked at.

A **draft** is complete when it has every section of the scout's output
contract; ends with the closing marker of its claims block; and holds, for
each row of the Findings table that has a DOI, exactly one claim in each of
the five categories, saying what the table shows, and no claim for anything
else.

A **report** is complete when it has the verifier's own sections and every
section of the draft; ends with its closing marker; copies the draft's table;
has the same papers under the same numbers in the corrected table, with a
passed value as it was and a failed one changed; and gives exactly one
verdict for each claim, naming the same identifier, DOI, category, and
proposed value. The claims are read from the draft again, and CLAIMS must
still hold them: a list cut short between the two steps would otherwise
decide what counts as checked.

What it can't see: a paper that the proposer found and then left out of both
the table and the claims.

Every problem found is printed to standard error, one to a line. A section
that the verifier changed, though it should have passed through as it was,
is printed as `CHANGED:` and doesn't fail the check.

Uses the standard library only.

Exit status: 0 when the file is complete; 1 when it isn't, or can't be read;
2 for a usage error; 3 for a draft with no claims block at all, which is how
drafts looked before the block existed. The output file is written only on
0, and is otherwise left empty.
"""

from __future__ import annotations

import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from loop_tools import extract_block, json_line, parse_record, text_lines
from split_claims import canonical_doi

CATEGORIES = ("authors", "year", "title", "citation_count", "doi_resolves")

FINDINGS = "Findings table"
#: The sections every draft has. "Venue analysis" and "Deeper chaining
#: candidates" depend on the request.
DRAFT_SECTIONS = (
    "TL;DR",
    FINDINGS,
    "Proposer self-check",
    "Landscape",
    "Thematic clusters",
    "Suggested reading",
    "Gaps noticed",
    "Library actions",
)
#: The sections the verifier adds.
REPORT_SECTIONS = ("Verification", "Original findings table", "Corrected findings table")
MACHINE_SECTION = "Machine-readable"

#: The column of the table that shows each kind of claim. A year stands in
#: brackets after the authors. `doi_resolves` has no column of its own.
COLUMNS = {
    "authors": "authors (year)",
    "year": "authors (year)",
    "title": "title",
    "citation_count": "cites",
}
#: How a table says that there is no value.
NO_VALUE = frozenset({"", "-", "–", "—", "?", "n/a", "none", "null", "unknown"})

#: A DOI inside a table cell, which may be plain, in backticks, or a link.
CELL_DOI = re.compile(r"10\.\d{4,9}/[^\s`<>\]|]+")
#: Used where a list of problems could run to hundreds of lines.
MOST_PROBLEMS = 20


def read_sections(text: str) -> dict[str, str]:
    """
    Split Markdown at its `## ` headings.

    Returns:
        Each heading's text, without the hashes, with what stands under it.
        A heading that comes twice keeps its first text.
    """
    sections: dict[str, list[str]] = {}
    under: list[str] = []  # lines before the first heading go nowhere
    for line in text_lines(text):
        if not line.startswith("## "):
            under.append(line)
            continue
        heading, under = line[3:].strip(), []
        sections.setdefault(heading, under)
    return {heading: "\n".join(lines).strip() for heading, lines in sections.items()}


def repeated_sections(text: str) -> list[str]:
    """
    Return a problem for each section that comes twice.

    Only the first would be checked, and a reader sees both. Two headings
    count as the same section when one begins with the other's fixed name.
    """
    headings = [line[3:].strip().casefold() for line in text_lines(text) if line.startswith("## ")]
    known = (*DRAFT_SECTIONS, *REPORT_SECTIONS)
    named = [
        next((name for name in known if heading.startswith(name.casefold())), heading)
        for heading in headings
    ]
    return [f"the section '## {name}' comes more than once" for name in repeats(named)]


def find_section(sections: dict[str, str], name: str) -> str | None:
    """Return the text of the first section whose heading starts with `name`."""
    for heading, text in sections.items():
        if heading.casefold().startswith(name.casefold()):
            return text
    return None


@dataclass(frozen=True)
class Row:
    """One row of a findings table."""

    number: str
    doi: str  # in canonical form; empty when the row has none
    cells: dict[str, str]  # every cell as plain text, by its column's name


def read_table(section: str) -> tuple[list[Row], list[str]]:
    """
    Read the findings table in `section`: the one table with a DOI column.

    Returns:
        Its rows, and a line for each thing that makes the table ambiguous:
        a second table, a row that is short of cells, or a number that is
        missing or used twice.
    """
    rows: list[Row] = []
    problems: list[str] = []
    names: list[str] | None = None  # the columns of the table being read
    tables = 0
    for line in map(str.strip, text_lines(section)):
        if not line.startswith("|"):
            names = None
            continue
        cells = [plain(cell) for cell in re.split(r"(?<!\\)\|", line)[1:-1]]
        if names is None:
            names = cells
            if "doi" in names:
                tables += 1
                problems += [f"two columns are named '{name}'" for name in repeats(names)]
        elif "doi" in names and not all(re.fullmatch(r":?-+:?", cell) for cell in cells):
            if len(cells) != len(names):
                problems.append(f"the row '{line[:60]}' doesn't have {len(names)} cells")
                continue
            found = CELL_DOI.search(cells[names.index("doi")])
            doi = cell_doi(found.group(0)) if found else ""
            rows.append(Row(cells[0], doi, dict(zip(names, cells, strict=True))))
    if tables > 1:
        problems.append("there are two tables with a DOI column")
    numbers = [row.number for row in rows]
    problems += [f"two rows have the number {number}" for number in repeats(numbers) if number]
    problems += ["a row has no number"] * ("" in numbers)
    return rows, problems


def plain(text: object) -> str:
    """Return text as a reader sees it: no Markdown emphasis or escapes, one kind of space."""
    text = re.sub(r"\\([|*_`])", r"\1", re.sub(r"(?<!\\)[*`]", "", str(text)))
    return " ".join(text.split()).casefold()


def as_shown(category: str, text: object) -> str:
    """
    Reduce a claimed value, or the cell that shows it, to a form that can be compared.

    Authors come without the year that follows them, a year on its own, and a
    count without separators. A row may show two years, "(2025; online 2024)";
    a claim's value is the first, and `online_year` gives the second. No value
    at all is an empty string.
    """
    value = "" if text is None else plain(text)
    if category in ("authors", "year"):
        dated = re.fullmatch(r"(.*?)\s*\((\d{4})[a-z]?(?:; online \d{4})?\)", value)
        if category == "year":
            value = dated.group(2) if dated else value
        elif dated:
            value = dated.group(1)
    elif category == "citation_count":
        value = re.sub(r"[,\s]", "", value)
    return "" if value in NO_VALUE else value


def online_year(row: Row) -> str:
    """Return the online year that a row shows beside the year of the issue, or nothing."""
    second = re.search(r"\(\d{4}[a-z]?; online (\d{4})\)$", row.cells.get(COLUMNS["year"], ""))
    return second.group(1) if second else ""


def cell_doi(text: str) -> str:
    """Return a DOI from a table cell in canonical form, without a link's closing bracket."""
    text = text.rstrip(".,;")
    while text.endswith(")") and text.count(")") > text.count("("):
        text = text[:-1].rstrip(".,;")
    return canonical_doi(text) or ""


def same_value(first: object, second: object) -> bool:
    """Whether two claimed values are the same, whatever type carried them."""
    return plain(first) == plain(second)


def last_line(text: str) -> str:
    """Return the last line of `text` that isn't blank."""
    return next((line.strip() for line in reversed(text_lines(text)) if line.strip()), "")


def read_block(text: str, marker: str, problems: list[str]) -> list[dict]:
    """Return the records of the file's closing block, adding what is wrong to `problems`."""
    if last_line(text) != f"<!-- END {marker} -->":
        problems.append(f"the file doesn't end with <!-- END {marker} -->")
    lines = extract_block(text, marker)
    if not lines:
        problems.append(f"there is no complete {marker} block")
        return []
    records = []
    for number, line in enumerate(lines, start=1):
        record = parse_record(line)
        if record is None:
            problems.append(f"{marker} line {number} is not one JSON object with a claim_id")
        else:
            records.append(record)
    return records


def key_of(record: dict) -> tuple[str, str]:
    """Return what a claim or verdict is about: its DOI, in canonical form, and its category."""
    return canonical_doi(record.get("doi")) or "", str(record.get("category") or "").strip()


def repeats(values: list) -> list:
    """Return the values that occur more than once, each one once."""
    return [value for value, count in Counter(values).items() if count > 1]


def shows(row: Row, category: str, value: object) -> bool:
    """
    Whether the row shows this value. A column that is missing doesn't.

    `doi_resolves` has no column, so there is nothing that could show another.
    """
    if category not in COLUMNS:
        return True
    cell = row.cells.get(COLUMNS[category])
    return cell is not None and as_shown(category, cell) == as_shown(category, value)


def check_draft(text: str) -> tuple[list[dict], list[str]]:
    """
    Check a proposer's draft.

    Returns:
        Its claims, and a line for each problem found.
    """
    problems = repeated_sections(text)
    sections = read_sections(text)
    for name in DRAFT_SECTIONS:
        if find_section(sections, name) is None:
            problems.append(f"there is no '## {name}' section")
    claims = read_block(text, "claims.jsonl", problems)

    rows, ambiguous = read_table(find_section(sections, FINDINGS) or "")
    problems += [f"Findings table: {line}" for line in ambiguous]
    dois = [row.doi for row in rows if row.doi]
    if not rows:
        problems.append("the Findings table has no rows")
    elif not dois:
        problems.append("no row of the Findings table has a DOI, so nothing can be verified")
    problems += [f"two rows of the Findings table have the DOI {doi}" for doi in repeats(dois)]
    problems += [
        f"the Findings table has no '{column}' column"
        for column in dict.fromkeys(COLUMNS.values())
        if rows and column not in rows[0].cells
    ]

    problems += [
        f"two claims have the claim_id {claim_id}"
        for claim_id in repeats([claim.get("claim_id") for claim in claims])
    ]
    keys = [key_of(claim) for claim in claims]
    problems += [f"two claims give the {category} of {doi}" for doi, category in repeats(keys)]
    problems += [
        f"claim {claim.get('claim_id')} has no value" for claim in claims if "value" not in claim
    ]
    expected = {(row.doi, category): row for row in rows if row.doi for category in CATEGORIES}
    problems += [
        f"row {row.number} ({doi}) has no {category} claim"
        for (doi, category), row in expected.items()
        if (doi, category) not in set(keys)
    ]
    for claim, key in zip(claims, keys, strict=True):
        if key not in expected:
            name = claim.get("claim_id")
            problems.append(f"claim {name} is not about any row of the Findings table")
        elif not shows(expected[key], key[1], claim.get("value")):
            problems.append(
                f"row {expected[key].number} doesn't show the {key[1]} that is claimed for it"
            )
    return claims, problems


def check_report(text: str, draft: str, claims: list[dict]) -> tuple[list[dict], list[str]]:
    """
    Check a verifier's report against the draft and the draft's claims.

    `claims` are the draft's own, or empty for a draft from before the claims
    block existed. The report then holds the single `_legacy` line, and no
    verdicts to match.

    Returns:
        Its verdicts, and a line for each problem found. A line that starts
        with `CHANGED:` is a remark, not a problem.
    """
    problems = repeated_sections(text)
    sections, before = read_sections(text), read_sections(draft)
    for name in REPORT_SECTIONS:
        if find_section(sections, name) is None:
            problems.append(f"there is no '## {name}' section")
    for heading, passage in before.items():
        if heading.startswith((FINDINGS, MACHINE_SECTION)):
            continue
        if heading not in sections:
            problems.append(f"the draft's '## {heading}' section is missing")
        elif sections[heading].split() != passage.split():
            problems.append(f"CHANGED: '## {heading}' differs from the draft")

    drafted, _ = read_table(find_section(before, FINDINGS) or "")
    tables = {}
    for name in REPORT_SECTIONS[1:]:
        tables[name], ambiguous = read_table(find_section(sections, name) or "")
        problems += [f"{name}: {line}" for line in ambiguous]
    original, corrected = tables.values()
    if original != drafted:
        problems.append("the original findings table is not the draft's")
    if drafted and corrected and drafted[0].cells.keys() != corrected[0].cells.keys():
        problems.append("the corrected table doesn't have the draft's columns")
    problems += compare_papers(drafted, corrected)

    verdicts = read_block(text, "corrections.jsonl", problems)
    if not claims:
        if [verdict.get("claim_id") for verdict in verdicts] != ["_legacy"]:
            problems.append("the draft has no claims, so the report should hold one _legacy line")
        return verdicts, problems

    claim_of = {claim.get("claim_id"): claim for claim in claims}
    given = [verdict.get("claim_id") for verdict in verdicts]
    problems += [f"{claim_id} has more than one verdict" for claim_id in repeats(given)]
    problems += [f"{claim_id} has no verdict" for claim_id in claim_of if claim_id not in given]
    for verdict in verdicts:
        claim_id = verdict.get("claim_id")
        claim = claim_of.get(claim_id)
        if claim is None:
            problems.append(f"the verdict for {claim_id} is for a claim that nobody made")
        elif key_of(verdict) != key_of(claim):
            problems.append(f"the verdict for {claim_id} names another DOI or category")
        elif not same_value(verdict.get("proposer_value"), claim.get("value")):
            problems.append(f"the verdict for {claim_id} is on another value than the draft's")
        else:
            problems += check_correction(drafted, corrected, verdict)
    return verdicts, problems


def compare_papers(drafted: list[Row], corrected: list[Row]) -> list[str]:
    """
    Say where the corrected table doesn't list the draft's papers under the draft's numbers.

    The other sections refer to rows by number, and a reader takes the paper
    from this table, so a paper swapped for another here would carry the
    first one's verdicts. A row without a DOI is known by its title.
    """
    before = {row.number: row for row in drafted}
    after = {row.number: row for row in corrected}
    problems = [f"row {n} is missing from the corrected table" for n in before if n not in after]
    problems += [
        f"row {n} of the corrected table is not in the draft" for n in after if n not in before
    ]
    for number in before.keys() & after.keys():
        old, new = before[number], after[number]
        if old.doi != new.doi or (not old.doi and old.cells.get("title") != new.cells.get("title")):
            problems.append(f"row {number} of the corrected table is about another paper")
    return sorted(problems)


def check_correction(drafted: list[Row], corrected: list[Row], verdict: dict) -> list[str]:
    """
    Check that the corrected table does what the verdict says.

    A value that passed, or that nobody could check, stays as it was claimed.
    One that failed is no longer shown. A partial match may go either way.
    Where a row shows two years, the verdict on its year covers both.
    """
    doi, category = key_of(verdict)
    row = next((row for row in corrected if row.doi == doi), None)
    status = str(verdict.get("status") or "").strip().casefold()
    if row is None or category not in COLUMNS or status == "partial":
        return []
    kept = shows(row, category, verdict.get("proposer_value"))
    if category == "year":
        before = next((each for each in drafted if each.doi == doi), row)
        kept = kept and online_year(row) == online_year(before)
    if status == "fail" and kept:
        return [f"row {row.number} still shows the {category} that failed"]
    if status != "fail" and not kept:
        return [f"row {row.number} shows another {category} than the one that was checked"]
    return []


def report_problems(path: Path, problems: list[str]) -> bool:
    """Print the problems to standard error, and return whether any fails the check."""
    for remark in [line for line in problems if line.startswith("CHANGED:")]:
        print(remark, file=sys.stderr)
    failures = [line for line in problems if not line.startswith("CHANGED:")]
    if failures:
        print(f"check_scout: {path} is not complete:", file=sys.stderr)
        for line in failures[:MOST_PROBLEMS]:
            print(f"- {line}", file=sys.stderr)
        if len(failures) > MOST_PROBLEMS:
            print(f"- and {len(failures) - MOST_PROBLEMS} more", file=sys.stderr)
    return bool(failures)


def has_claims_block(text: str) -> bool:
    """Whether a draft has, or was meant to have, a claims block. Older drafts have none."""
    return "claims.jsonl" in text


def write_records(target: Path, records: list[dict]) -> None:
    """Write one JSON object to a line."""
    target.write_text("".join(map(json_line, records)), encoding="utf-8")


def main(argv: list[str]) -> int:
    """Run the check named on the command line."""
    if not (len(argv) == 4 and argv[1] == "draft" or len(argv) == 6 and argv[1] == "report"):
        print(
            "usage: check_scout.py draft DRAFT CLAIMS\n"
            "       check_scout.py report REPORT DRAFT CLAIMS CORRECTIONS",
            file=sys.stderr,
        )
        return 2
    target = Path(argv[-1])
    try:
        target.write_text("", encoding="utf-8")
        text = Path(argv[2]).read_text(encoding="utf-8-sig", errors="replace")
        if argv[1] == "draft":
            if not has_claims_block(text):
                print(f"check_scout: {argv[2]} has no claims block", file=sys.stderr)
                return 3
            records, problems = check_draft(text)
        else:
            draft = Path(argv[3]).read_text(encoding="utf-8-sig", errors="replace")
            # This script wrote the claims itself, so they start with no byte order mark.
            lines = text_lines(Path(argv[4]).read_text(encoding="utf-8"))
            claims, faults = check_draft(draft) if has_claims_block(draft) else ([], [])
            records, problems = check_report(text, draft, claims)
            if [parse_record(line) for line in lines if line.strip()] != claims:
                problems.append(f"{argv[4]} doesn't hold the draft's claims: check the draft again")
            problems += [f"the draft: {line}" for line in faults]
    except (OSError, ValueError) as error:
        print(f"check_scout: {error}", file=sys.stderr)
        return 1
    if report_problems(Path(argv[2]), problems):
        return 1
    write_records(target, records)
    papers = len({key_of(record)[0] for record in records})
    noun = "claims" if argv[1] == "draft" else "verdicts"
    print(f"complete: {len(records)} {noun} on {papers} papers, written to {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
