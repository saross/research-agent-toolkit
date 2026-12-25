"""An invented source and its project, for the tests. No other plugin has a module of this name."""

import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts" / "src"))

from annobib.project import Project  # noqa: E402
from annobib.sources import find_sources  # noqa: E402

KEY = "ash_pits_2020"
SETTINGS = """bibliography = "refs.bib"

[paper]
description = "A paper about pits."
clusters = ["digging", "filling"]
authors = ["Ada Ash"]

[sources]
folder = "papers"
"""
BIB = """@article{ash_pits_2020,
  author = {Ash, Ada and Birch, Ben},
  title = {On {Pits} \\& Ditches},
  year = {2020}, journal = "Journal of Holes", doi = {10.1234/pits}
}

@book{cole2019, author = {Cole, Cy}, title = {A Lost Book}, date = {2019-04}}
"""
#: Long enough not to be called thin. Its four sentences are what the entry quotes.
SENTENCES = [
    "Most pits in the sample were dug in a single season.",
    "Three of the forty pits held no finds at all.",
    "Ditches were recut more often than pits were.",
    "We could not date the largest pit.",
]
PAGE = " ".join(SENTENCES) + " " + "The rest of the page is about other matters. " * 30


def number_of(part: str, review: list[dict]) -> int:
    """Return the place of a part's verdict in a review."""
    return [item["part"] for item in review].index(part)


def hand_in(project: Project, step: str, answer: object):
    """Answer the step that a source is at, as an agent with a fresh brief does."""
    state = project.advance(KEY)
    assert state.step == step
    return project.submit(KEY, step, state.token, copy.deepcopy(answer))


def written(folder: Path) -> Path:
    return folder / "annotated-bibliography" / f"{KEY}.md"


def kept(folder: Path, answer: str) -> Path:
    (found,) = (folder / "annotated-bibliography" / "_work").glob(f"{KEY}.{answer}-*.json")
    return found


SCHEMA = """
CREATE TABLE groups (groupID, libraryID, name);
CREATE TABLE collections (collectionID, collectionName, parentCollectionID, libraryID, key);
CREATE TABLE deletedCollections (collectionID);
CREATE TABLE deletedItems (itemID);
CREATE TABLE items (itemID, key);
CREATE TABLE collectionItems (collectionID, itemID);
CREATE TABLE fields (fieldID, fieldName);
CREATE TABLE itemData (itemID, fieldID, valueID);
CREATE TABLE itemDataValues (valueID, value);
CREATE TABLE itemAttachments (itemID, parentItemID, path, contentType);
CREATE TABLE itemCreators (itemID, creatorID, creatorTypeID, orderIndex);
CREATE TABLE creators (creatorID, firstName, lastName);
CREATE TABLE creatorTypes (creatorTypeID, creatorType);
INSERT INTO creatorTypes VALUES (1, 'author'), (2, 'editor');
INSERT INTO groups VALUES (77, 2, 'Pit Group');
INSERT INTO fields VALUES (1, 'title'), (2, 'DOI'), (3, 'date');
INSERT INTO collections VALUES (1, 'Reading', NULL, 1, 'AAAA1111'), (2, 'Pits', 1, 1, 'BBBB2222'),
                               (3, 'Pits', NULL, 2, 'CCCC3333'), (4, 'Old', NULL, 1, 'DDDD4444');
INSERT INTO deletedCollections VALUES (4);
"""


def match(zotero, entries: dict) -> tuple[dict, dict]:
    found, missing = find_sources(zotero[0], entries)
    return {key: path.read_text() for key, path in found.items()}, missing


def read(use, role: str) -> None:
    use("brief", role=role)
    use("read_pages")


def ticket_in(brief: str) -> str:
    """Return the ticket that a brief begins with."""
    return brief.split()[1]
