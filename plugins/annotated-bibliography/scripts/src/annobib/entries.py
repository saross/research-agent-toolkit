"""
The agents' answers: what they must hold, and whether they hold it.

A **draft** is one source's entry. A **review** is the second agent's verdict on
each part of it. A **correction** is the third agent's answer: the fields it
changes, and the changes that it declines. A **second reading** is a fourth
agent's verdict on the parts that the correction touched or declined.

No agent writes the final entry. The program makes it, by putting the
corrected fields into the draft, so nothing else can change on the way.

Every part of an entry has a name, such as `key_point_2` or `summary`, and
exactly one verdict is wanted on each. In earlier use reviews gave numbers,
some counted from 0 and some from 1, and more than half gave no verdict on the
summary, and nobody noticed. Since 0.2.0 an outcome is wanted for every sentence
as well (`statements.py`), and it has to agree with the verdict on its part.

The checks return every problem at once, in words that can go back to the agent.
"""

from __future__ import annotations

import copy
import re
from typing import Any

from .matching import QUOTED_WORDS, for_matching, is_quoted_from, quoted_passages, stands_in
from .sources import surname
from .statements import Statement, ranges, statements

STANCES = ("supports", "complicates", "extends", "background")
VERDICTS = ("SUPPORTED", "OVERREACH", "UNSUPPORTED", "NOT CHECKABLE")
#: What a reader says of one sentence.
OUTCOMES = STANDS, FAULT, OWN = ("stands", "fault", "own")
#: The name under which the last reader judges the reviewer's caution.
CAUTION = "caution"
FEWEST_POINTS, MOST_POINTS = 3, 7
SUMMARY_WORDS = (300, 500)  # a target, not a limit

#: Field -> (type, whether it must be there, what it is for).
Fields = dict[str, tuple[type, bool, str]]
QUOTED: Fields = {
    "quote": (str, True, "copied from the source, letter for letter, whole words only"),
    "page_index": (int, True, "the page_index that the quotation stands on"),
    "section": (str, False, "the heading it stands under, to help a reader find it"),
}
POINT: Fields = {
    **QUOTED,
    "paraphrase": (str, True, "what the quotation says, in your words, and no more"),
    "relevance": (str, True, "what it does for the paper, and where in it"),
    "stance": (
        str,
        True,
        "supports, complicates, extends, or background, if it has no direct bearing",
    ),
}
FURTHER: Fields = {**QUOTED, "paraphrase": POINT["paraphrase"]}
HOOK: Fields = {**QUOTED, "note": (str, True, "why it would open a passage well")}
#: Parts that are one text each. The warning is there only when an agent has something to warn of.
TEXTS: Fields = {
    "summary": (str, True, "300 to 500 words on the whole source"),
    "positioning": (str, True, "2 or 3 sentences: where the source stands towards the paper"),
    "cluster": (str, True, "one of the paper's clusters, word for word"),
    "warning": (str, False, "what a reader should know about the text you had"),
}
ENTRY: Fields = {
    **TEXTS,
    "key_points": (list, True, "3 to 7, the most important to the paper first"),
    "further_points": (list, False, "sound points that didn't fit"),
    "framing_hook": (dict, False, "one quotation that would open a passage well"),
}
VERDICT: Fields = {
    "part": (str, True, "the part's name, as the brief lists it"),
    "verdict": (str, True, "one of " + ", ".join(VERDICTS)),
    "note": (str, False, "what the source says, and on which page_index"),
}
REVIEWED: Fields = {
    **VERDICT,
    "fields": (list, False, "for a point or the framing hook: which of its fields must change"),
    "change": (str, False, "exactly what to replace, and with what"),
}
SENTENCE: Fields = {
    "number": (int, True, "the sentence's number in the brief"),
    "outcome": (
        str,
        True,
        "stands: the source bears it out; fault: it doesn't, or not as much; own: it says nothing "
        "of the source",
    ),
    "page_index": (int, False, "for a sentence that stands: the page that bears it out"),
}
_PARTS = (list, True, "one verdict on every part that the brief lists")
#: Reviews and readings from before 0.2.0 have none, and hold without them.
_SENTENCES = (list, False, "one outcome for every numbered sentence in the brief")
READING: Fields = {"parts": _PARTS, "sentences": _SENTENCES}
REVIEW: Fields = {
    **READING,
    "caution": (
        str,
        False,
        "what a reader should know about the source as a whole and that belongs to no one part; "
        "leave it out if there is nothing",
    ),
}
CHANGE: Fields = {
    "part": (str, True, "the part's name"),
    "field": (str, False, "for a point or the framing hook: which of its fields"),
    "value": (str, True, "the whole new text of it"),
}
DECLINED: Fields = {
    "part": (str, True, "the part's name"),
    "reason": (str, True, "what the source says, and on which page_index"),
}


def _shape(value: Any, fields: Fields, where: str) -> list[str]:
    """Return what is wrong with an object's fields: missing, empty, unknown, or of a wrong type."""
    if not isinstance(value, dict):
        return [f"{where} is not an object"]
    problems = [
        f"{where} has a field '{name}' that isn't known" for name in value if name not in fields
    ]
    for name, (kind, needed, _) in fields.items():
        given = value.get(name)
        if given is None:
            if needed:
                problems.append(f"{where} has no '{name}'")
        elif not isinstance(given, kind) or isinstance(given, bool):
            problems.append(
                f"{where}: '{name}' is not {'a number' if kind is int else 'the right type'}"
            )
        elif kind is str and needed and not given.strip():
            problems.append(f"{where}: '{name}' is empty")
    return problems


def _objects(value: Any, fields: Fields, where: str) -> tuple[list[dict], list[str]]:
    """Return the sound objects of a list, and what is wrong with the others."""
    if not isinstance(value, list):
        return [], [f"'{where}' is not a list"]
    sound, problems = [], []
    for number, item in enumerate(value, start=1):
        faults = _shape(item, fields, f"{where} {number}")
        problems += faults
        if not faults:
            sound.append(item)
    return sound, problems


def parts_of(entry: dict) -> dict[str, Any]:
    """Return an entry's parts by name, in reading order. Every one needs a verdict."""
    parts: dict[str, Any] = {name: entry[name] for name in TEXTS if entry.get(name)}
    for kind, field in (("key_point", "key_points"), ("further_point", "further_points")):
        for number, point in enumerate(entry.get(field) or [], start=1):
            parts[f"{kind}_{number}"] = point
    if entry.get("framing_hook"):
        parts["framing_hook"] = entry["framing_hook"]
    return parts


def fields_of(part: str) -> Fields:
    """Return the fields that a part has, by its name. A part that is one text has none."""
    if part.startswith("key_point"):
        return POINT
    if part.startswith("further_point"):
        return FURTHER
    return HOOK if part == "framing_hook" else {}


def quotations(entry: dict) -> dict[str, dict]:
    """Return the parts that rest on a quotation, by name."""
    return {name: part for name, part in parts_of(entry).items() if isinstance(part, dict)}


class Source:
    """What an entry may quote: the source's pages, and the paper's own words."""

    def __init__(self, pages: list[dict], own_words: str = "") -> None:
        """
        Take the pages, and the words that need no source: the paper's
        description, its clusters, and the source's own title.
        """
        self.pages = {page["page_index"]: for_matching(page["text"]) for page in pages}
        # A passage may run over a page break, so the whole text is looked through as well.
        whole = " ".join(self.pages.values())
        self.texts = [whole, for_matching(own_words)]

    def also(self, words: str) -> None:
        """Let an entry quote more: what its agents were told at the time."""
        if words and (words := for_matching(words)) not in self.texts:
            self.texts.append(words)

    def quotation_problem(self, name: str, part: dict) -> list[str]:
        """Return a problem if a part's quotation isn't in the source, or not on its page."""
        wanted = for_matching(part["quote"])
        found = {index: stands_in(wanted, text) for index, text in self.pages.items()}
        whole = [index for index, how in found.items() if how == "whole"]
        start = " ".join(part["quote"].split())[:70]
        if not whole:
            if "cut" in found.values():
                return [
                    f"{name}: the quotation starts or stops inside a longer word or number: "
                    f"“{start}”. Copy whole words, with any sign or unit that belongs to a number"
                ]
            return [
                f"{name}: the quotation is NOT IN THE SOURCE: “{start}”. Copy it from the pages "
                "again"
            ]
        if part["page_index"] not in whole:
            where = ", ".join(map(str, whole))
            return [f"{name}: the quotation is on page_index {where}, not {part['page_index']}"]
        return []

    def passage_problems(self, name: str, prose: str, also: str = "") -> list[str]:
        """
        Return a problem for each passage in quotation marks that nobody wrote.

        Args:
            name: what the text is, for the message.
            prose: an agent's own text.
            also: more that it may quote, such as the draft that a review is about.
        """
        texts = [*self.texts, for_matching(also)] if also else self.texts
        return [
            f"{name}: “{readings[-1]}” stands in quotation marks, but not in the source. Quote it "
            "as the source has it, or say it without the marks"
            for readings in quoted_passages(prose)
            if not any(
                is_quoted_from(passage, texts)
                for passage in readings
                if len(passage.split()) >= QUOTED_WORDS
            )
        ]


def check_entry(entry: Any, clusters: tuple[str, ...], source: Source) -> list[str]:
    """
    Check an entry: its shape, and everything in it that is quoted.

    Returns:
        A line for each problem. None means that the entry can be used.
    """
    problems = _shape(entry, ENTRY, "the entry")
    if not isinstance(entry, dict):
        return problems
    if isinstance(entry.get("cluster"), str) and entry["cluster"] not in clusters:
        problems.append(f"the cluster '{entry['cluster']}' is not one of the paper's")
    points = entry.get("key_points")
    if isinstance(points, list) and not FEWEST_POINTS <= len(points) <= MOST_POINTS:
        problems.append(f"there are {len(points)} key points, not {FEWEST_POINTS} to {MOST_POINTS}")
    if any(
        not isinstance(entry.get(f), (list, type(None))) for f in ("key_points", "further_points")
    ):
        return problems
    for name, part in parts_of(entry).items():
        fields = fields_of(name)
        if not fields:
            if isinstance(part, str):
                problems += source.passage_problems(name, part)
            continue
        faults = _shape(part, fields, name)
        if not faults and "stance" in fields and part["stance"] not in STANCES:
            faults.append(f"{name}: the stance is not {', '.join(STANCES)}")
        if not faults:
            faults = source.quotation_problem(name, part)
            for field in ("section", "paraphrase", "relevance", "note"):
                if field in fields and part.get(field):
                    faults += source.passage_problems(f"{name}, {field}", part[field])
        problems += faults
    return problems


def advice(entry: dict) -> list[str]:
    """Return remarks that never fail an entry: a summary far from its target length."""
    words = len(entry["summary"].split())
    if SUMMARY_WORDS[0] <= words <= SUMMARY_WORDS[1]:
        return []
    return [
        f"the summary has {words} words; the target is {SUMMARY_WORDS[0]} to {SUMMARY_WORDS[1]}"
    ]


# ---------------------------------------------------------------------------
# Verdicts
# ---------------------------------------------------------------------------


def _check_verdicts(
    items: Any, fields: Fields, wanted: list[str], source: Source, entry: dict
) -> tuple[list[dict], list[str]]:
    """Check a list of verdicts: exactly one on every part wanted, with a note where it matters."""
    sound, problems = _objects(items, fields, "verdict")
    quotable = "\n".join(map(str, _texts_in(entry)))
    seen: list[str] = []
    for item in sound:
        name, verdict = item["part"], item["verdict"]
        if name not in wanted:
            problems.append(f"'{name}' is not a part that needs a verdict")
        elif name in seen:
            problems.append(f"{name} has more than one verdict")
        seen.append(name)
        if verdict not in VERDICTS:
            problems.append(f"{name}: '{verdict}' is not one of {', '.join(VERDICTS)}")
        elif verdict != "SUPPORTED" and not (item.get("note") or "").strip():
            problems.append(f"{name}: {verdict} needs a note")
        problems += source.passage_problems(f"{name}, note", item.get("note") or "", quotable)
    problems += [f"{name} has no verdict" for name in wanted if name not in seen]
    return sound, problems


def _texts_in(value: Any) -> list[Any]:
    """Return every text and number in an entry, however deep it stands."""
    if isinstance(value, dict):
        return [text for item in value.values() for text in _texts_in(item)]
    if isinstance(value, list):
        return [text for item in value for text in _texts_in(item)]
    return [value]


def in_review(answer: Any) -> tuple[Any, str]:
    """
    Return a review's verdicts, and its caution about the source as a whole, or "".

    Before 0.2.0 a review without a caution was the list of its verdicts alone, and so was every
    second reading.
    """
    if isinstance(answer, dict):
        return answer.get("parts"), answer.get("caution") or ""
    return answer, ""


def goes_by_sentence(answer: Any) -> bool:
    """Say whether a review or reading is of 0.2.0 or later, with an outcome for every sentence."""
    return isinstance(answer, dict) and "sentences" in answer


def _check_kept_sentences(answer: Any, source: Source) -> list[str]:
    """
    Check the outcomes of an answer that was taken in before: that they are whole in themselves.

    They aren't held against the text again. A later version can split it otherwise, and an answer
    that was complete must not come undone by that.
    """
    if not goes_by_sentence(answer):
        return []
    sound, problems = _objects(answer["sentences"], SENTENCE, "sentence")
    if sorted(item["number"] for item in sound) != list(range(1, len(sound) + 1)):
        problems.append("its outcomes have gaps, or numbers that come twice")
    if any(item["outcome"] not in OUTCOMES for item in sound):
        problems.append(f"an outcome is not one of {', '.join(OUTCOMES)}")
    if any(
        item["outcome"] == STANDS and item.get("page_index") not in source.pages for item in sound
    ):
        problems.append("a sentence stands without a page that is there")
    return problems


def count_kept(answer: Any, noted: Any, judged: dict[str, Any]) -> list[str]:
    """
    Check that a kept answer has as many outcomes as when it was taken in.

    Args:
        answer: a review, or a second reading.
        noted: how many there were then, or None if nobody noted it.
        judged: the parts that it was about, which are counted if nobody did.
    """
    if not goes_by_sentence(answer):
        return []
    expected = len(statements(judged)) if noted is None else noted
    if len(answer["sentences"]) == expected:
        return []
    return [f"it has {len(answer['sentences'])} outcomes, and had {expected} when it came in"]


def outcomes_of(answer: Any) -> dict[str, int]:
    """Return how many sentences got each outcome. Empty for an answer from before 0.2.0."""
    if not goes_by_sentence(answer):
        return {}
    given = [item["outcome"] for item in answer["sentences"]]
    return {outcome: given.count(outcome) for outcome in OUTCOMES}


def pages_stood_on(answer: Any) -> set[int]:
    """Return the pages that an answer names for the sentences that stand, as far as it does."""
    given = answer.get("sentences") if isinstance(answer, dict) else None
    pages = [
        item.get("page_index")
        for item in (given if isinstance(given, list) else [])
        if isinstance(item, dict) and item.get("outcome") == STANDS
    ]
    return {page for page in pages if type(page) is int}


def _check_sentences(
    answer: Any, verdicts: list[dict], wanted: list[Statement], source: Source
) -> list[str]:
    """
    Check the outcomes: exactly one for every sentence, and no fault that its verdict passes over.

    Only the verdicts are acted on, so such a fault would be lost. The other way round nothing is
    lost: a part can mislead as a whole, by what it leaves out, while each of its sentences stands.
    """
    if not goes_by_sentence(answer):
        return ["there are no 'sentences': give an outcome for every numbered sentence"]
    sound, problems = _objects(answer["sentences"], SENTENCE, "sentence")
    if problems:
        return problems
    numbers = [item["number"] for item in sound]
    known = {one.number: one for one in wanted}
    if left := set(known) - set(numbers):
        problems.append(f"no outcome for these sentences: {ranges(left)}")
    if twice := {number for number in numbers if numbers.count(number) > 1}:
        problems.append(f"more than one outcome for these sentences: {ranges(twice)}")
    if other := set(numbers) - set(known):
        problems.append(f"there are no sentences with these numbers: {ranges(other)}")
    if wrong := sorted({item["outcome"] for item in sound} - set(OUTCOMES)):
        problems.append(f"an outcome is one of {', '.join(OUTCOMES)}, and not {', '.join(wrong)}")
    if lost := {
        item["number"]
        for item in sound
        if item["outcome"] == STANDS and item.get("page_index") not in source.pages
    }:
        problems.append(
            f"these stand, but without the page_index of a page that bears them out: {ranges(lost)}"
        )
    if empty := {
        item["number"]
        for item in sound
        if item["outcome"] == OWN
        and item["number"] in known
        and known[item["number"]].field == "paraphrase"
    }:
        problems.append(
            f"these are 'own', but a paraphrase says something of the source: {ranges(empty)}"
        )
    faults = [
        known[item["number"]]
        for item in sound
        if item["outcome"] == FAULT and item["number"] in known
    ]
    for verdict in verdicts:
        name, said = verdict["part"], verdict["verdict"]
        fields = set(map(str, verdict.get("fields") or []))
        own = [one for one in faults if one.part == name]
        listed = ranges(one.number for one in own)
        if own and said == "SUPPORTED":
            problems.append(f"{name} is SUPPORTED, but a fault was found in it: sentence {listed}")
        elif (verdict.get("change") or "").strip():
            if missed := sorted({one.field for one in own if one.field} - fields):
                problems.append(
                    f"{name}: a fault was found in its {' and '.join(missed)}, so 'fields' has to "
                    "name it"
                )
    return problems


def check_review(answer: Any, entry: dict, source: Source, new: bool = False) -> list[str]:
    """
    Check a review: exactly one verdict on every part of the entry, each backed up.

    OVERREACH and UNSUPPORTED need a change, which names the fields that it is
    about. Otherwise the correction would be left to chance, and a change to
    one field could bring in a new claim in another.

    A caution is only looked through for passages in quotation marks. It stands for no verdict.

    `new` is for a review that comes in now. Only then are its outcomes held against the text.
    """
    if isinstance(answer, dict) and (problems := _shape(answer, REVIEW, "the review")):
        return problems
    parts, caution = in_review(answer)
    sound, problems = _check_verdicts(parts, REVIEWED, list(parts_of(entry)), source, entry)
    problems += source.passage_problems("caution", caution, "\n".join(map(str, _texts_in(entry))))
    for item in sound:
        name, verdict = item["part"], item["verdict"]
        asked = bool((item.get("change") or "").strip())
        named, known = item.get("fields") or [], fields_of(name)
        if verdict in ("OVERREACH", "UNSUPPORTED") and not asked:
            problems.append(f"{name}: {verdict} needs a change")
        if verdict == "SUPPORTED" and (asked or named):
            problems.append(f"{name}: a part that is SUPPORTED needs no change")
        if asked and known and not named:
            problems.append(f"{name}: say in 'fields' which of its fields must change")
        if wrong := [str(field) for field in named if str(field) not in known]:
            problems.append(f"{name} has no field {', '.join(wrong)}")
    if new:
        return problems + _check_sentences(answer, sound, statements(parts_of(entry)), source)
    return problems + _check_kept_sentences(answer, source)


def changes(review: list[dict]) -> dict[str, dict]:
    """Return the verdicts that ask for a change, by part."""
    return {item["part"]: item for item in review if (item.get("change") or "").strip()}


def tally(review: list[dict]) -> str:
    """Return a review's result in numbers, worked out here and never stated by the agent."""
    verdicts = [item["verdict"] for item in review]
    shown = [
        f"{verdicts.count(verdict)} {said}"
        for verdict, said in (
            ("SUPPORTED", "supported"),
            ("OVERREACH", "said too much"),
            ("UNSUPPORTED", "not supported"),
            ("NOT CHECKABLE", "can't be checked against the source"),
        )
        if verdict in verdicts
    ]
    return f"of {len(verdicts)} parts, {', '.join(shown)}"


# ---------------------------------------------------------------------------
# The correction
# ---------------------------------------------------------------------------


def check_correction(correction: Any, draft: dict, review: list[dict]) -> list[str]:
    """
    Check that a correction answers every change that was asked for, and nothing else.

    Each part with a change asked is either changed or declined with a reason.
    Only the fields that the review named may change. All of those must be
    given, and at least one must differ, so that a field that stays as it was
    is a decision and not something forgotten. With a quotation its page and
    section may change too.
    """
    if not isinstance(correction, dict):
        return ["the correction is not an object"]
    made, problems = _objects(correction.get("changes") or [], CHANGE, "change")
    refused, faults = _objects(correction.get("declined") or [], DECLINED, "declined")
    problems += faults
    asked, parts = changes(review), parts_of(draft)
    changed: dict[str, set[str]] = {}
    really: set[str] = set()  # the parts in which something isn't as before
    for item in made:
        name, field = item["part"], item.get("field") or ""
        if name not in asked:
            problems.append(f"{name}: the review didn't ask for a change to it")
            continue
        if field in changed.setdefault(name, set()):
            problems.append(f"{name}: {field or 'it'} is changed twice")
        changed[name].add(field)
        named = set(asked[name].get("fields") or [])
        allowed = named | ({"page_index", "section"} if "quote" in named else set())
        if fields_of(name):
            if field not in allowed:
                problems.append(f"{name}: the review didn't ask for a change to '{field}'")
                continue
            old = parts[name].get(field)
        elif field:
            problems.append(f"{name} is one text, and has no field '{field}'")
            continue
        else:
            old = parts[name]
        was = "" if old is None else str(old)
        # A new page or section alone would leave the fault where it was.
        asked_for = field in named or not fields_of(name)
        value = item["value"].strip()
        if field == "page_index" and value.isdecimal():
            value = str(int(value))
        if asked_for and for_matching(was) != for_matching(value):
            really.add(name)
        if field == "page_index" and not item["value"].strip().isdecimal():
            problems.append(f"{name}: the page_index is not a number")
    names = [item["part"] for item in refused]
    problems += [f"{n} is declined twice" for n in sorted({n for n in names if names.count(n) > 1})]
    problems += [
        f"{n} is declined, but no change to it was asked for" for n in names if n not in asked
    ]
    for name, item in asked.items():
        if name in names and name in changed:
            problems.append(f"{name} is both changed and declined")
        elif name not in names and name not in changed:
            problems.append(f"{name} is neither changed nor declined")
        elif name in changed and (left := set(item.get("fields") or []) - changed[name]):
            problems.append(
                f"{name}: give {', '.join(sorted(left))} as well, as it was if it should stay"
            )
        elif name in changed and name not in really:
            problems.append(f"{name}: what the review asked to change is the same as before")
    return problems


def corrected(draft: dict, correction: dict) -> dict:
    """Return the draft with a correction's changes put in."""
    entry = copy.deepcopy(draft)
    parts = parts_of(entry)
    for item in correction.get("changes") or []:
        name, field = item["part"], item.get("field")
        if fields_of(name):
            is_number = fields_of(name)[field][0] is int
            parts[name][field] = int(item["value"]) if is_number else item["value"]
        else:
            entry[name] = item["value"]
    return entry


def check_reasons(correction: dict, source: Source, draft: dict) -> list[str]:
    """Check what the reasons for declining quote. They are shown to the reader."""
    quotable = "\n".join(map(str, _texts_in(draft)))
    return [
        problem
        for item in correction.get("declined") or []
        for problem in source.passage_problems(f"{item['part']}, reason", item["reason"], quotable)
    ]


def to_read_again(correction: dict) -> list[str]:
    """Return the parts that a correction changed or declined, in its order, each once."""
    items = [*(correction.get("changes") or []), *(correction.get("declined") or [])]
    return list(dict.fromkeys(item["part"] for item in items))


def pages_to_read(said: dict[str, Any]) -> set[int]:
    """Return the pages that a corrector or rereader must have seen: those its parts rest on."""
    correction = said.get("correction") or {}
    names = to_read_again(correction) if correction else list(changes(said.get("review") or []))
    parts = parts_of(corrected(said["draft"], correction)) if said.get("draft") else {}
    chosen = [parts.get(name) for name in names]
    return {part["page_index"] for part in chosen if isinstance(part, dict)}


def pages_moved_to(answer: Any) -> set[int]:
    """Return the pages that a correction gives, so far as they are numbers."""
    made = answer.get("changes") if isinstance(answer, dict) else None
    values = [
        str(item.get("value")).strip()
        for item in (made if isinstance(made, list) else [])
        if isinstance(item, dict) and item.get("field") == "page_index"
    ]
    return {int(value) for value in values if value.isdecimal()}


def for_the_last_reader(entry: dict, correction: dict, caution: str) -> dict[str, Any]:
    """
    Return what the fourth agent reads, by name: the parts that the correction touched or
    declined, as they now stand, and the reviewer's caution.
    """
    parts = parts_of(entry)
    chosen = {name: parts[name] for name in to_read_again(correction)}
    return {**chosen, CAUTION: caution} if caution else chosen


def check_second_reading(
    answer: Any,
    correction: dict,
    entry: dict,
    source: Source,
    caution: str = "",
    new: bool = False,
) -> list[str]:
    """
    Check a second reading: exactly one verdict on everything that was to be read.

    `new` as for a review.
    """
    if isinstance(answer, dict) and (problems := _shape(answer, READING, "the reading")):
        return problems
    wanted = for_the_last_reader(entry, correction, caution)
    quotable = {**entry, CAUTION: caution}
    sound, problems = _check_verdicts(in_review(answer)[0], VERDICT, list(wanted), source, quotable)
    if new:
        return problems + _check_sentences(answer, sound, statements(wanted), source)
    return problems + _check_kept_sentences(answer, source)


def to_decide(review: list[dict], correction: dict, second: list[dict] | None) -> dict[str, str]:
    """
    Return what the agents could not settle, by part, with the reason. It is for the user.

    That is a change that was declined, a correction or a caution that the
    second reading did not accept, and a statement that the source can't confirm
    and that was left standing.
    """
    open_parts = {}
    asked = changes(review)
    for item in review:
        if item["verdict"] == "NOT CHECKABLE" and item["part"] not in asked:
            open_parts[item["part"]] = f"it can't be checked against the source: {item['note']}"
    read = {item["part"]: item for item in second or []}
    declined = {item["part"]: item["reason"] for item in correction.get("declined") or []}
    for part in to_read_again(correction):
        again = read.get(part)
        if part in declined:
            said = f"a change was asked for and declined: {declined[part]}"
            if again:
                said += f" The second reading calls the part {again['verdict'].lower()}"
                said += f": {again['note']}" if again.get("note") else "."
            open_parts[part] = said
        elif again and again["verdict"] != "SUPPORTED":
            open_parts[part] = (
                f"it was corrected, and the second reading calls it {again['verdict'].lower()}: "
                f"{again['note']}"
            )
    if (doubt := read.get(CAUTION)) and doubt["verdict"] != "SUPPORTED":
        open_parts[CAUTION] = (
            f"the second agent said this of the source as a whole, and the second reading calls it "
            f"{doubt['verdict'].lower()}: {doubt['note']}"
        )
    return open_parts


def is_from_authors(entry: dict[str, str], authors: tuple[str, ...]) -> list[str]:
    """Return those of the citing paper's authors who are among a source's authors."""
    theirs = [surname(name) for name in re.split(r"\s+and\s+", entry.get("author", ""))]
    return [author for author in authors if surname(author) and surname(author) in theirs]


# ---------------------------------------------------------------------------
# The same forms, as the tools describe them to an agent
# ---------------------------------------------------------------------------

_JSON = {str: "string", int: "integer", list: "array", dict: "object"}
_CHOICES = {"stance": STANCES, "verdict": VERDICTS, "outcome": OUTCOMES}


def schema(fields: Fields, **inner: Fields) -> dict:
    """Return a form as a JSON schema. `inner` gives the form of a field that holds objects."""
    properties: dict[str, dict] = {}
    for name, (kind, _, meaning) in fields.items():
        shown: dict[str, Any] = {"type": _JSON[kind], "description": meaning}
        if name in _CHOICES:
            shown["enum"] = list(_CHOICES[name])
        if name in inner and kind is list:
            shown["items"] = schema(inner[name])
        elif name in inner:
            shown = {**schema(inner[name]), "description": meaning}
        elif kind is list:
            shown["items"] = {"type": "string"}
        properties[name] = shown
    needed = [name for name, (_, must, _) in fields.items() if must]
    return {
        "type": "object",
        "properties": properties,
        "required": needed,
        "additionalProperties": False,
    }


PASSAGE_RULE = (
    f"A passage of {QUOTED_WORDS} words or more between quotation marks is looked up in the "
    "source, wherever you write it"
)
