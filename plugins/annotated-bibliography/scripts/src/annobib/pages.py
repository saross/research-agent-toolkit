"""
Take a source's text out, page by page, and keep it as one snapshot.

A snapshot holds the text and which file it came from. The agents read from it
and the checks are made against it, so both always see the same words.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

from .matching import for_reading, section_heading, words_with_hyphens
from .settings import ProblemError

SECONDS = 300  # for the text of one PDF
SECONDS_TO_DRAW = 60  # for a picture, while other agents wait
MOST_UNREADABLE = 0.01  # of a web page's characters
READER = Path(__file__).parent.parent / "read_pdf.py"


class _Reader(HTMLParser):
    """Collect the readable text of a web page, without its scripts and styles."""

    HIDDEN = frozenset({"script", "style", "noscript", "template"})
    BLOCKS = frozenset(
        "p div br li tr td th dt dd caption figcaption h1 h2 h3 h4 h5 h6 blockquote section "
        "article header footer pre".split()
    )

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden = 0
        self.raised_from: int | None = None  # the first of the parts that stand above the line
        self.marked = False

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in self.HIDDEN:
            self.hidden += 1
        elif tag == "sup":
            self.raised_from = len(self.parts)
        elif tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.HIDDEN:
            self.hidden = max(0, self.hidden - 1)
        elif tag == "sup":
            self._mark_raised()
        elif tag in self.BLOCKS:
            self.parts.append("\n")

    def _mark_raised(self) -> None:
        """Mark what has stood above the line, all of it at once: 10<sup>9</sup> is not 109."""
        first, self.raised_from = self.raised_from, None
        if first is None:
            return
        before, raised = "".join(self.parts[max(0, first - 2) : first]), self.parts[first:]
        if re.search(r"\d[.,]?\Z", before) and re.match(
            r"[-+\u2010\u2011\u2212\u2013]?\d", "".join(raised)
        ):
            self.parts.insert(first, "^")
            self.marked = True

    def handle_data(self, data: str) -> None:
        if self.hidden:
            return
        self.parts.append(data)


def is_pdf(path: Path) -> bool:
    """Whether a file is a PDF, whatever its name says."""
    with path.open("rb") as file:
        return b"%PDF-" in file.read(1024)


def _from_html(path: Path) -> dict:
    """Return a saved web page as one page: it has no others."""
    raw = path.read_bytes()
    named = re.search(rb"charset\s*=\s*[\"']?\s*([\w.:-]+)", raw[:4096], re.IGNORECASE)
    try:
        text = raw.decode(named.group(1).decode() if named else "utf-8", errors="replace")
    except LookupError:  # it names an encoding that nobody knows
        text = raw.decode("utf-8", errors="replace")
    if text.count("\ufffd") > MOST_UNREADABLE * len(text):
        raise ProblemError("its letters can't be made out. Save it again, as UTF-8 or as a PDF")
    reader = _Reader()
    reader.feed(text)
    reader.close()  # without this, text after an unfinished tag is lost
    return {
        "pages": [{"text": "".join(reader.parts), "raised": reader.marked}],
        "reader": "web page",
    }


def read_pdf(*arguments: object, seconds: int = 0) -> dict:
    """
    Run `read_pdf.py` in a process of its own, for at most so many seconds.

    Raises:
        ProblemError: it failed, ran out of time, or crashed.
    """
    seconds = seconds or SECONDS
    try:
        done = subprocess.run(
            [sys.executable, str(READER), *map(str, arguments)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise ProblemError(f"it was not read in {seconds} seconds") from error
    if done.returncode:
        said = done.stderr.strip().splitlines()[-1:] or [f"the reader stopped ({done.returncode})"]
        raise ProblemError(said[0])
    try:
        return json.loads(done.stdout)
    except ValueError as error:
        raise ProblemError("the reader gave no sound answer") from error


def as_pages(texts: list[dict]) -> list[dict]:
    """
    Return pages in the form for reading: `page_index` from 0, `text`, `section`, and `raised`.

    `section` is the last heading seen before the page's end, a hint and no
    more. `raised` says that a raised digit is marked on the page with `^`.
    """
    with_hyphens = words_with_hyphens("\n".join(page["text"] for page in texts))
    pages, section = [], ""
    for number, page in enumerate(texts):
        text = for_reading(page["text"], with_hyphens)
        for line in text.splitlines():
            if section_heading(line):
                section = line.strip()
        raised = bool(page.get("raised"))
        pages.append({"page_index": number, "text": text, "section": section, "raised": raised})
    return pages


def take_out(path: Path) -> dict:
    """
    Return a snapshot of a source: its pages, and the file they came from.

    A file that can't be read gives a snapshot without pages and with a
    `fault`, so that text from an earlier version of it isn't used instead.
    """
    if path.suffix.lower() == ".pdf" and not is_pdf(path):
        fault = f"{path.name} can't be read: it is called a PDF, and isn't one"
        return {"file": about(path), "on": date.today().isoformat(), "pages": [], "fault": fault}
    snapshot = {"file": about(path), "on": date.today().isoformat(), "pages": [], "fault": ""}
    try:
        found = read_pdf("text", path) if is_pdf(path) else _from_html(path)
        if found.get("locked"):
            raise ProblemError("it needs a password")
    except (ProblemError, OSError) as error:
        return {**snapshot, "fault": f"{path.name} can't be read: {error}"}
    return {**snapshot, "reader": found["reader"], "pages": as_pages(found["pages"])}


def about(path: Path) -> dict[str, str]:
    """Return what tells one version of a file from another."""
    return {"name": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def write_whole(path: Path, content: str) -> None:
    """Write a file so that a stop half-way leaves the old one, never a part of the new."""
    # A name of its own for each, since the agents' tools and a command can write at the same time.
    number, part = tempfile.mkstemp(prefix=f"{path.name}.", suffix=".part", dir=path.parent)
    try:
        with os.fdopen(number, "w", encoding="utf-8", newline="\n") as file:
            file.write(content)
        os.chmod(part, path.stat().st_mode & 0o777 if path.exists() else 0o644)
        os.replace(part, path)
    except BaseException:
        os.unlink(part)
        raise


def draw(
    source: Path, page_index: int, to: Path, longest: int, part: str = "whole page", rotate: int = 0
) -> None:
    """
    Draw one page of a PDF as a picture.

    Args:
        source: the PDF.
        page_index: which page, from 0.
        to: where the picture goes.
        longest: the length of its longer side, in pixels.
        part: `whole page`, `upper half`, or `lower half`.
        rotate: degrees to turn it.

    Raises:
        ProblemError: there is no such page, or it can't be drawn.
    """
    done = read_pdf(
        "picture", source, page_index, longest, part, rotate, to, seconds=SECONDS_TO_DRAW
    )
    if "drawn" not in done:
        raise ProblemError(f"{source.name} has pages 0 to {done['pages'] - 1}")
