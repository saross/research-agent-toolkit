#!/usr/bin/env python3
"""
loop_tools.py
=============

Small tools for the commands that run a proposer and a verifier. Each
replaces a shell snippet that used to sit in the command text and went wrong
in practice.

    loop_tools.py new-run NAME < FOLDER
        Make a new, private folder for one run, and print its path.

    loop_tools.py extract INPUT MARKER OUTPUT
        Copy the machine-readable block out of an agent's Markdown.

    loop_tools.py count LOOP CORRECTIONS
        Count the verifier's verdicts by status and state the outcome.
        LOOP is `lit-scout`, `prior-art`, or `data-profile`.

`new-run` makes `NAME-YYYYMMDD-HHMMSS-xxxxxxxx` inside FOLDER. FOLDER is the
user's `runs_dir` option as it stands in the command text. It arrives on
standard input, from a quoted here-document, because the shell reads an
argument first: a path such as `/home/O'Brien/runs` would end the quotes.
When it is empty, or still Claude Code's unfilled placeholder, the folder is
`proposer-verifier/runs` under `$XDG_DATA_HOME`, or under `~/.local/share`.
Runs used to go under `/tmp`, which many systems clear at a restart, and
under names that two runs could share.

Why they are a script and not shell in the command file:

- Claude Code replaces `$1`, `$2`, and so on in a command file with words
  from the user's request. A shell function written there, with its own
  `$1`, arrived with the query's words in their place.
- The verdicts were counted by searching for the text `"status":"pass"`. A
  verifier that wrote `"status": "pass"`, with a space, was counted as
  having given no verdicts at all, and a run with failed claims would then
  have been reported as a pass. Here every line is parsed as JSON, and a
  line that can't be counted is reported, never ignored.

`extract` accepts exactly one shape, and nothing short of it. The text must
hold the line `<!-- BEGIN marker -->` once; the next non-blank line must be
exactly ```` ```jsonl ````; the block's lines follow; then a line that is
exactly ```` ``` ````; then, as the next non-blank line,
`<!-- END marker -->`. A block that is cut short, opened twice, fenced with
another language, or has another marker inside it is refused, because a
truncated report would otherwise pass as a short, clean one. Leading
indentation is ignored, since agent output is sometimes relayed indented.

`count` prints one `NAME=value` line for each of these, for the command to
read:

    PASS_CT, PARTIAL_CT, FAIL_CT   verdicts with that status
    UNVER_CT                       `unverifiable`, leaving out the legacy
                                   placeholder
    DOCDEF_CT                      `documentation_defect`; not printed for
                                   lit-scout, whose verifier doesn't use it
    LEGACY_CT                      the `_legacy` placeholder
    INVALID_CT                     lines that aren't a verdict: not a JSON
                                   object, a repeated key, no `claim_id`, a
                                   status this loop doesn't use, or a
                                   `_legacy` record that isn't `unverifiable`
    TOTAL_CT                       all non-blank lines; always the sum of
                                   the counts above
    FAIL_SET                       the failed `claim_id`s, sorted, separated
                                   by spaces, without white space at their
                                   ends; white space inside one is
                                   written as in a web address (`%20`)
    VERDICT                        the outcome, worked out here so that it
                                   doesn't rest on reading the counts right

`VERDICT` is the first of these that applies: `INVALID` (any invalid line,
or no lines); `LEGACY` (the placeholder is present); `FAIL` (any failed
claim); `PASS` (every verdict is a pass); `UNVERIFIABLE` (lit-scout only:
any claim couldn't be checked); `PARTIAL` (anything else short of a pass).
So `PASS` is never reached by a file with any verdict other than `pass`.

Uses the standard library only.

Exit status: `new-run` gives 0 when it made the folder, and 1 when it
couldn't; `extract` gives 0 when it wrote a complete block with at least
one line, and 1 otherwise (OUTPUT is then empty); `count` gives 0 unless
`VERDICT` is `INVALID`, when it gives 1. All give 2 for a usage error.
"""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

#: The statuses each loop's verifier may give.
LOOPS = {
    "lit-scout": ("pass", "partial", "fail", "unverifiable"),
    "prior-art": ("pass", "partial", "fail", "unverifiable", "documentation_defect"),
    "data-profile": ("pass", "partial", "fail", "unverifiable", "documentation_defect"),
}
COUNT_NAMES = {
    "pass": "PASS_CT",
    "partial": "PARTIAL_CT",
    "fail": "FAIL_CT",
    "unverifiable": "UNVER_CT",
    "documentation_defect": "DOCDEF_CT",
}


#: What Claude Code leaves in the text for an option that the user hasn't set.
PLACEHOLDER = "${user_config."


def new_run(name: str, folder: str) -> Path:
    """
    Make a new folder for one run, which only the user can read.

    Args:
        name: What the run is, such as `lit-scout`; it begins the folder's name.
        folder: Where run folders go: a full path, `~` allowed. Empty, blank,
            or an unfilled placeholder means the default.

    Returns:
        The new folder's path. No two calls return the same one.

    Raises:
        ValueError: `folder` is a relative path, or holds a character that a
            command couldn't carry safely between double quotes.
        OSError: the folder could not be made.
    """
    folder = folder.strip()
    if not folder or folder.startswith(PLACEHOLDER):
        # A relative XDG_DATA_HOME is to be ignored, by the XDG specification.
        data = Path(os.environ.get("XDG_DATA_HOME") or "")
        if not data.is_absolute():
            data = Path.home() / ".local" / "share"
        base = data / "proposer-verifier" / "runs"
    else:
        base = Path(folder).expanduser()
        if not base.is_absolute():
            raise ValueError(f"the folder for runs must be a full path, not {folder!r}")
    # The commands write this path between double quotes from here on.
    if unsafe := sorted(set(str(base)) & set('"$`\\\n\r')):
        raise ValueError(f"the folder for runs can't hold any of these characters: {unsafe}")
    base.mkdir(parents=True, exist_ok=True)
    # mkdtemp picks a free name and makes the folder in one step, mode 0700.
    return Path(tempfile.mkdtemp(prefix=f"{name}-{datetime.now():%Y%m%d-%H%M%S}-", dir=base))


def text_lines(text: str) -> list[str]:
    """
    Split text into lines, at line feeds alone.

    `str.splitlines()` splits at other characters too. Among them, U+2028,
    U+2029, and U+0085 may stand inside a JSON string, for example in a
    paper's title, so it can break a sound line in two.

    Args:
        text: Text as Python reads it from a file, with `\\n` for every line ending.

    Returns:
        The lines, without their endings. Text that ends in a line feed gives
        an empty last line.
    """
    return text.split("\n")


def json_line(record: dict) -> str:
    """
    Return a record as one line of JSON, which every reader takes for one line.

    The characters that `text_lines` is careful about are written as escapes,
    since a user's import command may well split the file with
    `str.splitlines()`. Other letters stay as they are, so that people can
    read the file.

    Args:
        record: The object to write.

    Returns:
        The JSON text and a line feed.
    """
    return one_line(json.dumps(record, ensure_ascii=False)) + "\n"


def one_line(text: str) -> str:
    """
    Return a line of JSON with the characters that some readers split at written as escapes.

    Args:
        text: One line that is known to be sound JSON.
    """
    for character in "\u0085\u2028\u2029":  # in JSON these occur only inside strings
        text = text.replace(character, f"\\u{ord(character):04x}")
    return text


def shown_id(claim_id: str) -> str:
    """
    Return an identifier in a form that can stand in the `FAIL_SET` line.

    White space, control characters, and `%` are written as in a web address.
    Otherwise an identifier with a line feed in it could print a line of its
    own, `VERDICT=PASS` for one, and one with a space would look like two.
    """
    return re.sub(r"[\s%\x00-\x1f\x7f-\x9f]", lambda found: quote(found[0]), claim_id)


def extract_block(text: str, marker: str) -> list[str] | None:
    """
    Return the lines of a marker's block, if the block is complete.

    Args:
        text: An agent's Markdown output.
        marker: The block's name, such as `claims.jsonl`.

    Returns:
        The non-blank lines of the block, stripped, when the text holds the
        whole shape described in the module docstring. None when anything is
        missing, repeated, out of order, or nested.
    """
    begin, end = f"<!-- BEGIN {marker} -->", f"<!-- END {marker} -->"
    lines = [raw.strip() for raw in text_lines(text)]
    if lines.count(begin) != 1 or lines.count(end) != 1:
        return None
    # A second marker may stand behind a character that only some readers take for a line's
    # end. Which of two blocks counts must not rest on that, so refuse both.
    seen_by_others = [raw.strip() for raw in text.splitlines()]
    if seen_by_others.count(begin) > 1 or seen_by_others.count(end) > 1:
        return None
    rest = iter(lines[lines.index(begin) + 1 :])
    if next((line for line in rest if line), None) != "```jsonl":
        return None
    found: list[str] = []
    for line in rest:
        if line == "```":
            break
        if line.startswith(("<!-- BEGIN ", "<!-- END ", "```")):
            return None  # another marker or fence inside the block
        if line:
            found.append(line)
    else:
        return None  # the text ended before the closing fence
    if next((line for line in rest if line), None) != end:
        return None
    return found


def parse_record(line: str) -> dict | None:
    """
    Parse one line as a JSON object with no repeated key.

    Python's parser keeps the last of two equal keys, so a record giving
    `status` twice would read as whichever came second. Such a record is
    ambiguous and is refused.

    Args:
        line: One line of a `corrections.jsonl` file.

    Returns:
        The object, or None if the line is not one unambiguous JSON object.
    """

    def no_repeats(pairs: list[tuple[str, object]]) -> dict:
        keys = [key for key, _ in pairs]
        if len(set(keys)) != len(keys):
            raise ValueError("repeated key")
        return dict(pairs)

    try:
        record = json.loads(line, object_pairs_hook=no_repeats)
    except ValueError:  # includes json.JSONDecodeError
        return None
    return record if isinstance(record, dict) else None


def count_verdicts(text: str, loop: str) -> dict[str, int | str]:
    """
    Count the verdicts in the text of a `corrections.jsonl` file.

    Args:
        text: The file's contents.
        loop: One of `LOOPS`; decides which statuses are valid.

    Returns:
        The counts, the failed set, and the verdict described in the module
        docstring. `TOTAL_CT` equals the sum of the other counts.
    """
    statuses = LOOPS[loop]
    counts = {name: 0 for name in (*COUNT_NAMES.values(), "LEGACY_CT", "INVALID_CT")}
    failed: set[str] = set()
    for line in text_lines(text):
        if not line.strip():
            continue
        record = parse_record(line) or {}
        claim_id = record.get("claim_id")
        status = record.get("status")
        status = status.strip().lower() if isinstance(status, str) else ""
        if not isinstance(claim_id, str) or not claim_id.strip() or status not in statuses:
            counts["INVALID_CT"] += 1
        elif claim_id.strip() == "_legacy":
            # The placeholder is only ever `unverifiable`; anything else is malformed.
            counts["LEGACY_CT" if status == "unverifiable" else "INVALID_CT"] += 1
        else:
            counts[COUNT_NAMES[status]] += 1
            if status == "fail":
                failed.add(claim_id.strip())
    total = sum(counts.values())
    if counts["INVALID_CT"] or total == 0:
        verdict = "INVALID"
    elif counts["LEGACY_CT"]:
        verdict = "LEGACY"
    elif counts["FAIL_CT"]:
        verdict = "FAIL"
    elif counts["PASS_CT"] == total:
        verdict = "PASS"
    elif loop == "lit-scout" and counts["UNVER_CT"]:
        verdict = "UNVERIFIABLE"
    else:
        verdict = "PARTIAL"
    result: dict[str, int | str] = dict(counts)
    result["TOTAL_CT"] = total
    result["FAIL_SET"] = " ".join(sorted(map(shown_id, failed)))
    result["VERDICT"] = verdict
    return result


def main(argv: list[str]) -> int:
    """Run the tool named on the command line."""
    if len(argv) == 3 and argv[1] == "new-run" and re.fullmatch(r"[a-z][a-z0-9-]*", argv[2]):
        try:
            print(new_run(argv[2], sys.stdin.read()))
        except (OSError, ValueError) as error:
            print(f"loop_tools: {error}", file=sys.stderr)
            return 1
        return 0
    if len(argv) == 5 and argv[1] == "extract":
        source, marker, target = Path(argv[2]), argv[3], Path(argv[4])
        try:
            lines = extract_block(source.read_text(encoding="utf-8-sig", errors="replace"), marker)
        except OSError as error:
            print(f"loop_tools: {error}", file=sys.stderr)
            lines = None
        # A line that is no sound record stays as it came, for `count` to refuse. An escape
        # could repair it: a lone backslash before a rare character would become a pair.
        text = "".join(
            (one_line(line) if parse_record(line) else line) + "\n" for line in lines or []
        )
        target.write_text(text, encoding="utf-8")
        if not lines:
            print(f"loop_tools: no complete {marker} block in {source}", file=sys.stderr)
            return 1
        print(f"{len(lines)} line(s) written to {target}")
        return 0
    if len(argv) == 4 and argv[1] == "count" and argv[2] in LOOPS:
        path = Path(argv[3])
        try:
            text = path.read_text(encoding="utf-8-sig", errors="replace")
        except OSError as error:
            print(f"loop_tools: {error}", file=sys.stderr)
            text = ""
        result = count_verdicts(text, argv[2])
        for name, value in result.items():
            if name == "DOCDEF_CT" and "documentation_defect" not in LOOPS[argv[2]]:
                continue  # a count this loop's command doesn't know about
            print(f"{name}={value}")
        if result["VERDICT"] == "INVALID":
            print(f"loop_tools: the verdicts in {path} can't be relied on", file=sys.stderr)
            return 1
        return 0
    print(
        "usage: loop_tools.py new-run NAME < FOLDER\n"
        "       loop_tools.py extract INPUT MARKER OUTPUT\n"
        "       loop_tools.py count {lit-scout|prior-art|data-profile} CORRECTIONS",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
