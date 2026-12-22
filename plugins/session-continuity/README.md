# Session continuity

Carries working state from one session with an AI assistant to the next.

An assistant starts every session knowing nothing of the last one. What it knew then (what was
decided and by whom, what is half done, what was learned along the way) is gone unless someone
wrote it down while it was still in view. This plugin makes writing it down a short ritual at the
end of a session, and reading it back automatic at the start of the next.

It keeps plain Markdown files, in your project and in your home folder. Nothing is hidden, and
nothing depends on this plugin to be read.

## What it keeps

| File | Where | Holds |
| --- | --- | --- |
| Continuity log | `wiki/continuity.md` in each project | Where the work stands: done, decided, in progress, next |
| Working notes | `wiki/working-notes.md` in each project | Numbered, dated observations worth finding again |
| Scratchpad | `~/notes/scratchpad.md` | Short rules for how to work, across every project |

The three answer different questions: where did we stop, what did we learn, and how do we work.
[`reference/protocol.md`](reference/protocol.md) sets out how an entry in each is written.

## Commands

| Command | What it does |
| --- | --- |
| `/session-continuity:init` | Creates the files from empty templates; never overwrites |
| `/session-continuity:handoff` | Closes a session: saves the continuity log first, asks everything that needs you in one message (open decisions, working notes, how to work), records the answers, commits and pushes, and only then ends with a prompt to paste into the next session |
| `/session-continuity:observe` | Records one numbered observation in the working notes, after showing you the draft |

A hook prints a few lines at the start of every session in a project that has a continuity log:
the branch and whether it is behind its remote, the latest continuity entry with its age and its
line numbers, the number of working notes, and where the scratchpad is. A log kept for months is
too big to read whole; the line numbers let the assistant read the part that matters. A project
without a continuity log sees nothing.

If your log keeps one section for the next session, put the words START HERE in its heading, in
capitals. The hook then names that section first. Mark it `[x]`, or superseded, when it is spent.

## Install

```text
/plugin marketplace add saross/research-agent-toolkit
/plugin install session-continuity@research-agent-toolkit
```

Then, in a project:

```text
/session-continuity:init
```

## Options

All five are optional. Set them at install, or later with `/plugin configure session-continuity`.

| Option | Default | Meaning |
| --- | --- | --- |
| `continuity_file` | `wiki/continuity.md` | Path of the continuity log, relative to each project |
| `working_notes_file` | `wiki/working-notes.md` | Path of the working notes, relative to each project |
| `scratchpad_path` | `~/notes/scratchpad.md` | Full path of the scratchpad |
| `observations_dir` | not set (off) | Full path of a private folder for observations about the collaboration |
| `observations_register` | `professional` | How those observations are written: `professional` or `full` (below) |

From version 0.2.0 the plugin needs Claude Code 2.1.271 or later: earlier versions cannot load a
plugin whose option offers a fixed list of values.

## Observations about the collaboration

Off unless you set `observations_dir`. When it is set, the session-close ritual also writes two
files there: what you said in passing about the assistant's work, quoted word for word; and what
the assistant noticed about how you work, with its own mistakes. They are useful for improving
how the two of you work together, and they are about you. A private folder, outside any project
you share or might hand over, is the safest place. If colleagues can read the folder, leave
`observations_register` at `professional`.

**One folder or several.** `observations_dir` is one folder for every project on that machine or
account, and each entry names its project. That suits an account where everything is written in
the professional register, such as a work account. If one machine holds both private projects and
projects that colleagues can read, either keep the folder private and outside all of them, or
leave the register at `professional`. The plugin does not yet support a separate folder or
register per project.

`observations_register` sets how the entries are written:

- `professional`, the default: each lesson in general terms, without retelling the incident; no
  other person named or judged; no security detail; no confidential figures, prices, terms, or
  client status; and nothing about you beyond a generic energy level, such as "a low-energy day".
  Your own working habits and decisions are still recorded. A lesson that cannot be written this
  way is said in the session's closing message instead.
- `full`: each incident as it happened, with the people and the context, for a folder only you
  read.

The default is `professional` because the folder may be committed to a repository that
colleagues can read, and a study of existing observation files found the lessons harmless and the
retold incidents sensitive. Any value other than `full` is read as `professional`.

A team may choose to record its client and partner relationships by name (who the contact is,
what was agreed), in a professional tone. If yours does, say so in the project's own
instructions, such as its `CLAUDE.md`.

## What the session-start check does on the network

To say whether the project is behind its remote, the hook runs `git fetch` with a five-second
limit and with prompts switched off. On a slow or absent network it gives up, and the status line
says the remote was not checked. It never asks for a password and never changes your files.

## Origins

Extracted from a personal system in daily use across research and software projects, where the
session-close ritual and its files were refined over many sessions. The parts that depended on
that system (a memory store, review loops between agents, a personal wiki) are left out; what
remains needs only Markdown files and, optionally, Git.

## Licence

Apache-2.0, as for the rest of the toolkit.
