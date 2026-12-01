---
description: Record one numbered, dated observation in the project's working notes, without changing earlier ones
argument-hint: "[what was found] [refs: numbers of related observations]"
---

# Record an observation

For a finding worth being able to find again: a result, a cause, a method that worked or failed,
a fact about the material. It is written once, with the next free number, and never edited.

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

This command uses NOTES. If the project has no NOTES file, ask whether to run
`/session-continuity:init` first, and stop if the answer is no. The layout of an observation and
its rules are in `${CLAUDE_PLUGIN_ROOT}/reference/protocol.md`.

## Steps

1. **Work out the finding.** If the request describes it, use that. If the request is empty,
   take the finding from what was just done or discussed, and say in one line what you think it
   is.
2. **Read the last two or three observations** in NOTES, and follow their layout. If the file
   has none yet, use the layout in the protocol.
3. **Take the next number:** the highest number in the file plus one. Search the file to check
   that it is free.
4. **Draft the observation:** a title in the file's style; the finding; the evidence, with the
   path or commit each specific came from, read again at its source; the earlier observations it
   bears on (those the user named, and any others you find by searching the file); and a line of
   search terms.
5. **Show the draft and wait.** Give the user the title, the finding, the cross-references, and
   any caveat, and ask for a yes or changes. Do not write before the answer.
6. **Append it** to NOTES. Change nothing else in the file. If the finding corrects an earlier
   observation, say so in the new one and leave the old one as it is.
7. **Commit,** as "Git" in the protocol says, naming the NOTES file as the path.
8. **Confirm in one line:** the number, the title, and the commit if there was one.
