---
description: Close a session cleanly. Updates the project's continuity log, records observations, commits and pushes, and ends with a resume prompt for the next session
argument-hint: "[light | full]"
---

# Close the session

Run when a session is ending and its content is still in view. It writes down what the next
session needs, while that can still be done accurately, and leaves the working tree clean.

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

If the project has no CONTINUITY file, ask whether to run `/session-continuity:init` first, and
stop if the answer is no. Read `${CLAUDE_PLUGIN_ROOT}/reference/protocol.md` for how each file is
written, and follow it.

## How much to do

Match the ritual to the session.

- **Light** (a quick question, routine tidying, nothing decided): steps 1 and 7 only; step 2 only
  if the state of the work changed, and steps 3 and 4 only if there is something to ask.
- **Full** (work done, decisions made, things learned): every step.
- **Checking only** (the session verified something and changed nothing): steps 1 and 7; add a
  continuity entry only if the result changes what happens next.

If the user asked for `light` or `full`, do that. Otherwise say in one line which you chose and
why, and carry on.

## Order: save first, then ask, and write the resume prompt last

A session often closes at the end of a long day, and the user may leave before answering. So the
continuity entry is written and committed first (step 2), with the open questions in it. Then
everything that needs the user is asked in one message (step 3), and the answers are recorded
(steps 4 to 6). The resume prompt (step 7) comes only after that. A resume prompt shown alongside
open questions goes stale as soon as they are answered, and a patched prompt is no use to a user
who needs one block to copy.

## Steps

1. **Sweep for what only this session knows.** Ask yourself: is there anything that can only be
   done, or only be remembered, with this session's context? Look for actions promised for
   another machine or another session; risks or faults noticed in passing and recorded nowhere;
   and state that vanishes with the session (a running process, the reason behind a decision, a
   half-checked idea). Each one is either done now or written where the next session will look:
   usually the continuity entry in step 2. In a light session this is a ten-second "nothing".

2. **Save the continuity entry.** Decide first what you will ask in step 3, including anything
   the previous entry holds over. If OBSERVATIONS is set, draft this session's observations now,
   as step 5 describes, without saving them: some will suggest a question. Then, in CONTINUITY,
   mark finished items done in place, and add one entry for this session at the top, under a
   dated heading, in the layout the protocol gives: done, decided (and by whom), in progress,
   next, open questions, candidate notes, and open how-to-work questions. The last three hold
   what you are about to ask, so nothing is lost if no answer comes. The log travels with the
   project, so word them by the professional rules below, whatever REGISTER is. Before writing
   any filename, count, version, or commit hash, read it again at its source. Leave earlier
   entries as they are. If the project is a Git repository, commit the entry by its path and
   push, as step 6 says.

3. **Ask everything at once, then wait.** Put all that needs the user in one message, as one
   numbered list in three sections, numbered straight through so each item can be answered by
   its number:

   - **Questions and decisions:** anything still open from this session, and any decision the
     next steps depend on. One line each, with your recommendation.
   - **Working notes:** first, any candidates held over from an earlier session; then the
     findings from this session worth finding again. One line each. For each, ask whether the
     problem behind it can simply be fixed, and say so: "fix now" when the fix is small and
     reversible, or "backlog" when it is larger. A note records a problem; a fix removes it, and
     a recorded problem is easily forgotten.
   - **How to work:** short questions about how the two of you should work, above all whether
     something that went well in this session should become the rule. First, any held over from
     an earlier session; then this session's. Each observation you drafted that suggests a rule
     gets its own question. One line each, with the rule you propose.

   Close the message with the form of a short answer (for example, "1 yes; 2 to 4 keep; 5 fix;
   6 no"), and stop. Do not write the resume prompt yet. When one of the decisions could change
   what the notes or questions say, ask the decisions alone first, then the rest. A section with
   nothing in it is left out.

4. **Record the answers,** and bring this session's continuity entry up to date with them.
   - **Working notes:** write the kept ones into NOTES as numbered observations, as
     `/session-continuity:observe` does, and drop the ones the user declines. Make the fixes the
     user approved, and capture the larger ones where the project keeps its backlog. None is a
     normal answer. **No answer is not a no:** a candidate the user has not ruled on is held
     over: its "Candidate notes" line stays in this session's continuity entry, and it is raised
     again at the next handoff. Nothing goes into NOTES without a yes, and nothing is dropped
     without a no.
   - **How to work:** an answer that holds everywhere becomes a dated entry in SCRATCHPAD; one
     that holds for this project only goes in the continuity entry, under "Decided", so that it
     travels with the project. Where the answer is better placed in a command or skill the user
     maintains, say so, and propose the change there instead. A question the user has not
     answered stays under "Open how-to-work questions" in this session's continuity entry, with
     the date it was first asked, and is asked again at every handoff until the user answers. As
     with candidate notes, no answer is not a no: nothing is dropped without a no.
   - **Questions and decisions:** each answer goes in the continuity entry, under "Decided", with
     who decided. An unanswered one stays under "Open questions".

5. **Record observations, only if OBSERVATIONS is set.** Write them in REGISTER, as "The
   observations register" below sets out. In that folder:
   - in `user-observations.md`, quote what the user said in passing about your work, word for
     word, with the date and one line of context. Re-read the session for the wording. Never
     write one on the user's behalf. None is a normal result;
   - in `assistant-observations.md`, write one to four things you noticed about how the user
     works or decides, and your own mistakes in this session with what you would do differently.

   The folder serves every project, so begin each entry with the date and the name of this
   project. Show the user everything you wrote, in full. Written is not the same as seen.

6. **Commit and push.** If the project is a Git repository, commit everything this session
   changed, in one commit for each kind of change (the work itself, the continuity log, the
   notes), naming the paths in each commit. Push if the branch has a remote. Follow the
   project's own Git rules where it has them. If the project works by pull request, list the
   open ones with their check status and ask the user which to merge; you do not merge them
   yourself unless asked. If a push fails, say so and stop. SCRATCHPAD and OBSERVATIONS are
   outside the project: commit them only if their folder is itself a repository.

7. **Write the resume prompt. Always, and last.** End with a short prompt the user can paste
   into the next session: which files to read first, the state in two or three lines, the next
   step, and anything the files do not capture. Put it last, in a fenced block, after the commit
   and push. Keep it short: it points to the continuity entry and does not restate it. If
   anything changes after the prompt is shown, an answer, a decision, or a late fix, update the
   records, commit again, and write the whole prompt again. Never give the user directions for
   editing an earlier prompt: they need one block to copy, as it stands.

## The observations register

One more option sets how the observations in step 5 are written. Its value is on the line below.

```text
${user_config.observations_register}
```

The value is `professional` or `full`. Anything else, including an empty line or an unfilled
placeholder, means `professional`, the default. Below, **REGISTER** means this value. The default
is `professional` because the observations folder may be committed to a repository that
colleagues can read, and a study of existing observation files found the lessons harmless and the
retold incidents sensitive.

**Professional.** Every entry, in both files, keeps to these rules:

1. Write the pattern and the lesson in general terms. Do not retell which document, meeting, or
   decision the incident was.
2. Name no third party (anyone other than the user and you); use a role only where one is
   needed. Do not assess any third party's competence, temperament, or conduct, named or not.
   This rule is about other people: it does not stop you describing the user's own working
   habits and decisions.
3. No security detail: findings, hostnames, account names, access arrangements, or where
   credentials live.
4. No confidential substance: figures, prices, contract or funding terms, client or partner
   status, or unpublished decisions.
5. Nothing about the user's state beyond a generic energy level, such as "a low-energy day" or "a
   high-energy day", with no reason given. No mood, stress, confidence, health, or life outside
   the work. Working preferences are fine.
6. A lesson that cannot be written within these rules stays out of the files. Say it in your
   closing message instead, and you may ask the user whether to record it somewhere private.

The rules hold for quotes in `user-observations.md` too: shorten a quote with an ellipsis to
leave out what breaks them, or leave the quote out.

**Full.** Write the entries as step 5 describes, with the incident, the people, and the context
as they were. This register is for a folder that only the user reads.

## What this does not do

It does not send or post anything to anyone. It does not change task lists or plans beyond the
continuity log. It does not tidy the project's other documents.

If the session mattered and you are tempted to skip step 2, don't. A missing continuity entry
is the most expensive mistake this ritual can make.
