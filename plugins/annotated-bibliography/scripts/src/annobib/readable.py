"""
Is a source's text fit to work from? Asked before any agent starts on it.

A scanned PDF can have no text at all, or only the publisher's download stamp
on every page, which looks like text to a careless check. An agent given
either would have nothing to read. Those fail.

Other faults leave text that is there and plausible: a repository's cover
sheet that shifts the page numbers, the end of the previous article on the
first page, a table whose body was not extracted. Those are cautions, which go
to the agents with the source. They are hints from simple rules, set on 113
papers, and some will be wrong.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

THIN = 1000  # characters a page; scans with a stamp had under 400, real papers over 1,300
LONGEST_COVER_SHEET = 2500
MOST_DOIS_ON_AN_EDGE_PAGE = 3  # with more, the page is a list of references
SHORTEST_BROKEN_OPENING = 50
SHORTEST_TRAILING_TEXT = 600
FEW_NUMBERS_ON_PAGE = 40
FEW_NUMBERS_NEAR_CAPTION = 4
NEAR_CAPTION = 600

COVER_SHEETS = (
    "Digital Academic Repository",
    "See discussions, stats, and author profiles for this publication",
    "researchgate.net/publication",
    "Citation for published version",
    "This is a repository copy",
    "Link to publication",
    "osf.io/preprints",
    "SocArXiv",
)
MANUSCRIPTS = ("Author manuscript", "HHS Public Access", "NIH Public Access", "available in PMC")

_DOI = re.compile(r"10\.\d{4,9}/[^\s\"<>)]+")
_REFERENCE = re.compile(r"(?m)^\s*(?:\d{1,3}\.|\[\d{1,3}\])\s+\S")
_BOILERPLATE = re.compile(
    r"downloaded from|copyright|©|terms of (service|use)|permissions|issn|reprints|"
    r"all rights reserved|creative commons|licens",
    re.IGNORECASE,
)
_CAPTION = re.compile(r"\b(?:TABLE|Table)\s+(?:[IVX]+|\d+)\s*[.:|]")
_NUMBER = re.compile(r"(?<![A-Za-z])\d+(?:[.,]\d+)?%?(?![A-Za-z])")
_RESULTS = re.compile(
    r"result|accurac|precision|recall|f1|iou|performance|comparison|score|statistic|error|"
    r"rate|mean|count|number|percent|%",
    re.IGNORECASE,
)


def named(pages: list[int]) -> str:
    """Return `page_index 3`, or `page_indexes 3, 5, and 7`, which says that all are pages."""
    *others, last = map(str, pages)
    before = ", ".join(others) + ("," if len(others) > 1 else "")
    return f"page_indexes {before} and {last}" if others else f"page_index {last}"


@dataclass(frozen=True)
class Reading:
    """What was found out about a source's text."""

    pages: int
    characters: int
    fault: str  # why it can't be used; empty when it can
    cautions: tuple[str, ...]


def judge(pages: list[dict], doi: str = "") -> Reading:
    """
    Say whether a source's text can be used, and with what cautions.

    Args:
        pages: the source's pages.
        doi: its DOI, if known, to tell a neighbouring article's from its own.
    """
    texts = [page["text"].strip() for page in pages]
    written = [text for text in texts if text]
    characters = sum(map(len, written))
    average = characters / len(pages) if pages else 0
    fault = ""
    if not written:
        fault = "no page has any text: it is probably a scan"
    elif max(Counter(written).values()) > 1 and average < THIN:
        fault = "its pages hold little but a repeated stamp: it is probably a scan"
    cautions = [] if fault else _cautions(texts, average, doi)
    return Reading(len(pages), characters, fault, tuple(cautions))


def _cautions(texts: list[str], average: float, doi: str) -> list[str]:
    """Return a caution for each rule that fires on a usable text."""
    first, last = texts[0], texts[-1]
    found = []
    if average < THIN:
        found.append(f"The text is thin: {average:.0f} characters a page. Some may be missing.")
    if empty := [number for number, text in enumerate(texts) if not text]:
        found.append(f"No text on {named(empty)}: pictures, or not extracted.")
    if len(first) <= LONGEST_COVER_SHEET and any(sign in first for sign in COVER_SHEETS):
        found.append(
            "page_index 0 is a repository's cover sheet, so the article's own first page is "
            "page_index 1."
        )
    if any(sign in first for sign in MANUSCRIPTS):
        found.append("This is an author's manuscript. Its pages are not the journal's.")
    found += _neighbours(first, last, doi)
    if (length := _text_after_references(last)) >= SHORTEST_TRAILING_TEXT:
        found.append(
            f"{length} characters follow the last reference: an appendix, the authors' "
            "biographies, or the next article. See which before quoting from there."
        )
    if tables := _tables_without_bodies(texts):
        found.append(
            f"A table on {named(tables)} may have lost its numbers. "
            "Look at the page itself before citing one."
        )
    return found


def _stem(doi: str) -> str:
    """Return a DOI without its last part, which articles in one issue often share."""
    prefix, _, rest = doi.partition("/")
    cut = max(rest.rfind("."), rest.rfind("/"), rest.rfind("_"))
    return f"{prefix}/{rest[:cut]}" if cut > 0 else ""


def _neighbours(first: str, last: str, doi: str) -> list[str]:
    """Return signs that another article shares the first or last page."""

    def clean(text: str) -> str:
        return text.casefold().rstrip(".,;:)]")

    found = []
    own = clean(doi)
    for name, text in (("first", first), ("last", last)):
        there = sorted({clean(match) for match in _DOI.findall(text)})
        others = [other for other in there if own and other != own and _stem(other) == _stem(own)]
        if others and _stem(own) and len(there) <= MOST_DOIS_ON_AN_EDGE_PAGE:
            found.append(
                f"Another article's DOI ({', '.join(others)}) is on the {name} page. Part of that "
                "page may be the other article: make sure that a quotation is from this one."
            )
    opening = first.split("\n", 1)[0]
    if len(opening) >= SHORTEST_BROKEN_OPENING and opening[0].islower() and ". " in opening:
        found.append(
            "The first page opens in the middle of a sentence, so it may begin with the end of "
            "the article before."
        )
    return found


def _text_after_references(page: str) -> int:
    """Return how many characters follow the last numbered reference on a page."""
    references = list(_REFERENCE.finditer(page))
    if not references:
        return 0
    lines = page[references[-1].end() :].splitlines()[1:]
    return sum(len(line) for line in lines if line.strip() and not _BOILERPLATE.search(line))


def _tables_without_bodies(texts: list[str]) -> list[int]:
    """Return the pages where a caption promises numbers and hardly any stand near it."""
    found = []
    for number, text in enumerate(texts):
        if len(_NUMBER.findall(text)) >= FEW_NUMBERS_ON_PAGE:
            continue
        for match in _CAPTION.finditer(text):
            caption = text[match.end() : match.end() + 200]
            before = text[max(0, match.start() - NEAR_CAPTION) : match.start()]
            after = text[match.end() + len(caption.split(".")[0]) : match.end() + NEAR_CAPTION]
            if _RESULTS.search(caption) and all(
                len(_NUMBER.findall(side)) < FEW_NUMBERS_NEAR_CAPTION for side in (before, after)
            ):
                found.append(number)
                break
    return found
