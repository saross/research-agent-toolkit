"""
Read the few BibTeX fields that a bibliography entry shows.

The full citation comes from the user's own file, never from an agent, which
could get a detail subtly wrong.
"""

from __future__ import annotations

import re
from pathlib import Path

from .settings import ProblemError

FIELDS = (
    "author",
    "title",
    "year",
    "date",
    "journal",
    "journaltitle",
    "booktitle",
    "doi",
    "eprint",
)
_NOT_SOURCES = frozenset({"string", "preamble", "comment"})


def _value(entry: str, name: str) -> str | None:
    """Return a field's text: in braces, nested ones included, in quotes, or bare."""
    start = re.search(rf"(?<![\w-]){name}\s*=\s*", entry, re.IGNORECASE)
    if not start:
        return None
    rest = entry[start.end() :]
    if rest[:1] not in ("{", '"'):
        return re.match(r"[^,}\s]*", rest).group(0)
    depth, closing = 0, "}" if rest[0] == "{" else '"'
    for place, character in enumerate(rest[1:], start=1):
        if character == closing and depth == 0 and rest[place - 1] != "\\":
            return rest[1:place]
        depth += (character == "{") - (character == "}")
    return None


def _plain(text: str) -> str:
    """Drop markup tags and protecting braces, and collapse the spacing."""
    text = re.sub(r"<[^>]+>", "", text).replace("{", "").replace("}", "")
    return re.sub(r"\s+", " ", re.sub(r"\\([&_%#$])", r"\1", text)).strip()


def read_bibliography(path: Path) -> dict[str, dict[str, str]]:
    """
    Return each entry's fields by citekey, in the file's order.

    Raises:
        ProblemError: the file can't be read, holds no entry, or uses a
            citekey twice.
    """
    try:
        text = path.read_text(encoding="utf-8-sig")  # some programs begin a file with a mark
    except (OSError, UnicodeDecodeError) as error:
        raise ProblemError(f"the bibliography can't be read: {error}") from error
    entries: dict[str, dict[str, str]] = {}
    twice, unread = [], []
    for chunk in re.split(r"(?m)^\s*(?=@)", text):
        kind = re.match(r"@(\w+)\s*[{(]", chunk)
        if not kind or kind.group(1).lower() in _NOT_SOURCES:
            continue
        head = re.match(r"@(\w+)\s*[{(]\s*([^,\s]+)\s*,", chunk)
        if not head:
            unread.append(" ".join(chunk.split())[:50])
            continue
        citekey = head.group(2)
        if citekey in entries:
            twice.append(citekey)
        found = {name: _value(chunk[head.end() :], name) for name in FIELDS}
        entries[citekey] = {name: _plain(value) for name, value in found.items() if value}
    if unread:
        raise ProblemError(
            f"{path.name} has entries without a sound citekey, or without fields: "
            + "; ".join(unread)
        )
    if twice:
        raise ProblemError(
            f"{path.name} uses these citekeys twice: {', '.join(sorted(set(twice)))}"
        )
    if not entries:
        raise ProblemError(f"{path.name} holds no BibTeX entry")
    return entries


def year_of(entry: dict[str, str]) -> str:
    """Return the year of an entry, from `year` or the start of `date`."""
    return entry.get("year") or entry.get("date", "")[:4]


def citation(entry: dict[str, str]) -> str:
    """Return an entry's citation in Markdown, from the fields that it has."""
    authors = [
        name.strip() for name in re.split(r"\s+and\s+", entry.get("author", "")) if name.strip()
    ]
    if len(authors) > 3:
        shown = f"{authors[0]} et al."
    else:
        shown = " & ".join(filter(None, [", ".join(authors[:-1]), *authors[-1:]]))
    venue = entry.get("journal") or entry.get("journaltitle") or entry.get("booktitle")
    parts = [
        shown,
        f"({year_of(entry)})" if year_of(entry) else "",
        f"*{entry['title'].rstrip('.')}.*" if entry.get("title") else "",
        f"{venue}." if venue else "",
        f"DOI: {entry['doi']}" if entry.get("doi") else "",
        f"arXiv: {entry['eprint']}" if entry.get("eprint") and not entry.get("doi") else "",
    ]
    return " ".join(filter(None, parts))
