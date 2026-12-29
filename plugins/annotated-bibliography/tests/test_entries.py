"""An agent's answer passes only when nothing in it was left unchecked."""

import copy

import pytest
from annobib import entries
from pits import PAGE, SENTENCES

PAGES = [
    {"page_index": 0, "text": PAGE},
    {"page_index": 1, "text": SENTENCES[0].replace(" ", "\n", 3)},
]
CLUSTERS = ("digging", "filling")
SOURCE = entries.Source(PAGES, "A paper about small holes in the ground.")


def entry_problems(entry: object) -> str:
    return "\n".join(entries.check_entry(entry, CLUSTERS, SOURCE))


def review_problems(review: object, entry: dict) -> str:
    return "\n".join(entries.check_review(review, entry, SOURCE))


def correction_problems(correction: object, entry: dict, asked: list[dict]) -> str:
    return "\n".join(entries.check_correction(correction, entry, asked))


def test_a_sound_entry_and_review_pass(entry, review, asked, correction, reading) -> None:
    assert entry_problems(entry) == ""
    assert review_problems(review, entry) == review_problems(asked, entry) == ""
    assert correction_problems(correction, entry, asked) == ""
    assert entries.check_second_reading(reading, correction, entry, SOURCE) == []


@pytest.mark.parametrize("part", ["key_points", "further_points", "framing_hook"])
def test_a_quotation_that_is_not_there_fails_wherever_it_stands(part: str, entry: dict) -> None:
    """One word is enough."""
    holder = entry[part] if part == "framing_hook" else entry[part][0]
    holder["quote"] = holder["quote"].replace("the", "all the").replace("Most", "Many")
    assert "NOT IN THE SOURCE" in entry_problems(entry)


def test_half_a_word_is_no_quotation(entry: dict) -> None:
    entry["key_points"][0]["quote"] = "ost pits in the sample were dug"
    assert "key_point_1: the quotation starts or stops inside" in entry_problems(entry)


def test_a_quotation_on_another_page_is_told_the_right_one(entry: dict) -> None:
    entry["key_points"][1]["page_index"] = 1
    assert "key_point_2: the quotation is on page_index 0, not 1" in entry_problems(entry)
    entry["key_points"][1]["page_index"] = 0
    entry["key_points"][0]["page_index"] = 1  # it stands on both pages, broken over lines
    assert entry_problems(entry) == ""


@pytest.mark.parametrize(
    ("field", "point"),
    [
        ("summary", None),
        ("positioning", None),
        ("warning", None),
        ("paraphrase", "key_points"),
        ("relevance", "key_points"),
        ("paraphrase", "further_points"),
        ("note", "framing_hook"),
    ],
)
def test_a_passage_in_quotation_marks_is_looked_up_in_every_text(field, point, entry) -> None:
    holder = entry if point is None else entry[point]
    holder = holder[0] if isinstance(holder, list) else holder
    holder[field] = (
        "They found that “most pits in the sample” matter to “small holes in the ground”."
    )
    assert entry_problems(entry) == ""
    holder[field] = "They found that “no pit was ever dug”."
    assert "“no pit was ever dug” stands in quotation marks, but not in" in entry_problems(entry)


@pytest.mark.parametrize(
    ("change", "said"),
    [
        (lambda e: e.pop("summary"), "the entry has no 'summary'"),
        (lambda e: e.update(positioning="  "), "'positioning' is empty"),
        (lambda e: e.update(cluster="Digging"), "'Digging' is not one of the paper's"),
        (lambda e: e.update(confidence=0.9), "a field 'confidence' that isn't known"),
        (lambda e: e.update(declined=[]), "a field 'declined' that isn't known"),
        (lambda e: e["key_points"].pop(), "there are 2 key points, not 3 to 7"),
        (lambda e: e["key_points"][0].pop("quote"), "key_point_1 has no 'quote'"),
        (lambda e: e["key_points"][0].update(page_index="0"), "'page_index' is not a number"),
        (lambda e: e["key_points"][0].update(page_index=True), "'page_index' is not a number"),
        (lambda e: e["key_points"][0].update(stance="agrees"), "the stance is not supports"),
        (lambda e: e["key_points"][0].update(quote=" "), "'quote' is empty"),
        (lambda e: e.update(key_points="none"), "'key_points' is not the right type"),
        (lambda e: e["key_points"].append("text"), "key_point_4 is not an object"),
        (lambda e: e["framing_hook"].pop("note"), "framing_hook has no 'note'"),
    ],
)
def test_a_fault_in_an_entry_is_named(change, said: str, entry: dict) -> None:
    change(entry)
    assert said in entry_problems(entry)


@pytest.mark.parametrize("value", [None, [], "text", 3])
def test_something_that_is_no_entry(value: object) -> None:
    assert "is not an object" in entry_problems(value)


def test_a_term_inside_does_not_vouch_for_the_passage(entry: dict) -> None:
    """The mark after "farmers" may end a term that is in the source, or not."""
    source = entries.Source([{"page_index": 0, "text": "The farmers dug. The farmers' pits held."}])
    assert source.passage_problems("x", "'the farmers' pits held'") == []
    assert source.passage_problems("x", "'the farmers' pits were invented'") != []


def test_the_summarys_length_is_advice(entry: dict) -> None:
    assert entries.advice(entry) == []
    entry["summary"] = "short"
    assert entry_problems(entry) == ""
    assert "1 words; the target is 300 to 500" in entries.advice(entry)[0]


# ---------------------------------------------------------------------------
# The review
# ---------------------------------------------------------------------------


def test_every_part_needs_a_verdict(entry: dict, review: list[dict]) -> None:
    """More than half the reviews in earlier use gave no verdict on the summary."""
    names = [item["part"] for item in review]
    assert names == [
        *("summary", "positioning", "cluster"),
        *("key_point_1", "key_point_2", "key_point_3"),
        "further_point_1",
        "framing_hook",
    ]
    for number, name in enumerate(names):
        less = review[:number] + review[number + 1 :]
        assert review_problems(less, entry) == f"{name} has no verdict"
    entry["warning"] = "Table 2 is missing."
    assert review_problems(review, entry) == "warning has no verdict"


def test_one_verdict_does_not_stand_for_two(entry: dict, review: list[dict]) -> None:
    review[4] = dict(review[3])
    assert review_problems(review, entry).splitlines() == [
        "key_point_1 has more than one verdict",
        "key_point_2 has no verdict",
    ]


@pytest.mark.parametrize("name", ["key_point_0", "key_point_4", "KP1", "2", "warning"])
def test_a_verdict_on_a_part_that_is_not_there(name: str, entry, review) -> None:
    review.append({"part": name, "verdict": "SUPPORTED"})
    assert review_problems(review, entry) == f"'{name}' is not a part that needs a verdict"


@pytest.mark.parametrize(
    ("said", "problem"),
    [
        ({"verdict": "OVERREACH", "note": "why"}, "needs a change"),
        ({"verdict": "UNSUPPORTED", "change": "what", "fields": ["quote"]}, "needs a note"),
        ({"verdict": "NOT CHECKABLE"}, "needs a note"),
        ({"verdict": "PARTLY", "note": "why"}, "is not one of"),
        ({"verdict": "supported"}, "is not one of"),
        ({"verdict": "SUPPORTED", "change": "what"}, "SUPPORTED needs no change"),
        ({"verdict": "SUPPORTED", "fields": ["quote"]}, "SUPPORTED needs no change"),
        ({"verdict": "OVERREACH", "note": "why", "change": "what"}, "say in 'fields' which"),
        (
            {"verdict": "OVERREACH", "note": "why", "change": "what", "fields": ["tone"]},
            "key_point_1 has no field tone",
        ),
        ({"verdict": "NOT CHECKABLE", "note": "It says “not in either text”."}, "but not in the"),
    ],
)
def test_a_verdict_must_be_backed_up(said: dict, problem: str, entry, review) -> None:
    review[3] = {"part": "key_point_1", **said}
    assert problem in review_problems(review, entry)


def test_a_note_may_quote_the_draft(entry, asked) -> None:
    asked[4]["note"] = "The draft has “It bears on section 2.”, and the source “most pits in the”."
    assert review_problems(asked, entry) == ""


@pytest.mark.parametrize(
    ("value", "problem"),
    [
        (None, "'verdict' is not a list"),
        ("text", "'verdict' is not a list"),
        ({}, "the review has no 'parts'"),
        ({"parts": []}, "summary has no verdict"),
    ],
)
def test_something_that_is_no_review(value: object, problem: str, entry: dict) -> None:
    assert problem in review_problems(value, entry)


def test_the_result_is_counted(review, asked) -> None:
    assert entries.tally(review) == "of 8 parts, 8 supported"
    assert entries.tally(asked) == "of 8 parts, 7 supported, 1 said too much"
    for item in review:
        item.update(verdict="NOT CHECKABLE", note="It rests on another paper.")
    assert entries.tally(review) == "of 8 parts, 8 can't be checked against the source"
    assert len(entries.to_decide(review, {}, None)) == 8


# ---------------------------------------------------------------------------
# The correction
# ---------------------------------------------------------------------------


def test_only_what_was_named_changes(entry, asked, correction) -> None:
    before = copy.deepcopy(entry)
    after = entries.corrected(entry, correction)
    assert entry == before
    assert after["key_points"][1].pop("paraphrase") == "Three of the forty pits were empty."
    del before["key_points"][1]["paraphrase"]
    assert after == before


def test_a_change_may_be_declined_with_a_reason(entry, asked) -> None:
    declined = {"changes": [], "declined": [{"part": "key_point_2", "reason": "It says three."}]}
    assert correction_problems(declined, entry, asked) == ""
    declined["declined"][0]["reason"] = ""
    assert "'reason' is empty" in correction_problems(declined, entry, asked)


def change(
    part: str = "key_point_2", field: str | None = "paraphrase", value: str = "New."
) -> dict:
    made = {"part": part, "field": field, "value": value}
    return {name: value for name, value in made.items() if value is not None}


def decline(part: str = "key_point_2") -> dict:
    return {"part": part, "reason": "Page 0 says so."}


@pytest.mark.parametrize(
    ("changes", "declined", "said"),
    [
        ([], [], "key_point_2 is neither changed nor declined"),
        ([change()], [decline()], "key_point_2 is both changed and declined"),
        ([change(), change()], [], "paraphrase is changed twice"),
        ([change(value="In other  words, 2.")], [], "change is the same as before"),
        # What the review didn't ask for: another field, another part, the cluster, the warning.
        ([change(), change(field="stance", value="extends")], [], "ask for a change to 'stance'"),
        ([change(), change(field="quote", value=SENTENCES[0])], [], "ask for a change to 'quote'"),
        ([change(field="section", value="Results")], [], "ask for a change to 'section'"),
        ([change(), change(part="key_point_1")], [], "key_point_1: the review didn't ask"),
        ([change(), change("cluster", None, "filling")], [], "cluster: the review didn't ask"),
        ([change(), change("warning", None, "All is well.")], [], "warning: the review didn't ask"),
        ([], [decline(), decline()], "key_point_2 is declined twice"),
        ([change()], [decline("nonsense")], "nonsense is declined, but no change to it"),
        ([change()], [decline("summary")], "summary is declined, but no change to it"),
        ([change(field=None)], [], "ask for a change to ''"),
        ([{"part": "key_point_2"}], [], "change 1 has no 'value'"),
        ("text", [], "'change' is not a list"),
    ],
)
def test_a_correction_answers_the_review_and_nothing_else(
    changes, declined, said: str, entry, asked
) -> None:
    """Whatever else changed would be something that nobody checked."""
    correction = {"changes": changes, "declined": declined}
    assert said in correction_problems(correction, entry, asked)


def test_every_named_field_must_be_answered(entry, asked) -> None:
    """One that stays as it was is a decision, and mustn't look like something forgotten."""
    asked[4]["fields"] = ["paraphrase", "relevance"]
    made = [change()]
    assert "give relevance as well" in correction_problems({"changes": made}, entry, asked)
    made.append(change(field="relevance", value=entry["key_points"][1]["relevance"]))
    assert correction_problems({"changes": made}, entry, asked) == ""


def test_a_new_quotation_may_bring_its_page(entry, asked) -> None:
    asked[4]["fields"] = ["quote"]
    made = [change(field="quote", value=SENTENCES[0]), change(field="page_index", value="1")]
    assert correction_problems({"changes": made}, entry, asked) == ""
    after = entries.corrected(entry, {"changes": made})
    assert after["key_points"][1]["page_index"] == 1
    assert entry_problems(after) == ""
    made[1]["value"] = "one"
    assert "the page_index is not a number" in correction_problems({"changes": made}, entry, asked)


@pytest.mark.parametrize("also", [("section", "Results"), ("page_index", "0")])
def test_a_new_section_is_no_correction_of_a_quotation(also: tuple, entry, asked) -> None:
    asked[4]["fields"] = ["quote"]
    same = change(field="quote", value=entry["key_points"][1]["quote"])
    made = {"changes": [same, change(field=also[0], value=also[1])]}
    assert "is the same as before" in correction_problems(made, entry, asked)


@pytest.mark.parametrize("value", ["0", "00", " 00 "])
def test_the_first_page_is_a_page(value: str, entry, asked) -> None:
    """It has the number 0, which is easily taken for nothing, and can be spelled in other ways."""
    asked[4]["fields"] = ["page_index"]
    made = {"changes": [change(field="page_index", value=value)]}
    assert "is the same as before" in correction_problems(made, entry, asked)


def test_the_pages_that_a_part_rests_on(entry, asked, correction) -> None:
    entry["key_points"][1]["page_index"] = 1
    said = {"draft": entry, "review": asked}
    assert entries.pages_to_read({"draft": entry}) == set()
    assert entries.pages_to_read(said) == {1}
    asked[4]["fields"] = ["quote"]
    correction["changes"] = [change(field="page_index", value="7"), change("summary", None)]
    assert entries.pages_to_read({**said, "correction": correction}) == {7}


def test_the_pages_that_a_correction_moves_to() -> None:
    values = ["3", " 04 ", "one", "\u00b9", "-2"]  # the fourth is a raised 1, and no number
    made = [change(field="page_index", value=value) for value in values]
    made += [change(field="paraphrase", value="7"), None, {"field": "page_index"}]
    assert entries.pages_moved_to({"changes": made}) == {3, 4}
    for nothing in (None, [], {}, {"changes": None}, {"changes": 5}):
        assert entries.pages_moved_to(nothing) == set()


def test_a_text_is_changed_whole(entry, review) -> None:
    review[2].update(verdict="OVERREACH", note="It is about filling.", change="Use filling.")
    made = {"changes": [change("cluster", None, "filling")]}
    assert correction_problems(made, entry, review) == ""
    assert entries.corrected(entry, made)["cluster"] == "filling"
    made = {"changes": [change("cluster", "name", "filling")]}
    assert "cluster is one text, and has no field" in correction_problems(made, entry, review)


# ---------------------------------------------------------------------------
# The second reading, and what is left to decide
# ---------------------------------------------------------------------------


def test_the_second_reading_covers_what_was_touched(entry, correction) -> None:
    correction["declined"] = [decline("summary")]
    assert entries.to_read_again(correction) == ["key_point_2", "summary"]
    problems = entries.check_second_reading([], correction, entry, SOURCE)
    assert problems == ["key_point_2 has no verdict", "summary has no verdict"]


def test_what_is_left_to_the_user(asked, correction, reading) -> None:
    assert entries.to_decide(asked, correction, reading) == {}
    reading[0].update(verdict="UNSUPPORTED", note="The source says two.")
    left = entries.to_decide(asked, correction, reading)
    assert "the second reading calls it unsupported: The source says two." in left["key_point_2"]
    declined = {"changes": [], "declined": [decline()]}
    reading[0] = {"part": "key_point_2", "verdict": "SUPPORTED"}
    left = entries.to_decide(asked, declined, reading)["key_point_2"]
    assert "declined: Page 0 says so. The second reading calls the part supported." in left


@pytest.mark.parametrize(
    ("authors", "found"),
    [(("Ada Ash",), ["Ada Ash"]), (("B. Birch", "Cy Cole"), ["B. Birch"]), (("Ann Ashe",), [])],
)
def test_the_citing_papers_own_authors_are_noticed(authors: tuple, found: list) -> None:
    source = {"author": "Ash, Ada and Ben Birch"}
    assert entries.is_from_authors(source, authors) == found


def test_the_form_that_the_tools_show_is_the_form_that_is_checked(entry) -> None:
    shown = entries.schema(entries.ENTRY, key_points=entries.POINT, framing_hook=entries.HOOK)
    assert set(entry) <= set(shown["properties"])
    point = shown["properties"]["key_points"]["items"]
    assert point["required"] == ["quote", "page_index", "paraphrase", "relevance", "stance"]
    assert point["properties"]["stance"]["enum"] == list(entries.STANCES)
    assert shown["properties"]["framing_hook"]["required"] == ["quote", "page_index", "note"]
