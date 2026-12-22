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
the five categories, and no claim for anything else.

A **report** is complete when it has the verifier's own sections and every
section of the draft; ends with its closing marker; keeps every row of the
draft's table in the corrected one; and gives exactly one verdict for each
claim, naming the same identifier, DOI, category, and proposed value.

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

import json
import re
import sys
from collections import Counter
from pathlib import Path

from loop_tools import extract_block, parse_record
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
    for line in text.splitlines():
        if not line.startswith("## "):
            under.append(line)
            continue
        heading, under = line[3:].strip(), []
        sections.setdefault(heading, under)
    return {heading: "\n".join(lines).strip() for heading, lines in sections.items()}


def find_section(sections: dict[str, str], name: str) -> str | None:
    """Return the text of the first section whose heading starts with `name`."""
    for heading, text in sections.items():
        if heading.casefold().startswith(name.casefold()):
            return text
    return None


def table_rows(section: str) -> list[tuple[str, str]]:
    """
    Read the first table in `section` that has a DOI column.

    Returns:
        For each row, the text of its first cell (the row number) and its
        DOI in canonical form, or an empty string when it has none.
    """
    rows: list[tuple[str, str]] = []
    column: int | None = None
    for line in section.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            if rows:
                break
            column = None
            continue
        cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", line)[1:-1]]
        if column is None:
            names = [cell.casefold() for cell in cells]
            column = names.index("doi") if "doi" in names else None
        elif cells and not all(re.fullmatch(r":?-+:?", cell) for cell in cells):
            found = CELL_DOI.search(cells[column]) if column < len(cells) else None
            rows.append((cells[0], cell_doi(found.group(0)) if found else ""))
    return rows


def cell_doi(text: str) -> str:
    """Return a DOI from a table cell in canonical form, without a link's closing bracket."""
    text = text.rstrip(".,;")
    while text.endswith(")") and text.count(")") > text.count("("):
        text = text[:-1].rstrip(".,;")
    return canonical_doi(text) or ""


def same_value(first: object, second: object) -> bool:
    """Whether two claimed values are the same, whatever type carried them."""
    return str(first).strip().casefold() == str(second).strip().casefold()


def last_line(text: str) -> str:
    """Return the last line of `text` that isn't blank."""
    return next((line.strip() for line in reversed(text.splitlines()) if line.strip()), "")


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


def check_draft(text: str) -> tuple[list[dict], list[str]]:
    """
    Check a proposer's draft.

    Returns:
        Its claims, and a line for each problem found.
    """
    problems: list[str] = []
    sections = read_sections(text)
    for name in DRAFT_SECTIONS:
        if find_section(sections, name) is None:
            problems.append(f"there is no '## {name}' section")
    claims = read_block(text, "claims.jsonl", problems)

    rows = table_rows(find_section(sections, FINDINGS) or "")
    dois = [doi for _, doi in rows if doi]
    if not rows:
        problems.append("the Findings table has no rows")
    elif not dois:
        problems.append("no row of the Findings table has a DOI, so nothing can be verified")
    problems += [f"two rows of the Findings table have the DOI {doi}" for doi in repeats(dois)]
    problems += [
        f"row {number} has no number of its own" for number in repeats([n for n, _ in rows])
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
    expected = {(doi, category): row for row, doi in rows if doi for category in CATEGORIES}
    problems += [
        f"row {row} ({doi}) has no {category} claim"
        for (doi, category), row in expected.items()
        if (doi, category) not in set(keys)
    ]
    problems += [
        f"claim {claim.get('claim_id')} is not about any row of the Findings table"
        for claim, key in zip(claims, keys, strict=True)
        if key not in expected
    ]
    return claims, problems


def check_report(text: str, draft: str, claims: list[dict]) -> tuple[list[dict], list[str]]:
    """
    Check a verifier's report against the draft and the draft's claims.

    `claims` is empty for a draft from before the claims block existed. The
    report then holds the single `_legacy` line, and no verdicts to match.

    Returns:
        Its verdicts, and a line for each problem found. A line that starts
        with `CHANGED:` is a remark, not a problem.
    """
    problems: list[str] = []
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

    kept = {number for number, _ in table_rows(find_section(sections, REPORT_SECTIONS[2]) or "")}
    problems += [
        f"row {number} is missing from the corrected table"
        for number, _ in table_rows(find_section(before, FINDINGS) or "")
        if number not in kept
    ]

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
    return verdicts, problems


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


def write_records(target: Path, records: list[dict]) -> None:
    """Write one JSON object to a line."""
    lines = (json.dumps(record, ensure_ascii=False) + "\n" for record in records)
    target.write_text("".join(lines), encoding="utf-8")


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
        text = Path(argv[2]).read_text(encoding="utf-8", errors="replace")
        if argv[1] == "draft":
            if "<!-- BEGIN claims.jsonl -->" not in text and "claims.jsonl" not in text:
                print(f"check_scout: {argv[2]} has no claims block", file=sys.stderr)
                return 3
            records, problems = check_draft(text)
        else:
            draft = Path(argv[3]).read_text(encoding="utf-8", errors="replace")
            lines = Path(argv[4]).read_text(encoding="utf-8").splitlines()
            claims = [json.loads(line) for line in lines if line.strip()]
            records, problems = check_report(text, draft, claims)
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
