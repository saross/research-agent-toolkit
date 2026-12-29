"""A text that nobody could work from is stopped, and a doubtful one gets a caution."""

import pytest
from annobib.readable import judge, named
from annobib.render import prose

BODY = "The text of an ordinary page goes on like this for a while. " * 40


def pages(*texts: str) -> list[dict]:
    return [{"page_index": n, "text": text, "section": ""} for n, text in enumerate(texts)]


def test_an_ordinary_text() -> None:
    reading = judge(pages(BODY, BODY + "x"))
    assert (reading.fault, reading.cautions, reading.pages) == ("", (), 2)


@pytest.mark.parametrize("texts", [("", " "), ("Downloaded by a user",) * 5, ()])
def test_a_scan_is_stopped(texts: tuple) -> None:
    assert "probably a scan" in judge(pages(*texts)).fault


@pytest.mark.parametrize(
    ("texts", "doi", "said"),
    [
        (("Short.", "Also short."), "", "The text is thin"),
        ((BODY, "", BODY + "x"), "", "No text on page_index 1"),
        (("Citation for published version: X", BODY * 2), "", "cover sheet"),
        (("Author manuscript\n" + BODY, BODY), "", "not the journal's"),
        ((BODY, BODY + " 10.1016/j.x.2019.07.010"), "10.1016/j.x.2019.07.009", "Another article"),
        (
            ("and so it ended, as the earlier paper had said. A new title\n" + BODY, BODY),
            "",
            "middle",
        ),
        ((BODY, BODY + "\n12. Last, A. 2001.\n" + BODY), "", "follow the last reference"),
        ((BODY, "Table 2. Accuracy by method\n" + BODY), "", "may have lost its numbers"),
    ],
)
def test_a_caution(texts: tuple, doi: str, said: str) -> None:
    reading = judge(pages(*texts), doi)
    assert reading.fault == ""
    assert any(said in caution for caution in reading.cautions), reading.cautions


@pytest.mark.parametrize(
    ("texts", "doi"),
    [
        ((BODY + " 10.1016/j.x.2019.07.009", BODY), "10.1016/j.x.2019.07.009"),
        (
            (BODY, BODY + " 10.1016/j.x.1.1 10.1016/j.x.1.2 10.1016/j.x.1.3 10.1016/j.x.1.4"),
            "10.1016/j.x.1.9",
        ),
        ((BODY, "Table 2. Accuracy by method\n0.91 0.87 0.85 0.80 0.75\n" + BODY), ""),
        ((BODY, BODY + "\n12. Last, A. 2001.\nCopyright notice. " + "x" * 900), ""),
    ],
)
def test_no_caution(texts: tuple, doi: str) -> None:
    assert judge(pages(*texts), doi).cautions == ()


def test_pages_that_the_program_names_are_all_turned_into_the_readers() -> None:
    """A caution goes to the agents as it is, and to the reader through `prose`."""
    table = "Table 2. Accuracy by method\n" + BODY
    (caution,) = judge(pages(BODY, table, BODY + "x", table + "y", table + "z")).cautions
    assert "A table on page_indexes 1, 3, and 4 may have" in caution
    assert "A table on pages 2, 4, and 5 may have" in prose(caution)
    empty = judge(pages(BODY * 3, "", "", BODY)).cautions
    assert "No text on pages 2 and 3: pictures" in prose(" ".join(empty))
    assert (named([3]), named([3, 5])) == ("page_index 3", "page_indexes 3 and 5")
