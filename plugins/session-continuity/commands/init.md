---
description: Create a project's continuity log and working notes, and the scratchpad, from the plugin's templates, without overwriting anything
argument-hint: "[no git]"
---

# Set up the continuity files

Creates the files the other commands read. Safe to run again: it never overwrites a file that
exists.

The user's request: $ARGUMENTS

## Find the files

Four options say where the files are. Each is the path on the line below its name.

Continuity log, relative to the project:

```text
${user_config.continuity_file}
```

Working notes, relative to the project:

```text
${user_config.working_notes_file}
```

Scratchpad, a full path:

```text
${user_config.scratchpad_path}
```

Observations folder, a full path:

```text
${user_config.observations_dir}
```

An option is **not set** if its line is empty, or if it is an unfilled placeholder: a dollar sign,
an opening brace, the words `user_config.` and the option's name, and a closing brace. The
defaults are `wiki/continuity.md`, `wiki/working-notes.md`, and `~/notes/scratchpad.md`; the
observations folder has no default, and when it is not set, observations are switched off. The
project is the folder this session was started in. Below, **CONTINUITY**, **NOTES**,
**SCRATCHPAD**, and **OBSERVATIONS** mean these four.

## Steps

1. **Say what will be created,** with full paths: CONTINUITY and NOTES in this project, and
   SCRATCHPAD. Leave out any that exist. If OBSERVATIONS is set, add its two files,
   `user-observations.md` and `assistant-observations.md`. If everything exists, say so and stop.
2. **Create each missing file** from its template in `${CLAUDE_PLUGIN_ROOT}/templates/`:
   `continuity.md`, `working-notes.md`, `scratchpad.md`, `user-observations.md`, and
   `assistant-observations.md`. Create the folders they need. Copy the template as it is; do not
   fill it in.
3. **Check the observations folder,** if OBSERVATIONS is set. If it is inside this project, warn
   the user that those files are about them and would travel with the project. Offer two choices:
   a folder outside it, or keeping them here in the professional register (the default for
   `observations_register`). Create nothing there until they answer.
4. **Commit,** unless the request says `no git` or the project is not a Git repository: commit
   the new project files by path, as "Git" in `${CLAUDE_PLUGIN_ROOT}/reference/protocol.md` says.
   Do not turn a folder into a repository without being asked.
5. **Report** what was created and what was already there, and tell the user the two commands:
   `/session-continuity:handoff` at the end of a session, and `/session-continuity:observe` for a
   finding worth keeping.
