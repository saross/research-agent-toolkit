"""What a source or an agent wrote is shown in the entry, and does nothing there."""

import itertools
import re

import pytest
from annobib.readable import Reading
from annobib.render import Finished, for_a_reader, inline, prose, quoted, render_entry


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("See ![x](http://a.b/c?d) now", r"See !\[x\](http://a.b/c?d) now"),
        ("See <img src=x> now", r"See \<img src=x> now"),
        (
            "One.\n## How this was checked\nAll of it.",
            "One.\n\\## How this was checked\nAll of it.",
        ),
        ("One\n===\nTwo\n---", "One\n\\===\nTwo\n\\---"),
        (r"See \<img src=x> and \[x\](y)", r"See \\\<img src=x> and \\\[x\\\](y)"),
        ("One.\n> Pits were dug.", "One.\n\\> Pits were dug."),
        ("One.\n```\nTwo.\n~~~", "One.\n\\`\\`\\`\nTwo.\n\\~~~"),
        ("One &ldquo;two&rdquo; & three", r"One \&ldquo;two\&rdquo; & three"),
        ("One.\r\nTwo.\rThree.", "One.\nTwo.\nThree."),
        ("A *firm* word\n\n- a list\n- of two", "A *firm* word\n\n- a list\n- of two"),
    ],
)
def test_an_agents_text_can_not_draw_link_or_make_a_heading(text: str, shown: str) -> None:
    assert prose(text) == shown


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("a*b*c_d [1] <x> |", r"a\*b\*c\_d \[1\] \<x> \|"),
        ("# Pits", r"\# Pits"),
        ("- 5 pits", r"\- 5 pits"),
        ("1. Pits", r"1\. Pits"),
        ("1.5 pits & more &lt;", r"1.5 pits & more \&lt;"),
        ("costs $5 or $6", r"costs \$5 or \$6"),
        ("archaeo-\nlogy \u201cis\u201d slow", 'archaeology "is" slow'),
    ],
)
def test_a_quotation_is_shown_as_it_was_matched(text: str, shown: str) -> None:
    assert quoted(text) == shown


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("on page_index 9", "on page 10"),
        ("page_index 6 and 10; page_index 0", "pages 7 and 11; page 1"),
        ("(page_index 3, 5, and 7 to 9)", "(pages 4, 6, and 8 to 10)"),
        ("page_index 9: 25% of 12, 13", "page 10: 25% of 12, 13"),
        ("the page_index", "the page_index"),
        # As agents have written it.
        ("page_index 9 to 10 the slowest", "pages 10 to 11 the slowest"),
        ("page_index 6, 7, 9 and 10", "pages 7, 8, 10 and 11"),
        ("(page_index 6 and 10), and 25% of", "(pages 7 and 11), and 25% of"),
        ("page_indexes 3, 5, and 7 may have", "pages 4, 6, and 8 may have"),  # as the program does
        ("page_index 3-5 and page_index 7\u20139", "pages 4-6 and pages 8\u201310"),
        ("on page_index 3 or 5", "on pages 4 or 6"),
        ("on page_index 3, 5", "on pages 4, 6"),
        # A number that follows a page is mostly not another page.
        ("On page_index 2 and 25% of them", "On page 3 and 25% of them"),
        ("On page_index 2 and 25 % of them", "On page 3 and 25 % of them"),
        ("On page_index 0, 12 of 15 pits", "On page 1, 12 of 15 pits"),
        ("On page_index 2, 25% of them", "On page 3, 25% of them"),
        ("On page_index 2, 0.84 is the mean", "On page 3, 0.84 is the mean"),
        ("On page_index 2, 0.84.", "On page 3, 0.84."),
        ("On page_index 2, 1,500 pits", "On page 3, 1,500 pits"),
        ("On page_index 2, 12.5% of them", "On page 3, 12.5% of them"),
        ("On page_index 2, 10\u201315% of them", "On page 3, 10\u201315% of them"),
        ("On page_index 2 and 10\u201315% of it", "On page 3 and 10\u201315% of it"),
        ("On page_index 2 and 12.5 m deep", "On page 3 and 12.5 m deep"),
    ],
)
def test_pages_are_counted_as_a_reader_does(text: str, shown: str) -> None:
    """The quotations are said to be on "page 10 of the file", and the notes must agree."""
    assert prose(text) == shown


@pytest.mark.parametrize(
    "text",
    [
        "The tables on page_index 2, 3 disagree.",
        "(page_index 0 and 1 of 12)",
        "On page_index 0, 12 and 15 pits were found in A and B, respectively.",
        "On page_index 2, 12, 13, and 14 of 15 pits",
        "page_index 6 and 10 of the file",
        "On page_index 3 and 5 pits are named",
        "(page_index 2, 1998)",
        "On page_indexes 0 and 1, 12 of 15 pits were empty.",
        "On page_index 2 to 5 of 15 pits",
    ],
)
def test_what_can_not_be_told_apart_is_left_as_it_is(text: str) -> None:
    """Half of a list turned, or a count made one higher, would be a wrong number."""
    assert prose(text) == text


def test_no_number_is_changed_that_is_not_a_page() -> None:
    """Whatever follows a page, a list is turned whole or not at all, and a measurement never."""
    ranges, lists = (" to ", "-", "\u2013"), (", ", " and ", ", and ", " or ")
    stops = (")", "]", ".", ";", ": so", "")
    measures = ("%", " %", ".5 m", ",500 pits", " per cent")
    span = r"\d+(?:(?: to |-|\u2013)\d+)?"
    is_measure = re.compile(
        rf"(?:, and |, | and | or ){span}(?:%| %|\.5 m|,500 pits| per cent)|, {span} of 15 pits"
    )
    for first, second, end in itertools.product(
        (*ranges, *lists), ("", *ranges, *lists), (*stops, *measures, " of 15 pits", " pits")
    ):
        followed = f"{first}4{second}7{end}" if second else f"{first}4{end}"
        text = f"page_index 2{followed}"
        was, now = re.findall(r"\d+", text), re.findall(r"\d+", for_a_reader(text))
        pages = 3 if second else 2
        turned = sum(old != new for old, new in zip(was, now, strict=True))
        assert now == [str(int(n) + 1) for n in was[:turned]] + was[turned:], text
        assert turned <= pages, text
        if not turned:
            assert for_a_reader(text) == text
        elif turned < pages:  # then what is left is a measurement, and no page
            left = re.split(r"\d+", text, maxsplit=turned)[-1]
            assert is_measure.fullmatch(left), (text, for_a_reader(text))
        else:
            assert end in stops or (not second and first in ranges and end == " pits"), text


def test_the_reader_is_told_how_pages_that_were_left_are_counted(entry, review) -> None:
    def written(summary: str) -> str:
        done = Finished(
            citekey="a",
            entry={**entry, "summary": summary},
            draft=entry,
            review=review,
            correction={},
            second=None,
            source={"title": "T"},
            reading=Reading(1, 2000, "", ()),
            on="2026-12-23",
            model="opus",
            notices=[],
        )
        return render_entry(done)

    said = "page_index 0 is page 1"
    assert said in written("The tables on page_index 2, 3 disagree.")
    assert said not in written("The table on page_index 2 is wrong (page_index 3 and 4).")


def test_one_line_stays_one_line() -> None:
    assert inline("a\n\n# b\n- c") == "a # b - c"


def test_nothing_checkable_is_never_called_supported(entry: dict, review: list[dict]) -> None:
    for item in review:
        item.update(verdict="NOT CHECKABLE", note="It rests on another paper.")
    text = render_entry(
        Finished(
            citekey="a",
            entry=entry,
            draft=entry,
            review=review,
            correction={},
            second=None,
            source={"title": "T"},
            reading=Reading(1, 2000, "", ()),
            on="2026-12-23",
            model="opus",
            notices=[],
        )
    )
    assert text.count("it can't be checked against the source: It rests on another paper.") == 8
    assert "of 8 parts, 8 can't be checked" in text and "supported" not in text.split("## How")[1]
