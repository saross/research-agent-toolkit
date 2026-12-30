"""Every sentence gets an outcome, in step with the verdicts, and old work isn't undone by it."""

import copy
import json
from pathlib import Path

import pytest
from annobib.briefs import brief
from annobib.entries import parts_of
from annobib.project import Project
from annobib.statements import numbered, ranges, sentences, statements
from pits import KEY, as_of_old, hand_in, kept, number_of, outcomes, read, written

SAID = "The source never says how the pits were chosen. It counts forty (page_index 0)."
SUPPORTED = {"part": "caution", "verdict": "SUPPORTED"}


# -- Splitting and numbering ------------------------------------------------


def test_a_text_is_split_where_its_sentences_end() -> None:
    text = "Smith et al. found 3.5 m. It is so (Fig. 2). “Was it?” Yes, i.e. No. 4.\n\nNew one"
    assert sentences(text) == [
        "Smith et al. found 3.5 m.",
        "It is so (Fig. 2).",
        "“Was it?”",
        "Yes, i.e. No. 4.",
        "New one",
    ]


@pytest.mark.parametrize("text", ["One. Two! Three? 4 is a number. “Five.” Six", "- a\n- b", "x"])
def test_no_word_is_lost_in_splitting(text) -> None:
    assert " ".join(sentences(text)).split() == text.split()


def test_all_prose_is_numbered_and_nothing_else(entry) -> None:
    entry["warning"] = "A table is garbled. Look at it."
    found = statements(parts_of(entry))
    assert [one.number for one in found] == list(range(1, len(found) + 1))
    fields = {(one.part, one.field) for one in found}
    assert {("summary", ""), ("positioning", ""), ("warning", "")} <= fields
    assert {("key_point_3", "paraphrase"), ("key_point_3", "relevance")} <= fields
    assert {("further_point_1", "paraphrase"), ("framing_hook", "note")} <= fields
    assert sum(one.part == "warning" for one in found) == 2
    assert not {part for part, _ in fields} & {"cluster"}
    assert not {field for _, field in fields} & {"quote", "stance", "section", "page_index"}


def test_what_is_shown_has_every_word_of_the_draft(entry) -> None:
    entry["key_points"][0].update(section="2.1 Results", relevance="It bears. On two things.")
    shown = "\n".join(line for lines in numbered(parts_of(entry)).values() for line in lines)
    for part in parts_of(entry).values():
        for value in part.values() if isinstance(part, dict) else [part]:
            words = str(value).split()
            assert all(word in shown for word in words)
    assert "stance: supports" in shown and "section: 2.1 Results" in shown
    assert "digging" in shown


def test_numbers_are_told_as_ranges() -> None:
    assert ranges({9, 3, 7, 8}) == "3, 7 to 9" and ranges([]) == ""


# -- The reviewer -----------------------------------------------------------


def test_the_reviewer_sees_the_numbers_that_it_has_to_answer(project, entry) -> None:
    hand_in(project, "draft", entry)
    text = brief(project, "review", KEY)[0]
    for one in statements(parts_of(entry)):
        assert text.count(f"[{one.number}] {one.text}") == 1


def changed(project, review, change):
    """Hand in a review whose outcomes were changed, and return what is said of it."""
    made = outcomes(project, review)
    change(made)
    answer = {"parts": review, "sentences": made}
    state = project.submit(KEY, "review", project.look(KEY).token, answer)
    assert state.step == "review" and state.problems
    return "; ".join(state.problems)


@pytest.mark.parametrize(
    ("change", "said"),
    [
        (lambda m: m.pop(2), "no outcome for these sentences: 3"),
        (lambda m: m.clear(), "no outcome for these sentences: 1 to "),
        (lambda m: m.append(dict(m[0])), "more than one outcome for these sentences: 1"),
        (lambda m: m.append({**m[0], "number": 99}), "no sentences with these numbers: 99"),
        (lambda m: m[1].update(outcome="fine"), "is one of stands, fault, own, and not fine"),
        (lambda m: m[1].pop("page_index"), "without the page_index of a page"),
        (lambda m: m[1].update(page_index=7), "without the page_index of a page"),
        (lambda m: m[1].update(page_index="0"), "'page_index' is not a number"),
        (lambda m: m[1].update(number=True), "'number' is not a number"),
        (lambda m: m[1].update(more=1), "'more' that isn't known"),
        (lambda m: m[0].update(outcome="fault"), "summary is SUPPORTED, but a fault was found"),
    ],
)
def test_outcomes_that_are_turned_down(change, said, project, entry, review) -> None:
    hand_in(project, "draft", entry)
    assert said in changed(project, review, change)


@pytest.mark.parametrize("given", [{}, {"sentences": None}, {"sentences": "all stand"}])
def test_a_review_without_outcomes_is_turned_down(given, project, entry, review) -> None:
    hand_in(project, "draft", entry)
    answer = {"parts": review, **given}
    state = project.submit(KEY, "review", project.look(KEY).token, answer)
    assert state.step == "review" and "sentence" in " ".join(state.problems)


def test_a_part_at_fault_needs_a_sentence_at_fault(project, entry, review) -> None:
    hand_in(project, "draft", entry)
    review[0].update(verdict="OVERREACH", note="n", change="c")

    def all_stand(made):
        made[0].update(outcome="stands", page_index=0)

    assert "summary is OVERREACH, but none of its sentences" in changed(project, review, all_stand)


def test_a_point_can_be_at_fault_without_a_sentence(project, entry, review) -> None:
    """In its quotation, or in its stance, which have no number."""
    hand_in(project, "draft", entry)
    given = {"verdict": "OVERREACH", "note": "n", "fields": ["stance"], "change": "extends"}
    review[number_of("key_point_1", review)].update(given)
    all_stand = [{**one, "outcome": "stands", "page_index": 0} for one in outcomes(project, review)]
    assert hand_in(project, "review", {"parts": review, "sentences": all_stand}).step == "correct"


def test_the_field_of_a_faulty_sentence_has_to_be_named(project, entry, asked) -> None:
    """The corrector can't touch any other."""
    hand_in(project, "draft", entry)
    (relevance,) = [
        one.number
        for one in statements(parts_of(entry))
        if (one.part, one.field) == ("key_point_2", "relevance")
    ]

    def also(made):
        made[relevance - 1] = {"number": relevance, "outcome": "fault"}

    assert "a fault was found in its relevance, so 'fields'" in changed(project, asked, also)


def test_what_says_nothing_of_the_source_needs_no_page(project, entry, review) -> None:
    hand_in(project, "draft", entry)
    made = [{"number": one["number"], "outcome": "own"} for one in outcomes(project, review)]
    assert hand_in(project, "review", {"parts": review, "sentences": made}).step == "done"


def test_the_reader_is_told_how_many_sentences_there_were(project, folder, entry, review) -> None:
    hand_in(project, "draft", entry)
    hand_in(project, "review", review)
    count = len(statements(parts_of(entry)))
    assert f"each of the draft's {count} sentences" in written(folder).read_text(encoding="utf-8")


# -- The last reader --------------------------------------------------------


def test_it_reads_a_caution_even_when_nothing_was_corrected(use, folder, entry, review) -> None:
    read(use, "draft")
    use("submit_draft", entry=entry)
    read(use, "review")
    use("submit_review", parts=review, caution=SAID)
    assert Project(folder).advance(KEY).step == "reread" and not written(folder).exists()
    text = use("brief", role="reread")
    assert "[1] The source never says how the pits were chosen." in text and "[2] It counts" in text
    assert "Nobody has checked it" in text and "WHAT A REVIEWER SAID" not in text
    assert "you haven't read any page" in use("submit_reading", parts=[SUPPORTED], fails=True)
    use("read_pages", first=0, last=0)
    assert use("submit_reading", parts=[SUPPORTED]).startswith("ACCEPTED")
    assert Project(folder).advance(KEY).step == "done"


def test_a_caution_that_it_doubts_is_left_to_the_user(project, folder, entry, review) -> None:
    hand_in(project, "draft", entry)
    hand_in(project, "review", {"parts": review, "caution": SAID})
    doubt = {"part": "caution", "verdict": "UNSUPPORTED", "note": "Page_index 0 says how."}
    state = hand_in(project, "reread", [doubt])
    assert state.step == "done" and "for you to decide: caution" in state.remarks
    text = written(folder).read_text(encoding="utf-8")
    to_decide = text.split("## For you to decide")[1].split("## A caution")[0]
    assert "- **Caution:** the second agent gave it, and the second reading calls it" in to_decide
    assert "Another agent read this against the source, and calls it unsupported" in text


def test_it_answers_for_every_sentence_as_well(
    project, folder, entry, asked, correction, reading
) -> None:
    hand_in(project, "draft", entry)
    hand_in(project, "review", {"parts": asked, "caution": SAID})
    correction["changes"][0]["value"] = "Three were empty. That is of forty."
    hand_in(project, "correct", correction)
    parts = [*reading, SUPPORTED]
    made = outcomes(project, parts)
    assert len(made) == 5  # two in the paraphrase, one in the relevance, and two in the caution
    state = hand_in(project, "reread", {"parts": parts, "sentences": made[:-1]})
    assert state.step == "reread" and "no outcome for these sentences: 5" in state.problems
    assert hand_in(project, "reread", parts).step == "done"
    account = written(folder).read_text(encoding="utf-8").split("## How this was checked")[1]
    assert "were read once more by another agent: of 1 parts, 1 supported" in account


def test_without_a_second_reading_nobody_reads_the_caution(folder, entry, review) -> None:
    settings = folder / "annotated-bibliography.toml"
    settings.write_text("reread = false\n" + settings.read_text())
    project = Project(folder)
    project.prepare(KEY)
    hand_in(project, "draft", entry)
    assert hand_in(project, "review", {"parts": review, "caution": SAID}).step == "done"
    assert "No other agent checked this." in written(folder).read_text(encoding="utf-8")


# -- Work from before 0.2.0 -------------------------------------------------


def test_an_entry_finished_before_0_2_0_stays_finished(
    project, folder, entry, asked, correction, reading
) -> None:
    hand_in(project, "draft", entry)
    as_of_old(project, "review", {"parts": asked, "caution": SAID})
    hand_in(project, "correct", correction)
    assert "how the pits" not in brief(project, "reread", KEY)[0]
    as_of_old(project, "reread", reading)
    assert Project(folder).advance(KEY).step == "done"
    text = written(folder).read_text(encoding="utf-8")
    assert "No other agent checked this." in text and "Sentence by sentence" not in text


@pytest.mark.parametrize("answer", [lambda r: r, lambda r: {"parts": r, "caution": SAID}])
def test_so_does_one_without_a_correction(answer, project, folder, entry, review) -> None:
    hand_in(project, "draft", entry)
    as_of_old(project, "review", answer(review))
    assert Project(folder).advance(KEY).step == "done"


def test_a_complete_review_outlives_another_way_of_splitting(
    project, folder, entry, review, monkeypatch
) -> None:
    """A later version may split a text otherwise. The work was done, and stays so."""
    hand_in(project, "draft", entry)
    hand_in(project, "review", {"parts": review, "caution": SAID})
    hand_in(project, "reread", [SUPPORTED])
    monkeypatch.setattr("annobib.entries.statements", lambda parts: [])
    assert Project(folder).advance(KEY).step == "done"


def test_a_kept_review_is_still_looked_at(project, folder, entry, review) -> None:
    """Its verdicts and its shape are checked each time, as ever."""
    hand_in(project, "draft", entry)
    hand_in(project, "review", review)
    file = kept(folder, "review")
    given = json.loads(file.read_text())
    damaged = copy.deepcopy(given)
    damaged["answer"]["parts"].pop()
    file.write_text(json.dumps(damaged))
    assert Project(folder).look(KEY).step == "review"
    given["answer"]["sentences"] = "all stand"
    file.write_text(json.dumps(given))
    assert Project(folder).look(KEY).step == "review"


# -- The agents -------------------------------------------------------------


def test_all_agents_work_at_the_level_that_was_tested() -> None:
    """Without a level of their own they would take the session's, which nobody would notice."""
    agents = sorted((Path(__file__).parent.parent / "agents").glob("*.md"))
    assert len(agents) == 4
    for agent in agents:
        head = agent.read_text(encoding="utf-8").split("---")[1].splitlines()
        assert "effort: high" in head and "model: opus" in head, agent.name
