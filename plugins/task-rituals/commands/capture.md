---
description: Add a quick capture to the inbox, to be decided on later
argument-hint: "[what to capture]"
---

# Capture to the inbox

For anything that should not be lost and does not need a decision now.

The capture: $ARGUMENTS

## Find the task folder

The folder that holds the task files is the path on the line below:

```text
${user_config.tasks_dir}
```

The option is **not set** if that line is empty, or if it is an unfilled placeholder: a dollar
sign, an opening brace, the words `user_config.tasks_dir`, and a closing brace. In either case the
folder is `~/task-system`. Below, **TASKS** means this folder.

If TASKS has no `inbox.md`, stop and ask the user to run `/task-rituals:init`.

## Steps

1. If the request is empty, ask what to capture.
2. Decide where it belongs, as `${CLAUDE_PLUGIN_ROOT}/reference/layout.md` sets out under "Inbox
   dispositions": a wait on someone else is a row in `waiting-for.md`; a task for a slot already
   in focus goes on that slot; everything else is an inbox row.
3. For an inbox row, append `- [ ] YYYY-MM-DD HH:MM | <text>` to `inbox.md`, in the user's words,
   with enough context to make sense in a month. Add a project tag if it is clear; don't guess one.
4. Commit, as "Git" in the layout reference says.
5. Confirm in one line where it went, and give the inbox count. Don't start work on the item.
