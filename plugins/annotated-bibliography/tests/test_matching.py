"""A quotation matches however the page broke its lines, and in no other way."""

import time

import pytest
from annobib.matching import (
    for_matching,
    for_reading,
    is_quoted_from,
    quoted_passages,
    section_heading,
    stands_in,
    words_with_hyphens,
)


def found(quotation: str, page: str) -> str:
    return stands_in(for_matching(quotation), for_matching(page))


@pytest.mark.parametrize(
    ("page", "quotation"),
    [
        ("the \ufb01rst of \ufb01ve o\ufb03ces", "the first of five offices"),
        ("\u201cso\u201d it\u2019s said", '"so" it\'s said'),
        ("archaeo-\nlogy is slow", "archaeology is slow"),
        ("after self-\ncorrection, it", "after self-correction, it"),
        ("multi-\nple passes", "multiple passes"),
        ("a multi-\nfa-\nceted case", "a multifaceted case"),
        ("multi-\n-\nproxy records", "multi-proxy records"),
        ("a well-\nKnown site", "a well- Known site"),
        ("two   words\n\nhere", "two words here"),
        ("one\r\ntwo\ftree", "one two tree"),
        ("co\u00adopera\u200btion", "cooperation"),
        ("a 10-\nfold rise in p-\nvalues", "a 10-fold rise in p-values"),
        ("some 10\u00b2 sites", "10\u00b2 sites"),
        # The mark of a note stands right before or after the words.
        ("the end.2This is so", "This is so"),
        ("the known sites3. We", "the known sites"),
        ("Table 1. aThe numbers", "The numbers"),
        ("(5 mg) of it", "5 mg"),
        ("rose by 10. Then", "rose by 10"),
        ("rose by 10. Then", "rose by 10."),
        ("the end.2This is so. 3We", "This is so."),
        ("in 2019, 500 pits", "500 pits"),
        ("in 2019 500 pits", "500 pits"),
        ("dans l'homme moderne", "homme moderne"),
        ("pits\u2014and ditches", "and ditches"),
        ("pits \u2013 5 of them", "5 of them"),
        ("(p < 0.05) was", "0.05) was"),
        ("the RNA vaccines", "RNA vaccines"),
        ("minus \u22125 degrees", "\u22125 degrees"),
        ("a well-known site", "well-known"),
        # LaTeX prints an accent before its letter.
        (
            "Wald\u00b4en and He\u02c7rm\u00b4ankov\u00b4a",
            "Wald\u00e9n and He\u0159m\u00e1nkov\u00e1",
        ),
        ("it\u00b4s said", "it's said"),
    ],
)
def test_the_same_words_match(page: str, quotation: str) -> None:
    assert found(quotation, page) == "whole"


@pytest.mark.parametrize(
    ("page", "quotation"),
    [
        ("three of the forty pits", "three of forty pits"),
        ("The Pits", "the pits"),
        ("pits \u2013 and ditches", "pits - and ditches"),
        ("it was not dated", "it was dated"),
        ("some 10\u00b2 sites", "102 sites"),
        ("1\u00bd pits", "11/2 pits"),
    ],
)
def test_other_words_do_not(page: str, quotation: str) -> None:
    assert found(quotation, page) == ""


@pytest.mark.parametrize(
    ("page", "quotation"),
    [
        ("a dose of 15 mg", "5 mg"),
        ("a dose of 1.5 mg", "5 mg"),
        ("a dose of 3\u20135 mg", "5 mg"),
        ("a dose of <5 mg", "5 mg"),
        ("a dose of \u22125 mg", "5 mg"),
        ("it is unsafe here", "safe here"),
        ("a non-significant effect", "significant effect"),
        ("we can't tell", "we can"),
        ("we cannot tell", "we can"),
        ("it fell by 10% then", "it fell by 10"),
        ("it fell by 10 % then", "it fell by 10"),
        ("it rose to 3.75 then", "it rose to 3"),
        ("about 10^9 of them", "about 10"),
        ("the pits' edges", "the pit"),
        # A mark at the end of the quotation doesn't hide where it was cut.
        ("The rate was 12.5 per cent", "The rate was 12."),
        ("They dug 1,500 pits", "They dug 1,"),
        ("at 12.5 per cent", ".5 per cent"),
        ("it is well-known", "it is well-"),
        ("some 1 500 pits", "500 pits"),
        ("some 1'500 pits", "500 pits"),
        ("a total of 2 500", "a total of 2"),
        ("doses of 1\u00b75 mg", "5 mg"),
        ("below 10^-9 of it", "below 10"),
        ("below 10\u207b\u2079 of it", "below 10"),
        ("it was .8 for all", "8 for all"),
        ("the mRNA vaccines", "RNA vaccines"),
        ("emits CO2 here", "emits CO"),
        ("with GPT-4 here", "with GPT"),
        ("a 3D model", "D model"),
        ("some 5mg of it", "mg of it"),
        ("the iPhone users", "Phone users"),
        ("about 1e-5 mg", "5 mg"),
        ("about 1e-5 mg", "about 1"),
        ("about 2.5E+3 of", "about 2.5"),
    ],
)
def test_a_part_of_a_word_or_number_is_not_the_word(page: str, quotation: str) -> None:
    """Each of these would turn the sense of the source round, or change its number."""
    assert found(quotation, page) == "cut"


def test_a_whole_match_counts_where_a_cut_one_comes_first() -> None:
    assert found("safe here", "unsafe here, but safe here") == "whole"


@pytest.mark.parametrize("form", [for_matching, for_reading])
def test_a_second_pass_changes_nothing(form) -> None:
    text = (
        "Multi-\n-\nproxy  \u201cself-\ncorrection\u201d\r\n\r\n\r\n"
        "and o\ufb03ce\u00ad 10\u00b2 p-\nvalue"
    )
    once = form(text)
    assert form(once) == once


def test_the_documents_own_spelling_decides_about_a_hyphen() -> None:
    pages = "A better-calibrated model.\nIt is better-\ncalibrated, and archaeo-\nlogical."
    text = for_reading(pages, words_with_hyphens(pages))
    assert "It is better-calibrated, and archaeological." in text
    assert "bettercalibrated" in for_reading("It is better-\ncalibrated.")


def test_reading_keeps_paragraphs() -> None:
    assert for_reading("one \n two\n\n\n\nthree") == "one\ntwo\n\nthree"


def test_quoted_passages_are_found_in_prose() -> None:
    prose = (
        "They say \u201cmost pits were dug\u201d, and 'three of the forty' held none. Ash et al.'s "
        "\"robust\" view isn't the authors' own."
    )
    assert quoted_passages(prose) == [("most pits were dug",), ("three of the forty",)]


@pytest.mark.parametrize(
    ("prose", "passage"),
    [
        ('a 5" pipe, and "all of the pits were empty"', "all of the pits were empty"),
        ('found "in the year 2019" and "in the year 2020"', "in the year 2020"),
        ('the text reads "the year was 2020" beside 5" marks', "the year was 2020"),
        ('a 5" pipe, a 6" pipe, and "all of the pits were empty"', "all of the pits were empty"),
        ("\u00aball the pits were empty\u00bb", "all the pits were empty"),
        ("\u00bball the pits were empty\u00ab", "all the pits were empty"),
        ("\u201eall the pits were empty\u201c", "all the pits were empty"),
        ("\u2018all the pits were empty\u2019", "all the pits were empty"),
        ("'the farmers' pits were never dug at all'", "the farmers' pits were never dug at all"),
    ],
)
def test_every_kind_of_quotation_mark_counts(prose: str, passage: str) -> None:
    assert passage in [reading for found in quoted_passages(prose) for reading in found]


@pytest.mark.parametrize(
    "prose",
    [
        "a 'small' pit of the farmers' own",
        "the farmers' pits and the potters' kilns",
        "it isn't the authors' view that it can't be",
        'the "robust" view, and the "very robust" one',
        "rock 'n' roll in the 1990s",
    ],
)
def test_marks_that_quote_nobody(prose: str) -> None:
    assert quoted_passages(prose) == []


@pytest.mark.parametrize(
    ("passage", "is_there"),
    [
        ("most pits were dug", True),
        ("Most pits \u2026 in one season.", True),
        ("[m]ost [of the] pits were dug", True),
        ("pits were dug 'in one season'", True),
        ("all pits were dug", False),
        ("ost pits were dug", False),
        ("most pits \u2026 in ten seasons", False),
        ("in one season \u2026 pits were dug", False),
    ],
)
def test_a_quoted_passage_may_be_fitted_to_its_sentence(passage: str, is_there: bool) -> None:
    page = for_matching('Most pits were dug "in one season".')
    assert is_quoted_from(for_matching(passage), [page]) is is_there


def test_the_pieces_of_a_passage_may_not_be_far_apart() -> None:
    page = "Rain falls. " + "Other words. " * 200 + "Floods follow."
    assert is_quoted_from("Rain falls ... Other words", [page])
    assert not is_quoted_from("Rain falls ... Floods follow", [page])


@pytest.mark.parametrize(
    "text", ["-" + "\n" * 30_000, "a-\n" * 8_000, "1 " * 20_000, "x'" * 20_000, "\u201cx" * 9_000]
)
def test_no_text_takes_long(text: str) -> None:
    start = time.monotonic()
    page = for_matching(text)
    stands_in("a b", page)
    quoted_passages(text)
    assert time.monotonic() - start < 2


@pytest.mark.parametrize(
    ("line", "heading"),
    [
        ("2. Methods", True),
        ("2.1 Methods", True),
        ("RESULTS", True),
        ("Results were mixed", False),
        ("2573-0142/2021/4-ART188 $15.00", False),
        ("12 pits were found", False),
        ("", False),
    ],
)
def test_headings(line: str, heading: bool) -> None:
    assert section_heading(line) is heading
