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


@pytest.mark.parametrize(
    ("text", "count"),
    [
        ("Ямите са сто. Едната е празна. Няма дата.", 3),
        ("Οι λάκκοι είναι δέκα. Ένας είναι κενός.", 2),
        ("Es waren zehn. Ähnlich viele lagen dort.", 2),
        ("Il y en a dix. Étant vides, ils n'ont pas de date.", 2),
        ("Ten pits.\n- One was empty.\n- Two were not.", 3),
        ("It is so. *Only* one was empty. **Three** were not.", 3),
        ("It is *so.* Then it ended.", 2),
        ("They dug by hand. it is written so.", 1),  # a stop that ends no sentence
        ("Found by J. Smith and A. Ash, pp. 3 ff.", 1),
        ("See Fig. 2, Tab. 3, and Eq. 4 of Smith et al. for these.", 1),
        ("One paragraph\n\nand another", 2),
    ],
)
def test_other_languages_lists_and_abbreviations(text, count) -> None:
    """One too few would let two sentences share an outcome."""
    assert len(sentences(text)) == count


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
        (lambda m: m.append({"number": 99, "outcome": "fault"}), "with these numbers: 99"),
        (lambda m: m[2].update(outcome="own"), "a paraphrase says something of the source: 3"),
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


def test_a_part_can_mislead_while_each_of_its_sentences_stands(project, entry, review) -> None:
    """By what it leaves out. A sentence that is true must not have to be called a fault for it."""
    hand_in(project, "draft", entry)
    given = outcomes(project, review)
    review[0].update(verdict="OVERREACH", note="It leaves out the ditches.", change="Add them.")
    assert hand_in(project, "review", {"parts": review, "sentences": given}).step == "correct"


def test_a_point_can_be_at_fault_without_a_sentence(project, entry, review) -> None:
    """In its quotation, or in its stance, which have no number."""
    hand_in(project, "draft", entry)
    given = {"verdict": "OVERREACH", "note": "n", "fields": ["stance"], "change": "extends"}
    review[number_of("key_point_1", review)].update(given)
    all_stand = [{**one, "outcome": "stands", "page_index": 0} for one in outcomes(project, review)]
    assert hand_in(project, "review", {"parts": review, "sentences": all_stand}).step == "correct"


def test_every_problem_is_told_at_once(project, entry, review) -> None:
    """An agent that is told of one at a time needs as many tries."""
    hand_in(project, "draft", entry)
    review.pop()
    said = changed(project, review, lambda made: made.pop(0))
    assert "framing_hook has no verdict" in said and "no outcome for these sentences: 1" in said


def test_a_field_that_is_no_name_is_told_so(project, entry, asked) -> None:
    hand_in(project, "draft", entry)
    asked[number_of("key_point_2", asked)]["fields"] = [["paraphrase"]]
    state = project.submit(
        KEY, "review", project.look(KEY).token, {"parts": asked, "sentences": []}
    )
    assert "key_point_2 has no field ['paraphrase']" in state.problems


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
    made = outcomes(project, review)
    made[0] = {"number": 1, "outcome": "own"}
    assert hand_in(project, "review", {"parts": review, "sentences": made}).step == "done"


def test_the_reader_is_told_what_became_of_the_sentences(finish, folder, entry) -> None:
    finish()
    count = len(statements(parts_of(entry)))
    text = written(folder).read_text(encoding="utf-8")
    assert f"each of the {count} numbered sentences of the draft: {count - 1} stand" in text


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
    assert "page_index 0 is left" in use("submit_reading", parts=[SUPPORTED], fails=True)
    use("read_pages")
    assert use("submit_reading", parts=[SUPPORTED]).startswith("ACCEPTED")
    assert Project(folder).advance(KEY).step == "done"


def test_a_caution_that_it_doubts_is_left_to_the_user(project, folder, entry, review) -> None:
    hand_in(project, "draft", entry)
    hand_in(project, "review", {"parts": review, "caution": SAID})
    doubt = {"part": "caution", "verdict": "UNSUPPORTED", "note": "Page_index 0 says how."}
    state = hand_in(project, "reread", [doubt])
    assert state.step == "done" and "for you to decide: caution" in state.remarks
    text = written(folder).read_text(encoding="utf-8")
    to_decide = text.split("## For you to decide")[1].split("## Summary")[0]
    assert "- **Caution:** “The source never says how the pits were chosen." in to_decide
    assert "the second reading calls it unsupported: Page_index 0 says how." in to_decide
    assert "## A caution" not in text and text.count("never says how the pits") == 1
    assert not [remark for remark in state.remarks if "at the top" in remark]


@pytest.fixture
def three_pages(folder):
    """The source, with two more pages."""
    project = Project(folder)
    project.prepare(KEY)
    snapshot = project.snapshot(KEY)
    first = snapshot["pages"][0]
    more = [{**first, "page_index": n, "text": f"More of it, on page {n}. " * 40} for n in (1, 2)]
    project.keep_snapshot(KEY, {**snapshot, "pages": [first, *more]})
    return project


def test_a_caution_is_judged_by_one_who_was_given_the_whole_source(
    use, three_pages, entry, review
) -> None:
    """It is about the source as a whole, and often says what that never does."""
    hand_in(three_pages, "draft", entry)
    hand_in(three_pages, "review", {"parts": review, "caution": SAID})
    use("brief", role="reread")
    use("read_pages", first=0, last=0)
    assert "page_index 1 to 2 is left" in use("submit_reading", parts=[SUPPORTED], fails=True)
    use("read_pages", first=1)
    assert use("submit_reading", parts=[SUPPORTED]).startswith("ACCEPTED")


def test_nothing_stands_by_a_page_that_the_last_reader_was_not_given(
    use, three_pages, entry, asked, correction, reading
) -> None:
    for step, answer in (("draft", entry), ("review", asked), ("correct", correction)):
        hand_in(three_pages, step, answer)
    use("brief", role="reread")
    use("read_pages", first=0, last=0)
    made = outcomes(three_pages, reading)
    made[0]["page_index"] = 2
    said = use("submit_reading", parts=reading, sentences=made, fails=True)
    assert "page_index 2 is left" in said
    use("read_pages", first=2, last=2)
    assert use("submit_reading", parts=reading, sentences=made).startswith("ACCEPTED")


@pytest.mark.parametrize("sentences", [5, "x", None, [3], [{}], [{"outcome": "stands"}]])
def test_outcomes_of_another_shape_do_not_stop_the_server(
    sentences, use, three_pages, entry, asked, correction, reading
) -> None:
    for step, answer in (("draft", entry), ("review", asked), ("correct", correction)):
        hand_in(three_pages, step, answer)
    read(use, "reread")
    said = use("submit_reading", parts=reading, sentences=sentences)
    assert said.startswith("TURNED DOWN")


def test_a_fault_in_a_caution_is_not_passed_over(project, entry, review) -> None:
    hand_in(project, "draft", entry)
    hand_in(project, "review", {"parts": review, "caution": SAID})
    made = [{"number": n, "outcome": "fault"} for n in (1, 2)]
    state = hand_in(project, "reread", {"parts": [SUPPORTED], "sentences": made})
    assert "caution is SUPPORTED, but a fault was found in it: sentence 1 to 2" in state.problems


def test_the_last_reader_may_quote_the_caution(project, entry, review) -> None:
    hand_in(project, "draft", entry)
    hand_in(project, "review", {"parts": review, "caution": SAID})
    note = "“never says how the pits were chosen” is wrong: page_index 0 does."
    doubt = {"part": "caution", "verdict": "UNSUPPORTED", "note": note}
    assert hand_in(project, "reread", [doubt]).step == "done"


def test_without_a_correction_the_account_speaks_of_none(project, folder, entry, review) -> None:
    hand_in(project, "draft", entry)
    hand_in(project, "review", {"parts": review, "caution": SAID})
    hand_in(project, "reread", [SUPPORTED])
    assert "parts it asked to change" not in written(folder).read_text(encoding="utf-8")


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


@pytest.mark.parametrize("step", ["review", "reading"])
def test_a_kept_answer_that_lost_its_end_does_not_pass_for_a_whole_one(
    step, project, folder, entry, review
) -> None:
    """Whether or not somebody noted how many outcomes there were."""
    hand_in(project, "draft", entry)
    hand_in(project, "review", {"parts": review, "caution": SAID})
    if step == "reading":
        hand_in(project, "reread", [SUPPORTED])
    file = kept(folder, step)
    given = json.loads(file.read_text())
    assert given["made"]["sentences"] == len(given["answer"]["sentences"]) > 1
    given["answer"]["sentences"] = given["answer"]["sentences"][:1]
    wanted = {"review": "review", "reading": "reread"}[step]
    file.write_text(json.dumps(given))
    assert "outcomes, and had" in Project(folder).look(KEY).problems[0]
    del given["made"]["sentences"]
    file.write_text(json.dumps(given))
    assert Project(folder).look(KEY).step == wanted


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
    whole = given["answer"]["sentences"]
    stands = {"number": 1, "outcome": "stands", "page_index": 0}
    bare, other = {"number": 1, "outcome": "stands"}, {**stands, "outcome": "x"}
    gone = [*whole[:-1], {**whole[-1], "page_index": 7}]
    damages = ("all stand", [{}], whole[1:], [*whole, whole[0]], [other], [bare], gone)
    for damage in (*damages, whole[:-1], whole[:1]):
        given["answer"]["sentences"] = damage
        file.write_text(json.dumps(given))
        assert Project(folder).look(KEY).step == "review", damage
    given["answer"]["sentences"] = whole
    file.write_text(json.dumps(given))
    assert Project(folder).look(KEY).step == "done"


# -- The agents -------------------------------------------------------------


def test_all_agents_work_at_the_level_that_was_tested() -> None:
    """Without a level of their own they would take the session's, which nobody would notice."""
    agents = sorted((Path(__file__).parent.parent / "agents").glob("*.md"))
    assert len(agents) == 4
    for agent in agents:
        head = agent.read_text(encoding="utf-8").split("---")[1].splitlines()
        assert "effort: high" in head and "model: opus" in head, agent.name
