"""Each part does its work where it is needed: through the real process, brief, and entry.

Most of these come from an audit that broke the program on purpose in 255 ways and looked for what
the other tests let through.
"""

import json
import os
import select
import shutil
import sqlite3
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from annobib import __version__, cli, entries, pages, server
from annobib import project as project_module
from annobib.bibtex import citation
from annobib.briefs import brief
from annobib.matching import for_matching, is_quoted_from, quoted_passages, stands_in
from annobib.project import Project
from annobib.readable import judge
from annobib.server import call, described
from annobib.settings import ProblemError, read_settings
from annobib.sources import find_sources
from pits import BIB, KEY, PAGE, SENTENCES, SETTINGS, hand_in, match, read, ticket_in, written

pymupdf = pytest.importorskip("pymupdf")
SRC = Path(cli.__file__).parent.parent


def start(folder, *extra, env=None):
    return subprocess.Popen(
        [sys.executable, str(SRC / "main.py"), "serve"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
    )


def ask(p, m):
    p.stdin.write((json.dumps(m, ensure_ascii=False) + "\n").encode())
    p.stdin.flush()
    assert select.select([p.stdout], [], [], 10)[0], "no answer while the pipe is open"
    return json.loads(p.stdout.readline())


def test_the_real_process_answers_while_open(folder):
    Project(folder).prepare(KEY)
    p = start(folder)
    try:
        assert "result" in ask(p, {"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        a = {"folder": str(folder), "citekey": KEY, "role": "draft"}
        r = ask(
            p,
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "brief", "arguments": a},
            },
        )
        text = r["result"]["content"][0]["text"]
        assert "SOURCE" in text
        a = {"ticket": ticket_in(text), "changes": [{"part": "cluster", "value": "é"}]}
        r = ask(
            p,
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "mend_draft", "arguments": a},
            },
        )
        assert r["id"] == 3 and "no draft was turned down" in r["result"]["content"][0]["text"]
    finally:
        p.kill()
        p.communicate()


def test_nothing_but_answers_on_stdout(use, monkeypatch, capsys):
    monkeypatch.setattr(server, "brief", lambda *_: 1 / 0)
    use("brief", role="draft", fails=True)
    assert capsys.readouterr().out == ""


def test_the_wrapper():
    if not shutil.which("uv"):
        pytest.skip()
    w = Path(__file__).parent.parent / "scripts/annobib"
    assert os.access(w, os.X_OK)
    r = subprocess.run(
        [w, "--help"], capture_output=True, text=True, env={**os.environ, "UV_OFFLINE": "1"}
    )
    assert r.returncode == 0 and "prepare" in r.stdout
    assert "pymupdf" in (w.parent / "src/main.py").read_text().split("# ///")[1]


def test_brief_cautions_language(folder):
    s = folder / "annotated-bibliography.toml"
    s.write_text('language = "UK English"\nmodel = "sonnet"\noutput = "out"\n' + s.read_text())
    (folder / "papers" / f"{KEY}.html").write_text(
        f"<p>Author manuscript. {PAGE} 10.1234/pats.2</p>"
    )
    (folder / "refs.bib").write_text(BIB.replace("10.1234/pits", "10.1234/pats.1"))
    pr = Project(folder)
    pr.prepare(KEY)
    text, _ = brief(pr, "draft", KEY)
    assert "CAUTION: This is an author's manuscript" in text and "Another article's DOI" in text
    assert "Write in: UK English" in text and "Ash, Ada" in text
    assert pr.settings.model == "sonnet" and pr.settings.output == folder / "out"


def test_briefs_exact(project, entry, asked, folder):
    hand_in(project, "draft", entry)
    t, _ = brief(project, "review", KEY)
    assert "It stands close to us." in t and '"made"' not in t and "opus" not in t
    hand_in(project, "review", asked)
    t, _ = brief(project, "correct", KEY)
    assert "It stands close to us." in t and "WHY: The source says three | not many." in t
    assert '"verdict"' not in t
    hand_in(
        project,
        "correct",
        {"changes": [], "declined": [{"part": "key_point_2", "reason": "Page 0 says so."}]},
    )
    t, _ = brief(project, "reread", KEY)
    assert (
        "The change was DECLINED: Page 0 says so." in t
        and "WHAT A REVIEWER SAID OF THE DRAFT: The source says three | not many." in t
    )
    assert "Say three of forty." not in t


def test_brief_foreign_author(folder, entry):
    s = folder / "annotated-bibliography.toml"
    s.write_text(s.read_text().replace("Ada Ash", "Cy Cole"))
    pr = Project(folder)
    pr.prepare(KEY)
    hand_in(pr, "draft", entry)
    assert "is an author of the citing" not in brief(pr, "review", KEY)[0]


def test_a_correction_brings_no_false_quotation(project, entry, asked):
    asked[4]["fields"] = ["quote"]
    hand_in(project, "draft", entry)
    hand_in(project, "review", asked)
    st = hand_in(
        project,
        "correct",
        {
            "changes": [
                {"part": "key_point_2", "field": "quote", "value": "Forty pits held gold."}
            ],
            "declined": [],
        },
    )
    assert st.step == "correct" and "NOT IN THE SOURCE" in st.problems[0]
    st = hand_in(
        project,
        "correct",
        {
            "changes": [],
            "declined": [{"part": "key_point_2", "reason": "It says “no pit was ever dug”."}],
        },
    )
    assert st.step == "correct" and "reason" in st.problems[0]


def test_decline_through_the_tool(use, entry, asked):
    read(use, "draft")
    use("submit_draft", entry=entry)
    read(use, "review")
    use("submit_review", parts=asked)
    read(use, "correct")
    assert use(
        "submit_correction",
        changes=[],
        declined=[{"part": "key_point_2", "reason": "Page 0 says so."}],
    ).startswith("ACCEPTED")


def test_new_brief_forgets_pages(use, entry):
    read(use, "draft")
    use("brief", role="draft")
    assert "haven't been given" in use("submit_draft", entry=entry, fails=True)


def test_mend_needs_reading(use, entry):
    read(use, "draft")
    use("submit_draft", entry={**entry, "cluster": "x"})
    use.tools.requests.clear()
    use("mend_draft", changes=[{"part": "cluster", "value": "digging"}], fails=True)


def test_two_sources_at_once(use, folder, entry):
    shutil.copy(folder / "papers" / f"{KEY}.html", folder / "papers" / "cole2019.html")
    Project(folder).prepare("cole2019")
    tickets = {}
    for key in (KEY, "cole2019"):
        use("brief", role="draft", citekey=key)
        tickets[key] = use.ticket
    use("read_pages", ticket=tickets[KEY])
    said = use("submit_draft", ticket=tickets["cole2019"], entry=entry, fails=True)
    assert "page_index 0 is left" in said
    assert "ACCEPTED" in use("submit_draft", ticket=tickets[KEY], entry=entry)
    assert [state.step for state in Project(folder).states()] == ["review", "draft"]


def test_long_single_page(use, monkeypatch):
    monkeypatch.setattr(server, "AT_ONCE", 100)
    use("brief", role="draft")
    assert SENTENCES[3] in use("read_pages")


def test_limits_declared():
    by = {t["name"]: t for t in described()}
    assert (
        server.AT_ONCE
        < server.AT_MOST
        < by["read_pages"]["_meta"]["anthropic/maxResultSizeChars"]
        == 500_000
    )


def test_first_out_of_range(use):
    use("brief", role="draft")
    for n in (-1, 1):
        use("read_pages", first=n, fails=True)


def test_paper_changed_between(use, folder, entry, review):
    read(use, "draft")
    s = folder / "annotated-bibliography.toml"
    s.write_text(s.read_text().replace("about pits", "about ditches"))
    use("submit_draft", entry=entry)
    read(use, "review")
    use("submit_review", parts=review)
    st = Project(folder).advance(KEY)
    assert st.step == "done" and "description has changed" in st.remarks[0]


def test_paper_changed_after_draft(project, folder, entry, review):
    hand_in(project, "draft", entry)
    s = folder / "annotated-bibliography.toml"
    s.write_text(s.read_text().replace("about pits", "about ditches"))
    st = hand_in(Project(folder), "review", review)
    assert "description has changed" in st.remarks[0]


def test_clashing_and_unknown_keys(folder):
    b = folder / "refs.bib"
    t = b.read_text()
    b.write_text(t + "@misc{a:b, title={X}}\n@misc{a_b, title={Y}}\n")
    with pytest.raises(ProblemError, match="same file names"):
        Project(folder)
    b.write_text(t)
    s = folder / "annotated-bibliography.toml"
    s.write_text(s.read_text() + 'files = {nobody = "x.pdf"}\n')
    with pytest.raises(ProblemError, match="not in the bibliography"):
        Project(folder)


def test_half_pages_differ(tmp_path):
    d = pymupdf.open()
    p = d.new_page()
    p.draw_rect(pymupdf.Rect(0, 0, p.rect.width, p.rect.height / 2), fill=(0, 0, 0))
    d.save(tmp_path / "a.pdf")

    def dark(part, rotate=0):
        pages.draw(tmp_path / "a.pdf", 0, tmp_path / "o.png", 300, part, rotate)
        m = pymupdf.Pixmap(tmp_path / "o.png")
        return (
            m.pixel(m.width // 2, m.height // 4)[0] < 128,
            m.pixel(m.width // 2, 3 * m.height // 4)[0] < 128,
            m.width > m.height,
        )

    assert dark("upper half")[:2] == (True, True) and dark("lower half")[:2] == (False, False)
    assert (
        dark("whole page") == (True, False, False)
        and dark("whole page", 180)[:2] == (False, True)
        and dark("whole page", 90)[2]
    )


def test_tool_passes_part_and_rotation(use, folder, monkeypatch):
    document = pymupdf.open()
    document.new_page().insert_textbox((50, 50, 550, 800), "Pits. " * 400)
    document.save(folder / "papers" / "cole2019.pdf")
    Project(folder).prepare("cole2019")
    seen, real = [], server.draw
    monkeypatch.setattr(server, "draw", lambda *given: (seen.append(given[3:]), real(*given)))
    use("brief", role="draft", citekey="cole2019")
    given = {"ticket": use.ticket, "page_index": 0, "part": "lower half", "rotate": 90}
    assert call(use.tools, "look_at_page", given)["content"][0]["type"] == "image"
    assert seen == [(1500, "lower half", 90)]


def test_scan(folder, monkeypatch, capsys):
    from annobib import scan

    d = pymupdf.open()
    d.new_page()
    d.new_page()
    d.save(folder / "papers" / "cole2019.pdf")
    calls = []
    monkeypatch.setattr(scan, "tesseract_version", lambda: "t 5")
    monkeypatch.setattr(cli, "tesseract_version", lambda: "t 5")
    drawn = []
    monkeypatch.setattr(
        scan, "draw", lambda _, n, to, longest, rotate=0: drawn.append((n, longest, rotate))
    )
    fail = []

    class S:
        @staticmethod
        def run(a, **k):
            calls.append(a)
            return subprocess.CompletedProcess(
                a, 1 if fail else 0, f"Page {len(calls)}. " + PAGE, "bad language"
            )

    monkeypatch.setattr(scan, "subprocess", S)
    assert (
        cli.main(
            ["--project", str(folder), "scan", "cole2019", "--language", "deu", "--rotate", "1:90"]
        )
        == 0
    )
    assert drawn == [(0, 3500, 0), (1, 3500, 90)] and all(a[-1] == "deu" for a in calls)
    pr = Project(folder)
    assert pr.advance("cole2019").step == "draft"
    assert "read from pictures" in brief(pr, "draft", "cole2019")[0]
    fail.append(1)
    assert cli.main(["--project", str(folder), "scan", "cole2019"]) == 1
    for bad in ("x", "1:45", "-1:90"):
        assert cli.main(["--project", str(folder), "scan", "cole2019", f"--rotate={bad}"]) == 1


def test_check_exit_and_reasons(project, folder, entry, capsys):
    hand_in(project, "draft", {**entry, "cluster": "x"})
    capsys.readouterr()
    assert cli.main(["--project", str(folder), "check", KEY]) == 1
    assert "the cluster 'x' is not one" in capsys.readouterr().out


def test_check_prints_remarks(finish, folder, capsys, entry):
    entry["summary"] = "short"
    finish()
    capsys.readouterr()
    cli.main(["--project", str(folder), "check", KEY])
    assert "summary has 1 words" in capsys.readouterr().out


def test_html_text(tmp_path):
    page = "<style>p {x}</style><template>gone</template></script><h1>Big Pits</h1><p>One</p>"
    page += "<p>10<sup>-9</sup> pits<sup>2</sup>, caf\u00e9</p><p>" + "Two. " * 200
    file = tmp_path / "a.html"
    file.write_bytes(page.encode("latin-1"))  # one letter that can't be read, of a thousand
    taken = pages.take_out(file)["pages"][0]
    assert "x}" not in taken["text"] and "gone" not in taken["text"]
    assert "One\n\n10^-9 pits2, caf\ufffd\n\nTwo." in taken["text"] and taken["raised"]


def test_the_letters_of_a_web_page(tmp_path):
    file, words = tmp_path / "a.html", "\u042f\u043c\u044b \u0438 \u0440\u0432\u044b. " * 90
    file.write_bytes(f"<meta charset='windows-1251'><p>{words}".encode("windows-1251"))
    assert words.strip() in pages.take_out(file)["pages"][0]["text"]
    for start in ("<p>", "<meta charset='no-such-thing'><p>"):
        file.write_bytes((start + words).encode("windows-1251"))
        assert "letters can't be made out" in pages.take_out(file)["fault"]


def test_a_file_is_what_it_holds_and_not_what_it_is_called(tmp_path):
    document = pymupdf.open()
    document.new_page().insert_textbox((50, 50, 550, 800), PAGE)
    document.save(tmp_path / "viewcontent.cgi")
    assert SENTENCES[0] in pages.take_out(tmp_path / "viewcontent.cgi")["pages"][0]["text"]
    (tmp_path / "a.pdf").write_text("<p>Please log in.</p>")
    assert "is called a PDF, and isn't one" in pages.take_out(tmp_path / "a.pdf")["fault"]


def test_what_the_library_says_does_not_spoil_the_answer(tmp_path, monkeypatch):
    """MuPDF prints complaints about a file where the reader's answer goes."""
    reader = tmp_path / "noisy.py"
    reader.write_text(
        "import os, pymupdf, runpy\n"
        "real = pymupdf.open\n"
        "def noisy(*given):\n"
        "    os.write(1, b'MuPDF error: syntax error\\n')\n"
        "    return real(*given)\n"
        "pymupdf.open = noisy\n"
        f"runpy.run_path({str(pages.READER)!r}, run_name='__main__')\n"
    )
    monkeypatch.setattr(pages, "READER", reader)
    document = pymupdf.open()
    document.new_page().insert_textbox((50, 50, 550, 800), PAGE)
    document.save(tmp_path / "a.pdf")
    assert pages.take_out(tmp_path / "a.pdf")["fault"] == ""


def test_a_raised_digit_is_marked_where_it_stands(tmp_path):
    """The same words can come before it on the page, with a number that is meant."""
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((50, 100), "datasets with 25 points", fontsize=12)
    page.insert_text((50, 200), "2", fontsize=12)
    page.insert_text((57, 195), "5", fontsize=7)
    document.save(tmp_path / "a.pdf")
    text = pages.take_out(tmp_path / "a.pdf")["pages"][0]["text"]
    assert text.split() == ["datasets", "with", "25", "points", "2^5"]


def test_doc_hyphens_and_sections(tmp_path):
    d = pymupdf.open()
    for t in (
        "2.1 Methods\nA better-calibrated model.\nRESULTS\nWe dug.",
        "It is better-\ncalibrated.",
    ):
        d.new_page().insert_textbox((50, 50, 550, 800), t)
    d.save(tmp_path / "a.PDF")
    p = pages.take_out(tmp_path / "a.PDF")["pages"]
    assert "better-calibrated" in p[1]["text"] and p[1]["section"] == "RESULTS"


def test_write_whole_interrupted(tmp_path, monkeypatch):
    f = tmp_path / "a"
    pages.write_whole(f, "old")
    monkeypatch.setattr(pages.os, "replace", lambda *_: (_ for _ in ()).throw(OSError()))
    with pytest.raises(OSError):
        pages.write_whole(f, "new")
    assert f.read_text() == "old"


def test_raised(tmp_path):
    def text(*bits):
        d = pymupdf.open()
        p = d.new_page()
        x = 50
        for t, up in bits:
            size = 7 if up else 12
            p.insert_text((x, 95 if up else 100), t, fontsize=size)
            x += pymupdf.get_text_length(t, fontsize=size)
        d.save(tmp_path / "r.pdf")
        q = pages.take_out(tmp_path / "r.pdf")["pages"][0]
        return q["text"], q["raised"]

    assert "10^-9" in text(("about 10", 0), ("-9", 1), (" pits", 0))[0]
    assert text(("the end", 0), ("2", 1), (" of it", 0)) == ("the end2 of it", False)
    assert "^" not in text(("about 1", 0), ("00", 1), (" pits", 0))[0]
    assert "^" not in text(("in 10", 0), ("th", 1), (" place", 0))[0]


def test_points_most(entry):
    s = entries.Source([{"page_index": 0, "text": PAGE}], "")
    entry["key_points"] = [entry["key_points"][0]] * 7
    assert entries.check_entry(entry, ("digging",), s) == []
    entry["key_points"] = [entry["key_points"][0]] * 8
    assert "there are 8" in entries.check_entry(entry, ("digging",), s)[0]


def test_passage_over_pages(entry):
    s = entries.Source(
        [{"page_index": 0, "text": PAGE + " It ends"}, {"page_index": 1, "text": "right here."}], ""
    )
    assert s.passage_problems("x", "“it ends right here”") == []


def test_second_not_checkable(asked, correction):
    left = entries.to_decide(
        asked,
        correction,
        [{"part": "key_point_2", "verdict": "NOT CHECKABLE", "note": "Elsewhere."}],
    )
    assert "Elsewhere." in left["key_point_2"]


def test_three_words():
    assert quoted_passages("“of the pits” and “the pits”") == [("of the pits",)]


@pytest.mark.parametrize(
    ("q", "p"),
    [
        ("5 mg", "~5 mg"),
        ("5 mg", "\u22655 mg"),
        ("4", "ratio 3:4 of"),
        ("3", "a ratio 3:4 of"),
        ("3", "from 3-4 of"),
        ("5", "5\u2030 of"),
        ("20", "20\u00b0 of"),
        ("5 mg", "1,5 mg"),
        ("about 1", "about 1,500"),
    ],
)
def test_numbers(q, p):
    assert stands_in(for_matching(q), for_matching(p)) == "cut"


def test_trash(zotero):
    st, add = zotero
    add("On pits and holes")
    add("On pits and holes")
    con = sqlite3.connect(st.zotero_data / "zotero.sqlite")
    it = con.execute("select max(itemID) from items where key like 'I%'").fetchone()[0]
    con.execute("insert into deletedItems values (?)", (it,))
    con.commit()
    assert "p" in match(zotero, {"p": {"title": "On pits and holes"}})[0]
    old, new = add(
        "Two files here", files=(("old.pdf", "application/pdf"), ("new.pdf", "application/pdf"))
    )
    con.execute("insert into deletedItems select itemID from items where key = ?", (old,))
    con.commit()
    con.close()
    assert match(zotero, {"p": {"title": "Two files here"}})[0]["p"].endswith("new.pdf")
    add("With a dataset", files=(("a.docx", "application/msword"),))
    assert "no PDF" in match(zotero, {"p": {"title": "With a dataset"}})[1]["p"]


def test_part_title_other_doi_or_year(zotero):
    zotero[1](
        "Pits and their many uses: a view from prehistory",
        author="Ash",
        doi="10.1/preprint",
        date="2018",
    )
    e = {"title": "Pits and their many uses", "author": "Ash, A"}
    assert "p" in match(zotero, {"p": {**e, "doi": "10.1/article"}})[1]
    assert "p" in match(zotero, {"p": {**e, "year": "2020"}})[1]
    assert "p" in match(zotero, {"p": {**e, "year": "2019"}})[0]


def test_two_items_one_doi(zotero):
    zotero[1]("A", doi="10.1/a")
    zotero[1]("B", doi="10.1/a")
    assert "2 items" in match(zotero, {"p": {"doi": "https://dx.doi.org/10.1/A"}})[1]["p"]
    assert "2 items" in match(zotero, {"p": {"doi": "doi: 10.1/A"}})[1]["p"]


def test_linked_and_named(zotero, tmp_path):
    st, add = zotero
    (key,) = add("Linked one")
    con = sqlite3.connect(st.zotero_data / "zotero.sqlite")
    f = tmp_path / "linked.pdf"
    f.write_text("L")
    con.execute("update itemAttachments set path = ?", (str(f),))
    con.commit()
    assert match(zotero, {"p": {"title": "Linked one"}})[0] == {"p": "L"}
    con.execute("update itemAttachments set path = 'attachments:x.pdf'")
    con.commit()
    con.close()
    assert "if it is somewhere else" in match(zotero, {"p": {"title": "Linked one"}})[1]["p"]
    (key,) = add("Gone", files=(("absent.pdf", "application/pdf"),))
    assert "sync it" in find_sources(replace(st, files={"p": key}), {"p": {}})[1]["p"]
    (tmp_path / "a.docx").write_text("x")
    assert "not a PDF" in find_sources(replace(st, files={"p": "a.docx"}), {"p": {}})[1]["p"]


def test_open_zotero(zotero):
    con = sqlite3.connect(zotero[0].zotero_data / "zotero.sqlite", isolation_level=None)
    con.execute("pragma locking_mode=exclusive")
    con.execute("begin exclusive")
    find_sources(zotero[0], {"p": {"title": "x"}})
    con.close()


def test_whole_entry(project, folder, entry, asked):
    entry["summary"] = "See [x](http://a) " + "word " * 310
    entry["key_points"][0].update(
        paraphrase="An <img src=x> one", quote="Most pits in the sample", section="Results"
    )
    asked[0] = {"part": "summary", "verdict": "NOT CHECKABLE", "note": "Elsewhere."}
    hand_in(project, "draft", entry)
    hand_in(project, "review", asked)
    hand_in(
        project,
        "correct",
        {"changes": [], "declined": [{"part": "key_point_2", "reason": "Page 0 <b>says</b> so."}]},
    )
    hand_in(project, "reread", [{"part": "key_point_2", "verdict": "SUPPORTED"}])
    t = written(folder).read_text()
    for w in (
        r"\[x\](http",
        r"\<img",
        "(Results)",
        "## A quotation to open with",
        "A surprise.",
        "## Further points",
        SENTENCES[3],
        "It stands close to us.",
        "It bears on section 2. (*supports*)",
        "| declined, and left as it was | supported |",
        "| left as it was |",
        r"\<b>says",
    ):
        assert w in t, w


def test_cautions_and_model_reach_the_reader(folder, entry, review):
    s = folder / "annotated-bibliography.toml"
    s.write_text('model = "sonnet"\n' + s.read_text())
    (folder / "papers" / f"{KEY}.html").write_text(f"<p>Author manuscript. {PAGE}</p>")
    pr = Project(folder)
    pr.prepare(KEY)
    hand_in(pr, "draft", entry)
    hand_in(pr, "review", review)
    t = written(folder).read_text()
    assert "Caution about the text:** This is an author's" in t and "asked for: sonnet." in t


def test_corrected_summary_is_shown(project, folder, entry, review):
    review[0] = {"part": "summary", "verdict": "OVERREACH", "note": "n", "change": "c"}
    hand_in(project, "draft", entry)
    hand_in(project, "review", review)
    hand_in(
        project,
        "correct",
        {"changes": [{"part": "summary", "value": "Better " * 310}], "declined": []},
    )
    hand_in(project, "reread", [{"part": "summary", "verdict": "SUPPORTED"}])
    assert "Better Better" in written(folder).read_text()


def test_zotero_settings(folder):
    p = folder / "annotated-bibliography.toml"
    p.write_text(
        SETTINGS.replace(
            'folder = "papers"', 'zotero_collection = "C"\nzotero_library = "L"\nzotero_data = "Z"'
        )
    )
    s = read_settings(p)
    assert (s.zotero_collection, s.zotero_library, s.zotero_data) == ("C", "L", folder / "Z")
    p.write_text(SETTINGS.replace('["digging", "filling"]', "[1]"))
    with pytest.raises(ProblemError):
        read_settings(p)


def test_own_words(folder, entry):
    b = folder / "refs.bib"
    b.write_text(b.read_text().replace("{On {Pits} \\& Ditches}", "{Many Deep Pits}"))
    s = folder / "annotated-bibliography.toml"
    s.write_text(s.read_text().replace('"filling"', '"filling them all in"'))
    pr = Project(folder)
    pr.prepare(KEY)
    entry["positioning"] = (
        "Its title is “Many Deep Pits”, for “filling them all in” in “A paper about pits”."
    )
    assert hand_in(pr, "draft", entry).step == "review"


def test_again(folder):
    pr = Project(folder)
    pr.prepare(KEY)
    snap = pr.snapshot(KEY)
    snap["pages"][0]["text"] = "old"
    pr.keep_snapshot(KEY, snap)
    cli.main(["--project", str(folder), "prepare", "--again", KEY])
    assert SENTENCES[0] in Project(folder).snapshot(KEY)["pages"][0]["text"]


def test_crash_between(finish, folder, monkeypatch, entry, review):
    pr = finish()
    real = project_module.write_whole

    def stop(path, text):
        if path.suffix == ".md":
            raise KeyboardInterrupt
        real(path, text)

    monkeypatch.setattr(project_module, "write_whole", stop)
    with pytest.raises(KeyboardInterrupt):
        pr.redo(KEY)
    monkeypatch.setattr(project_module, "write_whole", real)
    assert "by hand" not in str(pr.advance(KEY).remarks)
    assert written(folder).read_text().count("no longer stands") == 1


BODY = "The text of an ordinary page goes on like this for a while. " * 40


def P(*t):
    return [{"page_index": n, "text": x} for n, x in enumerate(t)]


def test_cautions_edges():
    def c(*texts: str, doi: str = "") -> str:
        return " ".join(judge(P(*texts), doi).cautions)

    assert "cover" in c("Digital Academic Repository", BODY * 2) and "cover" in c(
        "researchgate.net/publication/1", BODY * 2
    )
    assert "cover" not in c("SocArXiv " + BODY * 2, BODY)
    assert "journal's" in c("HHS Public Access " + BODY, BODY)
    assert "first page" in c(BODY + " 10.1016/j.x.2019.07.010", BODY, doi="10.1016/j.x.2019.07.009")
    assert c(BODY, BODY + " 10.9999/other.1", doi="10.1016/j.x.2019.07.009") == ""
    assert c(BODY + "1", BODY + "\n12. Last, A.\n" + "x" * 500) == ""
    assert "lost its numbers" in c(BODY, "TABLE II. Accuracy by method\n" + BODY)
    assert c(BODY, "Table 2. Kinds of pit\n" + BODY) == ""
    assert judge(P(BODY, "blank", "blank", BODY)).fault == ""


def test_citation():
    assert (
        citation({"author": "A and B and C and D", "title": "T", "booktitle": "P", "eprint": "1"})
        == "A et al. *T.* P. arXiv: 1"
    )


def test_section_quotes_are_looked_up(entry):
    s = entries.Source([{"page_index": 0, "text": PAGE}], "")
    entry["key_points"][0]["section"] = "Results: “no pit was ever dug by anyone”"
    assert entries.check_entry(entry, ("digging",), s)


def test_quotes_wired_and_page_number(folder, review):
    b = folder / "refs.bib"
    b.write_text(b.read_text().replace("On {Pits} \\& Ditches", "On <img src=x> Pits [a](b)"))
    d = pymupdf.open()
    d.new_page().insert_textbox((50, 50, 550, 800), "Filler words. " * 150)
    d.new_page().insert_textbox((50, 50, 550, 800), "We saw ![x](http://a.b/c) there. " + PAGE)
    (folder / "papers" / f"{KEY}.html").unlink()
    d.save(folder / "papers" / f"{KEY}.pdf")
    pr = Project(folder)
    pr.prepare(KEY)
    pt = {
        "quote": "We saw ![x](http://a.b/c) there.",
        "page_index": 1,
        "paraphrase": "p",
        "relevance": "r",
        "stance": "supports",
    }
    e = {
        "cluster": "digging",
        "summary": "word " * 310,
        "positioning": "p",
        "key_points": [pt, pt, pt],
        "framing_hook": {"quote": pt["quote"], "page_index": 1, "note": "n"},
    }
    hand_in(pr, "draft", e)
    pr.write_index(pr.states())
    assert "0 of 2 sources" in (folder / "annotated-bibliography/index.md").read_text()
    asked = [{"part": n, "verdict": "SUPPORTED"} for n in entries.parts_of(e)]
    asked[0] = {"part": "summary", "verdict": "OVERREACH", "note": "n", "change": "c"}
    hand_in(pr, "review", asked)
    pr.write_index(pr.states())
    assert "0 of 2 sources" in (folder / "annotated-bibliography/index.md").read_text()
    hand_in(pr, "correct", {"changes": [{"part": "summary", "value": "new"}], "declined": []})
    hand_in(pr, "reread", [{"part": "summary", "verdict": "SUPPORTED"}])
    t = written(folder).read_text()
    assert (
        "![x](" not in t
        and "[a](b)" not in t
        and " <img" not in t
        and t.count("page 2 of the file") == 4
    )


def test_tool_schema():
    e = {t["name"]: t for t in described()}["submit_draft"]["inputSchema"]["properties"]["entry"]
    assert e["properties"]["further_points"]["items"]["type"] == "object"


def test_stamped_scan_with_cover():
    assert "scan" in judge(P("A cover page of its own.", *["Downloaded by a user"] * 9)).fault


def test_docx_in_folder(settings, folder):
    (folder / "papers" / "cole2019.docx").write_text("x")
    assert "cole2019" in find_sources(settings, {"cole2019": {}})[1]


def test_pieces_one_text():
    assert not is_quoted_from(
        "most pits ... in the ground", ["most pits were dug", "small holes in the ground"]
    )


def test_limit(tmp_path):
    """A PDF that asks for all the memory there is must not get it."""
    script = (
        "import resource, runpy, sys\n"
        "sys.argv = ['r', 'text', '/nowhere.pdf']\n"
        "try:\n"
        f"    runpy.run_path({str(pages.READER)!r}, run_name='__main__')\n"
        "except Exception:\n"
        "    print(resource.getrlimit(resource.RLIMIT_AS)[0], file=sys.stderr)\n"
    )
    done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
    assert done.stderr.split()[-1] == str(4 * 1024**3)


def test_two_projects(use, folder, tmp_path_factory, entry):
    other = tmp_path_factory.mktemp("o") / "p"
    shutil.copytree(folder, other)
    Project(other).prepare(KEY)
    read(use, "draft")
    first = use.ticket
    use("brief", role="draft", folder=str(other))
    assert "page_index 0 is left" in use("submit_draft", entry=entry, fails=True)
    assert "ACCEPTED" in use("submit_draft", ticket=first, entry=entry)
    assert (Project(folder).look(KEY).step, Project(other).look(KEY).step) == ("review", "draft")


def test_every_brief_has_a_ticket_of_its_own(use, folder):
    first = [use("brief", role="draft"), use.ticket][1]
    use("brief", role="draft")
    assert use.ticket != first and list(use.tools.requests) == [use.ticket]


def test_a_doubt_that_was_corrected_is_not_left_to_the_user(review):
    review[0].update(verdict="NOT CHECKABLE", note="n", change="Leave it out.")
    made = {"changes": [{"part": "summary", "value": "Better."}]}
    again = [{"part": "summary", "verdict": "SUPPORTED"}]
    assert entries.to_decide(review, made, again) == {}


def test_a_long_passage_is_a_quotation_too():
    long = " ".join(["all of the pits were found to be empty"] * 20)
    assert quoted_passages(f"They say “{long}”, and '{long}'.") == [(long,), (long,)]


def test_only_the_sources_that_are_asked_for(folder):
    cli.main(["--project", str(folder), "prepare", "cole2019"])
    assert Project(folder).snapshot(KEY) is None


def test_no_page_comes_before_the_first(folder):
    document = pymupdf.open()
    document.new_page()
    document.save(folder / "a.pdf")
    with pytest.raises(ProblemError, match="has pages 0 to 0"):
        pages.draw(folder / "a.pdf", -1, folder / "a.png", 300)


def test_the_day_that_it_was_made(project, folder, entry, review):
    hand_in(project, "draft", entry)
    hand_in(project, "review", review)
    made = json.loads(next(folder.rglob("*.draft-*.json")).read_text())["made"]["on"]
    text = written(folder).read_text()
    assert made and f"**Made** {made};" in text
    assert f"Written out by annotated-bibliography {__version__}, which can be a later" in text
