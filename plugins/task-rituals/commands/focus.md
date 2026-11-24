---
description: Show the focus slots, or add, remove, or swap a task, with a scoping check on entry
argument-hint: "[add <task> | remove <task> | swap <current> -> <new>]"
---

# Manage the focus slots

The focus slots hold the few tasks in hand now. This command shows them and changes them, and it
holds the limit: a task enters only when a slot is free and the task is the right size.

The user's request: $ARGUMENTS

## Find the task folder

The folder that holds the task files is the path on the line below:

```text
${user_config.tasks_dir}
```

The option is **not set** if that line is empty, or if it is an unfilled placeholder: a dollar
sign, an opening brace, the words `user_config.tasks_dir`, and a closing brace. In either case the
folder is `~/task-system`. Below, **TASKS** means this folder.

If TASKS has no `FOCUS.md` or `SYSTEM.md`, stop and ask the user to run `/task-rituals:init`. Read
`${CLAUDE_PLUGIN_ROOT}/reference/layout.md` once per session; its "Focus slots" section sets the
slot format, the scoping check, and how days in focus are counted.

## Show (an empty request)

Read `FOCUS.md` and `focus_limit` from `SYSTEM.md`. Give the count of filled slots, then each slot:
the task, its project, its days in focus, its deadline and how far off it is, its next action, and
`Why this matters` and `Blocked by` where the slot has them. Add no commentary unless something is
plainly wrong: every slot empty, a deadline passed, a filled slot missing a field, or more slots
than `focus_limit`.

## Add

1. Count the filled slots: the slot headings that are not `[Empty]`. At `focus_limit`, refuse:

   ```text
   Focus is full (3 of 3):
     Slot 1: Send the draft budget to the steering group
     Slot 2: Draft the risk register
     Slot 3: Agree the reporting calendar

   To add "Book the venue for the launch", remove or swap one of these first:
   /task-rituals:focus remove <task>, or /task-rituals:focus swap <task> -> <new task>
   ```

   The limit holds, even for one small thing. Raising it is a change to `focus_limit` in
   `SYSTEM.md`, with the reason in its change log.

2. Gather the fields that "Focus slots" lists, asking for any the request did not give: the
   task, its project tag (lower case with hyphens; offer the nearest tag already used in
   `FOCUS.md`, `backlog.md`, or the time log), the deadline or none, what done means, and the
   next action. Then ask once, in one line, why it matters: what finishing it makes possible, or
   what slipping costs. Record the answer as `Why this matters`; if the user has none, leave the
   field out. If something is already in the way, record it as `Blocked by`, and if it is a wait
   on a person, add a row to `waiting-for.md` as well.
3. Run the scoping check before writing anything:

   - **Too broad:** a whole project, or weeks of work. Push back:

     ```text
     "Programme setup" sounds like a project, not a task. What would you finish first and
     call done? For example:
       - "Send the draft budget to the steering group", not "Programme setup"
       - "Draft the risk register", not "Governance"
     ```

   - **Too narrow:** a single action, such as "Email the finance officer". Suggest it as the next
     action on a slot already in focus, or as a capture with `/task-rituals:capture`.
   - **No clear finish:** ask "How will you know this is finished? What will exist, or have been
     sent?" The answer becomes `Done =`.

   When a broad task is broken down, the first piece goes into the slot. Offer to add the rest to
   `backlog.md` as rows with the same project, so the whole scope stays in view. For example,
   "Programme setup" might become a slot for "Send the draft budget to the steering group" and
   backlog rows for "Draft the risk register" and "Agree the reporting calendar".

   If the user keeps a task you judged too broad, accept it, and add the concern in a few words
   to the end of its `Done =` line, where the reviews will see it.

4. Write the task into the first empty slot, in the format "Focus slots" gives. `Started` is
   today ("Focus slots" covers a task queued at a weekend). Update the "Last updated" line.
5. If the task came from `inbox.md` or `backlog.md`, remove its row there: the filled slot is now
   its record.
6. Confirm in one line, with the count of filled slots.

## Remove

1. Find the slot by task name (a loose match is fine) or by slot number. If none matches, list
   the filled slots and ask which. If every slot is empty, say there is nothing to remove.
2. Ask what is happening to it:

   ```text
   Removing "Draft the risk register" from focus (day 6). Is it:
     (a) done: use /task-rituals:done, which records the closure
     (b) paused: it goes back to the backlog with a condition for return
     (c) dropped: you are not doing it
   ```

3. For **done**, hand over to `/task-rituals:done` and stop here.
4. For **paused**, ask why, and what would bring it back. Add a row to `backlog.md` with the task,
   its project, and its deadline, and in Notes: `paused YYYY-MM-DD after N days in focus: <why>;
   return when <condition>; next action was <next action>`.
5. For **dropped**, ask why, in a sentence. Record it in today's stand-up file,
   `standups/YYYY-MM-DD.md`, under a `## Closed today` heading, creating the file or the heading
   at its end if missing: `- Dropped: <task> (<project>), N days in focus. <why>`.
6. Clear the slot: set its heading to `## Slot N: [Empty]` and remove its fields. Update the
   "Last updated" line.
7. If every slot is now empty, ask what matters most now, and show the first rows of
   `backlog.md`.

## Swap

`swap <current> -> <new>` is a remove followed by an add, with both checks: the remove asks what
is happening to the current task, and the add runs the scoping check on the new one.

## Churn check

After a remove or a swap, count the tasks that left focus unfinished in the last seven days: the
`paused` notes in `backlog.md` and the `Dropped:` lines in `standups/`. At three or more, say so
once, in the voice `standup_tone` sets ("Tone"). For example, in the `direct` voice:

```text
Three tasks have left focus unfinished this week. Each change costs momentum. Are you rotating
through tasks instead of finishing them?
```

## Finish

Commit, as "Git" in the layout reference says.
