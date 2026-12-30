"""
Turn a finished entry into Markdown, with an account of how it was checked.

The account is part of the entry. It says what the program established, what a
second agent judged, what was changed after that, and what is left for the
reader to decide.

Everything here comes from a source or an agent, and neither is trusted. Text
that Markdown would act on is made harmless, so that a source can't put a
picture, a link, or a heading of its own into the reader's document.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from functools import cached_property
from typing import TYPE_CHECKING, Any

from . import __version__, entries
from .bibtex import citation
from .matching import for_matching
from .readable import Reading
from .sources import safe_name

if TYPE_CHECKING:
    from .project import State

WITHDRAWN = (
    "> **This entry no longer stands.** Its source, or a step of the work on it, has changed since "
    "it was written. `/annotated-bibliography:run` takes it up again."
)


@dataclass(frozen=True)
class Finished:
    """A finished entry, and everything that was said on the way to it."""

    citekey: str
    entry: dict  # with the corrections in place
    draft: dict
    review: list[dict]
    correction: dict  # empty when no change was asked for
    second: list[dict] | None  # None when nobody read the corrected parts again
    source: dict[str, str]
    reading: Reading
    on: str
    model: str
    notices: list[str]  # what has changed since, and doesn't undo it
    caution: str = ""  # the second agent's, about the source as a whole
    #: How many sentences of the draft got each outcome. Empty before 0.2.0.
    outcomes: Mapping[str, int] = field(default_factory=dict)

    @cached_property
    def open_parts(self) -> dict[str, str]:
        """What the agents left for the user to decide, by part."""
        return entries.to_decide(self.review, self.correction, self.second)


INDEX = "# Annotated bibliography"


def one_line(text: Any) -> str:
    """Return text on one line."""
    return " ".join(str(text).split())


def quoted(text: Any) -> str:
    """Return a source's own words, so that Markdown shows them and does nothing with them."""
    text = re.sub(r"([\\`*_\[\]<|~$]|&(?=#?\w+;))", r"\\\1", for_matching(str(text)))
    return re.sub(r"^([#>+-]|\d+(?=[.)]\s))", _escape_start, text)


def _escape_start(match: re.Match[str]) -> str:
    """Escape what would make a list, a heading, or a quotation of the text that follows."""
    start = match.group(1)
    return f"{start}\\" if start.isdigit() else f"\\{start}"


_SPAN = r"\d+(?:(?: to |-|\u2013)\d+)?"
#: A page with all the numbers that follow it directly, whether they are pages or not.
_PAGES = re.compile(rf"\bpage_index(es)? ({_SPAN})((?:(?:, and |, | and | or ){_SPAN})*)")
_OURS = re.compile(rf"(?:, {_SPAN})*,? and {_SPAN}")  # as `readable.named` writes a list
_ONE_MORE = re.compile(rf"(?:, and |, | and | or ){_SPAN}")
#: What follows a number that is no page: 25%, 0.84, or 1,500.
_MEASURE = re.compile(r"\s?%|[.,]\d|\sper\scent")
_COUNT = re.compile(r"\sof\s(?:the\s)?\d")  # 12 of 15
_CHAIN = re.compile(r"(?: to |-|\u2013)\d")  # 2-4-7
_STOP = re.compile(r"[)\]:;]|\.(?!\d)|\s*\Z")


def for_a_reader(text: str) -> str:
    """
    Return an agent's text with its page_index turned into the page that a reader would open.

    A number behind a page can be another page, or a count: "page_index 2, 3 disagree" and
    "page_index 0, 12 pits". A list is turned only if it is clearly one, since it ends at a stop.
    What can't be told apart is left whole, and the entry then says how page_index is counted.
    """

    def turned(match: re.Match[str]) -> str:
        listed, first, more = match.groups()
        is_measure, is_count, is_chain, is_stop = (
            it.match(text, match.end()) for it in (_MEASURE, _COUNT, _CHAIN, _STOP)
        )
        is_ours = listed and _OURS.fullmatch(more)
        if is_ours or (is_stop and not re.search(r"\d{4}", more)):
            return _as_pages(first + more)
        if is_chain:
            return match.group(0)
        if not more:
            return match.group(0) if is_measure or is_count else _as_pages(first)
        # One number behind the page that is no page itself, so that the page stands alone.
        is_apart = is_measure or (is_count and more.startswith(", ") and "and" not in more)
        return _as_pages(first) + more if is_apart and _ONE_MORE.fullmatch(more) else match.group(0)

    return _PAGES.sub(turned, text)


def _as_pages(numbers: str) -> str:
    """Return `3 and 5`, counted from 0, as `pages 4 and 6`."""
    raised = re.sub(r"\d+", lambda n: str(int(n.group(0)) + 1), numbers)
    return f"page{'' if raised.isdecimal() else 's'} {raised}"


def prose(text: Any) -> str:
    """
    Return an agent's text, with its paragraphs, lists, and emphasis.

    Pictures, links, HTML, code, headings, and blocks that would look like a
    quotation of the source are taken out of action.
    """
    text = for_a_reader(re.sub(r"\r\n?", "\n", str(text)).strip())
    text = re.sub(r"([\\`\[\]<]|&(?=#?\w+;))", r"\\\1", text)
    return re.sub(r"(?m)^(\s{0,3})(#+|>|~{3}|=+\s*$|-+\s*$)", r"\1\\\2", text)


def inline(text: Any) -> str:
    """Return an agent's text on one line."""
    return prose(one_line(text))


def in_table(text: Any) -> str:
    """Return text that can stand in a cell of a Markdown table."""
    return inline(text).replace("|", "\\|")


def spoken(part: str) -> str:
    """Return a part's name as a reader would say it: `key_point_2` is "Key point 2"."""
    return part.replace("_", " ").capitalize()


def _where(part: dict) -> str:
    """Return a quotation's place. The page is counted in the file, and the section is a hint."""
    section = f" ({inline(part['section'])})" if part.get("section") else ""
    return f"page {part['page_index'] + 1} of the file{section}"


def render_entry(done: Finished) -> str:
    """Return a finished entry as Markdown."""
    entry = done.entry
    lines = [
        f"# {inline(done.source.get('title') or done.citekey)}",
        "",
        inline_citation(done.source),
        "",
        f"**Citekey:** `{done.citekey}`  ",
        f"**Cluster:** {inline(entry['cluster'])}",
        "",
    ]
    if done.open_parts:
        lines += ["## For you to decide", "", "The agents could not settle this:", ""]
        for name, why in done.open_parts.items():
            if name == entries.CAUTION:  # it stands here alone, so that nobody reads it as sound
                why = f"“{one_line(done.caution)}” Here {why}"
            lines.append(f"- **{spoken(name)}:** {inline(why)}")
        lines += [""]
    if done.caution and entries.CAUTION not in done.open_parts:
        lines += ["## A caution from the second agent", "", prose(done.caution), ""]
        lines += [f"*{_who_read_the_caution(done)} A program looked up its longer quotations.*", ""]
    lines += ["## Summary", "", prose(entry["summary"]), ""]
    lines += ["## Where it stands towards the paper", "", prose(entry["positioning"]), ""]
    lines += ["## Key points", ""]
    for number, point in enumerate(entry["key_points"], start=1):
        lines += [
            f"### Key point {number}",
            "",
            f"> {quoted(point['quote'])}",
            "",
            f"— {_where(point)}",
            "",
            f"**In other words:** {inline(point['paraphrase'])}",
            "",
            f"**For the paper:** {inline(point['relevance'])} (*{point['stance']}*)",
            "",
        ]
    if hook := entry.get("framing_hook"):
        lines += ["## A quotation to open with", "", f"> {quoted(hook['quote'])}", ""]
        lines += [f"— {_where(hook)}. {inline(hook['note'])}", ""]
    if further := entry.get("further_points"):
        lines += ["## Further points", ""]
        for point in further:
            lines.append(f"- {inline(point['paraphrase'])}")
            lines.append(f"  “{quoted(point['quote'])}” ({_where(point)})")
        lines += [""]
    account = _account(done)
    if any(_PAGES.search(line) for line in lines + account):  # left, since it can't be told apart
        account.insert(
            2, "- **Pages counted from 0** stand after page_index: page_index 0 is page 1."
        )
    return "\n".join(lines + account) + "\n"


def _who_read_the_caution(done: Finished) -> str:
    """Return who checked the second agent's caution, if nobody doubted it."""
    if any(item["part"] == entries.CAUTION for item in done.second or []):
        return "Another agent read this against the source, and supports it."
    return "No other agent checked this."


def inline_citation(source: dict[str, str]) -> str:
    """Return a citation from the user's own BibTeX file, with stray markup made harmless."""
    return re.sub(r"([\[\]<`])", r"\\\1", citation(source))


def _account(done: Finished) -> list[str]:
    """Return the section that says how the entry was checked."""
    asked = entries.changes(done.review)
    touched = entries.to_read_again(done.correction)
    count = len(entries.quotations(done.entry))
    again = [item for item in done.second or [] if item["part"] != entries.CAUTION]
    lines = [
        "## How this was checked",
        "",
        f"- **Quotations, by a program:** the {count} quotations above stand in the source's text, "
        "on the pages given. Every longer passage in quotation marks, here or in what the agents "
        "say, stands in the source, in what they were told of the paper, or in the text that they "
        "judged. Line breaks, spacing, and typographic marks are ignored, and are made plain here. "
        "The text can lose the raising of a digit, so check an important number on the page.",
        "- **Meaning, by a second agent** that saw the source and the draft, and not how the "
        f"draft was made: {entries.tally(done.review)}. This is a judgement, not a proof.",
    ]
    if count := sum(done.outcomes.values()):
        stand, fault, own = (done.outcomes[it] for it in entries.OUTCOMES)
        lines.append(
            f"- **Sentence by sentence:** the second agent gave an outcome for each of the {count} "
            f"numbered sentences of the draft: {stand} stand, {fault} are at fault, and {own} say "
            "nothing of the source. A program saw to it that none was left out."
        )
    if asked and done.second is None:
        lines.append(
            f"- **The {len(touched)} parts it asked to change** were not read by anyone after that."
        )
    elif asked:
        lines.append(
            f"- **The {len(touched)} parts it asked to change** were read once more by another "
            f"agent: {entries.tally(again)}."
        )
    lines += [f"- **Changed since:** {inline(notice)}" for notice in done.notices]
    lines += [f"- **Caution about the text:** {inline(it)}" for it in done.reading.cautions]
    if warning := done.entry.get("warning"):
        lines.append(f"- **An agent's warning about the text:** {inline(warning)}")
    lines.append(
        f"- **Made** {done.on}; model asked for: {done.model}. Written out by "
        f"annotated-bibliography {__version__}, which can be a later version."
    )
    second = {item["part"]: item["verdict"].lower() for item in done.second or []}
    declined = {item["part"] for item in done.correction.get("declined") or []}
    rows = []
    for item in done.review:
        name = item["part"]
        if item["verdict"] == "SUPPORTED":
            continue
        what = "declined, and left as it was" if name in declined else "corrected"
        if name not in asked:
            what = "left as it was"
        cells = (spoken(name), item["verdict"].lower(), item["note"], what, second.get(name, "–"))
        rows.append("| " + " | ".join(map(in_table, cells)) + " |")
    if rows:
        lines += ["", "| Part of the draft | Verdict | Why | What was done | Read again |"]
        lines += ["| --- | --- | --- | --- | --- |", *rows]
    return lines


def render_index(
    states: Iterable[State],
    done: dict[str, Finished],
    bibliography: dict[str, dict[str, str]],
    clusters: tuple[str, ...],
) -> str:
    """Return the list of entries by cluster, of what is to decide, and of the sources left."""
    rest = [state for state in states if state.step != "done"]
    lines = [INDEX, ""]
    lines += [f"{len(done)} of {len(done) + len(rest)} sources have an entry.", ""]
    for cluster in clusters:
        keys = [key for key, it in done.items() if it.entry["cluster"] == cluster]
        if keys:
            lines += [f"## {cluster}", ""]
            lines += [
                f"- [`{key}`]({safe_name(key)}.md): {inline_citation(bibliography[key])}"
                for key in keys
            ]
            lines += [""]
    if waiting := {key: it.open_parts for key, it in done.items() if it.open_parts}:
        lines += ["## For you to decide", ""]
        for key, parts in waiting.items():
            named = ", ".join(map(spoken, parts)).lower()
            lines.append(f"- [`{key}`]({safe_name(key)}.md): {named}")
        lines += [""]
    if changed := {key: it.notices for key, it in done.items() if it.notices}:
        lines += ["## Something has changed since", ""]
        for key, notices in changed.items():
            lines.append(f"- [`{key}`]({safe_name(key)}.md): {inline(' '.join(notices))}")
        lines += [""]
    if rest:
        lines += ["## Without an entry", "", "| Source | Next step | Why |", "| --- | --- | --- |"]
        for state in rest:
            why = "; ".join(state.problems) or "not reached yet"
            lines.append(f"| `{state.citekey}` | {state.step} | {in_table(why)} |")
        lines += [""]
    return "\n".join(lines)
