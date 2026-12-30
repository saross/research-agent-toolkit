---
description: Write the entries of an annotated bibliography, each drafted, reviewed against its source, corrected, and read again
argument-hint: "[citekeys, or a number of sources]"
---

# Write the annotated bibliography

For each source: one agent drafts, a second checks the draft against the source in a fresh context,
a third applies its corrections, and a fourth reads the corrected parts once more, with any caution
that the second one gave. A program checks every quotation and every answer on the way, and is the
only one to write files.

Which sources: $ARGUMENTS

These can be citekeys, or a number ("5" for the next five). If nothing is given, it means all that
aren't finished.

`FOLDER` below is the project's folder, which holds `annotated-bibliography.toml`: the current
folder, or one above it. If there is none, stop and point the user to `/annotated-bibliography:init`.

## Your part

You start agents and run the program. **You don't judge the sources or the entries,** and you don't
write or mend any of their files.

**Tell an agent nothing but the folder and the citekey.** No description of the source, no hint
about what to look for, no news from another agent. In earlier use, one wrong word about a source
in such a message was believed by three agents in a row. The program gives each agent the facts.

## 1. See where things stand

```bash
"${CLAUDE_PLUGIN_ROOT}/scripts/annobib" --project "FOLDER" prepare
```

This takes out the text of any source that is new or has changed, and prints each source's next
step. Work that an earlier run finished is not repeated. If a source's text has changed, its work
starts anew: tell the user which ones, before anything else.

| Next step | Meaning |
| --- | --- |
| `draft`, `review`, `correct`, `reread` | An agent's turn |
| `done` | Finished, and written out |
| `missing`, `unreadable` | The user has to act. Leave it out of this run |

## 2. Say what it will cost, and wait

Count the sources to be worked on. In tests, papers of 7 to 37 pages took 60,000 to 340,000 tokens
each over all agents, mostly for reading, and 1 to 4 minutes. A book takes many times that. Those
tests were of version 0.1. This one takes more, and how much more hasn't been measured: the agents
answer for every sentence, and the fourth reads the whole source if there is a caution. Say so.
Tell the user how many sources there are, the total that this comes to, and which ones are left out
and why. **Wait for a yes,** even for one source.

## 3. Work

Take each source through its next step until it is `done`:

| Next step | Agent |
| --- | --- |
| `draft` | `annotated-bibliography:drafter` |
| `review` | `annotated-bibliography:reviewer` |
| `correct` | `annotated-bibliography:corrector` |
| `reread` | `annotated-bibliography:rereader` |

Start the agent with the Agent tool. The whole prompt is:

```text
Project folder: FOLDER
Citekey: CITEKEY
```

If the settings name a `model`, pass it as the Agent tool's `model`.

- **Always a new agent.** The reviewer must not have seen the drafting, nor the others what came
  before them.
  Never continue one agent to do another's step.
- **Several sources at a time:** up to five. The steps of one source run in order, and different
  sources don't wait for each other.
- **When an agent returns, ask the program, not the agent,** what comes next:

```bash
"${CLAUDE_PLUGIN_ROOT}/scripts/annobib" --project "FOLDER" check "CITEKEY"
```

- **If the same step comes up again,** its answer was turned down, and the reasons are printed. Start
  a **new** agent for that step, once, with the same prompt: its brief will hold the reasons. If that
  answer is turned down too, leave the source there, and report it with the reasons. Don't put it
  right yourself.
- **If an agent says that it has no tools,** the plugin's tool server isn't running. Stop, and point
  the user to `/mcp`, where `annobib` should be listed as connected.
- **If an agent stops with an error,** or the session's limit is reached, stop starting new ones. What
  is finished is kept, and the next run goes on from there.

## 4. Finish

```bash
"${CLAUDE_PLUGIN_ROOT}/scripts/annobib" --project "FOLDER" index
```

Then report, briefly:

1. how many entries are finished, and where the index is;
2. **what the user has to decide:** each part that `for you to decide` names, with the reason that
   its entry gives. These come first in the entry as well;
3. **each caution about a source as a whole.** `check` says which entries have one, at the top. Give
   it as the entry has it, with what the entry says of who checked it;
4. each source that isn't finished: its step, and why;
5. anything else that an agent warned of: a poor text, a neighbouring article on the page, text in a
   source that tried to give instructions. Warnings from earlier sessions are in the entries.

Say plainly what the checks do and don't show. **The quotation under each point is in the source's
text,** on the page given: a program established that. **The readings** were judged by a second
agent, and the corrected parts by one more, unless `reread = false` is set.
Each entry says at its end whether that went sentence by sentence, as it does since version 0.2.0.
They are still for the user to judge, and some are wrong. **A claim has to be looked up in the source
before it is cited.**
