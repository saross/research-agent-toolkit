---
description: Recap the day against the stand-up: closures, hours, loose ends, and tomorrow's plan
argument-hint: "[what happened today]"
---

# End-of-day recap

The evening partner to `/task-rituals:standup`. It sets what happened against the morning's
commitments, records closures and hours, catches loose ends before they are lost, and sets up
tomorrow. It calibrates and keeps the record; escalation belongs to the stand-up. The voice is
set by `standup_tone`, and facts follow the rule in the layout reference's "Tone" section.

The user's account of the day, if any: $ARGUMENTS

## Find the task folder

The folder that holds the task files is the path on the line below:

```text
${user_config.tasks_dir}
```

The option is **not set** if that line is empty, or if it is an unfilled placeholder: a dollar
sign, an opening brace, the words `user_config.tasks_dir`, and a closing brace. In either case the
folder is `~/task-system`. Below, **TASKS** means this folder.

If TASKS is missing `FOCUS.md`, `inbox.md`, `backlog.md`, `waiting-for.md`, `reports/time-log.csv`,
or the `standups` folder, stop and ask the user to run `/task-rituals:init`. Read
`${CLAUDE_PLUGIN_ROOT}/reference/layout.md` once per session; quoted section names are from it.

## Where the recap goes

Today's file is `standups/YYYY-MM-DD.md`. Append the recap to it beneath a `## Recap` heading,
after the stand-up. If the file is missing, or holds no stand-up, create it or add to it, and tell
the user: "No stand-up today, so there are no commitments to compare." If the file already has a
recap, append another headed `## Recap (HH:MM)`, with the time.

Write the recap to the file as soon as step 2 is agreed, and add to it as each later step ends, so
a session that stops early still leaves a record. The full shape:

```text
## Recap

### Committed vs actual

| # | Committed | What happened |
| --- | --- | --- |
| 1 | <as the stand-up recorded it> | <done, partly done, not started, or changed: why> |

### Also done

<work outside the commitments; with no stand-up, everything done today. Or "None.">

### Estimates

<one or two sentences: were the commitments the right size; what grew, what went faster>

### Developments

<new information, changed deadlines, decisions made. Or "None.">

### Hours

| Project | Hours | Description |
| --- | --- | --- |
| <project> | <hours> | <what the hours went on> |
| **Total** | **<sum of the rows above>** | |

### Captured

- <item>: <the file it went to>

### Tomorrow

- **Fixed:** <meetings, deadlines, and appointments the user named, with times>
- **Focus work:** <"Slot 1: next action", and so on for each filled slot>
- **If time allows:** <anything else the user named; leave the line out if nothing>
```

## Steps

### 1. Gather the day

Read today's file, the rows in `reports/time-log.csv` dated today, `FOCUS.md`, and the parameters
in `SYSTEM.md`. Show in a few lines what they record: the stand-up's commitments, closures already
under `## Closed today`, and the hours logged so far by project.

If the request above is empty, ask: **How did the day go? What did you work on, including what the
files don't show, such as meetings, reading, messages, and admin?** If it gives an account, use it,
and ask only about commitments it leaves out. What the user did is what they say or the files show.
Where there is a gap, ask; don't fill it.

### 2. Committed vs actual

Fill one row per commitment, in the stand-up's wording, with what happened in the user's words.
Then fill "Also done", "Estimates", and "Developments". Record scope that grew as information, not
as failure: "the agenda took the whole afternoon, not an hour" is what the next estimate needs.
Show the draft, take corrections, and write it to the file. Don't hold the write for a question
the user has not answered: write what is known, and put the open question in "Developments" as
`Open: <question>`, to be answered at the next stand-up.

### 3. Closures

Ask what was finished today, and handle each item:

- **A task still in a focus slot:** offer `/task-rituals:done`, which clears the slot and records
  the closure.
- **A small task from the inbox:** remove its row from `inbox.md` and record the closure, as
  "Inbox dispositions" sets out.
- **A wait that resolved:** strike its row through in `waiting-for.md` with today's date, as "Lists
  that are never deleted" sets out. It is a closure only if it finished a task of the user's.
- **Anything else the user counts as finished:** record the closure.

To record a closure, add a line under the `## Closed today` heading in today's file, outside the
recap, in the form "The day file" in the layout reference gives (`- Done (inbox): ...` for a task
that never held a slot). If the heading is there, add beneath it and skip anything already listed;
if not, add the heading after the recap. The weekly review gathers closures from this heading
("Closure record").

### 4. Hours

Propose entries for work not yet in the time log, one per project, from the user's account. Round
to the half hour and lean low: waiting, interruptions, and switching between tasks make active time
shorter than the span of the day. Use project names already in the log; if unsure of a project's
hours, ask rather than guess. If everything is already logged, say so and go to the table.

Show the proposal as a table and ask: **Record these?** On a yes, append the rows with today's date
as `/task-rituals:track` records them ("Time log"), but leave out its follow-up question: step 5
asks it. Then fill "Hours" from all of today's rows, with the total summed from those rows. If
`workday_target_hours` is set, give the total beside it; it is an average, so one day is no verdict.

### 5. What came up

The cheapest time to write down a loose end is the day it appears. Ask these four questions, one at
a time. "None" is a fine answer to any of them, but one reply does not skip the set.

1. **Put off:** did you push anything off during today's work (a subtask, a fix, a follow-up) that
   should be written down before it is forgotten?
2. **Surprises:** did anything take longer or shorter because of steps that weren't in the plan?
   Those steps belong with the task or project they surfaced in, so the next estimate sees them.
3. **Promises and requests:** did you promise anyone something today (a message, a file, a
   review), or did anyone ask something of you? Is there anyone you now need to chase?
4. **Further off:** did anything broader come up (an idea, a tool to try, something to read) that
   is worth a backlog row?

File each item as `/task-rituals:capture` would ("Inbox dispositions"): a wait on someone else to
`waiting-for.md`; a task for a slot in focus onto that slot; a scoped item the user wants in the
backlog to `backlog.md`; everything else to `inbox.md`, tagged `[recap]`. A promise goes in with
the person's name and any due date the user gives. Don't sort or merge items now; when unsure, use
the inbox. List each item under "Captured". If the user wants help with a message they owe, draft
it; it stays a draft ("Messages to other people").

### 6. Next actions

For each filled slot in `FOCUS.md`, ask whether its next action still holds after today. If it
changes, update it as "Focus slots" sets out, with the old action kept after `↻` and today's date,
and set **Last updated** to today. A finished task is a closure (step 3); a new task for a slot
goes through `/task-rituals:focus`.

### 7. Tomorrow

Ask: **What is fixed tomorrow (meetings, deadlines, appointments), and what else do you want to get
to?** Fill "Tomorrow": fixed items only as the user gives them; focus work from each slot's next
action unless the user changes it; the rest under "If time allows". Tomorrow's stand-up starts from
this section, so keep each line concrete.

### 8. Finish

Check that today's file holds the whole recap, show it, and commit, as "Git" in the layout
reference says.

On a Thursday or Friday, look in `reports/weekly/`. If it holds no review for the current ISO week
(with a fortnightly `review_cadence`, none for this week or the last), end with one line suggesting
`/task-rituals:weekly-review`. Look in the folder; don't assume.
