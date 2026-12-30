"""
An entry's statements, one by one, each with a number.

A verdict on a whole part let much through: in a test of 164 entries, half of
the errors found later stood in parts that the reviewer had called supported. A
summary has some fifteen sentences, and one verdict. So the reviewer, and the
agent that reads after the correction, give an outcome for every sentence, and
the program sees to it that none is left out.

Only an agent's own prose is numbered. The quotations are looked up by the
program, and the cluster and the stance come under the verdict on their part.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

#: The parts that are one text, and the fields of the others, that hold an agent's own prose.
PROSE_PARTS = ("summary", "positioning", "warning", "caution")
PROSE_FIELDS = ("paraphrase", "relevance", "note")

#: Words with a full stop that end no sentence.
_SHORT = re.compile(
    r"(?:\b(?:e\.g|i\.e|cf|vs|etc|al|Fig|Figs|Tab|Eq|Sec|No|Nos|Dr|Prof|St|approx|ca|pp|p|vol|ed|eds)"
    r"|\b[A-Z])\.$"
)
#: The last group is the first letter or digit of what follows.
_BREAK = re.compile(r"(?<=[.!?])([\"'\u201d\u2019)\]*_]*)\s+(?=[\"'\u201c\u2018(\[*_]*([^\W_]))")
#: Between two paragraphs, or before an item of a list.
_PARAGRAPH = re.compile(r"\n\s*\n|\n(?=\s*(?:[-*+]|\d+[.)])\s)")


@dataclass(frozen=True)
class Statement:
    """One sentence of an entry, with where it stands."""

    number: int  # from 1
    part: str
    field: str  # "" in a part that is one text
    text: str


def sentences(text: str) -> list[str]:
    """
    Split a text into sentences, in any script that puts a stop and a space between them.

    One split too many does no harm, since a number only says where to look. One too few does: two
    sentences would share an outcome.
    """
    found = []
    for paragraph in _PARAGRAPH.split(text.strip()):
        paragraph, start = " ".join(paragraph.split()), 0
        for gap in _BREAK.finditer(paragraph):
            if gap.group(2).islower() or _SHORT.search(paragraph[start : gap.start()]):
                continue
            found.append(paragraph[start : gap.end()].strip())
            start = gap.end()
        found.append(paragraph[start:].strip())
    return [sentence for sentence in found if sentence]


def statements(parts: dict[str, Any]) -> list[Statement]:
    """Return the statements of these parts of an entry, in reading order."""
    found: list[Statement] = []
    for part, held in parts.items():
        if isinstance(held, dict):
            texts = [(field, held[field]) for field in PROSE_FIELDS if held.get(field)]
        else:
            texts = [("", held)] if part in PROSE_PARTS else []
        for field, text in texts:
            for sentence in sentences(text):
                found.append(Statement(len(found) + 1, part, field, sentence))
    return found


def numbered(parts: dict[str, Any]) -> dict[str, list[str]]:
    """Return each part as an agent gets to see it, in lines, with its statements numbered."""
    known: dict[tuple[str, str], list[str]] = {}
    for one in statements(parts):
        known.setdefault((one.part, one.field), []).append(f"[{one.number}] {one.text}")
    shown = {}
    for part, held in parts.items():
        if not isinstance(held, dict):
            shown[part] = known.get((part, "")) or [" ".join(str(held).split())]
            continue
        lines: list[str] = []
        for field, value in held.items():
            if own := known.get((part, field)):
                lines += [f"{field}:", *(f"  {line}" for line in own)]
            else:
                lines.append(f"{field}: {' '.join(str(value).split())}")
        shown[part] = lines
    return shown


def ranges(numbers: Iterable[int]) -> str:
    """Return numbers in order as ranges, such as `3, 7 to 9`."""
    runs: list[list[int]] = []
    for number in sorted(numbers):
        if runs and number == runs[-1][-1] + 1:
            runs[-1].append(number)
        else:
            runs.append([number])
    return ", ".join(f"{run[0]} to {run[-1]}" if len(run) > 1 else f"{run[0]}" for run in runs)
