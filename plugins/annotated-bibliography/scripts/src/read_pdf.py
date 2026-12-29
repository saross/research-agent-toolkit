"""
Read one PDF, in a process of its own: `read_pdf.py text FILE` or `read_pdf.py picture ...`.

`annobib` starts this and gives it a time limit. A PDF comes from outside, and
a damaged or hostile one can crash or hang the library that reads it. That
then stops one source, and not the whole run. Nothing else here loads PyMuPDF.
"""

from __future__ import annotations

import json
import os
import sys
from typing import NamedTuple

MEMORY = 4 * 1024**3  # bytes

# What makes a digit raised, in parts of the size of the character before it.
RISE = (0.12, 0.95)  # this much higher: more than jitter, and less than a line
GAP = 0.4  # at most this far from its end
SMALLER = 0.9  # at most this size: a raised digit of full size is mostly half of a fraction
LEVEL = 0.1  # characters on one line of writing differ in height by at most this, and so by less
# than the lowest rise
SIGNS = "-+\u2010\u2011\u2212\u2013"  # also as true hyphens, a minus, and an en dash


def _limit_memory() -> None:
    """Set a ceiling on this process's memory, where the system has one to set."""
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    except (ImportError, ValueError, OSError):
        pass  # Windows has no such limit, and macOS refuses it


class Character(NamedTuple):
    """A character as it stands on the page, measured along its own line of writing."""

    text: str
    place: tuple[float, float]  # on the page
    start: float
    end: float
    height: float  # of its baseline, upwards
    size: float


def _characters(line: dict) -> list[Character]:
    """Return the characters of one line, in the order in which they are written."""
    x, y = line["dir"]  # (1, 0) for ordinary text, and (0, -1) for text that runs up the page
    made = []
    for span in line["spans"]:
        for item in span["chars"]:
            left, top, right, bottom = item["bbox"]
            start, end = sorted((left * x + top * y, right * x + bottom * y))
            height = item["origin"][0] * y - item["origin"][1] * x
            place = ((left + right) / 2, (top + bottom) / 2)
            made.append(Character(item["c"], place, start, end, height, span["size"]))
    return made


def _begins_raised(line: list[Character], place: int) -> bool:
    """
    Say whether raised digits, or a sign and raised digits, begin here, right after a number.

    PyMuPDF has a mark of its own for raised text, but it isn't set in a table on its side, nor in
    a line that begins with something raised. So each character is compared with the one before.
    """
    it, before = line[place], line[place - 1]
    # "2017." and a raised 70 would read as 2017.70, so one point or comma may stand between them.
    digit = line[place - 2] if before.text in ".," and place > 1 else before
    if not digit.text.isdecimal() or abs(it.start - before.end) > GAP * before.size:
        return False
    # The point can sit low itself, so what follows it has to stand higher than the digit as well.
    # But the digit can be raised too, as in "km².". Then what is before it is level with the point.
    earlier = line[place - 3] if digit is not before and place > 2 else None
    is_low = earlier is None or abs(earlier.height - before.height) > LEVEL * before.size
    bases = [before, digit] if is_low else [before]

    def is_raised(character: Character) -> bool:
        return all(
            RISE[0] * base.size <= character.height - base.height <= RISE[1] * base.size
            and character.size <= SMALLER * base.size
            for base in bases
        )

    after = line[place + 1] if place + 1 < len(line) else None
    another_follows = (
        after is not None
        and after.text.isdecimal()
        and abs(after.start - it.end) <= GAP * before.size
        and is_raised(after)
    )
    if not is_raised(it):
        return False
    if it.text in SIGNS:  # a sign alone is an ion's charge, and can sit high before a digit
        return another_follows
    # A raised "00" is a misread "100", or a mark for inches. No power or note begins with 0.
    return it.text.isdecimal() and not (it.text == "0" and another_follows)


def _is_on(characters: list[Character], areas: list[tuple]) -> bool:
    """Say whether one of some characters lies in one of some areas of the page."""
    return any(
        left <= x <= right and top <= y <= bottom
        for x, y in (it.place for it in characters)
        for left, top, right, bottom in areas
    )


def _with_raised_digits(page, text: str, flags: int) -> tuple[str, bool]:
    """
    Write a digit that stands raised after a number as `^`: 10² as `10^2`, not `102`.

    Unicode's own raised digits come through as they are. Most PDFs have an
    ordinary digit in a small size instead, and the text alone doesn't show that.
    Lines are looked for one after another, each behind the last one found, so
    that the mark goes to the line itself and not to the same words elsewhere.
    Text on a picture, as in a scan, is left as it is: the heights of its
    letters are a machine's guess.

    Returns:
        The text, and whether anything in it was marked.
    """
    made, place, marked = [], 0, False
    pictures: list[tuple] | None = None  # looked for only where something seems to be raised
    for block in page.get_text("rawdict", flags=flags)["blocks"]:
        for line in block.get("lines", []):
            characters = _characters(line)
            wanted = "".join(it.text for it in characters).strip()
            found = text.find(wanted, place) if wanted else -1
            if found < 0:
                continue
            starts = [n for n in range(1, len(characters)) if _begins_raised(characters, n)]
            if starts and pictures is None:
                pictures = [image["bbox"] for image in page.get_image_info()]
            # The first two, since a sign can stand beside the picture that its digit is on.
            starts = [n for n in starts if not _is_on(characters[n : n + 2], pictures)]
            if starts:
                shown = "".join("^" * (n in starts) + it.text for n, it in enumerate(characters))
                made += [text[place:found], shown.strip()]
                marked = True
            else:
                made.append(text[place : found + len(wanted)])
            place = found + len(wanted)
    return "".join(made) + text[place:], marked


def read_text(path: str) -> dict:
    """Return each page's text, and what read it. `locked` is true for a PDF with a password."""
    import pymupdf

    with pymupdf.open(path) as document:
        if document.needs_pass:
            return {"locked": True}
        pages = []
        flags = pymupdf.TEXTFLAGS_TEXT  # for both, so that they have the same characters
        for page in document:
            text = page.get_text("text", flags=flags) or ""
            text, marked = _with_raised_digits(page, text, flags)
            pages.append({"text": text, "raised": marked})
        return {"pages": pages, "reader": f"PyMuPDF {pymupdf.VersionBind}"}


def draw_page(path: str, page_index: str, longest: str, part: str, rotate: str, to: str) -> dict:
    """Draw a page, or its upper or lower half, so that its longer side has `longest` pixels."""
    import pymupdf

    with pymupdf.open(path) as document:
        if not 0 <= int(page_index) < len(document):
            return {"pages": len(document)}
        page = document[int(page_index)]
        page.set_rotation((page.rotation + int(rotate)) % 360)
        area = page.rect
        middle = (area.y0 + area.y1) / 2
        if part == "upper half":
            area = pymupdf.Rect(area.x0, area.y0, area.x1, middle)
        elif part == "lower half":
            area = pymupdf.Rect(area.x0, middle, area.x1, area.y1)
        zoom = int(longest) / max(area.width, area.height)
        page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=area).save(to)
        return {"drawn": to, "pages": len(document)}


if __name__ == "__main__":
    _limit_memory()
    # MuPDF prints its complaints about a file where our answer goes. Send them elsewhere.
    answer = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)
    work = {"text": read_text, "picture": draw_page}[sys.argv[1]]
    with answer:
        json.dump(work(*sys.argv[2:]), answer)
