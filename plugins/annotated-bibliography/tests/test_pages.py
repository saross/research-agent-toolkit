"""A PDF's text comes out as it was printed, in a process that can fail by itself."""

import sys
from pathlib import Path

import pytest
from annobib import pages
from annobib.project import Project
from annobib.settings import ProblemError

pymupdf = pytest.importorskip("pymupdf")


def save(document, to: Path) -> Path:
    document.save(to)
    return to


@pytest.fixture
def pdf(tmp_path: Path) -> Path:
    document = pymupdf.open()
    for text in ("2.1 Methods\nPits were dug by self-\ncorrecting teams. " + "More. " * 90,) * 2:
        document.new_page().insert_textbox((50, 50, 550, 800), text)
    return save(document, tmp_path / "a.pdf")


def test_a_pdf(pdf: Path) -> None:
    taken = pages.take_out(pdf)
    assert (taken["fault"], taken["file"]["name"]) == ("", "a.pdf")
    assert taken["reader"].startswith("PyMuPDF ")
    assert [page["page_index"] for page in taken["pages"]] == [0, 1]
    assert taken["pages"][0]["section"] == "2.1 Methods"
    assert "self-correcting teams" in taken["pages"][0]["text"]


def test_a_raised_digit_is_marked(tmp_path: Path, folder: Path) -> None:
    """Most PDFs print 10² with an ordinary 2 in a small size, and the text alone says 102."""
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((50, 100), "about 10", fontsize=12)
    after = 50 + pymupdf.get_text_length("about 10", fontsize=12)
    page.insert_text((after, 95), "9", fontsize=7)
    page.insert_text((after + 5, 100), "pits. " + "More words here. " * 3, fontsize=12)
    page.insert_textbox((50, 150, 550, 800), "Other words. " * 200)
    taken = pages.take_out(save(document, folder / "papers" / "cole2019.pdf"))
    assert "about 10^9" in taken["pages"][0]["text"]
    project = Project(folder)
    project.prepare("cole2019")
    assert (
        "On page_index 0, a caret (^) flags a possible" in project.reading("cole2019").cautions[0]
    )


def test_only_the_pages_with_a_mark_are_named(tmp_path: Path, folder: Path) -> None:
    document = pymupdf.open()
    for raised in (False, True, True):
        page = document.new_page()
        page.insert_text((50, 100), "about 10", fontsize=12)
        after = 50 + pymupdf.get_text_length("about 10", fontsize=12)
        page.insert_text((after, 95 if raised else 100), "9", fontsize=7 if raised else 12)
        page.insert_textbox((50, 150, 550, 800), "Other words. " * 200)
    save(document, folder / "papers" / "cole2019.pdf")
    project = Project(folder)
    project.prepare("cole2019")
    caution = project.reading("cole2019").cautions[0]
    assert caution.startswith("On page_indexes 1 and 2, a caret")
    assert "something misread. Look at the page" in caution


def test_a_pdf_that_is_damaged_or_locked(pdf: Path, tmp_path: Path) -> None:
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(b"%PDF-1.4 not really")
    assert "broken.pdf can't be read" in pages.take_out(broken)["fault"]
    locked = tmp_path / "locked.pdf"
    with pymupdf.open(pdf) as document:
        document.save(locked, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="a", owner_pw="b")
    assert "needs a password" in pages.take_out(locked)["fault"]


@pytest.mark.parametrize(
    ("script", "said"),
    [
        ("import time; time.sleep(60)", "not read in 1 seconds"),
        ("import os; os.kill(os.getpid(), 9)", "the reader stopped (-9)"),
        ("raise MemoryError('too large')", "MemoryError: too large"),
    ],
)
def test_a_reader_that_hangs_or_dies_costs_one_source(
    script: str, said: str, pdf: Path, tmp_path: Path, monkeypatch
) -> None:
    reader = tmp_path / "reader.py"
    reader.write_text(script)
    monkeypatch.setattr(pages, "READER", reader)
    monkeypatch.setattr(pages, "SECONDS", 1)
    assert said in pages.take_out(pdf)["fault"]


def test_a_picture_of_a_page(pdf: Path, tmp_path: Path) -> None:
    whole, half = tmp_path / "whole.png", tmp_path / "half.png"
    pages.draw(pdf, 1, whole, 1500)
    pages.draw(pdf, 1, half, 1500, part="upper half")
    assert max(pymupdf.Pixmap(whole).width, pymupdf.Pixmap(whole).height) in range(1499, 1502)
    assert pymupdf.Pixmap(half).width > pymupdf.Pixmap(whole).width  # shown larger
    with pytest.raises(ProblemError, match="has pages 0 to 1"):
        pages.draw(pdf, 2, whole, 1500)


def test_nothing_but_the_reader_loads_the_library() -> None:
    """A PDF that crashes the library would take the agents' tools with it."""
    source = Path(pages.__file__).parent
    for file in source.glob("*.py"):
        assert "import pymupdf" not in file.read_text(), file.name
    assert pages.READER.is_file() and sys.executable


def test_a_file_is_replaced_whole(tmp_path: Path) -> None:
    file = tmp_path / "a.json"
    pages.write_whole(file, "old")
    pages.write_whole(file, "new")
    assert file.read_text() == "new" and list(tmp_path.iterdir()) == [file]
