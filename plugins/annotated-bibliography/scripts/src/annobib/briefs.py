"""
What each agent is told about one source: the facts, by the program.

How to do the work is in the agents' own instructions. The person or agent who
starts them passes only a folder and a citekey, so no opinion of the source
travels with it. In earlier use one careless word about a source ("a working
paper") reached three agents before anyone noticed that it was wrong.
"""

from __future__ import annotations

import json

from . import entries
from .bibtex import citation
from .project import Project, State
from .settings import ProblemError
from .statements import numbered

ROLES = ("draft", "review", "correct", "reread")
RAISED_RULE = (
    "A raised digit can run into the number before it without any sign of that in the text: 104 "
    "may be 10 with a raised 4, and 2017.70 a year with the mark of a note. Check a number that "
    "matters, and its unit, on the page itself"
)


def brief(project: Project, role: str, citekey: str) -> tuple[str, State]:
    """
    Return the brief for one agent on one source, and the state that it is about.

    Raises:
        ProblemError: the source isn't at this agent's step.
    """
    state = project.look(citekey)  # and changes nothing: an agent only asks here
    if state.step != role:
        why = f" ({'; '.join(state.problems)})" if state.problems else ""
        raise ProblemError(f"{citekey} is not at this step: next is '{state.step}'{why}")
    settings, source = project.settings, project.bibliography[citekey]
    reading = project.reading(citekey)
    lines = [
        f"SOURCE: {citekey}",
        citation(source),
        f"Its text has {reading.pages} pages, page_index 0 to {reading.pages - 1}.",
    ]
    lines += [f"CAUTION: {caution}" for caution in reading.cautions]
    lines += ["", "THE PAPER THAT CITES IT", settings.paper, "", "Its clusters:"]
    lines += [f"- {cluster}" for cluster in settings.clusters]
    if settings.language:
        lines += ["", f"Write in: {settings.language}"]
    lines += ["", f"{RAISED_RULE}.", "", f"{entries.PASSAGE_RULE}."]
    if role == "review":
        lines += _for_the_reviewer(project, state)
    elif role != "draft":
        lines += _after_the_review(state, role)
    if state.problems:
        lines += ["", "THE LAST ANSWER TO THIS STEP WAS TURNED DOWN:"]
        lines += [f"- {problem}" for problem in state.problems]
        if (answer := project.turned_down(citekey, state)) is not None:
            lines += ["It was:", _shown(answer)]
    return "\n".join(lines), state


def _shown(value: object) -> str:
    """Return an agent's answer as it can be read."""
    return json.dumps(value, ensure_ascii=False, indent=1)


def _for_the_reviewer(project: Project, state: State) -> list[str]:
    """Return what the second agent needs besides the source."""
    draft, citekey = state.said["draft"], state.citekey
    parts = entries.parts_of(draft)
    lines = ["", "THE DRAFT, WITH A NUMBER BEFORE EVERY SENTENCE THAT NEEDS AN OUTCOME"]
    for name, shown in numbered(parts).items():
        lines += ["", f"{name}:", *(f"  {line}" for line in shown)]
    own = entries.is_from_authors(project.bibliography[citekey], project.settings.authors)
    if own:
        lines.append(
            f"CAUTION: {', '.join(own)} wrote this source, and is an author of the citing "
            "paper. Drafts flatter such sources. Look hardest at what it claims to show."
        )
    lines += ["", "Give one verdict on each of these parts, by these names:"]
    for name in parts:
        fields = ", ".join(entries.fields_of(name))
        lines.append(f"- {name}" + (f" (fields: {fields})" if fields else ""))
    return lines


def _after_the_review(state: State, role: str) -> list[str]:
    """Return what the third and fourth agents need: the parts in question, and no others."""
    draft, review = state.said["draft"], state.said["review"]
    before, asked = entries.parts_of(draft), entries.changes(review)
    if role == "correct":
        lines = ["", "THE DRAFT", _shown(draft), "", "THE REVIEW ASKS FOR THESE CHANGES"]
        for name, item in asked.items():
            fields = f", in: {', '.join(item['fields'])}" if item.get("fields") else ""
            lines += [
                f"- {name} ({item['verdict']}){fields}",
                f"  WHY: {item.get('note', '')}",
                f"  CHANGE: {item['change']}",
            ]
        return lines
    correction, caution = state.said.get("correction") or {}, state.said["to_read"]
    entry = entries.corrected(draft, correction)
    declined = {item["part"]: item["reason"] for item in correction.get("declined") or []}
    lines = ["", "GIVE ONE VERDICT ON EACH OF THESE PARTS, AS THEY NOW STAND, AND AN OUTCOME FOR"]
    lines += ["EVERY SENTENCE WITH A NUMBER"]
    wanted = numbered(entries.for_the_last_reader(entry, correction, caution))
    for name, shown in wanted.items():
        lines += ["", f"{name}, AS IT NOW STANDS:", *(f"  {line}" for line in shown)]
        if name == entries.CAUTION:
            lines += ["A reviewer gave this, on the source as a whole. Nobody has checked it."]
            continue
        lines += [f"WHAT A REVIEWER SAID OF THE DRAFT: {asked[name].get('note', '')}"]
        if name in declined:
            lines += [f"The change was DECLINED: {declined[name]}"]
        else:
            lines += ["IN THE DRAFT IT WAS:", _shown(before[name])]
    return lines
