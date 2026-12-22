---
description: Review the task system itself over a month, and tune its parameters on the evidence
argument-hint: "[this-month | YYYY-MM]"
---

# Monthly retro

A review of the system, not of the work: is it helping, and do its parameters still fit? It also
rolls the month's completions into one record.

The user's request: $ARGUMENTS

## Find the task folder

The folder that holds the task files is the path on the line below:

```text
${user_config.tasks_dir}
```

The option is **not set** if that line is empty, or if it is an unfilled placeholder: a dollar
sign, an opening brace, the words `user_config.tasks_dir`, and a closing brace. In either case the
folder is `~/task-system`. Below, **TASKS** means this folder.

If TASKS has no `SYSTEM.md` or `FOCUS.md`, stop and ask the user to run `/task-rituals:init`.
Read `${CLAUDE_PLUGIN_ROOT}/reference/layout.md` once per session: the steps below name its
sections.

## 1. Set the period

The previous calendar month; or `YYYY-MM`, that month; or `this-month`, from the first of this
month to today, marked as partial throughout.

## 2. Gather the record

Read, for the period:

- every weekly review in `reports/weekly/` that covers a day of the month: above all its
  Completions, and also its scorecard, patterns, and question;
- every stand-up file in `standups/` dated in the month;
- the rows of `reports/time-log.csv` dated in the month;
- `SYSTEM.md`: the parameters, the conventions, and the change log;
- `FOCUS.md`, `inbox.md`, `inbox-archive.md`, `backlog.md`, and `waiting-for.md`, for the present
  state and the dated rows they hold;
- the previous retro in `reports/retros/`, for what it proposed and what became of it.

If a week of the month has no weekly review, take that week's closures from the `## Closed today`
sections of its stand-up files, and say that the week had no review.

## 3. Roll up the completions

The Completions lines are dated, one closure each, in the form the weekly review writes. Count
each line by its own date, so that a week across two months is split correctly, and give:

- a table by project: focus tasks finished, other tasks finished, and the total;
- the focus tasks finished, one line each, with the week and the days in focus;
- a table by ISO week: focus tasks finished, other tasks finished, and hours tracked.

This roll-up is the month's closure record, as "Closure record" in the layout reference says.

## 4. Measure the system

Compute each figure from the files. Where one cannot be computed, write "not available" and say
which record is missing.

- **Stand-ups:** stand-up files out of weekdays in the period, and how many have a `## Recap`.
- **Weekly reviews:** reviews held out of reviews due under `review_cadence`.
- **Days in focus:** mean and longest for focus tasks finished; the longest now in a slot.
- **Completion rate:** focus tasks finished, out of all tasks that left focus in the month:
  `Done` lines, against `Dropped` lines in the day files and `paused` notes in `backlog.md`.
- **Focus churn:** tasks that left focus unfinished (dropped or paused), by week. With `use_git` on,
  check both figures against `git log -p -- FOCUS.md` for the month, and report
  any slot change the log shows that the day files do not.
- **Escalation reached:** focus tasks, finished or current, that reached each "Escalation" stage.
- **Commitments:** met out of made, summed from the weekly reviews' scorecards.
- **Hours:** the total, by project, and the weekday average against `workday_target_hours`.
- **Catch-up logging:** time-log rows marked `catch-up`, out of all rows.
- **Inbox:** rows open now and the oldest of them; rows archived, and backlog rows captured from
  the inbox, dated in the month.
- **Waiting for:** open rows, and the oldest of them.

## 5. What the rituals caught and missed

Give the evidence for each point.

- **Caught:** slips a stand-up or review named while there was still time to act; escalation
  questions that led to a changed plan; waits followed up before they stalled.
- **Missed:** closures marked `(added at review)`; deadlines passed with no warning in the
  stand-ups; weekdays with no stand-up or no recap; hours logged only as catch-up.

## 6. Friction

Look for where the system cost more than it gave: rituals skipped or cut short, files left stale,
parameters worked around rather than changed, next actions that never changed, the same question
asked day after day with no new answer. Use the stand-ups, the weekly reviews' patterns, and the
change log. Then ask the user directly what felt like a chore this month, and what helped.

**Records nobody reads.** List the files and folders in TASKS that were written to in the month
and, for each, the ritual that read it back. A record that nothing reads costs time and gives
none back. Take the ones with no reader, the most often written first and at most three in one
retro, and ask the user what each is for. Then offer three choices: give it a reader, naming the
ritual and the step; stop writing it; or keep it as an archive that nobody is expected to read.
Record the answers in the retro, under Friction.

## 7. Parameters

For each parameter in the `SYSTEM.md` table, give its current value, a proposal (keep it, or a
new value), and the evidence from this month. For example: most focus tasks finished on day 4 or
5, so questions from day 3 may be noise; or the direct stance was reached twice and both tasks
then finished, so the threshold is doing its job.

- Propose a change only on evidence from the period. Keeping a value is a valid conclusion.
- Prefer small steps to large swings: stability is worth something.
- A parameter the user worked around more than once is evidence that it needs changing.
- Leave out `standup_calendars` and `standup_mail`. They are the user's choice of what may be read,
  not something to tune. If the user changes one, the Change log row says only that the selection
  changed, without the old or new names.

Put the proposals to the user **one at a time**: accept, change, or reject. For each accepted
change, set the `Current` value in the Parameters table, add a Change log row (date, parameter,
from, to, and why, citing the evidence), and update `Last updated`. If `focus_limit` rises, add
`## Slot N: [Empty]` headings to `FOCUS.md`; if it falls below the filled slots, ask which task
returns to the backlog, and change nothing until the user says. Record rejected proposals in the
retro: they are evidence for the next one.

## 8. Conventions

Review the Conventions section of `SYSTEM.md`. Propose a convention to add where the month shows a
rule the user keeps stating or applying, and one to retire where it is no longer followed or no
longer needed. Put each to the user one at a time. Add an accepted convention with its date and
reason; retire one by striking it through with the date and reason, not by deleting it.

## 9. One question about the system

Ask one question about the system itself, not the work. For example: "Stand-ups ran on half the
weekdays: is this the right system, or the wrong time of day?" or "The last retro's proposals were
all rejected: is the retro asking the right things?" A month in which the system worked gets a
lighter question, such as what would break it. Wait for the answer, and record it.

## 10. Save

1. Write the retro in the voice `standup_tone` sets, as "Tone" describes, with these sections:
   Completions, Measures, Caught and missed, Friction, Parameters and Conventions (each with the
   proposals and decisions), and the question with its answer. Mark it partial for `this-month`.
2. Save it to `reports/retros/YYYY-MM.md` for the month covered, asking before replacing a file.
3. Set `Last retro` in `SYSTEM.md` to `YYYY-MM-DD (covering YYYY-MM)`: today's date and the month
   covered.
4. Show the retro, then commit, as "Git" in the layout reference says.

## Rules

- Never estimate a figure. A gap in the record is reported as a gap: it is evidence too.
- State facts from the files. Don't soften what did not work, and don't invent a success.
- Nothing in `SYSTEM.md` changes without the user's yes; a change applies from the next stand-up.
- The first retro has little to compare against: it sets the baseline.
