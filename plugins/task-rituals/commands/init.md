---
description: Create the task folder from the plugin's empty templates, without overwriting anything
argument-hint: "[no git]"
---

# Set up the task folder

Creates the files the other commands read. Safe to run again: it never overwrites a file that
exists.

The user's request: $ARGUMENTS

## Find the task folder

The folder that holds the task files is the path on the line below:

```text
${user_config.tasks_dir}
```

The option is **not set** if that line is empty, or if it is an unfilled placeholder: a dollar
sign, an opening brace, the words `user_config.tasks_dir`, and a closing brace. In either case the
folder is `~/task-system`. Below, **TASKS** means this folder.

## Steps

1. Tell the user which folder will be used, and whether the option is set. If they want a
   different folder, they set it with `/plugin configure task-rituals` and run this again.
2. Create TASKS if it is missing, with the folders `standups`, `reports/weekly`,
   `reports/collaborators`, and `reports/retros`.
3. For each file in `${CLAUDE_PLUGIN_ROOT}/templates/` (`FOCUS.md`, `SYSTEM.md`, `inbox.md`,
   `inbox-archive.md`, `backlog.md`, `waiting-for.md`, `collaborators.md`): copy it into TASKS
   **only if no file of that name is there**. Read each template and write the new file,
   rather than copying with a shell command: the plugin's folder is outside the working
   directory. In a new `FOCUS.md` and `SYSTEM.md`, replace
   `YYYY-MM-DD` on the "Last updated" line with today's date.
4. Create `reports/time-log.csv` if it is missing, holding only the header line
   `date,project,hours,description,notes`.
5. Set up Git, as "Git" in the layout reference sets out. If TASKS is already inside a Git
   repository, use it. Otherwise tell the user a local repository will be created, run `git init`
   in TASKS, and make a first commit of the new files with the message `Set up the task folder`.
   If the request says "no git", or the user declines, skip this and set `use_git` to `no` in
   `SYSTEM.md`. Never create a remote and never push: say that a **private** remote is the user's
   to add, because the files will name people and commitments. If TASKS sits inside a folder that
   a sync client manages (such as Google Drive, OneDrive, or Dropbox), warn that sync clients and
   Git repositories corrupt each other, and suggest a folder outside it.
6. Read `${CLAUDE_PLUGIN_ROOT}/reference/layout.md` and give the user a short orientation: what
   each file is for, and the order to start in. That order is: fill one focus slot with
   `/task-rituals:focus`, add the people who should get reports to `collaborators.md`, then run
   `/task-rituals:standup`.
7. List what was created and what was already there.
