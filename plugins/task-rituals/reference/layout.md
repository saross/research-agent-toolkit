# Task rituals: file layout and conventions

Every command in this plugin reads this file once per session. **TASKS** is the task folder, found
as each command's "Find the task folder" section says.

## Files

| Path under TASKS | What it holds |
| --- | --- |
| `FOCUS.md` | The focus slots: the few tasks in hand now |
| `SYSTEM.md` | Parameters the rituals read, conventions, and a change log |
| `inbox.md` | Quick captures awaiting a decision |
| `inbox-archive.md` | Captures dropped, superseded, or resolved without action |
| `backlog.md` | Scoped work not yet in focus |
| `waiting-for.md` | Things blocked on someone else |
| `collaborators.md` | Who gets a report from the weekly review, and how to write for them |
| `standups/YYYY-MM-DD.md` | Each day's stand-up, with the day's recap appended to it |
| `reports/time-log.csv` | The time log |
| `reports/weekly/YYYY-Www.md` | Weekly reviews (ISO week) |
| `reports/collaborators/<name>-YYYY-Www.md` | Draft reports for collaborators |
| `reports/retros/YYYY-MM.md` | Monthly retrospectives |

All of it is plain text.

## Git

TASKS is a Git repository by default: `init` creates a local one, and `use_git` in `SYSTEM.md`
records the choice. When `use_git` is `yes`:

- **Commit when a ritual finishes**, with a short message naming it, such as `Stand-up 2026-01-12`
  or `focus: add Draft the risk register`. Commit only files under TASKS.
- **Never push, and never create a remote.** The user sets up a private remote if they want one,
  and pushes themselves unless they have said that pushing is routine there.
- **History is a second source for the reviews.** `git log -p -- FOCUS.md` shows every slot
  change with its date. Use it where a command says so.

**The files are the record; Git checks and preserves it.** Every fact a ritual needs is written
into the files, as the closure lines are, so nothing is true only because of a log entry. Where
the log shows a change the files do not record, report the difference; never resolve it silently.

When `use_git` is `no`, skip the commits and the history checks, and say once per review that
slot-change history is not available. Everything else works the same.

## The day file

`standups/YYYY-MM-DD.md` is one file per day, shared by three commands. They agree on these
headings, so each can find what the others wrote:

| Heading | Written by | Read by |
| --- | --- | --- |
| `## Today`, with `### Commitments` beneath it | Stand-up | Recap |
| `## Closed today` | Done, and the recap | Recap, weekly review |
| `## Recap` (a second run that day is `## Recap (HH:MM)`) | Recap | Next stand-up, weekly review |
| `### Tomorrow`, beneath `## Recap` | Recap | Next stand-up |

Lines under `## Closed today` take one of three forms:

```text
- Done: <task> (<project>), N days in focus since YYYY-MM-DD. <note, if any>
- Done (inbox): <a small task that never held a slot> (<project, if known>)
- Dropped: <task> (<project>), N days in focus. <why>
```

The days in focus are written here because a slot's `Started` date is gone once the slot is
cleared. There is one such heading per file: add to it, never repeat it. `Dropped` lines are not
completions; the weekly review lists them apart. A second stand-up on the same day is appended
after a horizontal rule.

## Focus slots

- A slot holds **one task with a definite finish**, sized from about an hour to about a week. A
  project is a tag in the task's `Project` field, never the thing a slot holds.
- `focus_limit` in `SYSTEM.md` caps the number of slots. Finish before starting.
- A filled slot is a `## Slot N: <task>` heading followed by these fields, one per line:
  `- **Project:**`, `- **Started:** YYYY-MM-DD`, `- **Deadline:** YYYY-MM-DD` (or `—`),
  `- **Done =**`, and `- **Next action:**`. Two more are optional and worth having:
  `- **Why this matters:**` (one sentence on what finishing it makes possible, or what slipping
  costs) and `- **Blocked by:**` (what or who is in the way; remove the line when it clears).
  An empty slot is `## Slot N: [Empty]`.
- **Days in focus** is today minus `Started`, counting the start day as day 1. Weekend days count
  only if `count_weekends` is `yes`. A task queued at a weekend review starts on the Monday.
- When the next action changes, replace it and keep the old one on the same line after a `↻` with
  its date, so the slot shows its own history.
- Whenever a slot changes, set `**Last updated:**` at the top of `FOCUS.md` to today's date.
- A deadline is described as `in N days`, `tomorrow`, `TODAY`, or `OVERDUE by N days`.
- A task promoted from the inbox or the backlog loses its row there: the filled slot is its record.
- A paused task goes back to `backlog.md`, with
  `paused YYYY-MM-DD after N days in focus: <why>; return when <condition>; next action was <...>`
  in its Notes. A dropped task gets a `Dropped` line in the day file.
- A scoping check applies whenever something enters a slot: too broad (a whole project, or weeks of
  work), too narrow (a single action), or no clear finish. Push back and help rescope.

## Escalation

For each filled slot, from its days in focus and the `SYSTEM.md` parameters:

| Days in focus | Stance |
| --- | --- |
| Below `escalation_question_day` | Neutral: state the status |
| From `escalation_question_day` | Curious: what moved yesterday, and is the next action still right? |
| From `escalation_confront_day` | Direct: what is blocking this, specifically? |
| From `escalation_abandon_day` | Decide: recommit with a changed plan, pause with a condition for return, drop it, or ask for help |

If there is evidence of real progress in the last seven days, cap the stance at Direct however long
the task has run. Long is not the problem; long with no movement is. Say so when the cap applies.

## Tone

`standup_tone` in `SYSTEM.md` sets the voice of the stand-up, recap, and reviews.

- **gentle:** plain and kind; name the gap once and move on.
- **direct:** no pleasantries and no softening; state what the record shows.
- **confrontational:** direct, and connects each slip to what it costs; asks hard questions and
  expects answers; names avoidance when easy work moves and hard work does not.

Whatever the tone, state facts from the files, not impressions, and never invent a number, a date,
or a commitment. Reports for collaborators never use the internal tone: they use the tone set for
that person in `collaborators.md`.

## Inbox dispositions

The inbox is a working in-tray, not a log. A row leaves when it is dealt with:

| Disposition | Where the record goes |
| --- | --- |
| Done (a small task) | The day's recap, then the weekly review's Completions |
| Moved to backlog | A new row in `backlog.md`, with `(captured YYYY-MM-DD from inbox)` |
| Promoted to focus | A filled slot in `FOCUS.md` |
| Folded into an existing backlog row | A dated note on that row |
| Dropped, superseded, or resolved without action | `inbox-archive.md`, with the date and reason |

An inbox row is `- [ ] YYYY-MM-DD HH:MM | <text>`. A row captured by another ritual carries a tag
saying which, such as `[track-followup]` or `[recap]`; a backlog row added straight from a ritual
carries `(captured YYYY-MM-DD from recap)` in the same way. A wait on someone else goes to
`waiting-for.md`, not the inbox. A task for a slot already in focus goes on that slot.

## Closure record

The weekly review's Completions section is the record of what was finished. Each day's closures
are listed under `## Closed today` in the day file; the weekly review gathers them; the retro
rolls the month's reviews up.

A Completions line is `- YYYY-MM-DD | <project> | <task> | N days in focus`, with
`days not recorded` where the count is unknown and `(added at review)` on a closure that surfaced
only at the review. A review that covers more than one week is saved under the last week it
covers, and its header names every week; the collaborator reports follow the same rule. The retro
writes `Last retro: YYYY-MM-DD (covering YYYY-MM)` in `SYSTEM.md`.

## Time log

`reports/time-log.csv` has the header `date,project,hours,description,notes`. One row per entry;
the description always in double quotes, with any inner double quote doubled. `date` is the day the
work was done. `notes` is free: `catch-up` for hours logged on a later day, or a sub-tag.
An average against `workday_target_hours` is taken over Monday to Friday; weekend hours still
count in the totals.

## Lists that are never deleted

Checklist items and waiting-for rows are marked done with the date, or struck through; they are not
deleted. Parameter changes are added to the change log in `SYSTEM.md`, with the reason.

## Messages to other people

A report or message for someone else is always a draft. Save it, say it is ready for review, and
stop. Nothing is sent, posted, or shared under the user's name until they have read the actual text
and said to send it.
