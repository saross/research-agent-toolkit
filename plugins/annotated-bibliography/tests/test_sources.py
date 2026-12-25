"""Every citekey ends with a file or a reason."""

import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest
from annobib.settings import ProblemError
from annobib.sources import find_sources
from pits import match


def test_a_folder(settings, bibliography, folder: Path) -> None:
    found, missing = find_sources(settings, bibliography)
    assert found == {"ash_pits_2020": folder / "papers" / "ash_pits_2020.html"}
    assert "no file named cole2019.pdf" in missing["cole2019"]


def test_a_pdf_comes_before_a_web_page_and_case_does_not_matter(settings, folder: Path) -> None:
    (folder / "papers" / "ASH_pits_2020.PDF").write_text("")
    found, _ = find_sources(settings, {"ash_pits_2020": {}})
    assert found["ash_pits_2020"].name == "ASH_pits_2020.PDF"


def test_a_citekey_that_no_file_could_be_named(settings, folder: Path) -> None:
    (folder / "papers" / "DBLP_conf_x.pdf").write_text("")
    assert "DBLP:conf/x" in find_sources(settings, {"DBLP:conf/x": {}})[0]


def test_a_folder_with_two_files_of_one_name(settings, folder: Path) -> None:
    for number, name in enumerate(("a:b.pdf", "a_b.pdf")):
        (folder / "papers" / name).write_text(str(number))
    assert "it has 2 files" in find_sources(settings, {"a:b": {}})[1]["a:b"]
    named = replace(settings, files={"a:b": "a_b.pdf"})
    assert find_sources(named, {"a:b": {}})[0]["a:b"].name == "a_b.pdf"


def test_a_folder_that_is_not_there(settings, bibliography) -> None:
    with pytest.raises(ProblemError, match="isn't there"):
        find_sources(replace(settings, folder=Path("/nowhere/at/all")), bibliography)


def test_items_are_matched_by_doi_then_title_then_part_of_a_title(zotero) -> None:
    _, add = zotero
    add("Another title altogether", doi="https://doi.org/10.1234/PITS")
    add("A <i>Lost</i> Book")
    add("To trust or to think", author="Bu\u00e7inca")
    entries = {
        "one": {"title": "On Pits", "doi": "10.1234/pits"},
        "two": {"title": "A lost book"},
        "three": {"title": "To Trust or to Think: a subtitle", "author": "Bucinca, Z and Lin, P"},
        "four": {"title": "Unheard of"},
    }
    found, missing = match(zotero, entries)
    assert found == {
        "one": "Another title altogethera.pdf",
        "two": "A <i>Lost</i> Booka.pdf",
        "three": "To trust or to thinka.pdf",
    }
    assert missing == {"four": "no item in the collection has its DOI or title"}


def test_a_short_title_does_not_match_as_part_of_another(zotero) -> None:
    zotero[1]("Pits and their many uses in prehistory", author="Ash")
    assert "p" in match(zotero, {"p": {"title": "Pits", "author": "Ash, A"}})[1]


def test_a_title_without_its_subtitle_needs_the_same_author(zotero) -> None:
    zotero[1]("Pits and their many uses: a view from prehistory", author="Ash", date="2020")
    entry = {"title": "Pits and Their Many Uses", "author": "Ada Ash"}
    assert "p" in match(zotero, {"p": entry})[0]
    for other in ({"author": ""}, {"author": "Birch, B"}, {"doi": "10.1/a", "year": "1999"}):
        assert "p" in match(zotero, {"p": {**entry, **other}})[1]


def test_a_longer_title_is_another_work(zotero) -> None:
    """The review of a book, or a second paper on the same subject, often begins like it."""
    zotero[1]("Digital archaeology in practice: a review of ten years", author="Smith")
    entry = {"title": "Digital archaeology", "author": "Smith, J"}
    assert "p" in match(zotero, {"p": entry})[1]


def test_a_name_inside_another_is_another_name(zotero) -> None:
    zotero[1]("On pits and other holes", author="Thomas")
    entry = {"title": "On pits and other holes", "author": "Ma, Li"}
    assert "another first author (thomas)" in match(zotero, {"p": entry})[1]["p"]


def test_an_editor_listed_first_is_not_the_author(zotero) -> None:
    settings, add = zotero
    add("On pits and other holes", author="Ash")
    with sqlite3.connect(settings.zotero_data / "zotero.sqlite") as connection:
        connection.execute("UPDATE itemCreators SET orderIndex = orderIndex + 1")
        connection.execute("INSERT INTO creators VALUES (9999, 'E.', 'Editor')")
        item = connection.execute("SELECT DISTINCT itemID FROM itemCreators").fetchone()[0]
        connection.execute("INSERT INTO itemCreators VALUES (?, 9999, 2, 0)", (item,))
    entry = {"title": "On pits and other holes", "author": "Ash, Ada"}
    assert "p" in match(zotero, {"p": entry})[0]


@pytest.mark.parametrize(
    ("item", "entry", "said"),
    [
        ({"doi": "10.1/preprint"}, {"doi": "10.1/article"}, "another DOI (10.1/preprint)"),
        ({"author": "Birch"}, {"author": "Ash, Ada and Birch, Ben"}, "another first author"),
        ({"date": "2001-00-00 2001"}, {"year": "2020"}, "another year (2001)"),
    ],
)
def test_the_same_title_on_another_work(item: dict, entry: dict, said: str, zotero) -> None:
    """A preprint has other words and other pages than the article that is cited."""
    zotero[1]("On pits and other holes", **item)
    _, missing = match(zotero, {"p": {"title": "On pits and other holes", **entry}})
    assert said in missing["p"] and "under [sources.files]" in missing["p"]


@pytest.mark.parametrize(
    ("item", "entry"),
    [
        ({"date": "2021-02-00 2021-02"}, {"date": "2020-12"}),  # online first
        ({"author": "van den Akker"}, {"author": "Akker, Olmo van den"}),
        ({"author": "World Health Organization"}, {"author": "{World Health Organization}"}),
        ({"doi": "10.1/a"}, {}),
    ],
)
def test_small_differences_are_let_through(item: dict, entry: dict, zotero) -> None:
    zotero[1]("On pits and other holes", **item)
    entry = {name: value.strip("{}") for name, value in entry.items()}
    assert "p" in match(zotero, {"p": {"title": "On pits and other holes", **entry}})[0]


def test_two_entries_never_share_an_item_or_race_for_it(zotero) -> None:
    """The order of the bibliography must not decide which of them gets the file."""
    zotero[1]("On pits and other holes")
    entries = {"a": {"title": "On Pits and Other Holes"}, "b": {"title": "On pits and other holes"}}
    for order in (entries, dict(reversed(entries.items()))):
        found, missing = match(zotero, order)
        assert found == {} and all("both have the title of one item" in v for v in missing.values())


def test_an_item_that_is_taken_does_not_make_the_other_one_sure(zotero) -> None:
    zotero[1]("On pits and other holes", doi="10.1/a")
    zotero[1]("On pits and other holes")
    entries = {"a": {"doi": "10.1/a"}, "b": {"title": "On pits and other holes"}}
    found, missing = match(zotero, entries)
    assert list(found) == ["a"] and "2 items in the collection have its title" in missing["b"]


def test_an_entry_can_have_the_title_of_an_item_that_is_taken(zotero) -> None:
    zotero[1]("On pits and other holes", doi="10.1/a")
    entries = {"a": {"doi": "10.1/a"}, "b": {"title": "On pits and other holes"}}
    assert "belongs to another entry" in match(zotero, entries)[1]["b"]


def test_a_supplement_is_never_taken_for_the_paper(zotero) -> None:
    settings, add = zotero
    paper, supplement = add(
        "On pits", files=(("z.pdf", "application/pdf"), ("a-supplement.pdf", "application/pdf"))
    )
    entries = {"p": {"title": "On pits"}}
    _, missing = match(zotero, entries)
    assert "2 files, and only one can be the source" in missing["p"]
    assert f"z.pdf ({paper})" in missing["p"]
    named = replace(settings, files={"p": paper})
    assert find_sources(named, entries)[0]["p"].name == "z.pdf"
    named = replace(settings, files={"p": "papers/ash_pits_2020.html"})
    assert find_sources(named, entries)[0]["p"].name == "ash_pits_2020.html"
    named = replace(settings, files={"p": "papers/nowhere.pdf"})
    assert "isn't there" in find_sources(named, entries)[1]["p"]


@pytest.mark.parametrize("other", ["absent.pdf", "page.html"])
def test_a_file_that_is_somewhere_else_counts_too(other: str, zotero) -> None:
    """What is here could be the supplement of the paper that isn't."""
    kind = "text/html" if other.endswith("html") else "application/pdf"
    here = ("absent-paper.pdf", "application/pdf") if kind == "text/html" else ("s.pdf", kind)
    zotero[1]("On pits", files=((other, kind), here))
    found, missing = match(zotero, {"p": {"title": "On pits"}})
    assert found == {}
    assert ("not all are on this machine" in missing["p"]) or ("sync it" in missing["p"])


def test_copies_of_one_file_are_one_file(zotero, tmp_path) -> None:
    keys = zotero[1]("On pits", files=(("a.pdf", "application/pdf"), ("b.pdf", "application/pdf")))
    for key, name in zip(keys, ("a.pdf", "b.pdf"), strict=True):
        (tmp_path / "Zotero" / "storage" / key / name).write_text("the same")
    assert "p" in match(zotero, {"p": {"title": "On pits"}})[0]


def test_why_a_matched_item_has_no_file(zotero) -> None:
    settings, add = zotero
    add("No attachment", files=())
    add("Only a link", files=((None, "text/html"),))
    add("Not synced", files=(("absent.pdf", "application/pdf"),))
    add("Twice over", files=(("a.pdf", "application/pdf"),))
    add("Twice over")
    entries = {title: {"title": title} for title in ("No attachment", "Only a link", "Not synced")}
    _, missing = find_sources(settings, {**entries, "t": {"title": "Twice over"}})
    assert "no PDF" in missing["No attachment"] and "no PDF" in missing["Only a link"]
    assert "sync it" in missing["Not synced"]
    assert "2 items in the collection have its title" in missing["t"]


def test_a_pdf_attachment_comes_before_a_saved_page(zotero) -> None:
    settings, add = zotero
    add("Both", files=(("page.html", "text/html"), ("paper.pdf", "application/pdf")))
    assert find_sources(settings, {"b": {"title": "Both"}})[0]["b"].name == "paper.pdf"


@pytest.mark.parametrize(
    ("change", "said"),
    [
        ({"zotero_collection": "Pits"}, "more than one collection.*My Library: Reading / Pits"),
        ({"zotero_collection": "Pit"}, "no collection named 'Pit'. It has: .*Pit Group: Pits"),
        ({"zotero_collection": "Old"}, "no collection named 'Old'"),
        ({"zotero_library": "Pots"}, "no library named 'Pots'. It has: My Library, Pit Group"),
        ({"zotero_data": Path("/nowhere")}, "no Zotero database"),
    ],
)
def test_a_name_that_fits_nothing_stops_the_run(change: dict, said: str, zotero) -> None:
    """An old key that matched nothing once passed for an empty collection."""
    with pytest.raises(ProblemError, match=said):
        find_sources(replace(zotero[0], **change), {"a": {"title": "T"}})


@pytest.mark.parametrize(
    "change",
    [
        {"zotero_collection": "BBBB2222"},
        {"zotero_collection": "Pits", "zotero_library": "My Library"},
    ],
)
def test_a_collection_by_its_key_or_library(change: dict, zotero) -> None:
    settings, add = zotero
    add("Here")
    assert "h" in find_sources(replace(settings, **change), {"h": {"title": "Here"}})[0]
