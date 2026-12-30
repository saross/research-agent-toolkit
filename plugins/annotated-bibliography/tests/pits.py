"""An invented source and its project, for the tests. No other plugin has a module of this name."""

import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts" / "src"))

from annobib import entries  # noqa: E402
from annobib.project import Project  # noqa: E402
from annobib.sources import find_sources  # noqa: E402
from annobib.statements import Statement, statements  # noqa: E402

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


def to_judge(project: Project) -> list[Statement]:
    """Return the sentences that the brief of the reviewer, or of the last reader, numbers."""
    said = project.look(KEY).said
    if "review" not in said:
        return statements(entries.parts_of(said["draft"]))
    correction = said.get("correction") or {}
    entry = entries.corrected(said["draft"], correction)
    return statements(entries.for_the_last_reader(entry, correction, said["to_read"]))


def outcomes(project: Project, parts: object) -> list[dict]:
    """
    Return an outcome for every sentence, in step with these verdicts.

    The first sentence that can be meant is at fault in a part that isn't supported.
    """
    given = [item for item in parts if isinstance(item, dict)] if isinstance(parts, list) else []
    doubted = {i.get("part"): i.get("fields") for i in given if i.get("verdict") != "SUPPORTED"}
    made = []
    for one in to_judge(project):
        fields = doubted.get(one.part) or [one.field]
        if one.part in doubted and one.field in fields:
            made.append({"number": one.number, "outcome": "fault"})
            del doubted[one.part]
        else:
            made.append({"number": one.number, "outcome": "stands", "page_index": 0})
    return made


def hand_in(project: Project, step: str, answer: object, told: dict | None = None):
    """Answer the step that a source is at, as an agent with a fresh brief does."""
    state = project.advance(KEY)
    assert state.step == step
    answer = copy.deepcopy(answer)
    if step in ("review", "reread") and isinstance(answer, list):
        answer = {"parts": answer}
    if step in ("review", "reread") and "parts" in answer and "sentences" not in answer:
        answer["sentences"] = outcomes(project, answer["parts"])
    return project.submit(KEY, step, state.token, answer, told)


def as_of_old(project: Project, step: str, answer: object) -> None:
    """Keep an answer as 0.1.1 did, without an outcome for any sentence."""
    state = project.look(KEY)
    assert state.step == step
    name = {"review": "review", "reread": "reading"}[step]
    made = {"on": "2026-12-29", "model": "opus", **project.basis(KEY), "pictures": []}
    project._dump(
        project.path(KEY, f"{name}-{state.token}.json"),
        {"made": made, "answer": copy.deepcopy(answer)},
    )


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
