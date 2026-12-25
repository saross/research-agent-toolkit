"""From the source's file to the rendered entry, one step at a time."""

import json
import os
from pathlib import Path

import pytest
from annobib.briefs import brief
from annobib.cli import main
from annobib.project import Project
from annobib.render import WITHDRAWN
from annobib.settings import ProblemError
from pits import KEY, hand_in, kept, written

# ---------------------------------------------------------------------------
# The steps
# ---------------------------------------------------------------------------


def test_the_steps_when_nothing_needs_changing(project, folder, entry, review) -> None:
    entry["warning"] = "Table 2 is\nmissing."
    review.insert(3, {"part": "warning", "verdict": "SUPPORTED"})
    assert hand_in(project, "draft", entry).step == "review"
    assert not written(folder).exists()
    assert hand_in(project, "review", review).step == "done"
    text = written(folder).read_text()
    assert text.startswith("# On Pits & Ditches\n")
    assert "> Most pits in the sample were dug in a single season.\n\n— page 1 of the file" in text
    assert "the 5 quotations above stand in the source's text" in text
    assert "of 9 parts, 9 supported" in text and "| Verdict |" not in text
    assert "warning about the text:** Table 2 is missing." in text
    assert "to decide" not in text


def test_the_steps_with_a_correction(finish, folder) -> None:
    finish()
    text = written(folder).read_text()
    assert "Three of the forty pits were empty." in text and "In other words, 2." not in text
    assert "The 1 parts it asked to change** were read once more" in text
    row = (
        "| Key point 2 | overreach | The source says three \\| not many. | corrected | supported |"
    )
    assert row in text


def test_without_a_second_reading_the_entry_says_so(folder, entry, asked, correction) -> None:
    settings = folder / "annotated-bibliography.toml"
    settings.write_text("reread = false\n" + settings.read_text())
    project = Project(folder)
    project.prepare(KEY)
    for step, answer in (("draft", entry), ("review", asked), ("correct", correction)):
        state = hand_in(project, step, answer)
    assert state.step == "done"
    assert "not read by anyone after that" in written(folder).read_text()


def test_what_the_agents_could_not_settle_comes_first(project, folder, entry, asked) -> None:
    declined = {"changes": [], "declined": [{"part": "key_point_2", "reason": "Page 0 says so."}]}
    doubt = [{"part": "key_point_2", "verdict": "OVERREACH", "note": "It was three of forty."}]
    for step, answer in (("draft", entry), ("review", asked), ("correct", declined)):
        hand_in(project, step, answer)
    state = hand_in(project, "reread", doubt)
    assert state.remarks == ("for you to decide: key_point_2",)
    text = written(folder).read_text()
    assert text.index("## For you to decide") < text.index("## Summary")
    assert "declined: Page 0 says so. The second reading calls the part overreach" in text
    project.write_index(project.states())
    index = (folder / "annotated-bibliography" / "index.md").read_text()
    assert f"## For you to decide\n\n- [`{KEY}`]({KEY}.md): key point 2\n" in index


def test_an_answer_that_is_turned_down_is_not_kept(project, folder, entry) -> None:
    bad = {**entry, "summary": "They write “no pit was ever dug by anyone”."}
    state = hand_in(project, "draft", bad)
    assert (state.step, len(state.problems)) == ("draft", 1)
    assert not list((folder / "annotated-bibliography" / "_work").glob("*.draft-*"))
    assert project.advance(KEY).problems == state.problems  # for the next agent's brief
    assert hand_in(project, "draft", entry).step == "review"
    assert project.advance(KEY).problems == ()


# ---------------------------------------------------------------------------
# An answer counts only for what it answers
# ---------------------------------------------------------------------------


def test_an_old_review_cannot_vouch_for_a_new_draft(finish, folder, entry, asked) -> None:
    """Not even when it is touched, or when nobody had noted what it was a review of."""
    project = finish()
    old = kept(folder, "review")
    old.write_text(old.read_text() + "\n")
    assert project.advance(KEY).step == "done"  # a blank line changes nothing
    draft = json.loads(kept(folder, "draft").read_text())
    draft["answer"]["summary"] = "Every pit was a grave. " * 80
    kept(folder, "draft").write_text(json.dumps(draft))
    state = project.advance(KEY)
    assert (state.step, state.problems) == ("review", ())
    assert written(folder).read_text().startswith(WITHDRAWN)


def test_the_same_words_can_be_a_new_answer(project, folder, entry, review) -> None:
    """A second entry that is sound throughout gets the very same review as the first."""
    hand_in(project, "draft", entry)
    assert hand_in(project, "review", review).step == "done"
    project.redo(KEY)
    entry["summary"] = "Better " * 320
    hand_in(project, "draft", entry)
    assert hand_in(project, "review", review).step == "done"
    assert "Better Better" in written(folder).read_text()


def test_an_answer_to_an_earlier_brief_is_refused(project, folder, entry, review) -> None:
    hand_in(project, "draft", entry)
    token = project.advance(KEY).token
    draft = json.loads(kept(folder, "draft").read_text())
    draft["answer"]["positioning"] = "It stands far from us."
    kept(folder, "draft").write_text(json.dumps(draft))
    with pytest.raises(ProblemError, match="has changed since your brief"):
        project.submit(KEY, "review", token, review)
    with pytest.raises(ProblemError, match="not at this step: next is 'review'"):
        project.submit(KEY, "draft", token, entry)


@pytest.mark.parametrize("answer", ["draft", "review", "correction", "reading"])
@pytest.mark.parametrize("text", ["{oops", "[]", "{}", '{"answer": {}, "made": {}}'])
def test_a_damaged_file_stops_at_its_own_step(answer, text, finish, folder) -> None:
    project = finish()
    kept(folder, answer).write_text(text)
    state = project.advance(KEY)
    steps = {"draft": "draft", "review": "review", "correction": "correct", "reading": "reread"}
    assert state.step == steps[answer] and state.problems


def test_a_name_that_is_given_twice_is_refused(finish, folder) -> None:
    project = finish()
    file = kept(folder, "review")
    twice = '"verdict": "UNSUPPORTED", "verdict": "SUPPORTED"'
    file.write_text(file.read_text().replace('"verdict": "SUPPORTED"', twice, 1))
    assert "given twice" in project.advance(KEY).problems[0]


# ---------------------------------------------------------------------------
# The source is part of the chain
# ---------------------------------------------------------------------------


def test_a_changed_source_starts_the_work_anew(finish, folder) -> None:
    """The quotations may all still be there, with their sense turned round."""
    finish()
    source = folder / "papers" / f"{KEY}.html"
    source.write_text(source.read_text().replace("Most pits", "Some say, wrongly: Most pits"))
    state = Project(folder).prepare(KEY)
    assert state.step == "draft"
    assert "has changed, so its text was taken out again" in state.remarks[0]
    assert written(folder).read_text().startswith(WITHDRAWN)


def test_a_file_with_the_same_text_changes_nothing(finish, folder) -> None:
    """A highlight in a PDF changes the file, and nothing that anybody read."""
    finish()
    before = written(folder).read_text()
    source = folder / "papers" / f"{KEY}.html"
    source.write_text(source.read_text().replace(". ", ".\n").replace("<p>", "<p class='x'>"))
    assert Project(folder).prepare(KEY).step == "done"
    assert written(folder).read_text() == before


def test_a_source_that_can_no_longer_be_read_or_found(finish, folder) -> None:
    finish()
    source = folder / "papers" / f"{KEY}.html"
    text = source.read_text()
    source.unlink()
    state = Project(folder).prepare(KEY)
    assert state.step == "done" and "can't be found now" in state.remarks[0]
    (folder / "papers" / f"{KEY}.pdf").write_bytes(b"%PDF-1.4 not really")
    state = Project(folder).prepare(KEY)
    assert state.step == "unreadable" and "can't be read" in state.problems[0]
    assert Project(folder).advance(KEY).step == "unreadable"  # the old text isn't used instead
    (folder / "papers" / f"{KEY}.pdf").unlink()
    source.write_text(text)
    assert Project(folder).prepare(KEY).step == "done"


def test_a_new_description_of_the_paper_is_pointed_out(finish, folder) -> None:
    """It throws no work away: whether the change matters is for the user."""
    finish()
    settings = folder / "annotated-bibliography.toml"
    settings.write_text(settings.read_text().replace("about pits", "about ditches"))
    project = Project(folder)
    state = project.advance(KEY)
    assert state.step == "done" and "description has changed" in state.remarks[0]
    assert "paper's description has changed" in written(folder).read_text()
    project.write_index([state])
    index = (folder / "annotated-bibliography" / "index.md").read_text()
    assert f"## Something has changed since\n\n- [`{KEY}`]({KEY}.md): The paper's desc" in index
    assert project.redo(KEY).step == "draft"
    assert len(list((folder / "annotated-bibliography" / "_work").glob("*.draft-*"))) == 1


def test_a_review_for_another_description_is_pointed_out(project, folder, entry, review) -> None:
    """Also when the paper has gone back to the first one since."""
    hand_in(project, "draft", entry)
    settings = folder / "annotated-bibliography.toml"
    first = settings.read_text()
    settings.write_text(first.replace("about pits", "about ditches"))
    hand_in(Project(folder), "review", review)
    settings.write_text(first)
    assert "description has changed" in Project(folder).advance(KEY).remarks[0]


@pytest.mark.parametrize(("old", "new"), [("On {Pits}", "Another {Work} on"), ("1234/pits", "9/x")])
def test_a_new_record_of_the_source_is_pointed_out(old, new, finish, folder) -> None:
    """The entry would else show one work's title over the reading of another."""
    finish()
    bibliography = folder / "refs.bib"
    bibliography.write_text(bibliography.read_text().replace(old, new))
    state = Project(folder).advance(KEY)
    assert state.step == "done" and "title or DOI in the bibliography" in state.remarks[0]
    assert "**Changed since:** The title or DOI" in written(folder).read_text()


def test_pictures_of_a_file_that_has_changed(project, folder, entry, review) -> None:
    """A figure can change, and the words stay the same."""
    hand_in(project, "draft", entry)
    token = project.look(KEY).token
    told = {"paper": project.paper, "pictures": [0, 4]}
    assert project.submit(KEY, "review", token, review, told).remarks == ()
    source = folder / "papers" / f"{KEY}.html"
    source.write_text(source.read_text() + "<!-- a new figure -->")
    state = Project(folder).prepare(KEY)
    assert state.step == "done" and "pictures of its pages (1, 5)" in state.remarks[-1]


def test_an_entry_may_quote_the_description_that_it_was_written_for(
    project, folder, entry, review
) -> None:
    entry["positioning"] = "It suits “a paper about pits”."
    hand_in(project, "draft", entry)
    settings = folder / "annotated-bibliography.toml"
    settings.write_text(settings.read_text().replace("about pits", "about ditches"))
    assert hand_in(Project(folder), "review", review).step == "done"


def test_a_scan_that_has_changed_waits_for_a_new_reading(finish, folder) -> None:
    """A highlight in it would otherwise put an empty text in the place of the one that was read."""
    project = finish()
    before = written(folder).read_text()
    snapshot = project.snapshot(KEY)
    project.keep_snapshot(KEY, {**snapshot, "scan": {"tool": "t"}})
    source = folder / "papers" / f"{KEY}.html"
    source.write_text("<p>.</p>")
    state = Project(folder).prepare(KEY)
    assert state.step == "unreadable" and f"Run annobib scan {KEY} again" in state.problems[0]
    assert Project(folder).advance(KEY).step == "unreadable"
    project.keep_snapshot(KEY, snapshot)  # as the new reading gives the same text
    assert project.advance(KEY).step == "done" and written(folder).read_text() == before


def test_a_cluster_that_is_gone_can_be_mended(finish, folder) -> None:
    finish()
    settings = folder / "annotated-bibliography.toml"
    settings.write_text(settings.read_text().replace('"digging"', '"dug"'))
    project = Project(folder)
    text, _ = brief(project, "draft", KEY)
    assert "TURNED DOWN:\n- the cluster 'digging' is not one of the paper's" in text
    assert '"cluster": "digging"' in text  # with the draft, so that it needn't be made again


# ---------------------------------------------------------------------------
# What the user did by hand stays
# ---------------------------------------------------------------------------


def test_an_entry_that_was_changed_by_hand_is_left_alone(finish, folder) -> None:
    project = finish()
    mine = written(folder).read_text() + "\nMy own note.\n"
    written(folder).write_text(mine)
    assert "changed by hand, so it was left alone" in str(project.advance(KEY).remarks)
    state = project.redo(KEY)
    assert "changed by hand, and no longer stands" in state.remarks[0]
    assert written(folder).read_text() == mine


def test_a_note_of_the_users_survives_a_new_entry(finish, folder, entry, review) -> None:
    project = finish()
    project.redo(KEY)
    mine = "My own text."
    written(folder).write_text(mine)
    hand_in(project, "draft", entry)
    state = hand_in(project, "review", review)
    assert state.step == "done" and "it was left alone" in state.remarks[-1]
    assert written(folder).read_text() == mine
    written(folder).unlink()
    assert project.advance(KEY).remarks == ()
    assert written(folder).read_text().startswith("# On Pits")


def test_a_withdrawn_entry_comes_back_when_it_stands_again(finish, folder) -> None:
    project = finish()
    before, answer = written(folder).read_text(), kept(folder, "reading")
    away = answer.rename(answer.with_suffix(".away"))
    assert project.advance(KEY).step == project.advance(KEY).step == "reread"
    assert written(folder).read_text().count("no longer stands") == 1
    away.rename(answer)
    assert project.advance(KEY).step == "done"
    assert written(folder).read_text() == before


# ---------------------------------------------------------------------------
# Sources, briefs, and the command line
# ---------------------------------------------------------------------------


def test_sources_without_text_or_file(folder: Path) -> None:
    project = Project(folder)
    assert project.prepare("cole2019").step == "missing"
    (folder / "papers" / "cole2019.html").write_text("<p> </p><script>var hidden = 1</script>")
    state = Project(folder).prepare("cole2019")
    assert (state.step, "probably a scan" in state.problems[0]) == ("unreadable", True)


def test_the_page_text_never_reaches_git(project, folder: Path) -> None:
    work = folder / "annotated-bibliography" / "_work"
    assert "*" in (work / ".gitignore").read_text().splitlines()


def test_a_citekey_that_would_overwrite_the_index(folder: Path) -> None:
    bibliography = folder / "refs.bib"
    bibliography.write_text(bibliography.read_text().replace("cole2019", "Index"))
    with pytest.raises(ProblemError, match="the citekey 'index'"):
        Project(folder)


def test_one_damaged_source_does_not_stop_the_others(finish, folder) -> None:
    project = finish()
    (folder / "annotated-bibliography" / "_work" / "cole2019.source.json").write_text("{oops")
    states = project.states()
    assert [state.step for state in states] == ["done", "unreadable"]
    assert "is damaged" in states[1].problems[0]


@pytest.mark.parametrize("name", ["source", "record"])
def test_a_damaged_note_of_our_own(name: str, finish, folder) -> None:
    project = finish()
    file = folder / "annotated-bibliography" / "_work" / f"{KEY}.{name}.json"
    for text in ("{oops", "[]", '{"pages": 3}'):
        file.write_text(text)
        assert [state.citekey for state in project.states()] == [KEY, "cole2019"]
        assert [project.prepare(key).citekey for key in project.bibliography] == [KEY, "cole2019"]


def test_the_entry_of_a_damaged_source_no_longer_stands(finish, folder) -> None:
    project = finish()
    (folder / "annotated-bibliography" / "_work" / f"{KEY}.source.json").write_text("{oops")
    assert project.advance(KEY).step == "unreadable"
    assert written(folder).read_text().startswith(WITHDRAWN)


def test_looking_changes_nothing(finish, folder) -> None:
    project = finish()
    answer, before = kept(folder, "reading"), written(folder).read_text()
    answer.rename(answer.with_suffix(".away"))
    assert project.look(KEY).step == "reread"
    brief(project, "reread", KEY)
    assert written(folder).read_text() == before


def test_an_entry_that_is_no_longer_text(finish, folder) -> None:
    project = finish()
    written(folder).write_bytes(b"caf\xe9 \xff")
    assert "damaged" in project.advance(KEY).problems[0]
    assert written(folder).read_bytes() == b"caf\xe9 \xff"


def test_a_source_that_may_not_be_opened(folder) -> None:
    source = folder / "papers" / f"{KEY}.html"
    source.chmod(0)
    if os.access(source, os.R_OK):
        pytest.skip("this user can open anything")
    states = [Project(folder).prepare(key) for key in (KEY, "cole2019")]
    assert states[0].step == "missing" and "can't be opened" in states[0].problems[0]


def test_a_list_of_the_users_own_is_not_overwritten(project, folder) -> None:
    index = folder / "annotated-bibliography" / "index.md"
    index.write_text("# My notes\n")
    with pytest.raises(ProblemError, match="Move it away"):
        project.write_index(project.states())
    assert index.read_text() == "# My notes\n"


def test_the_briefs_give_each_agent_its_part(project, entry, asked, correction) -> None:
    first, _ = brief(project, "draft", KEY)
    for wanted in ("A paper about pits.", "- digging", "page_index 0 to 0", "quotation marks"):
        assert wanted in first
    hand_in(project, "draft", entry)
    second, _ = brief(project, "review", KEY)
    assert "- summary\n- positioning\n- cluster\n- key_point_1 (fields: quote, " in second
    assert "Ada Ash wrote this source, and is an author" in second
    hand_in(project, "review", asked)
    third, _ = brief(project, "correct", KEY)
    assert "- key_point_2 (OVERREACH), in: paraphrase" in third
    assert "CHANGE: Say three of forty." in third
    hand_in(project, "correct", correction)
    fourth, _ = brief(project, "reread", KEY)
    assert "Three of the forty pits were empty." in fourth and "In other words, 2." in fourth
    assert "key_point_1" not in fourth
    with pytest.raises(ProblemError, match="next is 'reread'"):
        brief(project, "review", KEY)


def test_the_command_line(finish, folder: Path, capsys) -> None:
    def run(*arguments: str) -> tuple[int, str, str]:
        status = main(["--project", str(folder), *arguments])
        captured = capsys.readouterr()
        return status, captured.out, captured.err

    status, out, _ = run("prepare")
    assert status == 0 and "-- 2 source(s): 1 missing, 1 draft" in out
    finish()
    assert run("check", KEY)[0] == 0
    states = json.loads(run("status", "--json")[1])
    assert [state["step"] for state in states] == ["done", "missing"]
    assert set(states[0]) == {"citekey", "step", "problems", "remarks"}
    assert run("index")[0] == 0
    index = (folder / "annotated-bibliography" / "index.md").read_text()
    assert "1 of 2 sources have an entry." in index
    assert f"## digging\n\n- [`{KEY}`]({KEY}.md): Ash, Ada & Birch, Ben (2020)" in index
    assert "| `cole2019` | missing | no file named cole2019.pdf" in index
    status, _, error = run("check", "nobody1999")
    assert status == 1 and "'nobody1999' is not in refs.bib" in error
    assert f"{KEY}  draft" in run("redo", KEY)[1]
    kept(folder, "draft")
