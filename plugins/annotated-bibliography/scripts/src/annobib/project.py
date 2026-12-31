"""
One project: its sources, how far each has got, and what comes next.

Nothing here remembers a run. How far a source has got is worked out from the
files in the working folder each time, so a run that stopped goes on from
where the files are.

Each answer of an agent is kept under a name that is made from what it answers:

    NAME.source.json                 the text, and the file it came from
    NAME.draft-<text>.json           first agent; <text> stands for that very text
    NAME.review-<draft>.json         second; <draft> for that very draft
    NAME.correction-<review>.json    third, when a change was asked for
    NAME.reading-<correction>.json   fourth, on what the correction touched, and on a caution

So an old review can't vouch for a new draft: under the new draft's name there
is no review yet. Nothing is overwritten, and nothing has to be declared stale.
`NAME.record.json` holds what files can't say: how often the user asked for
the work to be done again, and what the program last wrote for the reader.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date
from functools import cached_property
from pathlib import Path
from typing import Any

from . import entries
from .bibtex import read_bibliography
from .matching import for_matching
from .pages import about, take_out, write_whole
from .readable import Reading, judge, named
from .render import INDEX, WITHDRAWN, Finished, render_entry, render_index
from .settings import ProblemError, Settings, find_settings, read_settings
from .sources import find_sources, safe_name, title_key

#: What can come next for a source, and who does it.
STEPS = {
    "missing": "the user: there is no file for it",
    "prepare": "annobib prepare",
    "unreadable": "annobib scan, or the user: a better copy",
    "draft": "the drafter agent",
    "review": "the reviewer agent",
    "correct": "the corrector agent",
    "reread": "the rereader agent",
    "done": "nobody",
}
#: The steps that an agent takes -> what its answer is called.
ANSWERS = {"draft": "draft", "review": "review", "correct": "correction", "reread": "reading"}


@dataclass(frozen=True)
class State:
    """How far one source has got."""

    citekey: str
    step: str  # one of STEPS
    problems: tuple[str, ...] = ()  # why the last answer was turned down, or why it stopped
    remarks: tuple[str, ...] = ()
    #: What this step's answer has to be an answer to. Empty when no agent is wanted.
    token: str = ""
    #: What the agents have said so far, by the name of the answer.
    said: dict[str, Any] = field(default_factory=dict, repr=False)


#: What a file that is damaged, locked, or not text can raise.
FAULTS = (ProblemError, OSError, ValueError, KeyError, TypeError, AttributeError)


def _said(error: Exception) -> str:
    """Return a fault in words that help the user."""
    if isinstance(error, ProblemError):
        return str(error)
    if isinstance(error, OSError):
        return f"{Path(error.filename or 'a file').name} can't be opened: {error.strerror or error}"
    return f"one of its files is damaged ({type(error).__name__}: {error})"


def _digest(*parts: object) -> str:
    """Return a short name that stands for these values and no others."""
    text = json.dumps(parts, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def once(pairs: list[tuple[str, Any]]) -> dict:
    """Build a JSON object, and refuse one that gives a name twice."""
    made = dict(pairs)
    if len(made) != len(pairs):
        raise ValueError("a name is given twice in one object")
    return made


class Project:
    """A project folder with a settings file."""

    def __init__(self, folder: Path) -> None:
        """Read the settings and the bibliography. Raises ProblemError if either is at fault."""
        self.settings: Settings = read_settings(find_settings(folder.expanduser().resolve()))
        self.bibliography = read_bibliography(self.settings.bibliography)
        names = [safe_name(citekey).casefold() for citekey in self.bibliography]
        if clash := sorted({name for name in names if names.count(name) > 1}):
            raise ProblemError(f"these citekeys would use the same file names: {', '.join(clash)}")
        if "index" in names:
            raise ProblemError("a source has the citekey 'index', which the list of entries uses")
        if unknown := [key for key in self.settings.files if key not in self.bibliography]:
            raise ProblemError(
                f"[sources.files] names what is not in the bibliography: {', '.join(unknown)}"
            )

    @cached_property
    def sources(self) -> tuple[dict[str, Path], dict[str, str]]:
        """The sources' files by citekey, and the reason for each one that has none."""
        return find_sources(self.settings, self.bibliography)

    def cited(self, citekey: str) -> str:
        """Return what tells the cited work from others, as a short name for it."""
        entry = self.bibliography[citekey]
        return _digest(title_key(entry.get("title", "")), entry.get("doi", "").casefold())

    @property
    def paper(self) -> str:
        """What the agents are told of the citing paper, as a short name for it."""
        return _digest(self.settings.paper, self.settings.clusters)

    def basis(self, citekey: str) -> dict[str, str]:
        """Return what an answer rests on besides the text: the paper, the work, and the file."""
        file = (self.snapshot(citekey) or {}).get("file") or {}
        return {"paper": self.paper, "cited": self.cited(citekey), "file": file.get("sha256", "")}

    def path(self, citekey: str, kind: str) -> Path:
        """Return the path of one of a source's working files, such as `source.json`."""
        if citekey not in self.bibliography:
            raise ProblemError(f"'{citekey}' is not in {self.settings.bibliography.name}")
        return self.settings.work / f"{safe_name(citekey)}.{kind}"

    def target(self, citekey: str) -> Path:
        """Return the path of a source's finished entry."""
        return self.settings.output / f"{safe_name(citekey)}.md"

    # -- The source's text --------------------------------------------------

    def snapshot(self, citekey: str) -> dict | None:
        """Return a source's text and where it came from, or None before it is prepared."""
        return self._load(self.path(citekey, "source.json"))

    def keep_snapshot(self, citekey: str, snapshot: dict) -> None:
        """Keep a source's text."""
        self.settings.make_folders()
        self._dump(self.path(citekey, "source.json"), snapshot)

    def source_file(self, citekey: str) -> Path:
        """
        Return the file that a source's text was taken from.

        Raises:
            ProblemError: it isn't there, or has changed since.
        """
        source = self.sources[0].get(citekey)
        snapshot = self.snapshot(citekey)
        if source is None or snapshot is None:
            raise ProblemError(f"the file of {citekey} isn't there: run annobib prepare")
        if about(source)["sha256"] != snapshot["file"]["sha256"]:
            raise ProblemError(f"{source.name} has changed since it was read: run annobib prepare")
        return source

    def reading(self, citekey: str) -> Reading:
        """Say whether a prepared source's text can be used, and with what cautions."""
        snapshot = self.snapshot(citekey) or {"pages": []}
        if snapshot.get("fault"):
            return Reading(0, 0, snapshot["fault"], ())
        found = judge(snapshot["pages"], self.bibliography[citekey].get("doi", ""))
        cautions = list(found.cautions)
        if raised := [p["page_index"] for p in snapshot["pages"] if p.get("raised")]:
            cautions.insert(
                0,
                f"On {named(raised)}, a caret (^) flags a possible raised digit "
                "after a number, or after its full stop or comma. It can be a power (10^9), the "
                "mark of a note (2013^8), or something misread. Look at the page before using it.",
            )
        if snapshot.get("scan"):
            cautions.insert(
                0,
                "This text was read from pictures of the pages by a machine, and has errors. "
                "Look at the page itself for every quotation, name, and number that you use.",
            )
        return Reading(found.pages, found.characters, found.fault, tuple(cautions))

    def prepare(self, citekey: str, again: bool = False) -> State:
        """
        Take a source's text out, unless that is done, and say how far it has got.

        A file that has changed is read again. When its text is the same, as
        after a highlight was added, the work goes on. When it isn't, the work
        starts anew, since every reading was of the old text. A scan can only
        be read again by `annobib scan`, which the user starts.
        """
        self.path(citekey, "")  # refuses an unknown citekey
        try:
            return self._prepare(citekey, again)
        except FAULTS as error:
            return self._broken(citekey, error)

    def _prepare(self, citekey: str, again: bool) -> State:
        """Do what `prepare` says, for a source whose files are sound."""
        source, snapshot = self.sources[0].get(citekey), self.snapshot(citekey)
        if source is None:
            state = self.advance(citekey)
            if snapshot is None:
                return state
            why = f"its file can't be found now ({self.sources[1][citekey]}). The text is kept"
            return self._with(state, why)
        if snapshot and not again and about(source)["sha256"] == snapshot["file"]["sha256"]:
            return self.advance(citekey)
        if snapshot and snapshot.get("scan") and not again:
            fault = (
                f"{source.name} has changed since its scan was read. Run annobib scan {citekey} "
                "again: if the same text comes out, the work goes on"
            )
            self.keep_snapshot(citekey, {**snapshot, "fault": fault})
            return self.advance(citekey)
        self.keep_snapshot(citekey, take_out(source))
        state = self.advance(citekey)
        if snapshot is None or again:
            return state
        return self._with(state, f"{source.name} has changed, so its text was taken out again")

    @staticmethod
    def _with(state: State, remark: str) -> State:
        """Return a state with one more remark."""
        return State(**{**vars(state), "remarks": (remark, *state.remarks)})

    # -- How far it has got -------------------------------------------------

    def advance(self, citekey: str) -> State:
        """
        Check what is there for a source, and say what comes next.

        Everything is checked again each time, so that nothing rests on a note
        that it was once found good. The entry is written out only when
        everything before it holds.
        """
        self.path(citekey, "")  # refuses an unknown citekey
        try:
            state = self.look(citekey)
            return self._finish(state) if state.step == "done" else self._withdraw(state)
        except FAULTS as error:  # one damaged file must not stop the others
            return self._broken(citekey, error)

    def _broken(self, citekey: str, error: Exception) -> State:
        """Return the state of a source with a damaged file. Its old entry no longer stands."""
        state = State(citekey, "unreadable", (_said(error),))
        try:
            return self._withdraw(state)
        except FAULTS:  # the damage is in the entry, or in our note of it
            return state

    def look(self, citekey: str) -> State:
        """Work out a source's next step from its files, and change none of them."""
        self.path(citekey, "")  # refuses an unknown citekey
        snapshot = self.snapshot(citekey)
        if snapshot is None:
            if reason := self.sources[1].get(citekey):
                return State(citekey, "missing", (reason,))
            return State(citekey, "prepare")
        reading = self.reading(citekey)
        if reading.fault:
            return State(citekey, "unreadable", (reading.fault,))
        source = self.quotable(citekey)
        said: dict[str, Any] = {}
        # The text is compared as the quotations are, so that other line breaks change nothing.
        text = [for_matching(page["text"]) for page in snapshot["pages"]]
        token = _digest(self._record(citekey).get("round", 0), text)

        for step in ("draft", "review", "correct", "reread"):
            if step == "correct" and not entries.changes(said["review"]):
                continue
            if step == "reread" and not (self.settings.reread and self._is_left(said)):
                break
            answer, made, problems = self._answer(citekey, step, token)
            if made is not None:
                source.also(made.get("own_words", ""))
                problems = self.check(step, answer, said, source)
                if step in ("review", "reread") and not problems:
                    judged = self._judged(step, said)
                    problems = entries.count_kept(answer, made.get("sentences"), judged)
            if problems or made is None:
                return State(citekey, step, tuple(problems), token=token, said=said)
            said[ANSWERS[step]] = answer
            if step == "review":
                said["review"], said["caution"] = entries.in_review(answer)
                # A caution from before 0.2.0 was never to be read again: its entry is finished.
                said["to_read"] = said["caution"] if entries.goes_by_sentence(answer) else ""
                said["outcomes"] = entries.outcomes_of(answer)
            elif step == "reread":
                said["reading"] = entries.in_review(answer)[0]
            said.setdefault("made", []).append(made)
            token = _digest(token, answer)
        return State(citekey, "done", said=said)

    @staticmethod
    def _judged(step: str, said: dict[str, Any]) -> dict[str, Any]:
        """Return the parts of the entry that the reviewer, or the last reader, was to judge."""
        if step == "review":
            return entries.parts_of(said["draft"])
        correction = said.get("correction") or {}
        entry = entries.corrected(said["draft"], correction)
        return entries.for_the_last_reader(entry, correction, said["to_read"])

    @staticmethod
    def _is_left(said: dict[str, Any]) -> bool:
        """Say whether there is something for the last reader: a corrected part, or a caution."""
        return bool(entries.to_read_again(said.get("correction") or {}) or said["to_read"])

    def check(
        self,
        step: str,
        answer: Any,
        said: dict[str, Any],
        source: entries.Source,
        new: bool = False,
    ) -> list[str]:
        """
        Return what is wrong with an agent's answer, given what the agents before it said.

        `new` is for an answer that comes in now, of which more is wanted than of an old one.
        """
        clusters = self.settings.clusters
        if step == "draft":
            return entries.check_entry(answer, clusters, source)
        draft = said["draft"]
        if step == "review":
            return entries.check_review(answer, draft, source, new)
        if step == "correct":
            problems = entries.check_correction(answer, draft, said["review"])
            if problems:
                return problems
            problems = entries.check_entry(entries.corrected(draft, answer), clusters, source)
            return problems + entries.check_reasons(answer, source, draft)
        correction = said.get("correction") or {}
        entry = entries.corrected(draft, correction)
        return entries.check_second_reading(answer, correction, entry, source, said["to_read"], new)

    def quotable(self, citekey: str) -> entries.Source:
        """Return what an entry on a source may quote."""
        pages = (self.snapshot(citekey) or {"pages": []})["pages"]
        return entries.Source(pages, self._own_words(citekey))

    def _own_words(self, citekey: str) -> str:
        """Return what the agents are told, and may quote, besides the source."""
        title = self.bibliography[citekey].get("title", "")
        return "\n".join([self.settings.paper, *self.settings.clusters, title])

    def _answer(self, citekey: str, step: str, token: str) -> tuple[Any, dict | None, list[str]]:
        """
        Read the answer that an agent gave to exactly this.

        Returns:
            The answer and how it was made. Without one, None for both, and the
            reasons why the last one was turned down, if there was one.
        """
        path = self.path(citekey, f"{ANSWERS[step]}-{token}.json")
        if path.is_file():
            try:
                kept = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=once)
                return kept["answer"], dict(kept["made"]), []
            except (ValueError, OSError, KeyError, TypeError) as error:
                return None, None, [f"{path.name} can't be read: {error}"]
        refused = self._load(self.path(citekey, "refused.json")) or {}
        return None, None, list(refused["problems"]) if refused.get("token") == token else []

    # -- Taking an answer in ------------------------------------------------

    def submit(
        self, citekey: str, step: str, token: str, answer: Any, told: dict[str, Any] | None = None
    ) -> State:
        """
        Take an agent's answer to one brief, if it holds.

        Args:
            citekey: the source.
            step: the agent's step.
            token: what the brief was about.
            answer: what the agent says.
            told: what the agent had been given: what `Project.basis` said when it got
                its brief, and `pictures`, the pages that it looked at. `file` is the
                file that it saw in them, or empty if that was more than one.

        Returns:
            What comes next. With `problems`, the answer was turned down.

        Raises:
            ProblemError: the source is not at this step, or what the brief was
                about has changed since.
        """
        state = self.look(citekey)
        if state.step != step:
            raise ProblemError(f"{citekey} is not at this step: next is '{state.step}'")
        if state.token != token:
            raise ProblemError(
                "the source, or what an agent before you wrote, has changed since your brief. Ask "
                "for the brief again, and start from that"
            )
        source = self.quotable(citekey)
        for made in state.said.get("made", []):
            source.also(made.get("own_words", ""))
        problems = self.check(step, answer, state.said, source, new=True)
        refused = self.path(citekey, "refused.json")
        if problems:
            self._dump(refused, {"token": token, "problems": problems, "answer": answer})
            return State(citekey, step, tuple(problems), token=token, said=state.said)
        kept = {
            "made": {
                "on": date.today().isoformat(),
                "model": self.settings.model,
                **self.basis(citekey),
                "pictures": [],
                **(told or {}),
                # Kept, so that an answer that quotes it holds when the description changes.
                "own_words": self._own_words(citekey),
                # Kept, so that an answer that lost some later doesn't pass for a complete one.
                **(
                    {"sentences": len(answer["sentences"])}
                    if entries.goes_by_sentence(answer)
                    else {}
                ),
            },
            "answer": answer,
        }
        self._dump(self.path(citekey, f"{ANSWERS[step]}-{token}.json"), kept)
        refused.unlink(missing_ok=True)
        return self.advance(citekey)

    def turned_down(self, citekey: str, state: State) -> Any:
        """Return the last answer to this step that was turned down, to be mended, or None."""
        refused = self._load(self.path(citekey, "refused.json")) or {}
        if refused.get("token") == state.token:
            return refused["answer"]
        kept = self.path(citekey, f"{ANSWERS[state.step]}-{state.token}.json")
        try:
            return json.loads(kept.read_text(encoding="utf-8"))["answer"]
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def redo(self, citekey: str) -> State:
        """Start a source's work anew, on the user's word. Earlier answers are kept."""
        record = self._record(citekey)
        self.settings.make_folders()
        self._dump(
            self.path(citekey, "record.json"), {**record, "round": record.get("round", 0) + 1}
        )
        return self.advance(citekey)

    # -- What the reader sees -----------------------------------------------

    def finished(self, state: State) -> Finished:
        """Return everything about a finished entry that a reader should know."""
        said, citekey = state.said, state.citekey
        correction = said.get("correction") or {}
        made = said["made"][0]
        return Finished(
            citekey=citekey,
            entry=entries.corrected(said["draft"], correction),
            draft=said["draft"],
            review=said["review"],
            correction=correction,
            second=said.get("reading"),
            source=self.bibliography[citekey],
            reading=self.reading(citekey),
            on=made.get("on", ""),
            model=made.get("model", ""),
            notices=self._notices(citekey, said["made"]),
            caution=said["caution"],
            outcomes=said["outcomes"],
        )

    def _notices(self, citekey: str, made: list[dict]) -> list[str]:
        """
        Return what has changed since the agents' work, and doesn't undo it.

        Whether it matters is for the user. A comma in the description of the
        paper would otherwise throw every entry away.
        """
        notices = []
        if any(it.get("paper") != self.paper for it in made):
            notices.append(
                "The paper's description has changed since this was made, so what it says of the "
                "paper may be out of date."
            )
        if any(it.get("cited") != self.cited(citekey) for it in made):
            notices.append(
                "The title or DOI in the bibliography has changed since this was made. Make sure "
                "that the file it was made from is still the right one."
            )
        now = self.snapshot(citekey)["file"]["sha256"]
        seen = {n for it in made if it.get("file") != now for n in it.get("pictures", [])}
        if seen:
            pages = ", ".join(str(number + 1) for number in sorted(seen))
            notices.append(
                f"The file has changed since the agents looked at pictures of its pages ({pages}). "
                "Its text is the same, but its figures may not be."
            )
        return notices

    def _finish(self, state: State) -> State:
        """Write the finished entry, unless somebody has worked on the one that is there."""
        finished = self.finished(state)
        remarks = entries.advice(finished.entry)
        remarks += [f"for you to decide: {name}" for name in finished.open_parts]
        remarks += [f"{notice} `annobib redo` has it made anew" for notice in finished.notices]
        if not self._write(state.citekey, render_entry(finished)):
            remarks.append(
                f"{self.target(state.citekey).name} was changed by hand, so it was left alone. "
                "Move it away to have it written again"
            )
        elif finished.caution and entries.CAUTION not in finished.open_parts:
            remarks.append("a caution about the source as a whole: at the top of the entry")
        return State(**{**vars(state), "remarks": tuple(remarks)})

    def _withdraw(self, state: State) -> State:
        """Mark a written entry that no longer stands, so that nobody takes it for a checked one."""
        target = self.target(state.citekey)
        if not target.is_file():
            return state
        text = target.read_text(encoding="utf-8")
        if text.startswith(WITHDRAWN) or self._write(state.citekey, f"{WITHDRAWN}\n\n{text}"):
            return state
        return self._with(state, f"{target.name} was changed by hand, and no longer stands")

    def _write(self, citekey: str, text: str) -> bool:
        """Write an entry for the reader. Returns False if the one there isn't as we left it."""
        target, record = self.target(citekey), self._record(citekey)
        there = target.read_text(encoding="utf-8") if target.is_file() else None
        if there == text:
            return True
        if there is not None and _digest(there) not in record.get("written", []):
            return False
        self.settings.make_folders()
        # Both are noted first, so that a stop in between leaves a text that is known as ours.
        ours = [_digest(known) for known in (there, text) if known is not None]
        self._dump(self.path(citekey, "record.json"), {**record, "written": ours})
        write_whole(target, text)
        return True

    def states(self) -> list[State]:
        """Return how far every source has got, in the bibliography's order."""
        return [self.advance(citekey) for citekey in self.bibliography]

    def write_index(self, states: list[State]) -> Path:
        """Write the list of all entries, with those that are not finished and why."""
        self.settings.make_folders()
        done = {state.citekey: self.finished(state) for state in states if state.step == "done"}
        target = self.settings.output / "index.md"
        if target.is_file() and not target.read_text(encoding="utf-8").startswith(INDEX):
            raise ProblemError(f"{target} is not a list that this program wrote. Move it away")
        write_whole(target, render_index(states, done, self.bibliography, self.settings.clusters))
        return target

    # -- Files --------------------------------------------------------------

    def _record(self, citekey: str) -> dict:
        """Return what the program has noted about a source."""
        return self._load(self.path(citekey, "record.json")) or {}

    @staticmethod
    def _load(path: Path) -> dict | None:
        """Return a JSON file that this program wrote, or None when it isn't there."""
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except ValueError as error:
            raise ProblemError(f"{path} is damaged: {error}. Move it away") from error

    @staticmethod
    def _dump(path: Path, value: object) -> None:
        """Write a JSON file."""
        write_whole(path, json.dumps(value, ensure_ascii=False, indent=1) + "\n")
