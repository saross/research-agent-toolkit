"""
Text in two canonical forms, one to read and quote from and one to compare, and the comparison.

A quotation is in a source when its words stand there, one after another, from
the start of a word to the end of one. Line breaks, spacing, typographic
quotation marks, ligatures, and hyphens that only mark the end of a line are
ignored. Nothing else is forgiven: "safe" isn't in "unsafe", nor "5 mg" in
"15 mg". Both forms stay the same when made twice.
"""

from __future__ import annotations

import re
import unicodedata
from bisect import bisect_left
from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path

# Ligatures, typographic quotes, and hyphen variants become plain characters.
# En and em dashes stay: they are punctuation that carries meaning.
_CHARACTERS = str.maketrans(
    {
        **{"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "ft", "ﬆ": "st"},
        **dict.fromkeys("‘’‚‛′´`", "'"),
        **dict.fromkeys("“”„‟″", '"'),
        **dict.fromkeys("‐‑‒−", "-"),
        # Soft hyphen, zero-width characters, and the byte-order mark.
        **dict.fromkeys("\u00ad\u200b\u200c\u200d\ufeff", None),
        "\f": "\n",
    }
)

#: Prefixes that often keep their hyphen in academic prose ("self-correction").
COMPOUND_PREFIXES = frozenset(
    "anti co counter cross e half inter intra macro meta micro mid multi non over post pre "
    "pseudo quasi re self semi sub super ultra under well".split()
)


def _read_joined_words() -> frozenset[str]:
    """Return the closed words that begin with one of those prefixes."""
    path = Path(__file__).with_name("affix-joined-words.txt")
    lines = path.read_text(encoding="utf-8").splitlines()
    return frozenset(line.strip() for line in lines if line.strip() and not line.startswith("#"))


JOINED_WORDS = _read_joined_words()

# The space around a break is bounded: a page of nothing but line ends would take minutes.
_GAP = r"-[^\S\n]{0,20}\n\s{0,40}"
_BROKEN_WORD = re.compile(rf"(\w+)(?:{_GAP})+(?=[a-z])")
_REST_OF_WORD = re.compile(rf"[a-z]+(?:{_GAP}[a-z]+){{0,8}}")
_BREAK = re.compile(_GAP)


def words_with_hyphens(text: str) -> frozenset[str]:
    """Return the words that a text writes with a hyphen in the middle of a line."""
    plain = _plain_characters(text).translate(_CHARACTERS).lower()
    return frozenset(re.findall(r"[^\W_]+-[a-z]+", plain))


def _join_broken_words(text: str, with_hyphens: frozenset[str] = frozenset()) -> str:
    """
    Join words that a line break split: "archaeo-" + "logy" is "archaeology".

    Only a lower-case letter after the break joins, so "well-" + "Known" is
    left alone. The hyphen stays after a number or a single letter
    ("10-fold", "p-value"); in a word that the document writes with one
    elsewhere; and after a compound prefix, unless the joined form is a known
    word: "self-correction", but "multiple". This is a guess where the page
    itself doesn't say, and "re-" + "sign" becomes "resign".
    """

    def join(match: re.Match[str]) -> str:
        start = match.group(1)
        rest = _REST_OF_WORD.match(match.string, match.end())
        end = _BREAK.sub("", rest.group(0)) if rest else ""
        keeps_hyphen = (
            start.isdigit()
            or len(start) == 1
            or f"{start}-{end}".lower() in with_hyphens
            or (start.lower() in COMPOUND_PREFIXES and (start + end).lower() not in JOINED_WORDS)
        )
        return f"{start}-" if keeps_hyphen else start

    return _BROKEN_WORD.sub(join, text)


#: What Unicode calls a variant of a plain character, but which a number can't do without: 10² is
#: not 102, and 1½ is not 11/2.
_NOT_PLAIN = ("<super>", "<sub>", "<fraction>", "<circle>")


def _plain_characters(text: str) -> str:
    """Return the text with variants of a character made plain, except where that changes sense."""
    kept = {c for c in set(text) if unicodedata.decomposition(c).startswith(_NOT_PLAIN)}
    if not kept:
        return unicodedata.normalize("NFKC", text)
    pieces = re.split(f"([{re.escape(''.join(sorted(kept)))}])", text)
    return "".join(p if p in kept else unicodedata.normalize("NFKC", p) for p in pieces)


#: LaTeX often prints an accent as a mark of its own before the letter: "Wald\u00b4en". An acute
#: accent is also used for an apostrophe ("it\u00b4s"), so it joins only the letters that hardly
#: ever follow one.
_ACCENT = re.compile(
    "\u00b4([aeiouy\u0131cnzAEIOUYCNZ])|([\u00a8\u02c6\u02dc\u02c7\u02da\u00b8])([A-Za-z\u0131])"
)
_COMBINING = {
    "\u00a8": "\u0308",
    "\u02c6": "\u0302",
    "\u02dc": "\u0303",
    "\u02c7": "\u030c",
    "\u02da": "\u030a",
    "\u00b8": "\u0327",
}


def _with_accents(text: str) -> str:
    """Return the text with marks of accents put onto the letters that follow them."""

    def join(match: re.Match[str]) -> str:
        letter = (match.group(1) or match.group(3)).replace("\u0131", "i")
        mark = _COMBINING.get(match.group(2) or "", "\u0301")
        one = unicodedata.normalize("NFC", letter + mark)
        return one if len(one) == 1 else match.group(0)

    return _ACCENT.sub(join, text)


def _canonical(text: str, with_hyphens: frozenset[str] = frozenset()) -> str:
    """Apply what the two forms share."""
    # Before as well as after: "´" and "″" would come out of the middle step as something else.
    text = _plain_characters(_with_accents(text).translate(_CHARACTERS))
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return _join_broken_words(text.translate(_CHARACTERS), with_hyphens)


def for_reading(text: str, with_hyphens: frozenset[str] = frozenset()) -> str:
    """
    Return the text that quotations are taken from, with its lines and paragraphs.

    Args:
        text: a page.
        with_hyphens: what `words_with_hyphens` found in the whole document.
    """
    text = re.sub(r"[ \t]+", " ", _canonical(text, with_hyphens))
    text = re.sub(r" *\n *", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def for_matching(text: str) -> str:
    """Return the form in which a quotation and a page are compared: all on one line."""
    return re.sub(r"\s+", " ", _canonical(text)).strip()


_LETTER = r"[^\W\d_]"
_RAISED = "\u2070\u00b9\u00b2\u00b3\u2074-\u2079\u207a\u207b"
#: A number with all that belongs to it, or a word with its hyphens. A quotation can't start or stop
#: inside one of them.
_TOKEN = re.compile(
    rf"""
    # A sign, but not a dash after a word.
    (?: (?<![\w)\]]) [-\u2013<>\u2264\u2265\u00b1~\u2248] )?
    # .8
    (?: (?<![\w.]) \. )?
    # 1 500, 1'500, or 1500
    (?: \d{{1,3}} (?:[ '\u2019]\d{{3}})+ (?!\d) | \d+ )
    # 1.5, 1,500, 3-5, 10:30
    (?: [.,\u00b7/:'\u2013\u00d7-] \d+ )*
    # 1e-5
    (?: [eE][-+\u2013]?\d+ )?
    # 10^9
    (?: \^ [-+\u2013]? \d+ | [{_RAISED}]+ )?
    # 10 %, 5mg, 3D
    (?: \s? [%\u2030\u00b0] | [a-z\u00b5\u03bc]\w* | [A-Z](?![a-z])\w* )?
    |
    {_LETTER}+
    # CO2, but not a note's mark: sites3
    (?: (?<=[A-Z]) \d+\w* )?
    # well-known, can't, GPT-4
    (?: ['-] [^\W_]+ )*
    """,
    re.VERBOSE,
)
# How often a part can come again is bounded, so that a page of mere numbers takes no longer.
_NUMBER = r"(?: \d{1,3} (?:[ '\u2019]\d{3}){1,5} (?!\d) | \d+ )"
_BASE = rf"{_NUMBER} (?:[.,\u00b7]\d+){{0,5}}"
_POWER = rf"[\^{_RAISED}]"
#: A mark for raised digits, with the number before it and all that it holds: 10^9, 10^-4.5, 1^1/2,
#: or the notes in 2013^1,2. In 10^4/10.5^3 the second number is the base of its own power, and no
#: part of the first. This comes on top of the rule for words and numbers, and can only refuse more:
#: a quotation can't start or stop inside either.
_MARK = re.compile(
    rf"""
    (?: (?<!\d) {_BASE} )? \^ [-+\u2013]? \d+
    (?: (?: [.] (?! \d+ {_POWER} )
          | \u00b7 (?! {_NUMBER} (?:[.,]\d+){{0,5}} {_POWER} )  # a decimal point, or times
          | [,/\u2044] (?! {_BASE} {_POWER} )
        ) {_NUMBER}
    )*
    """,
    re.VERBOSE,
)


@lru_cache(maxsize=1024)
def _spans(pattern: re.Pattern[str], page: str) -> tuple[list[int], list[int]]:
    """Return where the matches of a pattern on a page start, and where they end."""
    spans = [match.span() for match in pattern.finditer(page)]
    return [start for start, _ in spans], [end for _, end in spans]


def _is_inside(pattern: re.Pattern[str], page: str, place: int) -> int:
    """Return where the match starts that a place on a page lies inside of, or -1 at an edge."""
    starts, ends = _spans(pattern, page)
    number = bisect_left(starts, place) - 1  # the last one that starts before the place
    return starts[number] if number >= 0 and place < ends[number] else -1


def _is_whole(page: str, start: int, end: int) -> bool:
    """Whether a stretch of a page starts and ends where a word or a number does."""
    if any(_is_inside(_MARK, page, place) >= 0 for place in (start, end)):
        return False
    if _is_inside(_TOKEN, page, end) >= 0:
        return False
    outer = _is_inside(_TOKEN, page, start)
    if outer < 0 or re.match(r"[^\W\d_]'", page[start - 2 : start]):
        return True  # "l'homme" can be quoted from "homme" on
    # The letter of a note stands right before the first word: "aThe numbers". Notes hardly ever go
    # beyond d, and "iPhone" is one word.
    return start - outer == 1 and bool(re.match(r"[a-d][A-Z][a-z]", page[outer : outer + 3]))


def _places(quotation: str, page: str, start: int = 0) -> Iterator[tuple[int, bool]]:
    """Give each place of a quotation on a page, and whether it stands there whole."""
    place = page.find(quotation, start) if quotation else -1
    while place >= 0:
        yield place, _is_whole(page, place, place + len(quotation))
        place = page.find(quotation, place + 1)


def stands_in(quotation: str, page: str) -> str:
    """
    Look for a quotation on a page. Both are in the form for matching.

    Returns:
        `whole` when it is there, `cut` when it is only there as part of a
        longer word or number, and an empty string when it isn't there.
    """
    found = ""
    for _, whole in _places(quotation, page):
        if whole:
            return "whole"
        found = "cut"
    return found


#: A passage of this many words between quotation marks claims to be somebody's words. Fewer are
#: often a term, or a word held at arm's length.
QUOTED_WORDS = 3
FARTHEST = 1500  # characters that "…" can stand for
#: Marks that open and close, which can be told apart. They are looked for first.
_PAIRS = (
    re.compile(r"[\u201c\u201e\u201f]([^\u201c\u201d\u201e]+)[\u201d\u201c]"),
    re.compile(r"\u00ab([^\u00ab\u00bb]+)\u00bb"),
    re.compile(r"\u00bb([^\u00ab\u00bb]+)\u00ab"),
    re.compile(r"\u2039([^\u2039\u203a]+)\u203a"),
)
_DOUBLE = re.compile(r'"([^"]+)"')
_OPENS = re.compile(r"(?<!\w)'(?=[^\s'])(?!s\b)")
_CLOSES = re.compile(r"(?<=[^\s'])'(?!\w)")
_LEFT_OUT = re.compile(r"\.\.\.|\[[^\]]*\]")
_OTHER_LETTER = re.compile(r"\[(\w)\](?=\w)")  # "[f]or", where the source has "For"


def _without_inches(text: str) -> str:
    """Return a text without the marks that stand for inches: 5" outside a quotation."""
    kept, inside = [], False
    for number, piece in enumerate(text.split('"')):
        if number:
            if not inside and kept[-1][-1:].isdigit() and not piece[:1].isalnum():
                kept.append(" " + piece)
                continue
            inside = not inside
            kept.append('"')
        kept.append(piece)
    return "".join(kept)


def quoted_passages(prose: str) -> list[tuple[str, ...]]:
    """
    Return the passages that a text gives as quotations, in the form for matching.

    Each comes as the ways in which it can be read: more than one only for
    single marks, where "the farmers' pits" may hold the end or not.
    """
    found: list[tuple[str, ...]] = []

    def take(match: re.Match[str]) -> str:
        found.append((for_matching(match.group(1)),))
        return " "

    prose = prose.replace("\u2033", " ")
    for marks in _PAIRS:
        prose = marks.sub(take, prose)
    text = for_matching(prose)
    text = _DOUBLE.sub(take, _without_inches(text))
    place = 0
    while opening := _OPENS.search(text, place):
        start, readings = opening.end(), []
        for closing in _CLOSES.finditer(text, start):
            readings.append(text[start : closing.start()])
            place = closing.end()
            # "farmers' pits": the mark may belong to the word, and the quotation go on. It
            # doesn't when the next mark opens another one.
            behind = text[closing.start() - 1 :]
            if not re.match(r"s' [a-z]", behind) or re.match(r"s'[^']*(?<!\w)'\S", behind):
                break
        if not readings:
            break
        found.append(tuple(readings))
    return [readings for readings in found if any(len(r.split()) >= QUOTED_WORDS for r in readings)]


def is_quoted_from(passage: str, texts: list[str]) -> bool:
    """
    Whether a quoted passage stands in one of some texts, in the form for matching.

    Words left out ("…") and put in ("[the pits]") are allowed for: the pieces
    around them must stand there in their order, and not far apart. So are a
    capital changed to fit the sentence, and a full stop or comma that belongs
    to it.
    """

    def plain(text: str) -> str:
        return text.casefold().replace('"', "'")

    passage = _OTHER_LETTER.sub(r"\1", passage)
    pieces = [plain(piece).strip(" ,.;:!?") for piece in _LEFT_OUT.split(passage)]
    pieces = [piece for piece in pieces if piece]

    def follow(text: str, start: int, left: list[str]) -> bool:
        """Whether the pieces that are left stand behind a place in a text."""
        if not left:
            return True
        for place, whole in _places(left[0], text, start):
            if place - start > FARTHEST:
                return False
            if whole and follow(text, place + len(left[0]), left[1:]):
                return True
        return False

    return bool(pieces) and any(
        whole and follow(text, place + len(pieces[0]), pieces[1:])
        for text in map(plain, texts)
        for place, whole in _places(pieces[0], text)
    )


def section_heading(line: str) -> bool:
    """
    Whether a line looks like a section heading, judging by its text alone.

    Finds numbered headings ("2.1 Methods") and headings in capitals. It misses
    many others, so a section is a hint, and the page is the locator.
    """
    line = line.strip()
    if not line or len(line) >= 100 or not re.search(r"[A-Za-z]{3,}", line):
        return False
    solid = re.sub(r"\s", "", line)
    if sum(map(str.isalpha, solid)) / len(solid) < 0.5:
        return False  # an ISSN or price line, not a heading
    return line.isupper() or bool(re.match(r"(\d+\.|\d+(\.\d+)+\.?)\s+[A-Z]", line))
