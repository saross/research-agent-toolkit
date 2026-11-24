---
description: Review the past week from the task files, plan the next, and draft collaborator reports
argument-hint: "[this-week | YYYY-Www | YYYY-Www to YYYY-Www]"
---

# Weekly review

The weekly reckoning: what was finished, where the time went, what is stuck, and which task sits
in which focus slot next week. It also drafts a short report for each person in
`collaborators.md`.

The user's request: $ARGUMENTS

## Find the task folder

The folder that holds the task files is the path on the line below:

```text
${user_config.tasks_dir}
```

The option is **not set** if that line is empty, or if it is an unfilled placeholder: a dollar
sign, an opening brace, the words `user_config.tasks_dir`, and a closing brace. In either case the
folder is `~/task-system`. Below, **TASKS** means this folder.

If TASKS has no `FOCUS.md`, `SYSTEM.md`, `inbox.md`, `waiting-for.md`, `collaborators.md`, or
`reports/time-log.csv`, stop and ask the user to run `/task-rituals:init`. Read
`${CLAUDE_PLUGIN_ROOT}/reference/layout.md` once per session: the steps below name its sections.

## 1. Set the period

- No request: the last complete ISO week, Monday to Sunday. If `review_cadence` in `SYSTEM.md` is
  `fortnightly`, the last two complete weeks.
- `this-week`: this Monday to today, marked as partial throughout.
- `YYYY-Www`, or `YYYY-Www to YYYY-Www`: those weeks.

Then list `reports/weekly/`. If a complete week since the last review has no review of its own,
say which and offer to cover it in this one. One review may cover several weeks: its header names
every week it covers, totals are given for each week and for the whole period, and it is saved
under the last week it covers. State the period at the top of everything that follows.

## 2. Gather the record

Read, for the period:

- every `standups/YYYY-MM-DD.md`: the day's commitments, the escalation questions asked and how
  they were answered, the `## Recap` section, and the `## Closed today` section;
- the rows of `reports/time-log.csv` whose `date` falls in the period;
- `FOCUS.md`: each slot's project, start, deadline, and next action with its `↻` history;
- `inbox.md`, `waiting-for.md`, and `backlog.md` as they stand;
- the latest earlier review in `reports/weekly/`, for its scorecard;
- `collaborators.md`: each person's projects, context, tone, and sensitivities.

A weekday with no stand-up file is a gap in the record. List those days; don't fill them in by
guessing.

## 3. Completions

This section of the review is the closure record, as "Closure record" in the layout reference
says. Build it with care:

1. Take every `Done` line from the `## Closed today` sections in the period ("The day file" in
   the layout reference gives the forms). `Dropped` lines are not completions: list them after
   the completions, under `### Dropped`, with the reason each gives.
2. Time-log descriptions such as "submitted the report" may corroborate a closure; never count
   one on its own. If a description suggests a closure that no record holds, ask the user.
3. Ask the user once whether anything else was finished in the period, naming the days with no
   stand-up file. Mark what they add `(added at review)`.
4. Remove duplicates, and write one line per closure in this form, so the retro can count them:

   ```text
   ### Focus tasks finished

   - YYYY-MM-DD | <project> | <task> | <N> days in focus

   ### Other tasks finished

   - YYYY-MM-DD | <project> | <task>
   ```

   Take days in focus from the record; where it does not give them, write `days not recorded`.

If nothing was finished, write "Nothing finished this period." and don't soften it.

## 4. Committed versus actual, and time

- **Commitments.** For each day, set what the stand-up committed to against what its `## Recap`
  records. Count the commitments met, partly met, and not met, and list the ones not met. Where a
  day's recap does not say, that day's count is not available.
- **Time.** From the time-log rows, total the hours by project and by day, with row and column
  totals, as a `/task-rituals:track` summary shows them. Average the hours over the weekdays in
  the period, leaving out any the user says were leave or holidays, and set the average against
  `workday_target_hours`; if that holds no number, leave the target out. Show weekend hours in
  the totals and say they are there. Give the number of rows marked `catch-up`: many of them mean
  the daily logging is slipping.

## 5. Clear the inbox and check the waits

**Inbox.** Every open row in `inbox.md` gets a decision from the table in "Inbox dispositions".
Go through the rows a few at a time, each with a suggested disposition and a one-line reason; the
user confirms or changes each. Then apply the decisions as that table says. A row the user marks
done also goes into this review's Completions, with the date they give and `(added at review)`.
A row the user will not decide on stays in the inbox, and the review names it with its age.

**Waiting for.** For every open row in `waiting-for.md`, give how long it has waited (from
`Since`) and how long since `Last followed up`. A row is due a follow-up when a week or more has
passed since the later of those dates. For each row that is due, ask the user: follow up, keep
waiting, or close. To follow up, offer a draft message, as "Messages to other people" requires,
and write today's date in `Last followed up` only when the user says they have followed up. Close
a row as "Lists that are never deleted" says.

## 6. Focus state and patterns

**Focus state.** For each slot: the task, its project, its days in focus, the deadline and how far
off it is, and the stance its days reach under "Escalation", noting when the cap for recent
progress applies. Flag a next action that is missing or has not changed all period. If TASKS is
a Git repository, read `git log -p -- FOCUS.md` for the period and list the slot changes it
shows (tasks added, closed, paused, dropped, and next actions replaced), with dates; say when
the log shows a change the day files do not record.

**Patterns.** Read across the stand-ups, recaps, completions, and time totals, and report only
what the files show, with the evidence: for example, "Monday's stand-up committed to the budget
draft; by Friday the time log shows no hours on it, and the hours went to admin." Look for:

- work that moved and work that did not, and whether the hard work is the work that stalled;
- what helped tasks finish: one task at a time, a deadline, someone waiting on the result;
- commitments that slipped more than once, and on which project or day of the week;
- friction with the system itself, such as rituals skipped or files left stale, for the retro.

If the record is too thin for a pattern, say so in one line.

## 7. Plan next week

Propose which task sits in which slot next week, up to `focus_limit`: the slots that carry on, the
ones expected to finish, and the backlog task to promote into each slot that opens, with deadlines
in view. Apply the scoping check in "Focus slots" to anything entering a slot. The user decides.
Record the plan as a table of slot, task, project, and deadline, leaving a deadline blank unless
the files or the user give one. If the user wants `FOCUS.md` changed now, make the change as
`/task-rituals:focus` does; a task queued at a weekend review starts on the Monday.

## 8. One strategic question

Ask one question about direction, not tactics, connecting the period to larger goals and what is
at stake: for example, "Two weeks of admin finished and the report not started: is the time going
where you said it would?" A good week gets a lighter question. Wait for the answer, and record it.

## 9. Save the review

Write the review in the voice `standup_tone` sets, as "Tone" describes, and save it to
`reports/weekly/YYYY-Www.md` for the ISO week (`date +%G-W%V` gives it). If the file exists, ask
before replacing it. Sections, in order:

1. A header naming the period and every week it covers, marked partial for `this-week`.
2. **Scorecard:** each measure below, with this period's figure and the change since the last
   review (`n/a` when there is no earlier review). A figure that cannot be counted is "not
   available".
3. **Completions**, from step 3.
4. **Committed versus actual** and **Time**, from step 4.
5. **Inbox** (the decisions applied and the rows left) and **Waiting for**, from step 5.
6. **Focus state** and **Patterns**, from step 6.
7. **Next week**, from step 7, and the **Question** with its answer, from step 8.

The scorecard measures are: focus tasks finished; other tasks finished; commitments met out of
commitments made; stand-up files out of weekdays; hours tracked, with the weekday average against
the target; inbox rows before and after the pass; and open waiting-for rows, with how many were
due a follow-up.

## 10. Draft the collaborator reports

For each person with a `## Name` entry in `collaborators.md` (the commented example is not one):

1. Keep only what concerns the projects in their **Projects** field: completions, focus state,
   hours, waiting-for rows, and next week's plan.
2. Write a short report in the first person, as the user, in the **Tone** set for that person.
   Never use the internal tone or its content: no escalation stances, no talk of avoidance, and
   no strategic question. Respect their **Sensitivities**.
3. For each of their projects, write these parts. **Progress:** what was done, plainly; if
   nothing, say so without inventing a reason. **Next:** concrete steps from next week's plan and
   the slots' next actions. **Blockers:** from the `Blocked by` field of slots in that
   project and from open waiting-for rows, stated plainly and without blame; leave the part out
   when there are none. **Needed from you:** from waiting-for rows on that person and the
   record, or "Nothing right now".
4. Save it to `reports/collaborators/<name-lowercase>-YYYY-Www.md`: the name in lower case with
   hyphens for spaces, and the same week as the review.

If none of a person's projects had any activity and nothing is needed from them, say so and ask
whether to write their report at all. These reports are drafts under "Messages to other people":
the user reads and sends each one themselves. Never send, post, or share one.

## 11. Close

1. Show the review, then list the collaborator reports with their paths, marked as drafts.
2. Read `Last retro` in `SYSTEM.md` and the newest file in `reports/retros/`. If a whole period of
   `retro_cadence` has ended since the last retro covered, or there has been no retro, say a retro
   is due and suggest `/task-rituals:retro`.
3. Commit, as the paragraph under "Files" in the layout reference says.

## Rules

- Every figure is counted from the files or computed from time-log rows. One that cannot be is
  "not available"; never estimate a total, a date, or a commitment.
- Keep the scorecard to figures. Interpretation belongs in Patterns and the question.
- A missing record is information: "No stand-ups on Tuesday or Wednesday" goes in the review.
- A first review has no trend to show, and that is expected.
