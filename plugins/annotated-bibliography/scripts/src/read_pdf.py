"""
Read one PDF, in a process of its own: `read_pdf.py text FILE` or `read_pdf.py picture ...`.

`annobib` starts this and gives it a time limit. A PDF comes from outside, and
a damaged or hostile one can crash or hang the library that reads it. That
then stops one source, and not the whole run. Nothing else here loads PyMuPDF.
"""

from __future__ import annotations

import json
import os
import re
import sys

MEMORY = 4 * 1024**3  # bytes
RAISED = 1  # PyMuPDF's flag for characters above the line


def _limit_memory() -> None:
    """Set a ceiling on this process's memory, where the system has one to set."""
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    except (ImportError, ValueError, OSError):
        pass  # Windows has no such limit, and macOS refuses it


def _with_raised_digits(page, text: str) -> tuple[str, bool]:
    """
    Write a digit that stands raised after another as `^`: 10² as `10^2`, not `102`.

    Unicode's own raised digits come through as they are. Most PDFs have an
    ordinary digit in a small size instead, and the text alone doesn't show that.
    Lines are looked for one after another, each behind the last one found, so
    that the mark goes to the line itself and not to the same words elsewhere.

    Returns:
        The text, and whether anything in it was marked.
    """
    made, place, marked = [], 0, False
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            plain = shown = ""
            for span in line["spans"]:
                piece = span["text"]
                raised = span["flags"] & RAISED and re.match(r"[-\u2212\u2013+]?\d", piece)
                # A raised "00" is a misread "100", since no power or note begins with 0.
                if raised and re.search(r"\d$", shown) and not re.match(r"0\d", piece):
                    shown += "^"
                plain += piece
                shown += piece
            wanted = plain.strip()
            found = text.find(wanted, place) if wanted else -1
            if found < 0:
                continue
            if shown != plain:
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
        for page in document:
            text, marked = _with_raised_digits(page, page.get_text("text") or "")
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
