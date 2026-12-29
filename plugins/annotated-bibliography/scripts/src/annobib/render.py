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
from collections.abc import Iterable
from dataclasses import dataclass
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


_PAGES = re.compile(r"\bpage_index(?:es)? (\d+(?:(?:, | and |, and | or | to |-|\u2013)\d+)*)")


def for_a_reader(text: str) -> str:
    """Return an agent's text with its page_index turned into the page that a reader would open."""

    def turned(match: re.Match[str]) -> str:
        numbers = re.sub(r"\d+", lambda n: str(int(n.group(0)) + 1), match.group(1))
        return f"page{'s' if numbers.strip('0123456789') else ''} {numbers}"

    return _PAGES.sub(turned, text)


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
        lines += [f"- **{spoken(name)}:** {inline(why)}" for name, why in done.open_parts.items()]
        lines += [""]
    if done.caution:
        lines += ["## A caution from the second agent", "", prose(done.caution), ""]
        lines += ["*No other agent checked this. A program looked up its longer quotations.*", ""]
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
    return "\n".join(lines + _account(done)) + "\n"


def inline_citation(source: dict[str, str]) -> str:
    """Return a citation from the user's own BibTeX file, with stray markup made harmless."""
    return re.sub(r"([\[\]<`])", r"\\\1", citation(source))


def _account(done: Finished) -> list[str]:
    """Return the section that says how the entry was checked."""
    asked = entries.changes(done.review)
    touched = entries.to_read_again(done.correction)
    count = len(entries.quotations(done.entry))
    lines = [
        "## How this was checked",
        "",
        f"- **Quotations, by a program:** the {count} quotations above stand in the source's text, "
        "on the pages given. Every longer passage in quotation marks, here or in what the agents "
        "say, stands in the source, in what they were told of the paper, or in the draft. Line "
        "breaks, spacing, and typographic marks are ignored, and are made plain here.",
        "- **Meaning, by a second agent** that saw the source and the draft, and not how the "
        f"draft was made: {entries.tally(done.review)}. This is a judgement, not a proof.",
    ]
    if asked and done.second is None:
        lines.append(
            f"- **The {len(touched)} parts it asked to change** were not read by anyone after that."
        )
    elif asked:
        lines.append(
            f"- **The {len(touched)} parts it asked to change** were read once more by another "
            f"agent: {entries.tally(done.second)}."
        )
    lines += [f"- **Changed since:** {inline(notice)}" for notice in done.notices]
    lines += [f"- **Caution about the text:** {inline(it)}" for it in done.reading.cautions]
    if warning := done.entry.get("warning"):
        lines.append(f"- **An agent's warning about the text:** {inline(warning)}")
    lines.append(
        f"- **Made** {done.on} with annotated-bibliography {__version__}; model asked for: "
        f"{done.model}."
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
