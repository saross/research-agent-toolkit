"""
Find each citekey's file, in a folder or in a Zotero collection.

What can't be found is reported with the reason, never left out in silence: a
source missing from the bibliography should be noticed. Where more than one
file could be the source, none is chosen. A supplement read in place of its
paper, or a preprint in place of the article, would give sound quotations from
the wrong text. The user names the right one under `[sources.files]`.

Zotero is read from its local database, and nothing is written. The file is
opened as "immutable", so this works while Zotero is open. A change made a
moment ago may then not show yet.
"""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from .bibtex import year_of
from .pages import about, is_pdf
from .settings import FILE_NAME, ProblemError, Settings

SUFFIXES = (".pdf", ".html", ".htm", ".xhtml")
#: The shortest title that may stand for one with a subtitle.
SHORTEST_TITLE = 12
#: An article often appears online in one year and in print in the next.
YEARS_APART = 1
CHOOSE = f"Name the right one in {FILE_NAME}, under [sources.files]"


def find_sources(
    settings: Settings, entries: dict[str, dict[str, str]]
) -> tuple[dict[str, Path], dict[str, str]]:
    """
    Find the file of every entry in the bibliography.

    Returns:
        The files that exist, by citekey, and the reason for each other one.

    Raises:
        ProblemError: the folder, database, library, or collection isn't there.
    """
    if settings.folder is not None:
        return _in_folder(settings, entries)
    return _in_zotero(settings, entries)


def _choose(files: list[File]) -> Path | str:
    """
    Return the one file to use, or the reason why none can be chosen.

    A PDF comes before a saved web page. Copies of one file count as one. A
    file that isn't on this machine counts too: the one that is here could be
    the supplement of the one that isn't.
    """
    if pdfs := [file for file in files if file.pdf]:
        files = pdfs
    here = [file.path for file in files if file.path and file.path.is_file()]
    if not here:
        return f"its file isn't on this machine: sync it. {CHOOSE} if it is somewhere else"
    try:
        copies = {about(path)["sha256"] for path in here}
    except OSError as error:
        return f"its file can't be opened: {error.strerror or error}"
    if len(copies) == 1 and len(here) == len(files):
        return min(here)
    listed = "; ".join(
        sorted(f"{file.name} ({file.key})" if file.key else file.name for file in files)
    )
    away = "" if len(here) == len(files) else ", and not all are on this machine"
    return f"it has {len(files)} files{away}, and only one can be the source: {listed}. {CHOOSE}"


@dataclass(frozen=True)
class File:
    """A file that could be a source."""

    name: str
    path: Path | None  # None when only Zotero's own settings know where it is
    pdf: bool
    key: str = ""  # the attachment's key in Zotero


def _nfc(text: str) -> str:
    """Return text with its accents written in one way, whatever a disk or a program does."""
    return unicodedata.normalize("NFC", text).casefold()


def _in_folder(
    settings: Settings, entries: dict[str, dict[str, str]]
) -> tuple[dict[str, Path], dict[str, str]]:
    """Match files whose names are the citekeys, whatever the letters' case."""
    folder = settings.folder
    if not folder.is_dir():
        raise ProblemError(f"the folder of sources isn't there: {folder}")
    files: dict[str, list[Path]] = {}
    for path in sorted(folder.iterdir()):
        if path.is_file() and path.suffix.lower() in SUFFIXES:
            files.setdefault(_nfc(path.stem), []).append(path)
    found, missing = {}, {}
    for citekey in entries:
        if named := settings.files.get(citekey):
            chosen = _named_file(settings.root / Path(named).expanduser(), folder / named)
        else:
            # A citekey may hold characters that a file's name can't.
            names = {_nfc(citekey), _nfc(safe_name(citekey))}
            paths = [path for name in sorted(names) for path in files.get(name, [])]
            there = [File(path.name, path, path.suffix.lower() == ".pdf") for path in paths]
            nothing = f"no file named {safe_name(citekey)}.pdf in {folder}"
            chosen = _choose(there) if there else nothing
        (missing if isinstance(chosen, str) else found)[citekey] = chosen
    return found, missing


def _named_file(*places: Path) -> Path | str:
    """Return the file that the user named, from the first of these places that has it."""
    for path in places:
        if path.is_file():
            sound = path.suffix.lower() in SUFFIXES or is_pdf(path)
            return path if sound else f"{path.name} is not a PDF or a web page"
    return f"[sources.files] names a file that isn't there: {places[0]}"


def safe_name(citekey: str) -> str:
    """Return a citekey as it can stand in a file's name."""
    return re.sub(r"[^\w.+-]", "_", citekey)


def title_key(title: str) -> str:
    """Reduce a title to its letters and digits, without markup, for comparing."""
    return re.sub(r"[\W_]+", "", re.sub(r"<[^>]+>", "", title).casefold())


COLLECTIONS = """
    SELECT c.collectionID, c.key, c.collectionName, c.parentCollectionID,
           COALESCE(g.name, 'My Library')
    FROM collections c
    LEFT JOIN groups g ON g.libraryID = c.libraryID
    WHERE c.collectionID NOT IN (SELECT collectionID FROM deletedCollections)
"""

ITEMS = """
    SELECT i.itemID, f.fieldName, v.value
    FROM collectionItems ci
    JOIN items i ON i.itemID = ci.itemID
    JOIN itemData d ON d.itemID = i.itemID
    JOIN fields f ON f.fieldID = d.fieldID AND f.fieldName IN ('title', 'DOI', 'date')
    JOIN itemDataValues v ON v.valueID = d.valueID
    WHERE ci.collectionID = ? AND i.itemID NOT IN (SELECT itemID FROM deletedItems)
"""

#: Authors before others: an editor can be listed first. In reverse, so that the first one is left
#: when the rows are read into a dictionary.
CREATORS = """
    SELECT ic.itemID, c.lastName
    FROM itemCreators ic
    JOIN creators c ON c.creatorID = ic.creatorID
    JOIN creatorTypes t ON t.creatorTypeID = ic.creatorTypeID
    JOIN collectionItems ci ON ci.itemID = ic.itemID
    WHERE ci.collectionID = ?
    ORDER BY t.creatorType = 'author', ic.orderIndex DESC
"""

ATTACHMENTS = """
    SELECT a.parentItemID, i.key, COALESCE(a.path, ''), COALESCE(a.contentType, '')
    FROM itemAttachments a
    JOIN items i ON i.itemID = a.itemID
    JOIN collectionItems ci ON ci.itemID = a.parentItemID
    WHERE ci.collectionID = ? AND a.contentType IN ('application/pdf', 'text/html')
      AND a.itemID NOT IN (SELECT itemID FROM deletedItems)
"""


def _pick_collection(connection: sqlite3.Connection, settings: Settings) -> int:
    """
    Return the database's number for the collection that the settings name.

    The name can be a path ("Parent / Child"), or the collection's key.

    Raises:
        ProblemError: no collection has it, or more than one. The text lists
            the ones there are, since a name that quietly matched nothing
            would look like an empty collection.
    """
    rows = connection.execute(COLLECTIONS).fetchall()
    names = {number: (name, parent) for number, _, name, parent, _ in rows}

    def path_of(number: int) -> str:
        parts = []
        while number in names and len(parts) < 50:
            name, number = names[number]
            parts.append(name)
        return " / ".join(reversed(parts))

    wanted = " / ".join(part.strip() for part in settings.zotero_collection.split("/"))
    library = settings.zotero_library
    if library and library not in {row[4] for row in rows}:
        there = ", ".join(sorted({row[4] for row in rows}))
        raise ProblemError(f"Zotero has no library named '{library}'. It has: {there}")
    rows = [row for row in rows if not library or row[4] == library]
    matches = [
        row
        for row in rows
        if wanted in (row[1], path_of(row[0])) or row[2] == settings.zotero_collection
    ]
    if len(matches) == 1:
        return matches[0][0]
    listed = "; ".join(sorted(f"{row[4]}: {path_of(row[0])}" for row in matches or rows)[:30])
    if matches:
        raise ProblemError(
            f"more than one collection is named '{wanted}': {listed}. Give its path, "
            "'Parent / Child', or its library in zotero_library"
        )
    raise ProblemError(f"Zotero has no collection named '{wanted}'. It has: {listed}")


@dataclass(frozen=True)
class Work:
    """What tells one published work from another."""

    doi: str
    title: str  # as `title_key` gives it
    main_title: str  # the same, without a subtitle
    surname: frozenset[str]  # the words of the first author's
    year: int  # 0 when it isn't known

    def differs_from(self, other: Work) -> str:
        """Return what shows that two records are of different works, or an empty string."""
        if self.doi and other.doi and self.doi != other.doi:
            return f"another DOI ({other.doi})"
        if self.surname and other.surname and not _same_name(self.surname, other.surname):
            return f"another first author ({' '.join(sorted(other.surname))})"
        if self.year and other.year and abs(self.year - other.year) > YEARS_APART:
            return f"another year ({other.year})"
        return ""

    def is_borne_out_by(self, other: Work) -> bool:
        """Whether two records share a first author, and nothing says that they differ."""
        return _same_name(self.surname, other.surname) and not self.differs_from(other)


def _plain_doi(text: str) -> str:
    """Return a DOI without the web address that it may stand in."""
    return re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", text.strip().casefold())


def surname(name: str) -> frozenset[str]:
    """Return the words of a surname, without accents, from `Last, First` or `First Last`."""
    last = name.split(",")[0] if "," in name else (name.split() or [""])[-1]
    letters = [c for c in unicodedata.normalize("NFKD", last) if not unicodedata.combining(c)]
    plain = re.sub(r"['\u2019]", "", "".join(letters)).casefold()  # O'Hara is one word
    return frozenset(re.findall(r"[^\W_]+", plain))


def _same_name(one: frozenset[str], other: frozenset[str]) -> bool:
    """Whether two surnames can be one: "Akker" and "van den Akker", but not "Ma" and "Thomas"."""
    return bool(one and other) and (one <= other or other <= one)


def _main_title(title: str) -> str:
    """Return a title as `title_key` does, without its subtitle."""
    return title_key(
        re.split(r"[:?!.\u2013\u2014]\s", re.sub(r"<[^>]+>", "", title), maxsplit=1)[0]
    )


def _year(text: str) -> int:
    """Return the first year in a date, or 0."""
    found = re.search(r"\d{4}", text)
    return int(found.group(0)) if found and found.group(0) != "0000" else 0


def _work_of_entry(entry: dict[str, str]) -> Work:
    """Return what a BibTeX entry says of its work."""
    first = re.split(r"\s+and\s+", entry.get("author", ""))[0]
    return Work(
        _plain_doi(entry.get("doi", "")),
        title_key(entry.get("title", "")),
        _main_title(entry.get("title", "")),
        surname(first),
        _year(year_of(entry)),
    )


def _in_zotero(
    settings: Settings, entries: dict[str, dict[str, str]]
) -> tuple[dict[str, Path], dict[str, str]]:
    """Match the bibliography's entries to a collection's items, by DOI and then by title."""
    database = settings.zotero_data / "zotero.sqlite"
    if not database.is_file():
        raise ProblemError(f"there is no Zotero database at {database}")
    try:
        with closing(sqlite3.connect(f"{database.as_uri()}?immutable=1", uri=True)) as connection:
            collection = _pick_collection(connection, settings)
            said: dict[int, dict[str, str]] = {}
            for number, name, value in connection.execute(ITEMS, (collection,)):
                said.setdefault(number, {})[name] = str(value)
            surnames = dict(connection.execute(CREATORS, (collection,)))
            attachments = connection.execute(ATTACHMENTS, (collection,)).fetchall()
    except sqlite3.Error as error:
        raise ProblemError(f"the Zotero database can't be read: {error}") from error
    items = {
        number: Work(
            _plain_doi(item.get("DOI", "")),
            title_key(item.get("title", "")),
            _main_title(item.get("title", "")),
            surname(f"{surnames.get(number) or ''},"),
            _year(item.get("date", "")),
        )
        for number, item in said.items()
    }
    files: dict[int, list[File]] = {}
    by_key: dict[str, Path | None] = {}
    for number, key, stored, kind in attachments:
        if stored:  # a bare web link has nothing to read
            path = _file_of(settings.zotero_data, key, stored)
            name = re.split(r"[:/\\]", stored)[-1]
            files.setdefault(number, []).append(File(name, path, kind == "application/pdf", key))
            by_key[key] = path

    found: dict[str, Path] = {}
    missing: dict[str, str] = {}
    left = {key: entry for key, entry in entries.items() if key not in settings.files}
    for citekey, named in settings.files.items():
        if citekey not in entries:
            continue
        if named in by_key:
            path = by_key[named]
            chosen = path if path and path.is_file() else f"the file of {named} isn't here: sync it"
        else:
            chosen = _named_file(settings.root / Path(named).expanduser())
        (missing if isinstance(chosen, str) else found)[citekey] = chosen
    for citekey, item in _match(left, items).items():
        if isinstance(item, str):
            missing[citekey] = item
            continue
        attached = files.get(item, [])
        nothing = "its Zotero item has no PDF or saved web page"
        chosen = _choose(attached) if attached else nothing
        (missing if isinstance(chosen, str) else found)[citekey] = chosen
    return found, missing


def _file_of(data: Path, key: str, stored: str) -> Path | None:
    """Return the path of an attachment, or None when only Zotero's own settings know it."""
    if stored.startswith("storage:"):
        return data / "storage" / key / stored.removeprefix("storage:")
    path = Path(stored)  # a linked file
    return path if path.is_absolute() else None


def _match(entries: dict[str, dict[str, str]], items: dict[int, Work]) -> dict[str, int | str]:
    """
    Match entries to items: by DOI, by whole title, then by title without a subtitle.

    Zotero keeps no citekeys of its own. Two records that name different DOIs,
    first authors, or years are of different works, whatever their titles. A
    title that only one of them gives a subtitle counts when the first author
    is the same as well. Nothing depends on the order of the entries: when two fit one
    item, or one fits two, none of them is matched.

    Returns:
        For each citekey the item's number, or the reason why it has none.
    """
    works = {citekey: _work_of_entry(entry) for citekey, entry in entries.items()}

    def same_doi(work: Work, item: Work) -> bool:
        return bool(work.doi) and work.doi == item.doi

    def same_title(work: Work, item: Work) -> bool:
        return bool(work.title) and work.title == item.title

    def but_for_a_subtitle(work: Work, item: Work) -> bool:
        one, other = sorted((work.title, item.title), key=len)
        longer = work if other == work.title else item
        return len(one) >= SHORTEST_TITLE and one == longer.main_title

    result: dict[str, int | str] = {}
    for fits, what in (
        (same_doi, "DOI"),
        (same_title, "title"),
        (but_for_a_subtitle, "title, but for a subtitle"),
    ):
        taken = {number for number in result.values() if isinstance(number, int)}
        wanted: dict[int, list[str]] = {}
        chosen: dict[str, int] = {}
        for citekey, work in works.items():
            if citekey in result:
                continue
            fitting = [number for number, item in items.items() if fits(work, item)]
            if fits is same_doi:
                sound = fitting
            elif fits is same_title:
                sound = [n for n in fitting if not work.differs_from(items[n])]
            else:
                sound = [n for n in fitting if work.is_borne_out_by(items[n])]
            if len(sound) > 1:
                result[citekey] = f"{len(sound)} items in the collection have its {what}. {CHOOSE}"
            elif sound:
                chosen[citekey] = sound[0]
                wanted.setdefault(sound[0], []).append(citekey)
            elif fitting and fits is not but_for_a_subtitle:
                differs = work.differs_from(items[fitting[0]])
                result[citekey] = (
                    f"the item with its {what} has {differs}, so it may be another version, or "
                    f"another work. Correct the one that is wrong. {CHOOSE} if it is this one"
                )
        for citekey, number in chosen.items():
            if len(wanted[number]) > 1:
                result[citekey] = f"{' and '.join(wanted[number])} both have the {what} of one item"
            elif number in taken:
                result[citekey] = f"the item with its {what} belongs to another entry, by its DOI"
            else:
                result[citekey] = number
    return {
        citekey: result.get(citekey, "no item in the collection has its DOI or title")
        for citekey in entries
    }
