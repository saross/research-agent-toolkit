"""
A raised digit after a number is marked with `^`, so that 10^4 isn't read as 104.

The agents quote from the text with its marks, and the quotations are checked against it. So a mark
where nothing is raised does harm as well.
"""

import itertools
import random
import time
from pathlib import Path

import pytest
from annobib import pages
from annobib.briefs import brief
from annobib.matching import _TOKEN, _is_whole, for_matching, is_quoted_from, stands_in
from pits import KEY, hand_in, written
from read_pdf import Character, _begins_raised

pymupdf = pytest.importorskip("pymupdf")
# Set from their files, since the usual way leaves out the minus. A sign has a font of its own, as
# in Marwick 2025, whose publisher's PDFs hold "−" and "06" as two pieces.
LETTERS, SIGNS = pymupdf.Font("helv"), pymupdf.Font("tiro")

#: Pieces of text, each with its size and how far it is raised, and what is read.
POWER = [("about 10", 11, 0), ("4", 7, 5), (" km", 11, 0)]
MARKED = {
    "a power": (POWER, "about 10^4 km"),
    "a sign and digits in two pieces": (
        [("2.67 \u00d7 10", 8, 0), ("\u2212", 6, 3.6), ("06", 6, 3.6), (". Panel", 8, 0)],
        "2.67 \u00d7 10^-06. Panel",
    ),
    "a sign and a digit at slightly other heights": (
        [("x10", 11, 0), ("-", 7, 5), ("6", 7, 4.6), (" m", 11, 0)],
        "x10^-6 m",
    ),
    "the mark of a note": ([("in 2013", 11, 0), ("12", 7, 4), (" it", 11, 0)], "in 2013^12 it"),
    "a note after a full stop": (
        [("in 2017.", 11, 0), ("70", 7, 4), (" So", 11, 0)],
        "in 2017.^70 So",
    ),
    "a note after a comma": ([("in 2021,", 11, 0), ("2", 7, 4), (" it", 11, 0)], "in 2021,^2 it"),
    "a note after a raised digit and a full stop": (
        [("100 km", 11, 0), ("2", 7, 4), (".", 11, 0), ("32", 7, 4), (" So", 11, 0)],
        "100 km2.^32 So",
    ),
    "a note after a lowered digit and a full stop": (
        [("so T", 11, 0), ("1", 7, -2), (".", 11, 0), ("11", 7, 4), (" So", 11, 0)],
        "so T1.^11 So",
    ),
    "a note after a power and a full stop": (
        [("of 10", 11, 0), ("2", 7, 4), (".", 11, 0), ("3", 7, 4), (" So", 11, 0)],
        "of 10^2.^3 So",
    ),
    "a line that begins with something raised": (
        [("1", 7, 5), (" See 10", 11, 0), ("4", 7, 5)],
        "1 See 10^4",
    ),
    "a power raised by a sixth, less than in Word": (
        [("about 10", 11, 0), ("4", 7, 1.8), (" km", 11, 0)],
        "about 10^4 km",
    ),
    "a large digit, raised high": (
        [("about 10", 11, 0), ("4", 9.5, 7), (" km", 11, 0)],
        "about 10^4 km",
    ),
    "a gap that is too small for a space": (
        [("about 10", 11, 0), ("4", 7, 5, 0.9), (" km", 11, 0)],
        "about 10^4 km",
    ),
    "a power of nought": ([("at 10", 11, 0), ("0", 7, 5), (" m", 11, 0)], "at 10^0 m"),
    "a sign and a digit at rather different heights": (
        [("x10", 11, 0), ("-", 7, 5), ("6", 7, 4.1), (" m", 11, 0)],
        "x10^-6 m",
    ),
    "a line with a ligature": (
        [("\ufb01lled 10", 11, 0), ("4", 7, 5), (" km", 11, 0)],
        "filled 10^4 km",
    ),
    "two powers": ([("10", 11, 0), ("4", 7, 5), ("-10", 11, 0), ("5", 7, 5)], "10^4-10^5"),
}
PLAIN = {
    "a number": ([("about 104 km", 11, 0)], "about 104 km"),
    "a decimal": ([("about 10.4 km", 11, 0)], "about 10.4 km"),
    "after a letter": ([("5 km", 11, 0), ("2", 7, 5), (" of", 11, 0)], "5 km2 of"),
    "after a bracket": ([("(1998)", 11, 0), ("3", 7, 5), (" of", 11, 0)], "(1998)3 of"),
    "after a sentence": ([("the end.", 11, 0), ("12", 7, 4), (" So", 11, 0)], "the end.12 So"),
    "a lowered digit": ([("x10", 11, 0), ("4", 7, -2), (" of", 11, 0)], "x104 of"),
    "a sign alone": ([("5", 11, 0), ("-", 7, 5), (" ions", 11, 0)], "5- ions"),
    "letters": ([("in the 10", 11, 0), ("th", 7, 5), (" year", 11, 0)], "in the 10th year"),
    "a prime that is read as noughts": (
        [("1", 11, 0), ("00", 7, 5), (" pits", 11, 0)],
        "100 pits",
    ),
    "an isotope after a space": (
        [("of 1479 ", 11, 0), ("14", 7, 5), ("C dates", 11, 0)],
        "of 1479 14C dates",
    ),
    "a digit of the same size that sits a little high": (
        [("(Vol. 34,", 11, 0), ("2009)", 11, 1.6)],
        "(Vol. 34,2009)",
    ),
    "the numerator of a fraction in the same size": (
        [("1.22", 11, 0), ("550", 11, 7.6), (" nm", 11, 7.6)],
        "1.22550 nm",
    ),
    "a small digit that sits a little high": (
        [("about 10", 11, 0), ("4", 7, 1), (" km", 11, 0)],
        "about 104 km",
    ),
    "a high digit of nearly the same size": (
        [("1.22", 11, 0), ("550", 10.4, 4), (" nm", 11, 0)],
        "1.22550 nm",
    ),
    "a range whose small dash sits high": (
        [("some 10", 11, 0), ("-", 7, 2.5), ("15", 11, 0), (" m", 11, 0)],
        "some 10-15 m",
    ),
    "a raised sign and a letter": (
        [("some 10", 11, 0), ("-", 7, 5), ("n", 7, 5), (" m", 11, 0)],
        "some 10-n m",
    ),
    "a line that begins with a full stop": (
        [(".", 11, 0), ("70", 7, 4), (" So in 1999", 11, 0)],
        ".70 So in 1999",
    ),
    "smaller decimals after a lowered point": (
        [("some 12", 11, 0), (".", 11, -2), ("5", 8, 0), (" m", 11, 0)],
        "some 12.5 m",
    ),
    "small figures around a lowered point of full size": (
        [("some ", 11, 0), ("12", 8, 0), (".", 11, -2), ("5 m", 8, 0)],
        "some 12.5 m",
    ),
    "the same, lowered less": (
        [("some ", 11, 0), ("12", 8, 0), (".", 11, -1.5), ("5 m", 8, 0)],
        "some 12.5 m",
    ),
    "the same at the start of a line": ([("2", 8, 0), (".", 11, -1.5), ("5 m", 8, 0)], "2.5 m"),
    "the same, with another lowered point at the end": (
        [("2", 8, 0), (".", 11, -2), ("5 m", 8, 0), (".", 11, -2)],
        "2.5 m.",
    ),
    "a small number after a letter, and a lowered point": (
        [("so T", 11, 0), ("2", 8, 0), (".", 11, -2), ("5 m", 8, 0)],
        "so T2.5 m",
    ),
    "the same, and lowered less": (
        [("so T", 11, 0), ("2", 8, 0), (".", 11, -1.5), ("5 m", 8, 0)],
        "so T2.5 m",
    ),
    "a number of full size after a letter": (
        [("so T2", 11, 0), (".", 11, -1.5), ("5 m", 8, 0)],
        "so T2.5 m",
    ),
    "a power that begins with a point, which is missed": (
        [("about 10", 11, 0), (".5", 7, 5), (" m", 11, 0)],
        "about 10.5 m",
    ),
    "a note after a dash of full size": (
        [("from 10", 11, 0), ("-", 11, 0), ("4", 7, 5), (" So", 11, 0)],
        "from 10-4 So",
    ),
    "a small hyphen that sits a little high": (
        [("from 10", 10, 0), ("-", 8.8, 1.25), ("4 m", 10, 0)],
        "from 10-4 m",
    ),
}


def drawn(
    folder: Path, pieces: list, sideways: bool = False, picture: tuple = (), turned: int = 0
) -> dict:
    """Draw text piece by piece, and a picture if its place is given. Return what is read."""
    (folder / "letters").write_bytes(LETTERS.buffer)
    (folder / "signs").write_bytes(SIGNS.buffer)
    with pymupdf.open() as document:
        page, along = document.new_page(), 72.0
        for text, size, raised, *gap in pieces:
            along += sum(gap)
            place = (300 - raised, 700 - along) if sideways else (along, 300 - raised)
            turn = 90 if sideways else 0
            name, font = ("signs", SIGNS) if text in "-\u2212" else ("letters", LETTERS)
            given = {"fontname": name, "fontfile": str(folder / name)}
            page.insert_text(place, text, fontsize=size, rotate=turn, **given)
            along += font.text_length(text, fontsize=size)
        if picture:
            grey = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, 9, 9))
            page.insert_image(picture, pixmap=grey, keep_proportion=False, overlay=False)
        page.set_rotation(turned)
        document.save(folder / "a.pdf")
    (taken,) = pages.take_out(folder / "a.pdf")["pages"]
    return taken


@pytest.mark.parametrize("sideways", [False, True])
@pytest.mark.parametrize("case", MARKED)
def test_what_is_marked(case: str, sideways: bool, tmp_path: Path) -> None:
    pieces, read = MARKED[case]
    taken = drawn(tmp_path, pieces, sideways)
    assert (taken["text"], taken["raised"]) == (read, True)


@pytest.mark.parametrize("sideways", [False, True])
@pytest.mark.parametrize("case", PLAIN)
def test_what_is_not(case: str, sideways: bool, tmp_path: Path) -> None:
    pieces, read = PLAIN[case]
    taken = drawn(tmp_path, pieces, sideways)
    assert (taken["text"], taken["raised"]) == (read, False)


@pytest.mark.parametrize("sign", "-+\u2010\u2011\u2212\u2013")
def test_every_sign_can_begin_a_power(sign: str) -> None:
    """Asked without a PDF, since no font that comes with PyMuPDF has all of them."""
    zero = Character("0", (0, 0), 0, 6, 0, 11)
    raised = [Character(sign, (0, 0), 6, 10, 5, 7), Character("6", (0, 0), 10, 14, 5, 7)]
    assert _begins_raised([zero, *raised], 1)


@pytest.mark.parametrize("sign", ["", "-"])
@pytest.mark.parametrize(
    ("gap", "rise", "marked"),
    [
        *((0, 0.15, True), (0, 0.08, False), (0, 0.9, True), (0, 1.0, False)),
        *((0.35, 0.4, True), (0.45, 0.4, False), (-0.35, 0.4, True), (-0.45, 0.4, False)),
    ],
)
def test_how_far_and_how_high(gap: float, rise: float, marked: bool, sign: str) -> None:
    """In parts of the size. PyMuPDF mostly puts a space or a new line in a gap, and not always."""
    line, after = [Character("7", (0, 0), 0, 10, 0, 10)], 10 + 10 * gap
    for text in f"{sign}4":
        line.append(Character(text, (0, 0), after, after + 4, 10 * rise, 6))
        after += 4
    assert _begins_raised(line, 1) is marked


@pytest.mark.parametrize(
    ("gap", "marked"), [(3.9, True), (4.1, False), (-3.9, True), (-4.1, False)]
)
def test_how_far_a_digit_may_be_from_its_sign(gap: float, marked: bool) -> None:
    line = [Character("7", (0, 0), 0, 10, 0, 10), Character("-", (0, 0), 10, 14, 4, 6)]
    assert _begins_raised([*line, Character("4", (0, 0), 14 + gap, 18 + gap, 4, 6)], 1) is marked


def test_digits_of_another_line_are_not_joined(tmp_path: Path) -> None:
    """Such as those at the ticks of an axis, which come one after another in the text."""
    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text((72, 300), "105", fontsize=11)
        after = 72 + pymupdf.get_text_length("105", fontsize=11)
        page.insert_text((after, 292), "7 of them", fontsize=7)  # 0.73 of the size higher
        document.save(tmp_path / "a.pdf")
    (taken,) = pages.take_out(tmp_path / "a.pdf")["pages"]
    assert (taken["raised"], taken["text"]) == (False, "105\n7 of them")


@pytest.mark.parametrize("turned", [0, 90, 180])
@pytest.mark.parametrize(
    ("picture", "marked"),
    [
        ((0, 0, 595, 842), False),
        ((60, 250, 200, 320), False),  # a clipping, on a page that is otherwise empty
        ((60, 400, 500, 800), True),
        ((250, 250, 500, 320), True),
        ((60, 60, 500, 250), True),  # above the line
        ((60, 250, 90, 320), True),  # behind the start of the line, and not behind the 4
    ],
)
def test_a_scan_is_left_as_it_is(picture, marked, turned, tmp_path: Path) -> None:
    """The heights of its letters are a machine's guess. Other text on the page is marked."""
    taken = drawn(tmp_path, POWER, picture=picture, turned=turned)
    assert (taken["raised"], "10^4" in taken["text"]) == (marked, marked)


def test_a_raised_digit_on_a_picture_whose_sign_is_beside_it(tmp_path: Path) -> None:
    pieces = [("about 10", 11, 0), ("-", 7, 5), ("4", 7, 5)]
    assert drawn(tmp_path, pieces)["raised"]
    edge = 72 + LETTERS.text_length("about 10", 11) + SIGNS.text_length("-", 7)
    assert not drawn(tmp_path, pieces, picture=(edge, 250, 500, 320))["raised"]


@pytest.mark.parametrize(
    ("page", "read"),
    [
        ("10<sup>\u22124.<i>5</i></sup> m", "10^-4.5 m"),
        ("10<sup><i>\u2212</i>4</sup> m", "10^-4 m"),
        ("10<br><sup>14</sup>C dates", "10\n14C dates"),
        ("10<sup>4</sup>, 10<sup>5</sup> m", "10^4, 10^5 m"),
        ("10<sup>n</sup> of 5<sup>2</sup> m", "10n of 5^2 m"),
        ('sites<sup><a href="#a">1</a>,<a href="#b">2</a></sup> So', "sites1,2 So"),
        ('2017.<sup><a href="#a">1</a>,<a href="#b">2</a></sup> So', "2017.^1,2 So"),
        (
            "10<sup>\u20136</sup>, 10<sup>\u20106</sup>, 10<sup>\u20116</sup>",
            "10^\u20136, 10^-6, 10^-6",
        ),
    ],
)
def test_one_raised_part_of_a_web_page_gets_one_mark(page: str, read: str, tmp_path: Path) -> None:
    (tmp_path / "a.html").write_text(f"<p>{page}</p><p>" + "More. " * 300)
    (taken,) = pages.take_out(tmp_path / "a.html")["pages"]
    assert (taken["text"].split("\n\nMore")[0], taken["raised"]) == (read, "^" in read)


def test_a_picture_behind_the_raised_digit_alone(tmp_path: Path) -> None:
    left = 72 + LETTERS.text_length("about 10", 11)
    behind = (left, 250, left + LETTERS.text_length("4", 7), 320)
    assert not drawn(tmp_path, POWER, picture=behind)["raised"]


def test_every_picture_on_the_page_counts(tmp_path: Path) -> None:
    drawn(tmp_path, POWER, picture=(300, 500, 400, 600))
    with pymupdf.open(tmp_path / "a.pdf") as document:
        grey = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, 9, 9))
        document[0].insert_image((60, 250, 200, 320), pixmap=grey, keep_proportion=False)
        document.save(tmp_path / "b.pdf")
    (taken,) = pages.take_out(tmp_path / "b.pdf")["pages"]
    assert (taken["raised"], "104" in taken["text"]) == (False, True)


def test_an_empty_line_does_not_end_the_search(tmp_path: Path) -> None:
    with pymupdf.open() as document:
        page = document.new_page()
        for height, text in ((288, "One line"), (300, " "), (312, "about 10")):
            page.insert_text((72, height), text, fontsize=11)
        after = 72 + pymupdf.get_text_length("about 10", fontsize=11)
        page.insert_text((after, 307), "4", fontsize=7)
        document.save(tmp_path / "a.pdf")
    (taken,) = pages.take_out(tmp_path / "a.pdf")["pages"]
    assert "about 10^4" in taken["text"]


def test_a_web_page(tmp_path: Path) -> None:
    file = tmp_path / "a.html"
    file.write_text(
        "<p>in 2017.<sup>70</sup> So <b>2021</b>,<sup>2</sup> or 10<sup>\u22124</sup>, and "
        "the end.<sup>3</sup> But 5 m<sup>2</sup> of 1<sup>st</sup> rank, 10<sup>+6</sup>, "
        "<b>1,</b>500, and <i>10</i>5." + " More." * 300
    )
    (taken,) = pages.take_out(file)["pages"]
    assert taken["text"].startswith(
        "in 2017.^70 So 2021,^2 or 10^-4, and the end.3 But 5 m2 of 1st rank, 10^+6, 1,500, "
        "and 105."
    )


NOTE, POWERS = "disbanded in 2017.^70 Rockwell et al. say", "about 10^-4.5 per litre of water"
NOTES = "found there in 2017.^1,2,3 Rockwell et al. say"
LIST, HALF = "at least 4,000,^1 corresponding to it", "some 1^1/2 metres deep and wide"
RATIO, THREE = "the ratio was 10^4/10^5 per unit", "levels of 10^3,10^4,10^5 in all pits"


@pytest.mark.parametrize(
    ("page", "quotation", "how"),
    [
        (NOTE, "disbanded in 2017.", "whole"),
        (NOTE, "disbanded in 2017", "whole"),
        (NOTE, "in 2017.^70 Rockwell et al.", "whole"),
        (NOTE, "Rockwell et al. say", "whole"),
        (NOTE, "70 Rockwell et al.", "cut"),
        (NOTE, "0 Rockwell et al.", "cut"),
        (NOTE, "disbanded in 2017.^", "cut"),
        (NOTE, "disbanded in 2017.^7", "cut"),
        (NOTE, "in 2017. Rockwell et al.", ""),
        (NOTE, "in 2017.70 Rockwell et al.", ""),
        (NOTES, "found there in 2017.^1", "cut"),
        (NOTES, "found there in 2017.^1,2", "cut"),
        (NOTES, "3 Rockwell et al.", "cut"),
        ("about 10^+6 of them", "about 10", "cut"),
        ("about 10^\u20136 of them", "about 10", "cut"),
        (LIST, "at least 4,000,", "whole"),
        (LIST, "corresponding to it", "whole"),
        (LIST, "1 corresponding to it", "cut"),
        (LIST, "at least 4,000,^", "cut"),
        (POWERS, "about 10^-4.5 per litre", "whole"),
        (POWERS, "about 10^-4", "cut"),
        (POWERS, "5 per litre of water", "cut"),
        (POWERS, "4.5 per litre of water", "cut"),
        (HALF, "some 1^1/2 metres deep", "whole"),
        (HALF, "some 1^1", "cut"),
        (HALF, "2 metres deep and wide", "cut"),
        ("some 1^1\u20442 metres deep", "2 metres deep", "cut"),
        ("about 10^-4\u00b75 per litre", "about 10^-4", "cut"),
        ("about 10^-4\u00b75 per litre", "5 per litre", "cut"),
        # Two powers in a row are two numbers, and each keeps its own base.
        (RATIO, "the ratio was 10^4/10", "cut"),
        (RATIO, "the ratio was 10^4/1", "cut"),
        (RATIO, "the ratio was 10^4", "whole"),
        (RATIO, "10^5 per unit", "whole"),
        (RATIO, "^5 per unit", "cut"),
        (THREE, "levels of 10^3,10", "cut"),
        (THREE, "levels of 10^3,10^4", "whole"),
        (THREE, "10^4,10^5 in all pits", "whole"),
        ("the value 10^4.10^5 is given", "the value 10^4.10", "cut"),
        ("a total of 10^4\u00b75\u00b710^4 pits", "a total of 10^4", "cut"),
        # Where the rule for plain numbers doesn't help.
        ("a sum of 5^10,5 metres", "a sum of 5^10", "cut"),
        ("found in 2017.^4,1 500 pits", "found in 2017.^4,1", "cut"),
        ("a sum of 10^-10.5\u20445 metres", "a sum of 10^-10.5", "cut"),
        ("a sum of \u00bd-10,5^4 metres", "a sum of \u00bd-10", "cut"),
        ("a ratio of 10^4/10.5^3 per unit", "a ratio of 10^4/10", "cut"),
        ("a ratio of 10^4/10,5^3 per unit", "a ratio of 10^4/10", "cut"),
        ("a ratio of 10^4/10,5^3 per unit", "10,5^3 per unit", "whole"),
        ("a ratio of 10^4/1 500 per unit", "a ratio of 10^4/1", "cut"),
        ("a ratio of 10^4/1 500 per unit", "500 per unit", "cut"),
        ("a ratio of 10^4/1'500 per unit", "a ratio of 10^4/1", "cut"),
        ("a ratio of 10^4/1 500 per unit", "a ratio of 10^4/1 500", "whole"),
        ("a ratio of 10^4/10.5^3 per unit", "10.5^3 per unit", "whole"),
        ("a ratio of 10^4/10\u2075 per unit", "a ratio of 10^4/10", "cut"),
        ("a ratio of 10^4/10\u2075 per unit", "10\u2075 per unit", "whole"),
    ],
)
def test_a_quotation_can_not_stop_inside_a_mark(page: str, quotation: str, how: str) -> None:
    """A mark after a full stop stands by itself, and would leave its digits free to be quoted."""
    assert stands_in(for_matching(quotation), for_matching(page)) == how
    # The same for a passage in quotation marks, in which a stop at the end is let go.
    assert is_quoted_from(for_matching(quotation), [for_matching(page)]) is (how == "whole")


def test_numbers_beside_each_other_keep_to_themselves() -> None:
    """
    However powers are joined, each can be quoted, and no part of one.

    Except where the rule for plain numbers sees one number across the joint, as in 10^-4.5/10^4.
    Powers that Unicode has characters for are left to that rule.
    """
    bases = ("10", "10.5", "10,5", "10\u00b75", "1,000", "1 000", "1'000", "2")
    powers = ("^4", "^-4", "^-4.5", "^4\u00b75", "\u2074", "\u207b\u2074")
    numbers = [base + power for base in bases for power in powers]
    for one, joint, two in itertools.product(
        numbers, ("/", ",", "\u00b7", "\u2044", ", ", " \u00d7 "), numbers
    ):
        if joint in (",", "\u00b7") and "\u00b7" in one + two:
            continue  # in 10^4·5,10^4 the dot and the comma can each be a decimal sign or not
        page = f"some {one}{joint}{two} per unit"
        at = len(f"some {one}{joint}")
        for stretch, edge in ((page[: 5 + len(one)], 5 + len(one)), (page[at:], at)):
            across = any(it.start() < edge < it.end() for it in _TOKEN.finditer(page))
            assert stands_in(stretch, page) == ("cut" if across else "whole"), (page, stretch)
        for start, number in ((5, one), (at, two)):
            if "^" not in number:
                continue
            for cut in range(start + 1, start + len(number)):
                assert not _is_whole(page, 0, cut), (page, page[:cut])
                assert not _is_whole(page, cut, len(page)), (page, page[cut:])


@pytest.mark.parametrize("piece", ["1,", "100 ", "1", "^1,", "10^4/", "1.1^", "1 000,5"])
def test_a_page_of_nothing_but_numbers_takes_no_longer(piece: str) -> None:
    """A source is somebody else's document, and could be made to keep the program busy."""
    page = piece * (40_000 // len(piece))  # long enough to tell, and to fail soon
    start = time.perf_counter()
    _is_whole(page, 0, len(page) // 2)
    assert time.perf_counter() - start < 2  # it takes a small part of one


def test_a_mark_only_ever_adds_a_refusal() -> None:
    """What the rule for plain words and numbers refuses is refused, whatever mark is beside it."""
    made = random.Random(1)
    pieces = "10|5|1 500|1'500|^|^-|/|,|.|\u00b7| |\u2075|-|a|%".split("|")
    refused = 0
    for _ in range(3000):
        page = for_matching("".join(made.choices(pieces, k=8)))
        inside = {n for it in _TOKEN.finditer(page) for n in range(it.start() + 1, it.end())}
        for cut in inside:
            assert not _is_whole(page, 0, cut), (page, page[:cut])
            assert not _is_whole(page, cut, len(page)), (page, page[cut:])
        refused += len(inside)
    assert refused > 10_000


def test_agents_and_readers_are_told_that_some_are_missed(
    project, folder, entry, asked, correction, reading
) -> None:
    """Also where nothing is marked, since that is where a raised digit went unseen."""
    assert not project.snapshot(KEY)["pages"][0]["raised"]
    steps = {"draft": entry, "review": asked, "correct": correction, "reread": reading}
    for step, answer in steps.items():
        assert "104 may be 10 with a raised 4" in brief(project, step, KEY)[0]
        hand_in(project, step, answer)
    assert "can lose the raising of a digit" in written(folder).read_text(encoding="utf-8")
