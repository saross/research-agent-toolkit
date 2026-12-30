"""The fixtures. What isn't one is in pits.py: a second conftest.py would hide this one."""

import copy
import sqlite3
import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts" / "src"))

from annobib.bibtex import read_bibliography  # noqa: E402
from annobib.project import Project  # noqa: E402
from annobib.server import Tools, call  # noqa: E402
from annobib.settings import read_settings  # noqa: E402
from pits import (  # noqa: E402
    BIB,
    KEY,
    PAGE,
    SCHEMA,
    SENTENCES,
    SETTINGS,
    hand_in,
    number_of,
    outcomes,
    ticket_in,
)


@pytest.fixture
def entry() -> dict:
    """An entry on the invented source, sound in every part."""
    points = [
        {
            "quote": quote,
            "page_index": 0,
            "paraphrase": f"In other words, {number}.",
            "relevance": "It bears on section 2.",
            "stance": "supports",
        }
        for number, quote in enumerate(SENTENCES[:3], start=1)
    ]
    return {
        "cluster": "digging",
        "summary": "word " * 320,
        "positioning": "It stands close to us.",
        "key_points": points,
        "further_points": [{"quote": SENTENCES[3], "page_index": 0, "paraphrase": "No date."}],
        "framing_hook": {"quote": SENTENCES[1], "page_index": 0, "note": "A surprise."},
    }


@pytest.fixture
def review(entry: dict) -> list[dict]:
    """A review of that entry that finds nothing wrong."""
    from annobib.entries import parts_of

    return [{"part": name, "verdict": "SUPPORTED"} for name in parts_of(entry)]


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """A project folder: settings, a bibliography of two, and a file for the first."""
    (tmp_path / "annotated-bibliography.toml").write_text(SETTINGS)
    (tmp_path / "refs.bib").write_text(BIB)
    (tmp_path / "papers").mkdir()
    (tmp_path / "papers" / "ash_pits_2020.html").write_text(f"<p>{PAGE}</p>")
    return tmp_path


@pytest.fixture
def asked(review: list[dict]) -> list[dict]:
    """A review that asks for a change to key point 2."""
    asked = copy.deepcopy(review)
    asked[number_of("key_point_2", asked)] = {
        "part": "key_point_2",
        "verdict": "OVERREACH",
        "note": "The source says three | not many.",
        "fields": ["paraphrase"],
        "change": "Say three of forty.",
    }
    return asked


@pytest.fixture
def correction() -> dict:
    """The correction that makes that change."""
    text = "Three of the forty pits were empty."
    return {
        "changes": [{"part": "key_point_2", "field": "paraphrase", "value": text}],
        "declined": [],
    }


@pytest.fixture
def reading() -> list[dict]:
    """A second reading that accepts it."""
    return [{"part": "key_point_2", "verdict": "SUPPORTED"}]


@pytest.fixture
def project(folder: Path) -> Project:
    made = Project(folder)
    assert made.prepare(KEY).step == "draft"
    return made


@pytest.fixture
def finish(project, entry, asked, correction, reading):
    """Take the source through every step."""

    def run() -> Project:
        answers = {"draft": entry, "review": asked, "correct": correction, "reread": reading}
        for step, answer in answers.items():
            state = hand_in(project, step, answer)
        assert state.step == "done", state
        return project

    return run


@pytest.fixture
def settings(folder: Path):
    return read_settings(folder / "annotated-bibliography.toml")


@pytest.fixture
def bibliography(folder: Path):
    return read_bibliography(folder / "refs.bib")


@pytest.fixture
def zotero(settings, tmp_path: Path):
    """A Zotero data folder with two collections named Pits, and a way to add items to one."""
    data = tmp_path / "Zotero"
    data.mkdir()
    connection = sqlite3.connect(data / "zotero.sqlite")
    connection.execute("PRAGMA synchronous = OFF")  # nothing here has to survive a crash
    connection.executescript(SCHEMA)
    count = iter(range(100, 1000))

    def add(
        title: str,
        doi: str = "",
        files: tuple = (("a.pdf", "application/pdf"),),
        author: str = "",
        date: str = "",
    ) -> list[str]:
        item = next(count)
        connection.execute("INSERT INTO items VALUES (?, ?)", (item, f"I{item}"))
        connection.execute("INSERT INTO collectionItems VALUES (2, ?)", (item,))
        for field, value in ((1, title), (2, doi), (3, date)):
            if value:
                number = next(count)
                connection.execute("INSERT INTO itemDataValues VALUES (?, ?)", (number, value))
                connection.execute("INSERT INTO itemData VALUES (?, ?, ?)", (item, field, number))
        if author:
            for place, name in enumerate((author, "Zimmer")):
                number = next(count)
                connection.execute("INSERT INTO creators VALUES (?, 'A.', ?)", (number, name))
                row = (item, number, 1, place)
                connection.execute("INSERT INTO itemCreators VALUES (?, ?, ?, ?)", row)
        keys = []
        for name, kind in files:
            attachment = next(count)
            key = f"F{attachment}"
            keys.append(key)
            connection.execute("INSERT INTO items VALUES (?, ?)", (attachment, key))
            stored = f"storage:{name}" if name else None
            row = (attachment, item, stored, kind)
            connection.execute("INSERT INTO itemAttachments VALUES (?, ?, ?, ?)", row)
            if name and not name.startswith("absent"):
                (data / "storage" / key).mkdir(parents=True)
                (data / "storage" / key / name).write_text(f"{title}{name}")
        connection.commit()
        return keys

    where = {"folder": None, "zotero_data": data}
    yield replace(settings, **where, zotero_collection="Reading / Pits"), add
    connection.close()


@pytest.fixture
def use(folder: Path):
    """Call a tool on the project's first source, as an agent would. Returns its text."""
    Project(folder).prepare(KEY)
    tools = Tools()

    def run(name: str, *, fails: bool = False, **arguments: object) -> str:
        given = (
            {"folder": str(folder), "citekey": KEY} if name == "brief" else {"ticket": run.ticket}
        )
        if name in ("submit_review", "submit_reading") and "sentences" not in arguments:
            # As a careful agent would. A test of the outcomes gives its own.
            step = Project(folder).look(KEY).step
            is_its_turn = step == {"submit_review": "review", "submit_reading": "reread"}[name]
            parts = arguments.get("parts")
            given["sentences"] = outcomes(Project(folder), parts) if is_its_turn else []
        result = call(tools, name, {**given, **arguments})
        assert bool(result.get("isError")) is fails, result
        text = result["content"][0]["text"]
        if name == "brief" and not fails:
            run.ticket = ticket_in(text)
        return text

    run.tools, run.ticket = tools, "none yet"
    return run
