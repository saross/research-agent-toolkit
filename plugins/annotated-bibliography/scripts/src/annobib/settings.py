"""
The project's settings: the file `annotated-bibliography.toml`.

It stands in the project's folder, and paths in it are taken from there. A
setting that isn't known is an error, so that a misspelt one can't be ignored
in silence.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

FILE_NAME = "annotated-bibliography.toml"


class ProblemError(Exception):
    """Something the user can put right. Its text says what."""


@dataclass(frozen=True)
class Settings:
    """The settings, checked, with full paths."""

    root: Path  # the folder that holds the settings file
    bibliography: Path
    output: Path
    paper: str  # what the citing paper is about
    clusters: tuple[str, ...]
    authors: tuple[str, ...] = ()
    language: str = ""
    model: str = "opus"
    reread: bool = True  # have the corrected parts read once more
    folder: Path | None = None
    zotero_collection: str = ""
    zotero_library: str = ""
    zotero_data: Path = field(default_factory=lambda: Path.home() / "Zotero")
    files: dict[str, str] = field(default_factory=dict)  # the file of a source, by citekey

    @property
    def work(self) -> Path:
        """Where working files go. They hold page text, which is under copyright."""
        return self.output / "_work"

    def make_folders(self) -> None:
        """Create the output folders, and keep the working one out of Git."""
        self.work.mkdir(parents=True, exist_ok=True)
        ignore = self.work / ".gitignore"
        if not ignore.exists():
            ignore.write_text("# Page text is under copyright. Never commit it.\n*\n")


#: Section -> setting -> the type it must have.
KNOWN: dict[str, dict[str, type]] = {
    "": {"bibliography": str, "output": str, "language": str, "model": str, "reread": bool},
    "paper": {"description": str, "clusters": list, "authors": list},
    "sources": {
        "folder": str,
        "zotero_collection": str,
        "zotero_library": str,
        "zotero_data": str,
        "files": dict,
    },
}
_NAMES = {str: "text", list: "a list", bool: "true or false", dict: "a table of citekeys and files"}


def find_settings(start: Path) -> Path:
    """Return the settings file in `start` or the nearest folder above it."""
    for folder in (start, *start.parents):
        if (folder / FILE_NAME).is_file():
            return folder / FILE_NAME
    raise ProblemError(
        f"there is no {FILE_NAME} in {start} or above it: run /annotated-bibliography:init"
    )


def _checked(data: dict) -> dict[str, dict]:
    """Return the file's sections, or say everything that is wrong with them."""
    sections = {"": {k: v for k, v in data.items() if not isinstance(v, dict)}}
    sections.update({k: v for k, v in data.items() if isinstance(v, dict)})
    problems = []
    for section, values in sections.items():
        where = f"[{section}] " if section else ""
        if section not in KNOWN:
            problems.append(f"[{section}] is not a known section")
            continue
        for name, value in values.items():
            wanted = KNOWN[section].get(name)
            if wanted is None:
                problems.append(f"{where}{name} is not a known setting")
            elif not isinstance(value, wanted):
                problems.append(f"{where}{name} must be {_NAMES[wanted]}")
            elif wanted is list and not all(isinstance(item, str) and item for item in value):
                problems.append(f"{where}{name} must be a list of texts")
            elif wanted is dict and not all(isinstance(v, str) and v for v in value.values()):
                problems.append(f"{where}{name} must give one text for each citekey")
    if problems:
        raise ProblemError(f"{FILE_NAME}: " + "; ".join(problems))
    return {section: sections.get(section, {}) for section in KNOWN}


def read_settings(path: Path) -> Settings:
    """
    Read and check a settings file.

    Raises:
        ProblemError: it can't be read, or a setting is missing, unknown, or
            of the wrong kind, or names no source or two.
    """
    try:
        sections = _checked(tomllib.loads(path.read_text(encoding="utf-8")))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise ProblemError(f"{path}: {error}") from error
    top, paper, sources = sections[""], sections["paper"], sections["sources"]

    def full(text: str) -> Path:
        return path.parent / Path(text).expanduser()

    missing = [
        name
        for name, value in (
            ("bibliography", top.get("bibliography")),
            ("[paper] description", (paper.get("description") or "").strip()),
            ("[paper] clusters", paper.get("clusters")),
        )
        if not value
    ]
    if missing:
        raise ProblemError(f"{FILE_NAME}: {', '.join(missing)} must be given")
    if bool(sources.get("folder")) == bool(sources.get("zotero_collection")):
        raise ProblemError(f"{FILE_NAME}: [sources] needs either folder or zotero_collection")
    return Settings(
        root=path.parent,
        bibliography=full(top["bibliography"]),
        output=full(top.get("output") or "annotated-bibliography"),
        paper=paper["description"].strip(),
        clusters=tuple(paper["clusters"]),
        authors=tuple(paper.get("authors", ())),
        language=top.get("language", "").strip(),
        model=top.get("model", "").strip() or "opus",
        reread=top.get("reread", True),
        folder=full(sources["folder"]) if sources.get("folder") else None,
        zotero_collection=sources.get("zotero_collection", "").strip(),
        zotero_library=sources.get("zotero_library", "").strip(),
        zotero_data=full(sources.get("zotero_data") or "~/Zotero"),
        files=dict(sources.get("files", {})),
    )
