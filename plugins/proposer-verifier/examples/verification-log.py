#!/usr/bin/env python3
"""
verification-log.py
===================

An example verification log command.

The plugin can run a command of yours after each verifier finishes (plugin
option `verification_log_command`; see the repository README, "Optional: keep
a verification log"). This is a working example. Each time it runs, it adds
one row to a text file, so that you can see over time how often the first
agent's claims fail checking. Copy it somewhere of your own, check it does
what you want, and set the option to `python3` followed by its full path.

It uses the Python standard library alone, and reads only the verdicts file
and the end of its own log. It records counts, never what a claim says: a
status or failure type that it doesn't know is counted as `other`, and its
text is not repeated. It does record the run's name, which comes from the
label, and its messages show file paths. The plugin makes both from folder
names, so keep private words out of those.

Usage:
    python3 verification-log.py VERIFIER CORRECTIONS_FILE LABEL

The plugin supplies the three arguments: the verifier's name, the path to the
run's `corrections.jsonl`, and a short label for the run. If the verifier
failed, the second is the path to an empty file instead, named for the reason.

Where the log goes: `proposer-verifier/verification-log.tsv` under
`$XDG_STATE_HOME`, or under `~/.local/state`. To keep it elsewhere, set the
environment variable `PROPOSER_VERIFIER_LOG` to the full path of a file.

A row is a time in UTC and then `name=value` cells, separated by tabs, always
in this order:

    source                 the verifier's name
    run                    the label, without its iteration
    iteration              0 for the first pass of a closed loop, then 1, 2,
                           and so on; `-` for a command that runs once
    file                   the state of the verdicts file, described below
    reason                 why the verifier failed: `error`, `timeout`,
                           `incomplete`, or `invalid`; `-` if it didn't
    checked                verdicts that were read: the sum of the next six. A
                           claim with two verdicts is counted twice
    pass, fail, partial, unverifiable, documentation_defect
                           verdicts with that status
    other                  verdicts with any other status
    confab                 failures whose failure type is `confabulation`
    kinds                  the failure types among the failures, separated by
                           commas; `none` if nothing failed
    legacy                 `_legacy` placeholders, which are not claims
    unreadable             lines that could not be read as a verdict

`file` is the first of these that applies: `failed` (the verifier failed, and
the plugin gave an empty file named for the reason in place of its verdicts);
`damaged` (at least one unreadable
line, so the counts may be incomplete); `legacy` (the draft had no machine-readable
claims, and the verifier left a placeholder); `empty` (nothing in the file);
`complete` (every line was read, which doesn't show that every claim has one).

**Finding the runs that failed.** A verifier that failed gets a row too, with
`file=failed` and the reason: it returned an `error`, or didn't return in time
(`timeout`), or its report was `incomplete`, or its verdicts were `invalid`. The
run's folder holds whatever it left. `damaged` and `empty` are for files that
you give the script by hand.

**What the log can't show.** A run whose verifier never started, because the
first agent's draft wasn't complete, has no row, and a run that was stopped
part-way may have none. The dataset verifier writes its verdicts file itself, so
one that lost some lines, and that nothing else gave away, still reads as
`complete`.

**Working out a failure rate.** Use only rows with `file=complete`, and count
the others separately, as runs that gave no sound result. Divide `fail` by the
verdicts that settled something: `pass`, `fail`, `partial`, and
`documentation_defect`. Leave out `unverifiable`, which means that nobody could
check, for example because a registry was down. If nothing was settled, there
is no rate, which isn't a rate of zero. The plugin doesn't treat
`partial` or `documentation_defect` as a failure, or as a pass. Say so if you
count them otherwise.

**Counting the first pass alone.** Each iteration of a closed loop checks the
draft again, so adding up every row counts most claims several times. Rows
with `iteration=0` or `iteration=-` are first passes. The exception is a run
whose name starts with `lit-scout-verify`: it checks an existing draft, which
an earlier row may already cover. The log knows nothing of your questions, so
if you ask the same one twice, that makes two first passes.

Exit status: 0 when a row was written, whatever the state of the file; 1 when
the verdicts file could not be read or the row could not be written in full; 2
for a bad argument, including a verdicts file that doesn't exist. Don't run it
again for the same run because of the status alone. Look for the row first.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path
from typing import TextIO

#: The verifiers whose runs are logged.
SOURCES = ("lit-scout-verifier", "prior-art-scout-verifier", "data-profile-verifier")

#: The statuses a verifier may give a claim, in the order of the row.
STATUSES = ("pass", "fail", "partial", "unverifiable", "documentation_defect")

#: The failure types a verifier may give a failed claim.
FAILURE_TYPES = ("confabulation", "encoding_artefact", "metadata_drift", "stale_count")

#: The `claim_id` a verifier writes when the draft had no machine-readable claims.
PLACEHOLDER_ID = "_legacy"

#: The empty file that the plugin gives in place of the verdicts when the verifier failed.
STAND_IN = re.compile(r"verifier-failed-(error|timeout|incomplete|invalid)\.jsonl")

#: Longest run name kept.
RUN_LENGTH = 120


def log_path() -> Path:
    """
    Work out where the log is.

    Returns:
        The file that `PROPOSER_VERIFIER_LOG` names, or the default.

    Raises:
        ValueError: `PROPOSER_VERIFIER_LOG` is a relative path, which would
            put the log in whatever folder the agent happened to be in.
        RuntimeError: there is no home folder to resolve `~` with.
    """
    chosen = os.environ.get("PROPOSER_VERIFIER_LOG", "").strip()
    if chosen:
        path = Path(chosen).expanduser()
        if not path.is_absolute():
            raise ValueError("PROPOSER_VERIFIER_LOG must be a full path")
        return path
    # A relative XDG_STATE_HOME is to be ignored, by the XDG specification.
    state = Path(os.environ.get("XDG_STATE_HOME") or "")
    if not state.is_absolute():
        state = Path.home() / ".local" / "state"
    return state / "proposer-verifier" / "verification-log.tsv"


def split_label(label: str) -> tuple[str, str]:
    """
    Split a run label into the run's name and its iteration.

    A closed loop labels each verifier run `NAME-iter-N`. The name is cut down
    to characters that can't break a row, after the iteration is taken off, so
    that a long name can't cost the row its iteration.

    Args:
        label: The label the plugin passed.

    Returns:
        The name, and the iteration as digits, or `-` for a label without one.
    """
    match = re.fullmatch(r"(.*)-iter-([0-9]+)", label.strip(), flags=re.DOTALL)
    name, iteration = match.groups() if match else (label, "-")
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-")[:RUN_LENGTH]
    return name or "-", iteration


def parse_verdict(line: str) -> dict | None:
    """
    Parse one line of `corrections.jsonl`.

    Args:
        line: The line, not blank.

    Returns:
        The verdict, or None if the line is not one JSON object with a
        `claim_id` and a `status`, each given once and not blank. Python keeps
        the last of two equal keys, so a line that gives `status` twice would
        otherwise be counted under whichever came second.
    """

    def no_repeats(pairs: list[tuple[str, object]]) -> dict:
        record = dict(pairs)
        if len(record) != len(pairs):
            raise ValueError("repeated key")
        return record

    try:
        record = json.loads(line, object_pairs_hook=no_repeats)
    except (ValueError, RecursionError):  # ValueError includes JSONDecodeError
        return None
    if not isinstance(record, dict):
        return None
    for key in ("claim_id", "status"):
        if not isinstance(record.get(key), str) or not record[key].strip():
            return None
    return record


def tally(text: str, name: str = "corrections.jsonl") -> dict[str, int | str]:
    """
    Count the verdicts in the text of a verdicts file.

    Args:
        text: The file's contents.
        name: The file's name, which says if it stands in for a failed run's.

    Returns:
        The cells of the row from `file` onwards, in order.
    """
    statuses: Counter[str] = Counter()
    kinds: Counter[str] = Counter()
    legacy = unreadable = 0
    # Not splitlines(), which also splits at characters that JSON allows inside a string.
    for line in text.split("\n"):
        if not line.strip():
            continue
        record = parse_verdict(line)
        if record is None:
            unreadable += 1
            continue
        status = record["status"].strip().lower()
        if record["claim_id"].strip() == PLACEHOLDER_ID:
            # The placeholder is only ever `unverifiable`; anything else is malformed.
            if status == "unverifiable":
                legacy += 1
            else:
                unreadable += 1
            continue
        statuses[status if status in STATUSES else "other"] += 1
        if status == "fail":
            kind = str(record.get("failure_type")).strip().lower()
            kinds[kind if kind in FAILURE_TYPES else "other"] += 1

    checked = sum(statuses.values())
    stand_in = STAND_IN.fullmatch(name)
    if stand_in and not text:
        state = "failed"
    elif stand_in or unreadable:  # a stand-in with something in it is no sound record
        state = "damaged"
    elif legacy:
        state = "legacy"
    elif not checked:
        state = "empty"
    else:
        state = "complete"
    return {
        "file": state,
        "reason": stand_in.group(1) if stand_in else "-",
        "checked": checked,
        **{status: statuses[status] for status in (*STATUSES, "other")},
        "confab": kinds["confabulation"],
        "kinds": ",".join(sorted(kinds)) or "none",
        "legacy": legacy,
        "unreadable": unreadable,
    }


def ends_mid_line(log: Path) -> bool:
    """Say whether the log's last line has no ending, as after a hand edit or a full disk."""
    try:
        with log.open("rb") as handle:
            handle.seek(-1, os.SEEK_END)
            return handle.read(1) != b"\n"
    except OSError:  # there is no log yet, or it is empty
        return False


def append_row(log: Path, row: str) -> None:
    """
    Add one row to the log, making the file and its folder if need be.

    The row goes out in a single write to a file opened for appending, so on a
    local disk rows from two runs that finish together don't mix. A new log
    can be read only by the user.

    Args:
        log: The log file.
        row: The row, without its line ending.

    Raises:
        OSError: the row was not written, or only part of it was.
    """
    log.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    data = (("\n" if ends_mid_line(log) else "") + row + "\n").encode("utf-8")
    descriptor = os.open(log, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        if os.write(descriptor, data) != len(data):
            raise OSError("only part of the row was written")
    finally:
        os.close(descriptor)


def say(message: str, stream: TextIO | None) -> None:
    """
    Print a message about a row that is already written.

    Nothing that goes wrong here may look like a failure to write the row: not
    a letter in a path that the terminal can't show, and not output that is
    closed, full, or no longer read.

    Args:
        message: What to print.
        stream: Standard output or standard error, or None if it is closed.
    """
    if stream is None:
        return
    stream.reconfigure(errors="backslashreplace")
    try:
        print(message, file=stream, flush=True)
    except OSError:
        # Python tries once more as it exits, and would fail then.
        os.dup2(os.open(os.devnull, os.O_WRONLY), stream.fileno())


def main(argv: list[str]) -> int:
    """Check the three arguments, log the run, and say what was recorded."""
    if len(argv) != 4:
        print("usage: verification-log.py VERIFIER CORRECTIONS_FILE LABEL", file=sys.stderr)
        return 2
    source, corrections, label = argv[1], Path(argv[2]), argv[3]
    if source not in SOURCES:
        print(f"verification log: the verifier must be one of {SOURCES}", file=sys.stderr)
        return 2
    try:
        if not corrections.is_file():
            print(f"verification log: no such file: {corrections}", file=sys.stderr)
            return 2
        # A stand-in has to be empty to the last byte, so a byte order mark isn't passed over.
        coding = "utf-8" if STAND_IN.fullmatch(corrections.name) else "utf-8-sig"
        text = corrections.read_text(encoding=coding, errors="replace")
        counts = tally(text, corrections.name)
        run, iteration = split_label(label)
        cells = {"source": source, "run": run, "iteration": iteration, **counts}
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
        log = log_path()
        append_row(log, "\t".join([stamp, *(f"{name}={value}" for name, value in cells.items())]))
    except (OSError, ValueError, RuntimeError) as error:
        print(f"verification log: this run was not recorded: {error}", file=sys.stderr)
        return 1
    found = ", ".join(f"{counts[s]} {s}" for s in (*STATUSES, "other") if counts[s])
    if counts["file"] == "failed":
        found = f"none, since the verifier failed ({counts['reason']})"
    say(f"verification log: recorded {source}, verdicts: {found or 'none'}, in {log}", sys.stdout)
    if counts["unreadable"]:
        say(
            f"verification log: {counts['unreadable']} line(s) of the verdicts file could not be "
            "read as a verdict, so the counts may be incomplete",
            sys.stderr,
        )
    elif counts["file"] == "empty":
        say("verification log: the verdicts file was empty", sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
