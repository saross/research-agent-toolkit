# Annotated bibliography

An annotated bibliography written for the paper you are working on, in which **the quotations are
checked word for word against their sources, by a program**.

A language model asked for quotations will sometimes invent one, mend one, or give the wrong page.
Here the quotation under each point has to stand in the source's text, on the page given, or the
entry is turned down. A longer passage in quotation marks anywhere else has to stand somewhere in
the source, in what the agents were told of your paper, or in the text that is being judged. What a
source *means* can't be settled that way. So a second agent, which hasn't seen how the entry was
made, reads it against the source sentence by sentence, a third corrects what says too much, and a
fourth reads the corrections once more. What they can't settle is put to you.

## What you get

For each source, a Markdown file with:

- a summary of 300 to 500 words, and where the source stands towards your paper;
- 3 to 7 key points, the most important to your paper first, each with its quotation, page, what it
  says in other words, and whether it *supports*, *complicates*, or *extends* your argument, or is
  *background* without a direct bearing on it;
- **what is left for you to decide,** if anything: a correction that was declined, one that the last
  reader still doubts, or a statement that the source can't confirm;
- **a caution from the second agent,** if it has one, about the source as a whole: which cases its
  main figure covers, or what it never says. The fourth agent checks it. One that it
  doubts is put to you to decide;
- an account of how it was checked: what the second agent questioned, and what was done about it.

And an index of all of them, by the strands of your literature review.

## Use

```text
/plugin install annotated-bibliography@research-agent-toolkit
/annotated-bibliography:init
/annotated-bibliography:run
```

`init` asks about your paper and its sources, and writes the settings to
`annotated-bibliography.toml` in the paper's folder. `run` says what the work will cost, waits for
your yes, and then takes each source through its steps. A run that stops goes on from there the next
time. `run 5` does the next five, and `run smith2020` does one.

If a source's file changes, its text is taken out again. When the text is the same, as after you
highlight a passage, nothing else happens. When it isn't, the work on that source starts anew, and
its old entry is marked as no longer standing. Other changes leave an entry standing, with a line that
says what has changed: the paper's description, the source's title or DOI in your bibliography, or a
file of which the agents looked at pictures. An entry that you have edited yourself is never
overwritten.

**The description of your paper matters most.** The agents judge every source by it, and know
nothing else of the paper.

### Where the sources come from

You need a BibTeX file, and the sources themselves, from either of these:

- **a folder** with a PDF or a saved web page for each source, named by its citekey (`smith2020.pdf`);
- **a Zotero collection** on the same computer, by name. The plugin only reads Zotero's database. It
  matches entries to items by DOI, then by title.

It never guesses between files. An item with two PDFs, such as a paper and its supplement, or one with
the right title and another DOI, such as a preprint, is reported. You name the right file in the
settings.

A source without a file, or whose PDF is a scan without text, is reported, with the reason. With
[Tesseract](https://tesseract-ocr.github.io/) installed, a scan can be read by machine. The entry
then says so, since the quotations are checked against the machine's reading.

### What the agents can do

Your sources are other people's documents, and a document can hold text that is written to give an
agent orders. So the agents have no shell, no files, and no network. They have a few tools of the
plugin's own, which hand them one source's text and take in their answer. A program checks each
answer, and only that program writes files. PDFs are read in a separate process, with a time limit.

Claude Code starts the program that serves these tools with each session in which the plugin is on.
If it asks you about each tool, you can allow `mcp__plugin_annotated-bibliography_annobib__*` once.
An organisation that restricts MCP servers has to allow this one.

### Requirements

[`uv`](https://docs.astral.sh/uv/), which installs the one Python package needed on first use:
[PyMuPDF](https://pymupdf.readthedocs.io/), licensed under the AGPL 3.0 or commercially. It isn't
part of this repository.

## What it costs

In tests with Claude Opus, papers of 7 to 37 pages took 60,000 to 340,000 tokens each, mostly for
reading, and 1 to 4 minutes. The lowest was a paper whose draft needed no correction, so that two
agents were enough. The fourth agent's reading was 20 to 25% of the whole. A book takes many times
that. Up to five sources are worked on at a time. These figures are from version 0.1. In a test
on 41 papers, version 0.2.0 took about a quarter more: its agents work at a higher effort level, go
through each entry sentence by sentence, and the fourth reads the whole source if there is a caution.

The agents work at the effort level `high`, whatever level your session has. In a test with version
0.1.1 on 41 papers, entries written at `high` had about half as many errors as those written at
`medium`, for 15% more, and `xhigh` wasn't shown to do better. The errors were counted by other
agents of the same model, which don't find them all. If the environment variable
`CLAUDE_CODE_EFFORT_LEVEL` is set, it takes precedence.

## What the checks show, and what they don't

| | Checked by | So |
| --- | --- | --- |
| Quotations and their pages | a program | They stand in the text taken from the file, whole words and numbers. Line breaks, spacing, and typographic marks are ignored |
| Passages of three words or more in quotation marks, in the summary and elsewhere | a program | They stand somewhere in the source, in your own description of the paper, or, where a later agent says something, in the text that it judged. No page is checked |
| That the first two agents were given the whole text, and the others the pages that their parts and their answers rest on | a program | Given, and not necessarily heeded |
| That every part was reviewed, and that the review was of this draft of this text | a program | |
| That corrections changed what the review named, and nothing else | a program | It puts them in itself |
| That the second agent gave an outcome for every sentence of the draft, and the fourth for every sentence that it read | a program, since 0.2.0 | Given, and not necessarily right |
| What the source means | a second agent | A judgement. It catches a good deal, and not everything |
| Corrected parts, and the second agent's caution about the source as a whole | a fourth agent | Another judgement. `reread = false` in the settings leaves it out |
| The section named beside a page | nobody | It is a hint. The page was checked |
| Whether the best points were chosen | nobody | That is for you |

**The text is not the page.** It is what could be taken from the file, and the quotations are compared
with that. Tables and formulas come out badly, and a word broken at the end of a line is joined by
rule: "re-" and "sign" become "resign". Before you print a quotation, look at the page. Page numbers
count the pages of the file, and the printed ones may differ.

**A caret (`^`) flags a possible raised digit** after a number, or after its full stop or comma. It
may be a power (`10^9`), the mark of a note (`2017.^70`), or a layout that was misread. Some raised
digits are missed, and then 10⁴ reads as 104. None is marked in what Tesseract has read, nor in text
that lies on a picture, as in most scans. Check important numbers and their units on the page, above
all in scans, tables, figures, and formulas.

**A text that was taken out stays as it is** when the plugin is updated, until its file changes. If
the text then has a new caret, the work on that source starts anew. The quotations in finished
entries are looked up again each time, by the rules of the version that you have.

**The sources' text is under copyright.** It is kept in `_work` in the output folder, which keeps
itself out of Git. The entries quote a few sentences from each source.

## Origins

Developed as "AB+" (annotated bibliography, plus the checks) by Shawn Ross, for two papers. The
larger one used it for 113 sources. This version was rebuilt from that code. On the same corpus, all
860 quotations that could be compared were confirmed again.
The word list behind the matching of hyphenated words comes from SCOWL; its notice is
[beside it](scripts/src/annobib/affix-joined-words.LICENSE.txt).
