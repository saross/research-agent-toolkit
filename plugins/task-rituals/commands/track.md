---
description: Log hours against a project in the time log, or show a summary for a week or month
argument-hint: "[project] [hours] [description] | summary [week|month|YYYY-MM-DD]"
---

# Track time

Light daily logging for seeing where time goes. Hours are approximate.

The user's request: $ARGUMENTS

## Find the task folder

The folder that holds the task files is the path on the line below:

```text
${user_config.tasks_dir}
```

The option is **not set** if that line is empty, or if it is an unfilled placeholder: a dollar
sign, an opening brace, the words `user_config.tasks_dir`, and a closing brace. In either case the
folder is `~/task-system`. Below, **TASKS** means this folder.

If TASKS has no `reports/time-log.csv`, stop and ask the user to run `/task-rituals:init`. Read
`${CLAUDE_PLUGIN_ROOT}/reference/layout.md` once per session for the time log's format.

## Recording

1. Take the project, the hours, and the description from the request. Several entries can come in
   one request, and each may name its own day.
2. Write the project in lower case with hyphens. If it matches no project already in the log,
   say so and offer the closest existing name before adding a new one.
3. Check that the hours are a positive number no greater than 16.
4. Append one row per entry to `reports/time-log.csv`. Use the day the work was done; if the user
   doesn't say, use today, and ask when a morning entry could belong to the day before. Put
   `catch-up` in `notes` for hours logged on a later day.
5. Confirm each entry, then give the day's total by project:

   ```text
   Tracked: 1.5 h on programme-setup: "Drafted the steering group agenda"
   Today's total: 4 h (programme-setup 2.5, admin 1.5)
   ```

6. If there was no description, record the entry and suggest adding one next time.
7. Ask once, in one line: **Any follow-up tasks from this block? (quick list, or "none")**
   Handle the answer as a capture: nothing for "none"; a wait on someone else goes to
   `waiting-for.md`; a task for a slot already in focus goes on that slot in `FOCUS.md`; anything
   else becomes an inbox row tagged `[track-followup]`.
8. Commit, as "Git" in the layout reference says.

## Summary

For `summary` (this week, Monday to Sunday), `summary month`, or `summary YYYY-MM-DD` (the week
holding that date): read the log, keep the rows in the period, and show a table of projects
against days with row and column totals. For a month, show weekly subtotals and a grand total.
Compute every total from the rows; never estimate one.
