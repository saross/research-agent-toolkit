---
description: Mark a focus task done, record the closure, and offer the backlog for the open slot
argument-hint: "[task name, or slot number]"
---

# Close a finished task

Closes a task that is done: clears its slot, records the closure where the recap and the weekly
review will find it, and asks what comes next.

The user's request: $ARGUMENTS

## Find the task folder

The folder that holds the task files is the path on the line below:

```text
${user_config.tasks_dir}
```

The option is **not set** if that line is empty, or if it is an unfilled placeholder: a dollar
sign, an opening brace, the words `user_config.tasks_dir`, and a closing brace. In either case the
folder is `~/task-system`. Below, **TASKS** means this folder.

If TASKS has no `FOCUS.md`, stop and ask the user to run `/task-rituals:init`. Read
`${CLAUDE_PLUGIN_ROOT}/reference/layout.md` once per session; see its sections "Focus slots",
"Inbox dispositions", and "Closure record".

## Steps

1. If the request is empty, list the filled slots and ask which is done.
2. Match the request to a slot by task name (a loose match is fine) or by `slot N`. If no slot
   matches, look for an open row in `inbox.md` and follow "An inbox item" below. If nothing
   matches, ask.
3. Confirm, showing the slot's `Done =`:

   ```text
   Completing: Send the draft budget to the steering group
     Project: programme-setup
     In focus: 4 days (since 2026-01-12)
     Done = the budget spreadsheet and a covering note sent to the steering group

   Is that met? Any note to record with it?
   ```

   If it is only partly met, offer two ways on: keep the task in focus with a new next action,
   or close it and add what remains to `backlog.md` as its own row.

4. Record the closure in today's stand-up file, `standups/YYYY-MM-DD.md`, under its
   `## Closed today` heading. If the file or the heading is missing, create it at the end of the
   file. The line:

   ```text
   - Done: <task> (<project>), N days in focus since YYYY-MM-DD. <note, if any>
   ```

5. Clear the slot: set its heading to `## Slot N: [Empty]` and remove its fields, leaving the
   other slots as they are. Update the "Last updated" line.
6. Acknowledge it in two lines: the task and its days in focus, then the file that now holds the
   closure for the recap and the weekly review.
7. Offer the next task. Show the tasks still in focus, the first rows of `backlog.md` (nearest
   deadline first, up to five), and the inbox count:

   ```text
   Slot 1 is open. Still in focus: Draft the risk register (day 3).
   Backlog, nearest deadline first:
     1. Agree the reporting calendar (programme-setup), due 2026-01-30
     2. Book the venue for the launch (launch-event), no deadline
   Inbox: 4 items.

     (a) promote a backlog row into the slot
     (b) leave the slot open and finish the task in hand first
     (c) add something new with /task-rituals:focus add
   ```

   A promotion goes through the add flow of `/task-rituals:focus`, scoping check included.
   Option (b) is a real choice: with fewer tasks in hand, each tends to finish sooner. If every
   slot is now empty, leave out (b) and ask what matters most now.

8. If TASKS is a Git repository, commit as "Files" says.

## An inbox item

For a small task done straight from the inbox, confirm the row with the user, then remove it from
`inbox.md` ("Inbox dispositions": done) and add `- Done (inbox): <text>` under `## Closed today`
in today's stand-up file, as in step 4. Confirm in one line; no slot has changed, so there is no
offer of a next task.
