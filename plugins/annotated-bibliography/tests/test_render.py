"""What a source or an agent wrote is shown in the entry, and does nothing there."""

import pytest
from annobib.readable import Reading
from annobib.render import Finished, inline, prose, quoted, render_entry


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
    ],
)
def test_pages_are_counted_as_a_reader_does(text: str, shown: str) -> None:
    """The quotations are said to be on "page 10 of the file", and the notes must agree."""
    assert prose(text) == shown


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
