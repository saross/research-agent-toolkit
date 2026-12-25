# Research agent toolkit

Verification-first AI tooling for research: agents, skills, prompts, and methods for working with
large language models (LLMs) without trusting what they say unchecked.

The tools come from the author's own research practice in archaeology, history, and digital
humanities, where an invented citation, a wrong number, or an unpowered decision is expensive. Each
one either checks work independently or forces a check at the point where errors are cheapest to
catch.

**Status: version 0.1** (November 2026). The tools have been used in real research, and were
rewritten for release so that they run without the author's private set-up. Expect rough edges.

## What is here

| Part | What it does |
| --- | --- |
| [`plugins/proposer-verifier`](plugins/proposer-verifier) | Proposer and verifier agent pairs: literature scouting with citation chaining, prior-art discovery, and dataset profiling. A second agent, in a fresh context, re-checks the first one's factual claims against authoritative sources: each row of a findings table (authors, title, DOI, citations; repositories and packages), and each key figure of a data profile. The literature scout's narrative synthesis is not verified |
| [`plugins/annotated-bibliography`](plugins/annotated-bibliography) | An annotated bibliography written for the paper you are working on. For each source one agent drafts, a second checks the draft against the source, a third corrects it, and a fourth reads the corrections once more. A program checks every quotation word for word against the source's text |
| [`plugins/research-gates`](plugins/research-gates) | Checkpoints: statistical power before scaling up (`phase-gate`), configuration audits before paid runs (`audit-config`), reviews of unattended pipelines (`pre-run-review`), implementation reviews (`review-implementation`), and two-lens code audits (`code-audit`) |
| [`plugins/prompt-hardening`](plugins/prompt-hardening) | `improve-prompt`: strengthens a prompt against the model stopping at good enough |
| [`plugins/house-style`](plugins/house-style) | Drafting discipline that loads your own register before any prose is touched: academic prose (`academic-prose`) and email (`draft-email`, which drafts, and sends only the exact text you have approved). And `review-paper`, a panel of fresh-context reviewers for LaTeX paper drafts, constructive or adversarial, whose verdict is computed from the severity of the findings and never taken from any reviewer's opinion |
| [`plugins/session-reflection`](plugins/session-reflection) | `reflect`: an end-of-session reflection protocol for research projects, with prioritised documents, a rotating prompt pool, a schema for surprising findings, and a register of the agent's own observations of the collaboration |
| [`plugins/heritage-taxonomy`](plugins/heritage-taxonomy) | `entity-classifier`: classifies mentions of hotels, churches, halls, and other dual-nature entities in historical text as building, organisation, or both, for faceted taxonomies |
| [`plugins/task-rituals`](plugins/task-rituals) | A small personal task system in plain Markdown files: a few focus slots, an inbox, a backlog, and a waiting-for list, kept honest by a daily stand-up and recap, a weekly review that drafts reports for collaborators, and a monthly retrospective |
| [`plugins/session-continuity`](plugins/session-continuity) | Carries working state from one session to the next: a session-close ritual that updates a continuity log and ends with a resume prompt, numbered working notes that are never edited, and a session-start status that says where the last session stopped |
| [`prompts`](prompts) | Six plain prompts that work with any capable model |
| [`docs/methods`](docs/methods) | How the verification approach works, and the evidence for it |
| [`guard`](guard) | A pre-push check and an agent hook that keep secrets and private material out of public repositories, and a watcher that reports what reaches them by other routes |

## Install the Claude Code plugins

In Claude Code, add this repository as a plugin marketplace, then install the plugins you want:

```text
/plugin marketplace add saross/research-agent-toolkit
/plugin install proposer-verifier@research-agent-toolkit
/plugin install annotated-bibliography@research-agent-toolkit
/plugin install research-gates@research-agent-toolkit
/plugin install prompt-hardening@research-agent-toolkit
/plugin install house-style@research-agent-toolkit
/plugin install session-reflection@research-agent-toolkit
/plugin install heritage-taxonomy@research-agent-toolkit
/plugin install task-rituals@research-agent-toolkit
/plugin install session-continuity@research-agent-toolkit
```

Plugin commands, skills, and agents are namespaced, so the literature scout runs as
`/proposer-verifier:lit-scout`, and the paper review as `/house-style:review-paper`.

`proposer-verifier` was called `verification-agents` before version 0.4.0. If you installed it
under the old name, run `/plugin install proposer-verifier@research-agent-toolkit` once. The
marketplace maps the old name to the new one, so Claude Code moves your settings across, options
included, and drops the old install. Commands and agents are now `/proposer-verifier:…` and
`proposer-verifier:…`, so update any old names in your own instructions or scripts.

**Requirements:**

- A current Claude Code. These instructions were tested on 2.1.322. Moving from
  `verification-agents` needs 2.1.193 or later, and the shell form of `claude plugin configure`
  needs 2.1.285 or later.
- The `proposer-verifier` and `annotated-bibliography` helper scripts need
  [`uv`](https://docs.astral.sh/uv/), which installs their Python dependencies on first use.
- The prior-art scout works best with the GitHub CLI, `gh`, signed in.
- Optionally, set `LIT_SCOUT_MAILTO` to your own email address. Scholarly APIs give identified
  callers higher rate limits. The literature scout also uses two free keys if they are set,
  `OPENALEX_API_KEY` and `S2_API_KEY` (Semantic Scholar), which make long runs more complete.
- `review-paper` needs Claude Code's Workflow tool (dynamic workflows, on paid plans; on Pro, turn
  it on in `/config`). Its mechanical pre-pass needs only Python 3, and uses `aspell` and
  `texcount` when they are installed. The Workflow tool loads a script only from a directory the
  session can work in, so the panel needs the plugin's folder added: list the plugin cache,
  `/home/<you>/.claude/plugins/cache/research-agent-toolkit`, under
  `permissions.additionalDirectories` in your user settings, or add it for one session with
  `/add-dir`. That gives Claude the same file access there as in your working directory. Without
  it, the skill runs the pre-pass, then stops and names the folder.

The agents take your field and language conventions from your `CLAUDE.md`, so they need no other
configuration.

### Optional: use your own registers

`academic-prose` and `draft-email` read a register before they draft: a Markdown file that sets
out how you write (voice, punctuation, sign-offs, measured targets) and the checks a draft must
pass before it is handed to you. Each ships with a generic register,
[`plugins/house-style/registers`](plugins/house-style/registers), distilled from one author's
registers with the personal detail removed. It works as it is, but a register is personal by
nature: copy one, make it yours, and point the plugin at your copy.

| Option | Read by | Points at |
| --- | --- | --- |
| `academic_register` | `academic-prose` | Your academic register. A project's own register notes (files in its `.notes/` or `docs/` whose names mention register, prose, style, voice, or writing, or files its `CLAUDE.md` names) override it |
| `email_register` | `draft-email` | Your email register. It can also set out how drafts are made: which mail account or tool, the signature, attachments, and where to record a draft |

```bash
claude plugin install house-style@research-agent-toolkit \
  --config academic_register="$HOME/notes/register-academic.md" \
  --config email_register="$HOME/notes/register-email.md"
```

A register can name companion files to load with it, as the bundled ones name
[`anti-tic.md`](plugins/house-style/registers/anti-tic.md), a set of rules against the tells of
machine-written prose. Both options are off until you set them, and the values are shown to the
model, so keep anything secret out of the files they point at.

### Optional: connect your reference library

The literature scout can check what you already hold, and import what it finds, through two
commands of your own. Both are plugin options, both are off until you set them, and the plugin
ships no reference-manager code: you point it at a script that knows your library. A third
option, described below under "Optional: keep a verification log", records what the verifiers
find.

| Option | The command is given | The command prints |
| --- | --- | --- |
| `library_check_command` | Candidate DOIs on standard input, one per line | One line for each DOI your library holds: the DOI, then optionally a tab and a note. The scout marks those rows `[HAVE]` |
| `library_import_command` | One argument: the run folder of a finished `lit-scout-iterate`, in which the verified papers are listed separately from the rest | A Markdown summary, which becomes the report's "Library import" section |

**Import from `verified-claims.jsonl`.** Before it runs your import command, the plugin divides
the run's results into two files in the run folder:

| File | Holds |
| --- | --- |
| `verified-claims.jsonl` | The claims (authors, year, title, citation count, DOI) for papers whose every claim passed. One record per claim, each with the full `doi` |
| `unverified-claims.jsonl` | The same for every other paper: a claim failed, was only a partial match, couldn't be checked, or has no verdict. Each record has a `verification` field saying which |

A run can end with unverified papers still in its table, for example when a registry was
throttled. An import command that reads only `verified-claims.jsonl` can't put one of those into
your library by accident. Import the unverified ones only if your command marks them clearly
(a tag, a separate collection), so that you check them before you cite them.

The run folder also holds `query.txt` (your query) and one `iter-N` folder per iteration; the
highest-numbered holds the final `claims.jsonl`, `corrections.jsonl` (the verifier's verdict on
each claim), and `report.md` (the verified report).

**Time.** Each command is given 10 minutes. One that may need longer should stop itself before
then, say what it finished, and be safe to run again by hand.

**Failing clearly.** Both commands must exit with an error status when they couldn't do their
job, and a check command must print a DOI only when it found exactly that DOI. A check that
exits cleanly with no output means "nothing held", so a check that can't read your library and
still exits cleanly hides every duplicate. On an error the scout reports the library as not
checked and never marks a row `[HAVE]`. An import command can also finish with some items not
imported; it should say which in its summary, which the report keeps in full, whether or not the
command exits with an error. The plugin never
runs an import a second time, since that could create duplicates: if one fails part-way, you
decide what to do.

**What a value may be.** A value is a script or program with any fixed arguments, written as
you would type it in a shell; the plugin adds the run folder, or the DOIs on standard input.
Quote a path that contains spaces. Put pipelines and anything more involved inside a script of
your own, and give its path.

Set the options when you install:

```bash
claude plugin install proposer-verifier@research-agent-toolkit \
  --config library_check_command="python3 $HOME/bin/zotero-library-check.py"
```

To change them later, use `/plugin configure proposer-verifier` inside Claude Code. In a shell,
`claude plugin configure proposer-verifier@research-agent-toolkit` lists the options and which
are set, and with `--values-stdin` it saves the values in a JSON object read from standard input
(options you leave out keep their values). Use full paths, and keep API keys out of the option
values: they are stored in your `settings.json` and shown to the model. A script that needs a
key should read it from its own environment or file.

**An example for Zotero.**
[`plugins/proposer-verifier/examples/zotero-library-check.py`](plugins/proposer-verifier/examples/zotero-library-check.py)
is a working check command for a Zotero library on the same computer. It reads the DOI field of
every item in your local Zotero database, in all your libraries, never changes your library,
and needs only Python. Copy it somewhere of your own, read it, and set `library_check_command` to
`python3` followed by its full path. There is no example import command: importing writes to
your library, and how you want new items filed, tagged, and de-duplicated is yours to decide.
The Zotero web API and the `pyzotero` library are the usual route.

The values are commands that the agent runs in your shell, so set them only to scripts you
trust; this is not a sandbox. What your scripts print goes into the agent's context and the
report as text, and the agents are told to treat it as data, not instructions. An unset option
needs Claude Code to leave its placeholder in the text or to fill it with nothing, which is how
version 2.1.322 behaves; the agents treat either as "not set".

### Which year the literature scout gives

Many papers are online a year or more before their issue is printed. The scout gives the year of
the issue, which goes with the volume and pages, and the verifier accepts the online year too.
Registries often put the online year in their BibTeX beside the issue's volume, so the scout
corrects the year and month there, with a comment above each entry that it changed. If your style
wants the online year, it is in that comment. A comment also marks any entry whose year couldn't be
checked or agrees with neither date. A journal that is only online has just the one year.

### Where the literature scout keeps its files

Every run has a folder of its own, which only you can read, with the query, the draft, the
verified report, the BibTeX file, and the agents' working files (`scout-work` and `verifier-work`).
The folders go in `~/.local/share/proposer-verifier/runs`, or in the folder that the option
`runs_dir` names (a full path). Nothing deletes them, so clear out old ones when you like. Before
version 0.5.0 these files went under `/tmp`, which many systems empty at a restart.

Each file is checked before anything relies on it: every section present; five claims for each paper
that has a DOI, saying what the table shows; exactly one verdict on every claim; and a corrected
table that lists the same papers, with the failed values changed and no others. The check can't see
a paper that the scout found and then left out of its draft, and it doesn't judge the narrative
sections.

### Optional: keep a verification log

Set `verification_log_command` to a command of your own, and each closed-loop or single-round
command runs it after every verifier finishes, with three arguments: the verifier's name
(`lit-scout-verifier`, `prior-art-scout-verifier`, or `data-profile-verifier`), the path to that
run's `corrections.jsonl`, and a short label made from a folder or file name (never your
query). Each line of `corrections.jsonl` is one checked claim, with its `status` and, for a
failure, a `failure_type` such as `confabulation`. Counting those over time tells you how often
the first agent's claims fail checking, which is the evidence for whether verification is
earning its cost in your own work. A failure of this command never changes a run's verdict. The
plugin also runs it when the verifier itself failed, so that your record can show how often that
happens. The file is then an empty one in the run's folder, named for the reason:
`verifier-failed-error.jsonl`, or with `timeout`, `incomplete`, or `invalid` in place of `error`.
Your command must allow for an empty file, and not take it for a run without faults. The record
isn't exact: a run that is stopped part-way may leave none.

**An example.**
[`plugins/proposer-verifier/examples/verification-log.py`](plugins/proposer-verifier/examples/verification-log.py)
is a working command. Each time it runs, it adds one row to
`~/.local/state/proposer-verifier/verification-log.tsv` (or the same path under `$XDG_STATE_HOME`,
if that is set): how many claims got each status, how many failures were confabulations, and which
iteration it was, so that you can count first passes alone. It records counts, never a claim's
text, and needs only Python. Copy it somewhere of your own, read it, and set
`verification_log_command` to `python3` followed by its full path. To keep the log elsewhere, set
the environment variable `PROPOSER_VERIFIER_LOG` to the full path of a file. The top of the script
describes the row.

### Optional: run a dataset profile on another machine

The dataset profiler can run its Python on another machine over SSH, with git carrying the
script there and the results back. Give `remote_exec: {host, workdir, venv_python}` in the
configuration you pass to `/proposer-verifier:data-profile-iterate`. The repository must
already be cloned on that machine. The exchange makes two commits on your current branch and
pushes them: the profile script, and the output files the script lists. A script in the plugin
(`scripts/remote_run.py`) does it as one checked step. It refuses to start unless both clones
are clean, on the same branch and commit, and level with the remote. Each push names one commit
and one branch, after checking that the commit sits directly on the one before it and changes
only the expected files, so other branches, tags, and anyone else's commits are not published
by it. The remote must have a single effective address, after git's own address rewriting,
and that is checked at the start and again just before each push. The
script does not lock the clones: it checks where each one is before and after every step, and
stops if something else has moved it, but it can't promise to notice another writer in every
instant. It never switches branch, resets, or force-pushes.
The verifier still runs on this machine, so the dataset must be readable here as well.

## Why verification first

A model states an invented specific, such as a citation, author list, number, or file path, with the
same fluency as a true one. Asking it to check its own work in the same context mostly confirms the
error. These tools separate the roles: one agent proposes, a second agent with no access to the
first one's reasoning verifies against authoritative sources, and the disagreements are resolved by
evidence, not by whichever agent spoke last. The commands carry out these steps as instructions to
Claude: they have no option that skips the verifier, but no hook forces it to run.
[`docs/methods`](docs/methods) sets out the method and what it has caught in practice.

## Licence

[Apache License 2.0](LICENSE).
