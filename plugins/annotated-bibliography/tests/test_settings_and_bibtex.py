"""The project's own files: a mistake in either is named, never passed over."""

import re
from pathlib import Path

import pytest
from annobib.bibtex import citation, read_bibliography
from annobib.settings import ProblemError, find_settings, read_settings
from pits import BIB, SETTINGS

PLUGIN = Path(__file__).parent.parent


def _settings(folder: Path, text: str):
    path = folder / "annotated-bibliography.toml"
    path.write_text(text)
    return read_settings(path)


def test_paths_start_at_the_settings_file(tmp_path: Path) -> None:
    settings = _settings(tmp_path, SETTINGS)
    assert settings.bibliography == tmp_path / "refs.bib"
    assert settings.work == tmp_path / "annotated-bibliography" / "_work"
    assert (settings.folder, settings.model) == (tmp_path / "papers", "opus")
    assert (settings.reread, settings.files) == (True, {})


def test_the_template_is_sound(tmp_path: Path) -> None:
    """With the paper filled in, and with every setting that it only shows."""
    text = (PLUGIN / "templates" / "annotated-bibliography.toml").read_text()
    text = text.replace('description = """\n"""', 'description = "P"')
    text = text.replace("clusters = [\n]", 'clusters = ["c"]')
    assert _settings(tmp_path, text).folder == tmp_path / "papers"
    shown = re.sub(r"(?m)^# (?=(\w+ = |\[sources\.files\]))", "", text)
    shown = shown.replace('zotero_collection = "My paper"', "")
    settings = _settings(tmp_path, shown)
    assert settings.files == {"smith2020": "ABCD2345"} and settings.authors == ("Given Family",)


@pytest.mark.parametrize(
    ("old", "new", "said"),
    [
        ('bibliography = "refs.bib"', 'bibliograhy = "refs.bib"', "bibliograhy is not a known"),
        ('bibliography = "refs.bib"', "bibliography = 3", "bibliography must be text"),
        ('description = "A paper about pits."', 'description = " "', "description must be given"),
        ('clusters = ["digging", "filling"]', 'clusters = "digging"', "clusters must be a list"),
        ('clusters = ["digging", "filling"]', "clusters = []", "clusters must be given"),
        ('folder = "papers"', "", "either folder or zotero_collection"),
        ('folder = "papers"', 'folder = "p"\nzotero_collection = "c"', "either folder or"),
        ("[paper]", 'reread = "no"\n[paper]', "reread must be true or false"),
        ('folder = "papers"', 'folder = "p"\nfiles = "a"', "files must be a table"),
        ('folder = "papers"', 'folder = "p"\nfiles = {a = 3}', "files must give one text"),
        ("[sources]", "[source]", "[source] is not a known section"),
        ("[sources]", "[sources", "annotated-bibliography.toml"),
    ],
)
def test_a_mistake_is_named(old: str, new: str, said: str, tmp_path: Path) -> None:
    with pytest.raises(ProblemError, match=said.replace("[", r"\[").replace("]", r"\]")):
        _settings(tmp_path, SETTINGS.replace(old, new))


def test_the_settings_are_found_from_a_folder_below(folder: Path) -> None:
    below = folder / "a" / "b"
    below.mkdir(parents=True)
    assert find_settings(below) == folder / "annotated-bibliography.toml"


def test_bibtex_values_in_every_form(tmp_path: Path) -> None:
    (tmp_path / "b.bib").write_text(BIB + '@string{x = "y"}\n@misc{bare, year = 2001, title = {T}}')
    entries = read_bibliography(tmp_path / "b.bib")
    assert list(entries) == ["ash_pits_2020", "cole2019", "bare"]
    assert entries["ash_pits_2020"]["title"] == "On Pits & Ditches"
    assert entries["ash_pits_2020"]["journal"] == "Journal of Holes"
    assert entries["bare"]["year"] == "2001"
    assert citation(entries["ash_pits_2020"]) == (
        "Ash, Ada & Birch, Ben (2020) *On Pits & Ditches.* Journal of Holes. DOI: 10.1234/pits"
    )
    assert citation(entries["cole2019"]) == "Cole, Cy (2019) *A Lost Book.*"


def test_booktitle_is_not_taken_for_title(tmp_path: Path) -> None:
    (tmp_path / "b.bib").write_text("@inproceedings{a, booktitle = {Proceedings}, title = {Real}}")
    assert read_bibliography(tmp_path / "b.bib")["a"]["title"] == "Real"


def test_no_entry_is_dropped_in_silence(tmp_path: Path) -> None:
    (tmp_path / "b.bib").write_text("\ufeff" + BIB, encoding="utf-8")
    assert len(read_bibliography(tmp_path / "b.bib")) == 2
    for bad in ("@misc{two words, title = {T}}", "@misc{bare}"):
        (tmp_path / "b.bib").write_text(f"{BIB}\n{bad}\n")
        with pytest.raises(ProblemError, match="without a sound citekey, or without fields: @misc"):
            read_bibliography(tmp_path / "b.bib")


def test_a_doi_with_an_escaped_mark(tmp_path: Path) -> None:
    (tmp_path / "b.bib").write_text(r"@misc{a, doi = {10.1007/978-3\_4}}")
    assert read_bibliography(tmp_path / "b.bib")["a"]["doi"] == "10.1007/978-3_4"


@pytest.mark.parametrize("text", ["", "nothing here", BIB + BIB])
def test_an_unusable_bibliography_is_refused(text: str, tmp_path: Path) -> None:
    (tmp_path / "b.bib").write_text(text)
    with pytest.raises(ProblemError):
        read_bibliography(tmp_path / "b.bib")
