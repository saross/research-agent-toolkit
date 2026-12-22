# The files and their conventions

The commands in this plugin keep three kinds of file. This page says what each is for and how an
entry is written. The commands follow it; so can you, by hand.

| File | Default path | Scope | Holds |
| --- | --- | --- | --- |
| Continuity log | `wiki/continuity.md` | one project | What is in progress, what was decided, what comes next |
| Working notes | `wiki/working-notes.md` | one project | Numbered, dated observations worth finding again |
| Scratchpad | `~/notes/scratchpad.md` | every project | Short rules and preferences for how to work |

Optional, and off unless you set a folder for them:

| File | Path | Holds |
| --- | --- | --- |
| User observations | `user-observations.md` in the observations folder | Remarks the user made about the assistant's work, quoted |
| Assistant observations | `assistant-observations.md` in the observations folder | What the assistant noticed about the collaboration, and its own mistakes |

## Why three files

They answer different questions, and mixing them loses all three.

- **The continuity log** answers "where did we stop?". It is read at the start of every session
  and is rewritten often. Its entries go stale, and that is fine.
- **Working notes** answer "what did we learn?". An observation is written once and never edited:
  a correction is a new observation that cites the old one. That makes the file safe to cite.
- **The scratchpad** answers "how do we work?". It holds the principle, not the incident: a rule
  the user gave, a preference, an approach that worked or failed.

## The continuity log

Newest entry first. Each session that changes the state of the work adds one entry under a dated
heading:

```markdown
## 2026-01-12 (Mon): budget draft sent; staffing rows still open

- **Done:** the draft budget went to the steering group (`reports/budget-v2.xlsx`, commit `3f2a91c`).
- **Decided:** travel stays out of year one (the user, 12 Jan).
- **In progress:** staffing rows 14 to 20 need rates from finance.
- **Next:** ask finance for the rates; then fill the rows and send version 3.
- **Open questions:** does the levy apply to casual staff?
```

Rules:

- **Say who decided.** "Decided" without a name reads as fact when it was a proposal.
- **Anchor every specific.** A filename, a count, a version, or a commit hash carries the path or
  the commit it came from. Re-read the source before writing it down. If it cannot be anchored,
  reword it so that it does not claim the precision.
- **Mark finished items in place** with `[x]` and the date. Do not delete them.
- **Leave earlier entries alone,** apart from marking items done. The log is a history.
- **START HERE is optional.** A project with a long plan may keep one section, outside the dated
  entries, whose heading says START HERE. The start-of-session status names it first. Keep it
  short, date it, and replace it in place; mark an old one `[x]` or superseded in its heading.
- **Carry forward what the files do not hold:** a promise made for another machine, a risk noticed
  in passing, a half-checked idea. If the next session would not find it elsewhere, it goes here.
- **Hold over undecided candidates.** A finding proposed for the working notes that the user has
  neither kept nor declined goes on a "Candidate notes" line, one candidate to a line, and is
  raised again when the next session closes. A missing reply is not a rejection. An unanswered
  question about how to work goes under "Open how-to-work questions", with the date it was first
  asked. It is held in the same way and is asked again at every handoff until the user answers:
  a yes records it as a rule and a no drops it.

## Working notes

Each observation has the next free number, the date, and a title:

```markdown
## Obs 7 (2026-01-12): the levy rate changed mid-year

**Finding.** The 2025 rate applies to contracts signed before 1 July; later ones use the new rate.

**Evidence.** `data/rates.csv`, rows 40 to 52; finance's email of 9 Jan.

**Bears on.** Obs 3 (the budget assumed one rate throughout).

**Findable later:** levy, rate change, casual staff, budget.
```

Rules:

- **The next number is the highest number in the file plus one.** Check that it is free before
  writing.
- **Never edit an earlier observation.** A correction or an update is a new observation that
  names the one it corrects.
- **Match the file.** If the project's notes already use another layout, follow that layout.
- **Anchor every specific,** as for the continuity log.

## The scratchpad

One dated entry of two or three lines per rule, newest last:

```markdown
- 2026-01-12: **Show the totals before the breakdown.** The user reads the summary row first and
  the detail only if the total surprises them. Applies to every table.
```

Write an entry when the user states a constraint or a preference, when an approach clearly works
or fails, or when a pattern recurs. Record the principle. An entry that only describes a mistake
teaches nothing the next time.

## Observations about the collaboration (optional)

These are about the people, not the project, so a private folder is the safest place for them.
Where colleagues can read the folder, the professional register (below) is what keeps the
entries fit to share.

- **User observations:** what the user said, in passing, about the assistant's work. Quote it
  word for word, with the date and one line of context. Criticism counts as much as praise. The
  assistant never writes one on the user's behalf.
- **Assistant observations:** one to four things the assistant noticed about how the user works
  or decides, and its own mistakes in the session, with what it would do differently.

One folder holds the observations from every project, so each entry begins with the date and the
name of the project it came from:

```markdown
- 2026-01-12, levy-study: "I liked that you put the totals first." Said after the rates table.
```

Both are shown to the user in full when they are written. The user corrects or deletes freely.

The `observations_register` option sets how both are written. In `professional`, the default,
each lesson is given in general terms, and other people, security detail, confidential figures
and terms, and anything about the user beyond a generic energy level are left out. In `full`,
each incident is written as it happened, for a folder only the user reads. The rules are listed
in the `handoff` command, under "The observations register".

## Git

When the project is a Git repository, each command commits what it changed, naming the paths it
means to commit, and pushes if the branch has a remote. Follow the project's own rules where it
has them (a branch and a pull request, a commit format, a review step): those come first. Never
force a push. If a push fails, say so and stop; do not work around it.
