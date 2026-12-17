# Task rituals

Have you always wanted your own personal assistant to help you manage your time?

This is a small personal task system for people who work with Claude Code every day. It consists
of a folder of plain Markdown files and nine commands to read and write them. The files hold the
state; the rituals keep it honest.

It was built by and for one user through months of daily use, then stripped of everything
particular to him. Change it to fit your needs: you control the parameters, which can be tuned
during a periodic 'retrospective'.

## The idea

- **A few focus slots, not a long list.** Three by default. A slot holds one task with a definite
  finish, sized from an hour to about a week. Finish before starting a new one.
- **Everything else has a place.** An inbox for captures awaiting a decision, a backlog for scoped
  work, and a waiting-for list for things blocked on other people.
- **A daily stand-up that reads the record.** It shows how long each task has been in focus and
  what its deadline is, and asks harder questions the longer a task sits without moving.
- **A weekly review that closes the loop.** It records what was finished, empties the inbox,
  chases the waiting-for list, plans the next week, and drafts a short report for each
  collaborator you have listed, such as a supervisor or a co-author.
- **A monthly retrospective on the system itself.**

## Where it comes from

The system borrows from three places and adds one idea of its own.

- **Getting Things Done** (David Allen): the inbox that is emptied by deciding, the waiting-for
  list, and the weekly review.
- **Kanban's limit on work in progress:** the focus slots. A hard cap on what is in hand, so that
  starting something new means finishing or dropping something first.
- **The stand-up and the retrospective** of agile teams, run by the assistant for the user.
- **Its own idea: accountability that escalates.** The original design set out five principles
  to combat the productivity problems particular to the user who built the system: sequential
  focus wins; parallel sprawl fails; external accountability works; grounded confrontation beats
  nagging (state the gap plainly, connect it to what matters, ask what is really happening); and
  completion counts, not activity.

## Commands

| Command | What it does |
| --- | --- |
| `/task-rituals:init` | Creates the task folder from empty templates; never overwrites |
| `/task-rituals:standup` | The daily check: focus slots, deadlines, inbox, waiting-for, one hard question |
| `/task-rituals:recap` | The end-of-day recap: committed versus actual, closures, hours, tomorrow |
| `/task-rituals:focus` | Shows the slots, or adds, changes, pauses, or drops a task, with a scoping check |
| `/task-rituals:done` | Closes the task in a slot and offers the backlog for the next one |
| `/task-rituals:capture` | Adds a quick capture to the inbox |
| `/task-rituals:track` | Logs hours against a project, or summarises a week or month |
| `/task-rituals:weekly-review` | The weekly review, with draft reports for collaborators |
| `/task-rituals:retro` | The monthly retrospective, with proposed parameter changes |

A hook prints a few lines of task status at the start of every session, so the assistant knows
what is in hand whichever project you open.

## Install

```text
/plugin marketplace add saross/research-agent-toolkit
/plugin install task-rituals@research-agent-toolkit
```

Then, in any session:

```text
/task-rituals:init
```

The task folder is `~/task-system` unless you set the plugin's one option, `tasks_dir`, to another
full path, at install or later with `/plugin configure task-rituals`:

```bash
claude plugin install task-rituals@research-agent-toolkit --config tasks_dir="$HOME/work/tasks"
```

## Your files

The layout and the conventions the commands follow are in
[`reference/layout.md`](reference/layout.md). In short:

| File | What it holds |
| --- | --- |
| `FOCUS.md` | The focus slots |
| `SYSTEM.md` | Parameters (slot limit, escalation days, tone), conventions, and a change log |
| `inbox.md`, `inbox-archive.md` | Captures awaiting a decision, and those dropped |
| `backlog.md` | Scoped work not yet in focus |
| `waiting-for.md` | Things blocked on someone else |
| `collaborators.md` | Who gets a weekly report, and how to write for them |
| `standups/`, `reports/` | Daily stand-ups and recaps, the time log, weekly reviews, retrospectives |

**The folder is a Git repository by default.** `init` creates a local one, and each ritual commits
when it finishes, so every change to a commitment has a date and can be undone. The reviews read
that history to check what changed. Nothing is ever pushed, and no remote is created: add a
**private** remote yourself if you want a backup or a second machine. To run without Git, use
`/task-rituals:init no git`; you lose the history and the checks, and nothing else.

**Keep the folder private.** It will name colleagues and commitments. For work, check where your
organisation allows such notes to be stored. Don't put the repository inside a folder that a sync
client manages (Google Drive, OneDrive, Dropbox): sync clients and Git repositories corrupt each
other.

## Tone

`standup_tone` in `SYSTEM.md` is `direct` by default. `gentle` softens it. `confrontational` is
what the author uses: it connects each slip to what it costs and names avoidance. Reports for
collaborators never use the internal tone; each person's entry in `collaborators.md` sets theirs.

## What it does not do

- **It sends nothing.** Reports and messages are drafts for you to read and send.
- **It calls no service of its own.** The stand-up reads your calendar and mail only if you have
  connected those tools to Claude Code, and it changes nothing in them. No command uses an issue
  tracker, or a paid model call beyond the session you are already in.
- **It remembers only what is in the files.** There is no separate memory store; patterns are
  read from your recent stand-ups, the time log, and the history on each slot.

## Requirements

Claude Code with plugin support, Git, and Python 3.10 or later for the session-start status.
