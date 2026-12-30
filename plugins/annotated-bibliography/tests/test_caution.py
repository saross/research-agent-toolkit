"""A reviewer's caution about the source as a whole reaches the reader, and vouches for nothing."""

import json
from pathlib import Path

import pytest
from annobib.briefs import brief
from annobib.project import Project
from annobib.server import described
from pits import KEY, SENTENCES, hand_in, kept, read, written

SAID = "The source never says how the pits on page_index 0 were chosen."
HEADING = "## A caution from the second agent"


SUPPORTED = [{"part": "caution", "verdict": "SUPPORTED"}]


def finished(folder) -> str:
    """Return the written entry of a source, once the last reader has supported a caution."""
    project = Project(folder)
    if project.advance(KEY).step == "reread":
        hand_in(project, "reread", SUPPORTED)
    assert Project(folder).advance(KEY).step == "done"
    return written(folder).read_text(encoding="utf-8")


def test_it_stands_at_the_top_of_the_entry(use, folder, entry, review) -> None:
    read(use, "draft")
    use("submit_draft", entry=entry)
    read(use, "review")
    said = use("submit_review", parts=review, caution=SAID)
    assert said.startswith("ACCEPTED")
    text = finished(folder)
    assert text.index(HEADING) < text.index("## Summary")
    above = text.split(HEADING)[1].split("## Summary")[0]
    assert "The source never says how the pits on page 1 were chosen." in above
    assert "Another agent read this against the source, and supports it. A program looked" in above
    assert text.count("were chosen") == 1


def test_its_numbers_stay_as_they_are(project, folder, entry, review) -> None:
    """The page is counted as a reader does, and nothing else is."""
    hand_in(project, "draft", entry)
    said = "On page_index 0, 12 of 15 pits were empty."
    hand_in(project, "review", {"parts": review, "caution": said})
    assert "\nOn page 1, 12 of 15 pits were empty.\n" in finished(folder)


def test_an_entry_that_the_user_changed(project, folder, entry, review) -> None:
    """The run command isn't sent to an entry that doesn't have it."""
    hand_in(project, "draft", entry)
    hand_in(project, "review", {"parts": review, "caution": SAID})
    written(folder).write_text("My own words.")
    state = Project(folder).advance(KEY)
    assert "changed by hand" in " ".join(state.remarks)
    assert "caution" not in " ".join(state.remarks)


def test_it_comes_after_what_the_user_has_to_decide(project, folder, entry, review) -> None:
    hand_in(project, "draft", entry)
    review[0].update(verdict="NOT CHECKABLE", note="It rests on another paper.")
    hand_in(project, "review", {"parts": review, "caution": SAID})
    state = hand_in(project, "reread", SUPPORTED)
    assert "for you to decide: summary" in state.remarks  # the run command asks the user about it
    text = finished(folder)
    assert text.index("## For you to decide") < text.index(HEADING) < text.index("## Summary")


def test_the_run_is_told_that_there_is_one_and_not_what_it_says(project, entry, review) -> None:
    """It stands in one place, the entry, from which the run command gives it to the user."""
    hand_in(project, "draft", entry)
    hand_in(project, "review", {"parts": review, "caution": SAID})
    state = hand_in(project, "reread", SUPPORTED)
    (remark,) = [it for it in state.remarks if "caution" in it]
    assert "top of the entry" in remark
    assert not [it for it in state.remarks if "chosen" in it]


@pytest.mark.parametrize("caution", ["", "  \n", None])
def test_without_one_nothing_is_said(caution, use, folder, entry, review) -> None:
    read(use, "draft")
    use("submit_draft", entry=entry)
    read(use, "review")
    more = {} if caution is None else {"caution": caution}
    assert use("submit_review", parts=review, **more).startswith("ACCEPTED")
    assert "caution" not in finished(folder).lower()
    assert not [it for it in Project(folder).advance(KEY).remarks if "caution" in it]
    assert set(json.loads(kept(folder, "review").read_text())["answer"]) == {"parts", "sentences"}


@pytest.mark.parametrize(
    ("caution", "said"),
    [
        ("It calls them “sacred pits of the king”.", "caution: “sacred pits of the king”"),
        (["x"], "'caution' is not the right type"),
        ({"text": "x"}, "'caution' is not the right type"),
        (5, "'caution' is not the right type"),
    ],
)
def test_one_that_is_turned_down(caution, said, use, folder, entry, review) -> None:
    read(use, "draft")
    use("submit_draft", entry=entry)
    read(use, "review")
    answer = use("submit_review", parts=review, caution=caution)
    assert answer.startswith("TURNED DOWN") and said in answer
    assert Project(folder).advance(KEY).step == "review"


def test_it_may_quote_the_source_and_the_draft(project, entry, review) -> None:
    hand_in(project, "draft", entry)
    quoting = f"“{SENTENCES[0]}” is all it says, and “It stands close to us” rests on that."
    assert hand_in(project, "review", {"parts": review, "caution": quoting}).step == "reread"


def test_it_does_not_stand_for_a_verdict(project, entry, review) -> None:
    hand_in(project, "draft", entry)
    state = hand_in(project, "review", {"parts": review[1:], "caution": SAID})
    assert state.step == "review" and f"{review[0]['part']} has no verdict" in state.problems


@pytest.mark.parametrize(
    "answer",
    [
        {"caution": SAID},
        {"parts": "x", "caution": SAID},
        {"parts": [], "caution": SAID, "more": 1},
        {},
    ],
)
def test_a_review_of_another_shape(answer, project, entry) -> None:
    hand_in(project, "draft", entry)
    state = hand_in(project, "review", answer)
    assert state.step == "review" and state.problems


def test_it_goes_through_a_correction(project, folder, entry, asked, correction, reading) -> None:
    """The corrector isn't told of it. The last reader is, and judges it with the parts."""
    hand_in(project, "draft", entry)
    hand_in(project, "review", {"parts": asked, "caution": SAID})
    assert "how the pits" not in brief(project, "correct", KEY)[0]
    hand_in(project, "correct", correction)
    assert "how the pits" in brief(project, "reread", KEY)[0]
    assert "caution has no verdict" in hand_in(project, "reread", reading).problems
    hand_in(project, "reread", [*reading, *SUPPORTED])
    text = finished(folder)
    assert HEADING in text and "Three of the forty pits were empty." in text


def test_another_caution_is_another_review(project, folder, entry, asked, correction) -> None:
    """What comes after a review is bound to all of it."""
    hand_in(project, "draft", entry)
    hand_in(project, "review", {"parts": asked, "caution": SAID})
    hand_in(project, "correct", correction)
    file = kept(folder, "review")
    file.write_text(file.read_text().replace("never says", "says"))
    assert Project(folder).look(KEY).step == "correct"


def test_what_it_says_does_nothing_in_the_entry(project, folder, entry, review) -> None:
    hand_in(project, "draft", entry)
    bad = "Mind this.\n\n## Key points\n\n![x](http://a.b/c) <img src=x>"
    hand_in(project, "review", {"parts": review, "caution": bad})
    text = finished(folder)
    assert text.count("\n## Key points") == 1
    assert "![x]" not in text and " <img" not in text


def test_a_damaged_one_is_noticed(project, folder, entry, review) -> None:
    """Everything is checked again whenever the entry is looked at."""
    hand_in(project, "draft", entry)
    hand_in(project, "review", {"parts": review, "caution": SAID})
    finished(folder)
    file = kept(folder, "review")
    file.write_text(file.read_text().replace("The source never", "The “first of the kings” never"))
    state = Project(folder).advance(KEY)
    assert state.step == "review" and "first of the kings" in state.problems[0]
    assert written(folder).read_text().startswith("> **This entry no longer stands.**")


def test_the_reviewer_is_offered_it_and_need_not_use_it() -> None:
    (tool,) = [it for it in described() if it["name"] == "submit_review"]
    form = tool["inputSchema"]
    assert form["properties"]["caution"]["type"] == "string"
    assert form["required"] == ["ticket", "sentences", "parts"]
    assert "source as a whole" in form["properties"]["caution"]["description"]
    assert "a caution about the source as a whole" in tool["description"]


def test_the_agent_and_the_run_command_are_told_of_it() -> None:
    plugin = Path(__file__).parent.parent
    assert "in `caution`" in (plugin / "agents" / "reviewer.md").read_text(encoding="utf-8")
    orders = (plugin / "commands" / "run.md").read_text(encoding="utf-8")
    assert "each caution about a source as a whole" in orders
