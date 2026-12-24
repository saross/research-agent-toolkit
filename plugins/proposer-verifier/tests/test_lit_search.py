"""
Unit tests for the lit-search helper (scripts/lit_search.py).

Tests the parsing, normalisation, deduplication, and fallback logic
using mocked HTTP responses. Does not hit real APIs.
"""

import base64
import email.utils
import itertools
import json
import os
import subprocess
import sys
import urllib.parse
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest

# The helper lives in the plugin's scripts folder.
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

import lit_search  # noqa: E402


@pytest.fixture(autouse=True)
def _own_state_folder(monkeypatch, tmp_path):
    """Keep the time of the last request out of the user's own state folder."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))


@pytest.fixture(autouse=True)
def _no_openalex_key(monkeypatch):
    """
    Run every test without an OpenAlex key, whatever the shell has set.

    Paging differs with and without one, so a test about the cursor sets a
    key of its own (`with_openalex_key`).
    """
    monkeypatch.setattr(lit_search, "OPENALEX_API_KEY", "")


@pytest.fixture(autouse=True)
def _no_s2_key(monkeypatch):
    """The same for Semantic Scholar, whose refusals get more attempts with a key."""
    monkeypatch.setattr(lit_search, "S2_API_KEY", "")


@pytest.fixture
def with_openalex_key(monkeypatch, _no_openalex_key):
    """Give the helper an invented OpenAlex key, so that it pages by cursor."""
    monkeypatch.setattr(lit_search, "OPENALEX_API_KEY", "an-invented-key")


# ============================================================================
# Fixtures: realistic API response payloads
# ============================================================================


CROSSREF_WORK = {
    "message": {
        "DOI": "10.1371/journal.pcbi.1009041",
        "title": ["Ten simple rules for making a vocabulary FAIR"],
        "author": [
            {"given": "Simon J. D.", "family": "Cox"},
            {"given": "Alejandra N.", "family": "Gonzalez-Beltran"},
        ],
        "published-print": {"date-parts": [[2021, 6, 24]]},
        "is-referenced-by-count": 37,
        "abstract": "We present ten simple rules...",
        "reference": [
            {
                "DOI": "10.1038/sdata.2016.18",
                "article-title": "The FAIR Guiding Principles",
                "author": "Wilkinson",
                "year": "2016",
            },
            {
                "DOI": "10.1371/journal.pcbi.1004743",
                "article-title": "Ten Simple Rules for Bio-ontology",
                "author": "Malone",
                "year": "2016",
            },
            {
                "unstructured": "Some unstructured reference text",
            },
        ],
    }
}


S2_PAPER = {
    "paperId": "7e2451a298b1c5c6dd7c7c881861a8cb3621f6fa",
    "title": "Ten simple rules for making a vocabulary FAIR",
    "authors": [
        {"name": "Simon J. D. Cox"},
        {"name": "Alejandra N. Gonzalez-Beltran"},
    ],
    "year": 2021,
    "abstract": "We present ten simple rules...",
    "citationCount": 35,
    "referenceCount": 38,
    "fieldsOfStudy": ["Computer Science"],
    "publicationTypes": ["JournalArticle"],
    "externalIds": {"DOI": "10.1371/journal.pcbi.1009041"},
}


S2_PAPER_WITH_REFS = {
    **S2_PAPER,
    "references": [
        {
            "paperId": "abc123",
            "title": "The FAIR Guiding Principles",
            "authors": [{"name": "Mark D. Wilkinson"}],
            "year": 2016,
            "externalIds": {"DOI": "10.1038/sdata.2016.18"},
            "citationCount": 5000,
        },
        {
            "paperId": "def456",
            "title": "A unique S2 reference",
            "authors": [{"name": "Someone Else"}],
            "year": 2020,
            "externalIds": {"DOI": "10.9999/unique"},
            "citationCount": 10,
        },
    ],
}


S2_PAPER_WITH_CITATIONS = {
    **S2_PAPER,
    "citations": [
        {
            "paperId": "cit001",
            "title": "Citing paper A",
            "authors": [{"name": "Author A"}],
            "year": 2023,
            "externalIds": {"DOI": "10.9999/cit-a"},
            "citationCount": 50,
        },
        {
            "paperId": "cit002",
            "title": "Citing paper B",
            "authors": [{"name": "Author B"}],
            "year": 2024,
            "externalIds": {"DOI": "10.9999/cit-b"},
            "citationCount": 100,
        },
    ],
}


OPENALEX_WORK = {
    "id": "https://openalex.org/W3113245274",
    "doi": "https://doi.org/10.1371/journal.pcbi.1009041",
    "display_name": "Ten simple rules for making a vocabulary FAIR",
    "publication_year": 2021,
    "cited_by_count": 40,
    "authorships": [
        {"author": {"display_name": "Simon J. D. Cox"}},
        {"author": {"display_name": "Alejandra N. Gonzalez-Beltran"}},
    ],
    "open_access": {"is_oa": True, "oa_url": "https://doi.org/10.1371/..."},
    "abstract_inverted_index": {
        "We": [0],
        "present": [1],
        "ten": [2],
        "simple": [3],
        "rules": [4],
    },
    "referenced_works": [
        "https://openalex.org/W1234",
        "https://openalex.org/W5678",
    ],
}


# ============================================================================
# Tests: normalisation
# ============================================================================


class TestNormaliseCrossRef:
    """Tests for CrossRef record normalisation."""

    def test_basic_fields(self):
        record = lit_search._normalise_crossref(CROSSREF_WORK["message"])
        assert record["title"] == "Ten simple rules for making a vocabulary FAIR"
        assert record["year"] == 2021
        assert record["doi"] == "10.1371/journal.pcbi.1009041"
        assert record["source"] == "crossref"

    def test_authors_formatted(self):
        record = lit_search._normalise_crossref(CROSSREF_WORK["message"])
        assert record["authors"] == [
            "Cox, Simon J. D.",
            "Gonzalez-Beltran, Alejandra N.",
        ]

    def test_missing_fields_are_none(self):
        record = lit_search._normalise_crossref({})
        assert record["title"] is None
        assert record["year"] is None
        assert record["doi"] is None
        assert record["authors"] == []


class TestNormaliseS2:
    """Tests for Semantic Scholar record normalisation."""

    def test_basic_fields(self):
        record = lit_search._normalise_s2(S2_PAPER)
        assert record["title"] == "Ten simple rules for making a vocabulary FAIR"
        assert record["year"] == 2021
        assert record["doi"] == "10.1371/journal.pcbi.1009041"
        assert record["s2_id"] == "7e2451a298b1c5c6dd7c7c881861a8cb3621f6fa"
        assert record["source"] == "s2"

    def test_authors_are_names(self):
        record = lit_search._normalise_s2(S2_PAPER)
        assert "Simon J. D. Cox" in record["authors"]

    def test_missing_external_ids(self):
        paper = {**S2_PAPER, "externalIds": None}
        record = lit_search._normalise_s2(paper)
        assert record["doi"] is None


class TestNormaliseOpenAlex:
    """Tests for OpenAlex record normalisation."""

    def test_basic_fields(self):
        record = lit_search._normalise_openalex(OPENALEX_WORK)
        assert record["title"] == "Ten simple rules for making a vocabulary FAIR"
        assert record["year"] == 2021
        assert record["doi"] == "10.1371/journal.pcbi.1009041"
        assert record["openalex_id"] == "https://openalex.org/W3113245274"
        assert record["source"] == "openalex"

    def test_doi_prefix_stripped(self):
        record = lit_search._normalise_openalex(OPENALEX_WORK)
        assert not record["doi"].startswith("https://")

    def test_abstract_reconstructed(self):
        record = lit_search._normalise_openalex(OPENALEX_WORK)
        assert record["abstract"] == "We present ten simple rules"


# ============================================================================
# Tests: deduplication
# ============================================================================


class TestDeduplication:
    """Tests for cross-source deduplication."""

    def test_same_doi_kept_once(self):
        papers = [
            {
                "doi": "10.1234/test",
                "title": "Paper A",
                "source": "crossref",
                "authors": None,
                "year": None,
            },
            {
                "doi": "10.1234/test",
                "title": "Paper A",
                "source": "s2",
                "authors": ["Author"],
                "year": 2021,
            },
        ]
        result = lit_search._deduplicate(papers)
        assert len(result) == 1

    def test_prefers_more_complete_record(self):
        papers = [
            {
                "doi": "10.1234/test",
                "title": None,
                "source": "crossref",
                "authors": None,
                "year": None,
                "abstract": None,
            },
            {
                "doi": "10.1234/test",
                "title": "Full Title",
                "source": "s2",
                "authors": ["Author"],
                "year": 2021,
                "abstract": "Text",
            },
        ]
        result = lit_search._deduplicate(papers)
        assert result[0]["title"] == "Full Title"

    def test_papers_without_doi_kept(self):
        papers = [
            {"doi": None, "title": "Paper A", "source": "crossref"},
            {"doi": None, "title": "Paper B", "source": "s2"},
        ]
        result = lit_search._deduplicate(papers)
        assert len(result) == 2

    def test_case_insensitive_doi_matching(self):
        papers = [
            {"doi": "10.1234/TEST", "title": "Paper A", "source": "crossref"},
            {"doi": "10.1234/test", "title": "Paper A", "source": "s2"},
        ]
        result = lit_search._deduplicate(papers)
        assert len(result) == 1

    def test_case_outside_basic_latin_keeps_dois_apart(self):
        """DOI URI Scheme, chapter 3: only A-Z match a-z; "Ä" and "ä" are two names."""
        papers = [
            {"doi": "10.1234/Ä", "title": "Paper A", "source": "crossref"},
            {"doi": "10.1234/ä", "title": "Paper B", "source": "s2"},
        ]
        result = lit_search._deduplicate(papers)
        assert [paper["title"] for paper in result] == ["Paper A", "Paper B"]


# ============================================================================
# Tests: subcommands with mocked HTTP
# ============================================================================


class TestMetadata:
    """Tests for the metadata subcommand."""

    @patch.object(lit_search, "_safe_get")
    def test_merges_multiple_sources(self, mock_get):
        """Metadata from multiple sources is merged into one record."""
        mock_get.side_effect = [
            CROSSREF_WORK,  # CrossRef
            S2_PAPER,  # S2
            OPENALEX_WORK,  # OpenAlex
        ]
        client = MagicMock()
        result = lit_search.cmd_metadata("10.1371/journal.pcbi.1009041", client)
        assert result["title"] == "Ten simple rules for making a vocabulary FAIR"
        assert result["s2_id"] is not None
        assert result["openalex_id"] is not None
        assert "crossref" in result["sources"]
        # The indexes answered, so doi.org was not asked for the agency's record.
        client.get.assert_not_called()

    @patch.object(lit_search, "_agency_record", return_value=None)
    @patch.object(lit_search, "_safe_get")
    def test_handles_all_sources_failing(self, mock_get, mock_agency):
        """Returns error when the three indexes and the registering agency all fail."""
        mock_get.return_value = None
        client = MagicMock()
        result = lit_search.cmd_metadata("10.9999/nonexistent", client)
        assert "error" in result
        mock_agency.assert_called_once_with("10.9999/nonexistent", client)


class TestMetadataCitationCounts:
    """
    `metadata` gives each source's citation count, as well as the one it picked.

    The sources count differently, and the one picked depends on which of them
    answered. In real runs on 8 December 2026 a count changed between two
    calls, which a verifier could take for an error in the row.
    """

    OPENALEX = {"id": "https://openalex.org/W1", "display_name": "A title", "cited_by_count": 41}

    def _counts(self, *answers) -> tuple[int | None, dict]:
        """Run `cmd_metadata` on CrossRef's, Semantic Scholar's, and OpenAlex's answers."""
        with patch.object(lit_search, "_safe_get", side_effect=answers):
            record = lit_search.cmd_metadata("10.1371/journal.pcbi.1009041", MagicMock())
        return record["citation_count"], record["citation_counts"]

    def test_every_sources_count_is_given(self):
        picked, counts = self._counts(CROSSREF_WORK, S2_PAPER, self.OPENALEX)
        assert picked == 37
        assert counts == {"crossref": 37, "s2": 35, "openalex": 41}

    def test_a_source_that_did_not_answer_is_left_out(self):
        picked, counts = self._counts(None, None, self.OPENALEX)
        assert picked == 41
        assert counts == {"openalex": 41}

    def test_a_record_through_doi_org_has_no_counts(self):
        """No source gave one, which isn't the same as a source that gave zero."""
        agency = {"title": "T", "doi": "10.1234/x", "citation_count": None}
        with patch.object(lit_search, "_agency_record", return_value=agency):
            assert self._counts(None, None, None) == (None, {})

    def test_a_count_of_zero_is_kept(self):
        """Zero is an answer, unlike no answer."""
        uncited = {**self.OPENALEX, "cited_by_count": 0}
        assert self._counts(CROSSREF_WORK, None, uncited)[1] == {"crossref": 37, "openalex": 0}


class TestMetadataIsOfThePaperAskedFor:
    """
    Another paper's record is no evidence about this one.

    `metadata` took whatever each source answered. If Semantic Scholar gave the record of
    another DOI, its count stood in `citation_counts`, and a claim of it passed.
    """

    DOI = "10.1371/journal.pcbi.1009041"

    def _metadata(self, *answers, doi: str = DOI) -> dict:
        """Run `cmd_metadata` on CrossRef's, Semantic Scholar's, and OpenAlex's answers."""
        with patch.object(lit_search, "_safe_get", side_effect=answers):
            return lit_search.cmd_metadata(doi, MagicMock())

    @pytest.mark.parametrize("at", [0, 1, 2], ids=["crossref", "s2", "openalex"])
    def test_a_record_of_another_doi_is_left_out(self, at, caplog):
        other = "10.9999/another"
        answers = [CROSSREF_WORK, S2_PAPER, OPENALEX_WORK]
        answers[at] = [
            {"message": {**CROSSREF_WORK["message"], "DOI": other, "is-referenced-by-count": 900}},
            {**S2_PAPER, "externalIds": {"DOI": other}, "citationCount": 900},
            {**OPENALEX_WORK, "doi": f"https://doi.org/{other}", "cited_by_count": 900},
        ][at]
        record = self._metadata(*answers)
        name = ["crossref", "s2", "openalex"][at]
        assert name not in record["sources"] and name not in record["citation_counts"]
        assert 900 not in record["citation_counts"].values()
        assert record["doi"].lower() == self.DOI
        assert f"{name} answered with the record of another paper" in caplog.text
        assert other in caplog.text

    def test_the_same_doi_in_another_form_is_the_same_paper(self, caplog):
        shouted = {**S2_PAPER, "externalIds": {"DOI": self.DOI.upper()}}
        for asked in (self.DOI, f"https://doi.org/{self.DOI}", f"doi:{self.DOI.upper()}"):
            record = self._metadata(CROSSREF_WORK, shouted, OPENALEX_WORK, doi=asked)
            assert record["sources"] == ["crossref", "s2", "openalex"], asked
        assert "another paper" not in caplog.text

    @pytest.mark.parametrize(
        "ids", [None, {}, {"DOI": None}, {"DOI": " "}, {"CorpusId": 5}, "none"]
    )
    def test_a_record_that_names_no_doi_is_taken(self, ids):
        record = self._metadata(CROSSREF_WORK, {**S2_PAPER, "externalIds": ids}, None)
        assert record["sources"] == ["crossref", "s2"]

    PREPRINT = "10.48550/arXiv.2602.06718"

    @pytest.mark.parametrize("openalex", [True, False], ids=["with-openalex", "without"])
    def test_a_preprint_does_not_get_its_published_papers_record(self, openalex):
        """Semantic Scholar keeps one record for both, whose title and authors can differ."""
        ids = {"DOI": "10.5555/published", "ArXiv": "2602.06718"}
        published = {**S2_PAPER, "title": "As published", "externalIds": ids}
        exact = {**OPENALEX_WORK, "doi": f"https://doi.org/{self.PREPRINT}", "display_name": "P"}
        agency = {"title": "P", "doi": self.PREPRINT}
        with patch.object(lit_search, "_agency_record", return_value=agency):
            record = self._metadata(
                None, published, exact if openalex else None, doi=f"https://doi.org/{self.PREPRINT}"
            )
        assert (record["title"], record["doi"]) == ("P", self.PREPRINT)
        assert "s2" not in record["sources"] and "s2" not in record["citation_counts"]

    @pytest.mark.parametrize(
        ("version", "arxiv", "taken"),
        [
            ("", "2602.06718", True),
            ("", "2602.06718v3", True),
            ("v2", "2602.06718", True),
            ("v2", "2602.06718V2", True),
            ("v2", "2602.06718v3", False),  # authors and dates can differ between versions
            ("", "2602.06719", False),
            ("", None, True),
        ],
    )
    def test_without_a_doi_the_arxiv_identifier_tells(self, version, arxiv, taken):
        record = {**S2_PAPER, "externalIds": {"ArXiv": arxiv}}
        with patch.object(lit_search, "_agency_record", return_value={"title": "P"}):
            for asked in (self.PREPRINT + version, (self.PREPRINT + version).upper()):
                sources = self._metadata(None, record, None, doi=asked)["sources"]
                assert ("s2" in sources) == taken, asked
            assert "s2" in self._metadata(None, record, None)["sources"]  # another kind of DOI

    @pytest.mark.parametrize(
        ("asked", "link", "taken"),
        [
            ("10.1000/a#b", "https://doi.org/10.1000/a%23b", True),
            ("10.1000/a%23b", "https://doi.org/10.1000/a%23b", False),
            ("10.1000/a%23b", "https://doi.org/10.1000/a%2523b", True),
            ("https://doi.org/10.1000/a%23b", "https://doi.org/10.1000/a%23b", True),
            ("10.1000/a", "https://doi.org/10.1000/%FF", False),
        ],
    )
    def test_a_link_is_decoded_once_before_it_is_compared(self, asked, link, taken):
        work = {**OPENALEX_WORK, "doi": link}
        with patch.object(lit_search, "_agency_record", return_value={"title": "P"}):
            record = self._metadata(None, None, work, doi=asked)
        assert ("openalex" in record["sources"]) == taken
        if taken:
            assert record["doi"] == lit_search._bare_doi(asked)

    @pytest.mark.parametrize(
        "command",
        ["cmd_metadata", "cmd_references", "cmd_citations", "cmd_openalex_cited_by", "cmd_bibtex"],
    )
    def test_every_source_is_asked_for_the_name_and_not_the_link(self, command):
        """A link was put into the addresses as it stood, so nobody knew the paper."""
        paths: list[str] = []

        def answer(request: httpx.Request) -> httpx.Response:
            paths.append(request.url.raw_path.decode())  # with the query, which names the paper
            return httpx.Response(404)

        client = httpx.Client(transport=httpx.MockTransport(answer))
        seen = []
        for asked in ("10.1000/a#b", "https://doi.org/10.1000/a%23b", "doi:10.1000/a%23b"):
            paths.clear()
            with (
                patch.object(lit_search, "_rate_limit"),
                patch.object(lit_search, "_agency_record", return_value=None),
            ):
                run = getattr(lit_search, command)
                run([asked] if command == "cmd_bibtex" else asked, client)
            assert paths and all("a%23b" in path and "doi.org" not in path for path in paths)
            seen.append(list(paths))
        assert seen[0] == seen[1] == seen[2]

    @pytest.mark.parametrize("asked", ["https://doi.org/%FF", "  ", "https://doi.org/"])
    def test_what_names_no_doi_is_an_error_and_asks_no_one(self, asked):
        with patch.object(lit_search, "_safe_get") as get:
            assert "error" in lit_search.cmd_metadata(asked, MagicMock())
        assert not get.called

    def test_with_only_another_papers_records_doi_org_is_asked(self):
        other = {**S2_PAPER, "externalIds": {"DOI": "10.9999/another"}}
        agency = {"title": "T", "doi": self.DOI}
        with patch.object(lit_search, "_agency_record", return_value=agency) as asked:
            record = self._metadata(None, other, None)
        assert asked.called and record["citation_counts"] == {}

    @pytest.mark.parametrize(
        "empty", [{"message": None}, {"message": "busy"}, {"message": []}, {"message": {}}]
    )
    def test_an_answer_without_a_record_does_not_stop_the_lookup(self, empty):
        record = self._metadata(empty, {"paperId": None}, {**OPENALEX_WORK})
        assert record["sources"] == ["openalex"]

    @pytest.mark.parametrize("odd", [True, -1, 12.0, "12", None, [12]], ids=repr)
    def test_a_count_that_is_no_count_is_no_evidence(self, odd):
        answers = (
            {"message": {**CROSSREF_WORK["message"], "is-referenced-by-count": odd}},
            {**S2_PAPER, "citationCount": odd},
            {**OPENALEX_WORK, "cited_by_count": odd},
        )
        record = self._metadata(*answers)
        assert record["citation_counts"] == {} and record["citation_count"] is None


class TestYears:
    """
    A paper's year is that of its printed issue, and an earlier online year is given beside it.

    Many papers are online a year or more before their issue. The issue's year goes with the
    volume and pages, so it is the one to cite. Other indexes often give the online year, and
    a verifier that knew only one of them called the other an error.
    """

    S2 = {"paperId": "p", "title": "T", "externalIds": {"DOI": "10.1234/x"}}
    OPENALEX = {"id": "https://openalex.org/W1", "doi": "https://doi.org/10.1234/x"}

    @staticmethod
    def _years(**dates: object) -> tuple:
        """The two years that `_normalise_crossref` makes of these dates, given by field name."""
        raw = {field.replace("_", "-"): {"date-parts": value} for field, value in dates.items()}
        record = lit_search._normalise_crossref(raw)
        return record["year"], record["year_online"]

    def test_the_issues_year_comes_first_and_the_earlier_one_is_given(self):
        dates = {"published_print": [[2025, 4]], "published_online": [[2024, 10, 3]]}
        assert self._years(**dates, issued=[[2024, 10, 3]]) == (2025, 2024)

    @pytest.mark.parametrize("online", [[1999, 1], [2010, 1], [1998, 2]], ids=str)
    def test_an_online_year_that_is_not_earlier_is_left_out(self, online):
        """Printed in 1998 and digitised in 2010: nobody should cite it as 2010."""
        dates = {"published_print": [[1998, 6]], "published_online": [online]}
        assert self._years(**dates, issued=[[1998, 6]]) == (1998, None)

    def test_a_journal_that_is_only_online_has_the_one_year(self):
        assert self._years(published_online=[[2022, 5]], issued=[[2021, 5]]) == (2022, None)

    def test_a_record_with_only_issued_keeps_its_year(self):
        assert self._years(issued=[[2026]]) == (2026, None)

    @pytest.mark.parametrize(
        "broken",
        [[[None]], [[]], [], None, [None], [2019], "2019", [["n.d."]], [[0]], [[20245]]]
        + [[["20245"]], [["2024-10"]], [[True]], [[2024.0]], [[1399]], [[2101]]],
        ids=repr,
    )
    def test_an_unreadable_date_gives_way_to_the_next(self, broken):
        """A year of five digits is an error, and no reason to take the first four."""
        dates = {"published_print": broken, "published_online": broken}
        assert self._years(**dates, issued=[[2020, 1]]) == (2020, None)

    @pytest.mark.parametrize(
        ("parts", "expected"),
        [
            ([[2025, 4, 30]], (2025, 4)),
            ([["2025"]], (2025, None)),
            ([[2025, None]], (2025, None)),
            ([[2025, 13]], (2025, None)),
            ([[2025, 0]], (2025, None)),
            ([[2025, 12]], (2025, 12)),
            ([[2025, 1]], (2025, 1)),
        ],
    )
    def test_a_date_is_read_as_far_as_it_goes(self, parts, expected):
        assert lit_search._crossref_date({"issued": {"date-parts": parts}}, "issued") == expected

    @staticmethod
    def _metadata(*answers) -> dict:
        """Run `cmd_metadata` on CrossRef's, Semantic Scholar's, and OpenAlex's answers."""
        with patch.object(lit_search, "_safe_get", side_effect=answers):
            return lit_search.cmd_metadata("10.1234/x", MagicMock())

    def test_metadata_gives_both_whatever_the_other_sources_say(self):
        dates = {
            "published-print": {"date-parts": [[2025, 4]]},
            "published-online": {"date-parts": [[2024, 10]]},
        }
        record = self._metadata(
            {"message": {"title": ["T"], "DOI": "10.1234/x", **dates}},
            {**self.S2, "year": 2024},
            {**self.OPENALEX, "publication_year": 2024},
        )
        assert (record["year"], record["year_online"]) == (2025, 2024)
        assert record["sources"] == ["crossref", "s2", "openalex"]

    def test_without_crossrefs_years_the_order_of_the_sources_stands(self):
        """As in 0.6.0: Semantic Scholar's year, then OpenAlex's, and no second one."""
        record = self._metadata(
            {"message": {"title": ["T"], "DOI": "10.1234/x"}},
            {**self.S2, "year": 2023},
            {**self.OPENALEX, "publication_year": 2024},
        )
        assert (record["year"], record["year_online"]) == (2023, None)


class TestReferences:
    """Tests for the references (backward chaining) subcommand."""

    @patch.object(lit_search, "_safe_get")
    def test_crossref_references_parsed(self, mock_get):
        """CrossRef reference array is correctly parsed."""
        mock_get.side_effect = [
            CROSSREF_WORK,  # CrossRef
            None,  # S2 fails
            None,  # OpenAlex fails
        ]
        client = MagicMock()
        result = lit_search.cmd_references("10.1371/journal.pcbi.1009041", client)
        # CrossRef fixture has 3 references (one unstructured)
        assert len(result) >= 2
        dois = [p["doi"] for p in result if p.get("doi")]
        assert "10.1038/sdata.2016.18" in dois

    @patch.object(lit_search, "_safe_get")
    def test_crossref_fails_s2_fallback(self, mock_get):
        """Falls back to S2 when CrossRef returns nothing."""
        mock_get.side_effect = [
            {"message": {}},  # CrossRef: no references
            S2_PAPER_WITH_REFS,  # S2: has references
            None,  # OpenAlex fails
        ]
        client = MagicMock()
        result = lit_search.cmd_references("10.1371/journal.pcbi.1009041", client)
        assert len(result) >= 1
        # Should have the unique S2 reference
        dois = [p["doi"] for p in result if p.get("doi")]
        assert "10.9999/unique" in dois

    @patch.object(lit_search, "_safe_get")
    def test_deduplicates_across_sources(self, mock_get):
        """Same DOI from CrossRef and S2 appears only once."""
        mock_get.side_effect = [
            CROSSREF_WORK,  # CrossRef: has 10.1038/sdata.2016.18
            S2_PAPER_WITH_REFS,  # S2: also has 10.1038/sdata.2016.18
            None,  # OpenAlex fails
        ]
        client = MagicMock()
        result = lit_search.cmd_references("10.1371/journal.pcbi.1009041", client)
        fair_refs = [p for p in result if p.get("doi") == "10.1038/sdata.2016.18"]
        assert len(fair_refs) == 1


class TestCitations:
    """Tests for the citations (forward chaining) subcommand."""

    @patch.object(lit_search, "_safe_get")
    def test_sorted_by_citation_count(self, mock_get):
        """Citations are sorted by citation count descending."""
        mock_get.side_effect = [
            S2_PAPER_WITH_CITATIONS,  # S2
            None,  # OpenAlex DOI resolve fails
        ]
        client = MagicMock()
        result = lit_search.cmd_citations("10.1371/journal.pcbi.1009041", client)
        assert len(result) == 2
        # Citation counts should be descending
        counts = [p.get("citation_count", 0) for p in result]
        assert counts == sorted(counts, reverse=True)

    @patch.object(lit_search, "_safe_get")
    def test_respects_limit(self, mock_get):
        """Limit parameter caps the number of results."""
        mock_get.side_effect = [
            S2_PAPER_WITH_CITATIONS,
            None,
        ]
        client = MagicMock()
        result = lit_search.cmd_citations("10.1371/journal.pcbi.1009041", client, limit=1)
        assert len(result) <= 1


# ============================================================================
# Tests: helpers
# ============================================================================


class TestParseYear:
    """Tests for year parsing from various formats."""

    def test_string_year(self):
        assert lit_search._parse_year("2021") == 2021

    def test_int_year(self):
        assert lit_search._parse_year(2021) == 2021

    def test_none_year(self):
        assert lit_search._parse_year(None) is None

    def test_garbage_year(self):
        assert lit_search._parse_year("not-a-year") is None

    def test_date_string(self):
        assert lit_search._parse_year("2021-06-24") == 2021


class TestReconstructAbstract:
    """Tests for OpenAlex inverted index abstract reconstruction."""

    def test_basic_reconstruction(self):
        raw = {
            "abstract_inverted_index": {
                "Hello": [0],
                "world": [1],
                "foo": [2],
            }
        }
        result = lit_search._reconstruct_openalex_abstract(raw)
        assert result == "Hello world foo"

    def test_missing_index(self):
        assert lit_search._reconstruct_openalex_abstract({}) is None

    def test_repeated_words(self):
        raw = {
            "abstract_inverted_index": {
                "the": [0, 2],
                "cat": [1],
                "sat": [3],
            }
        }
        result = lit_search._reconstruct_openalex_abstract(raw)
        assert result == "the cat the sat"


class TestParseYearRangeValidation:
    """Tests for year range validation (audit fix)."""

    def test_nonsensical_small_year(self):
        assert lit_search._parse_year(3) is None

    def test_nonsensical_two_digit(self):
        assert lit_search._parse_year(20) is None

    def test_valid_historical_year(self):
        assert lit_search._parse_year(1850) == 1850

    def test_boundary_low(self):
        assert lit_search._parse_year(1400) == 1400

    def test_boundary_high(self):
        assert lit_search._parse_year(2100) == 2100

    def test_out_of_range_high(self):
        assert lit_search._parse_year(2101) is None


# ============================================================================
# Tests: _safe_get (HTTP layer)
# ============================================================================


class TestSafeGet:
    """Tests for the HTTP request wrapper with rate limiting and retries."""

    def _make_mock_response(
        self,
        status_code: int = 200,
        json_data: dict | None = None,
        raise_json_error: bool = False,
    ) -> MagicMock:
        """Create a mock httpx response."""
        mock = MagicMock()
        mock.status_code = status_code
        # Real dict, not an auto-MagicMock: headers.get("Retry-After") must
        # return a genuine miss — float(MagicMock) is 1.0, which would smuggle
        # a phantom Retry-After hint into the retry-delay calculation.
        mock.headers = {}
        if raise_json_error:
            mock.json.side_effect = json.JSONDecodeError("test", "doc", 0)
        else:
            mock.json.return_value = json_data or {}
        return mock

    @patch.object(lit_search, "_rate_limit")
    def test_success_returns_json(self, mock_rl):
        """200 response with valid dict JSON returns the dict."""
        client = MagicMock()
        expected = {"message": {"title": "Test"}}
        client.get.return_value = self._make_mock_response(200, expected)
        result = lit_search._safe_get(client, "http://test", "crossref")
        assert result == expected

    @patch.object(lit_search, "_rate_limit")
    def test_non_200_returns_none(self, mock_rl):
        """Non-200 status code returns None."""
        client = MagicMock()
        client.get.return_value = self._make_mock_response(404)
        result = lit_search._safe_get(client, "http://test", "crossref")
        assert result is None

    @patch("time.sleep")
    def test_429_then_success_returns_second_response(self, mock_sleep):
        """429 then 200: one backed-off retry recovers the response.

        The delay itself is jittered (fbe743c, 2026-06-06), so assert that
        a sleep happened — never its exact value.
        """
        client = MagicMock()
        expected = {"message": "ok"}
        client.get.side_effect = [
            self._make_mock_response(429),
            self._make_mock_response(200, expected),
        ]
        result = lit_search._safe_get(client, "http://test", "s2")
        assert result == expected
        assert client.get.call_count == 2
        assert mock_sleep.called

    @patch("time.sleep")
    def test_429_exhausts_retries_returns_none(self, mock_sleep):
        """429 on every attempt: MAX_RETRIES attempts, then None."""
        client = MagicMock()
        client.get.side_effect = [
            self._make_mock_response(429) for _ in range(lit_search.MAX_RETRIES)
        ]
        result = lit_search._safe_get(client, "http://test", "s2")
        assert result is None
        assert client.get.call_count == lit_search.MAX_RETRIES

    @patch("time.sleep")
    def test_network_error_returns_none(self, mock_sleep):
        """Connection errors are retried, then degrade to None.

        time.sleep MUST be patched here: connection errors became
        retryable in fbe743c, and the unpatched backoff slept ~16 real
        seconds per run while the test still passed.
        """
        client = MagicMock()
        client.get.side_effect = httpx.ConnectError("Connection refused")
        result = lit_search._safe_get(client, "http://test", "crossref")
        assert result is None
        assert client.get.call_count == lit_search.MAX_RETRIES

    @patch.object(lit_search, "_rate_limit")
    def test_invalid_json_returns_none(self, mock_rl):
        """Valid HTTP but invalid JSON returns None."""
        client = MagicMock()
        client.get.return_value = self._make_mock_response(200, raise_json_error=True)
        result = lit_search._safe_get(client, "http://test", "crossref")
        assert result is None

    @patch.object(lit_search, "_rate_limit")
    def test_non_dict_json_returns_none(self, mock_rl):
        """JSON response that is a list (not dict) returns None."""
        client = MagicMock()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = ["not", "a", "dict"]
        client.get.return_value = mock_resp
        result = lit_search._safe_get(client, "http://test", "crossref")
        assert result is None


# ============================================================================
# Tests: cmd_search
# ============================================================================


CROSSREF_SEARCH_RESPONSE = {
    "message": {
        "items": [
            {
                "DOI": "10.1234/paper-a",
                "title": ["Paper A about FAIR"],
                "author": [{"given": "Alice", "family": "Smith"}],
                "published-print": {"date-parts": [[2021]]},
                "is-referenced-by-count": 10,
            },
            {
                "DOI": "10.1234/paper-b",
                "title": ["Paper B about SKOS"],
                "author": [{"given": "Bob", "family": "Jones"}],
                "published-print": {"date-parts": [[2022]]},
                "is-referenced-by-count": 5,
            },
        ]
    }
}


OPENALEX_SEARCH_RESPONSE = {
    "results": [
        {
            "id": "https://openalex.org/W999",
            "doi": "https://doi.org/10.1234/paper-a",
            "display_name": "Paper A about FAIR",
            "publication_year": 2021,
            "cited_by_count": 12,
            "authorships": [{"author": {"display_name": "Alice Smith"}}],
        },
        {
            "id": "https://openalex.org/W888",
            "doi": "https://doi.org/10.5678/paper-c",
            "display_name": "Paper C unique to OpenAlex",
            "publication_year": 2023,
            "cited_by_count": 3,
            "authorships": [{"author": {"display_name": "Carol Lee"}}],
        },
    ]
}


class TestOpenAlexApiKey:
    """Tests for OpenAlex key attachment (`_with_openalex_key`).

    A free OpenAlex key raises the daily budget from $0.10 to $1.00. It is
    attached per request rather than as a client header because one
    `httpx.Client` serves five APIs; sending the user's credential to the
    other four would be a leak, so `test_key_not_sent_to_other_hosts` is
    the load-bearing case here.
    """

    OPENALEX_URL = "https://api.openalex.org/works"
    CROSSREF_URL = "https://api.crossref.org/works"

    def test_no_key_leaves_params_untouched(self):
        """Absent a key, params pass through unchanged — same object."""
        with patch.object(lit_search, "OPENALEX_API_KEY", ""):
            params = {"filter": "doi:10.1234/x"}
            result = lit_search._with_openalex_key("api.openalex.org", params)
            assert result is params

    def test_no_key_leaves_none_as_none(self):
        """Absent a key, a None params stays None (no empty dict)."""
        with patch.object(lit_search, "OPENALEX_API_KEY", ""):
            assert lit_search._with_openalex_key("api.openalex.org", None) is None

    def test_key_attached_for_openalex_host(self):
        """With a key, OpenAlex requests carry it as `api_key`."""
        with patch.object(lit_search, "OPENALEX_API_KEY", "secret-key"):
            result = lit_search._with_openalex_key("api.openalex.org", {"filter": "doi:10.1234/x"})
            assert result["api_key"] == "secret-key"
            assert result["filter"] == "doi:10.1234/x"

    def test_key_attached_when_params_is_none(self):
        """A keyed request with no other params still gets the key."""
        with patch.object(lit_search, "OPENALEX_API_KEY", "secret-key"):
            assert lit_search._with_openalex_key("api.openalex.org", None) == {
                "api_key": "secret-key"
            }

    def test_caller_params_not_mutated(self):
        """The caller's dict is copied, not modified in place."""
        with patch.object(lit_search, "OPENALEX_API_KEY", "secret-key"):
            params = {"filter": "doi:10.1234/x"}
            lit_search._with_openalex_key("api.openalex.org", params)
            assert "api_key" not in params

    def test_explicit_api_key_wins(self):
        """A caller-supplied api_key is left alone."""
        with patch.object(lit_search, "OPENALEX_API_KEY", "env-key"):
            result = lit_search._with_openalex_key("api.openalex.org", {"api_key": "caller-key"})
            assert result["api_key"] == "caller-key"

    @pytest.mark.parametrize(
        "host",
        [
            "api.crossref.org",
            "api.datacite.org",
            "api.semanticscholar.org",
            "export.arxiv.org",
        ],
    )
    def test_key_not_sent_to_other_hosts(self, host):
        """The key never travels to a non-OpenAlex host."""
        with patch.object(lit_search, "OPENALEX_API_KEY", "secret-key"):
            params = {"query": "archaeology"}
            result = lit_search._with_openalex_key(host, params)
            assert result is params
            assert "api_key" not in result

    @patch.object(lit_search, "_rate_limit")
    def test_safe_get_sends_key_to_openalex(self, mock_rl):
        """End to end: `_safe_get` puts the key on an OpenAlex call."""
        client = MagicMock()
        resp = MagicMock()
        resp.status_code = 200
        resp.headers = {}
        resp.json.return_value = {"results": []}
        client.get.return_value = resp
        with patch.object(lit_search, "OPENALEX_API_KEY", "secret-key"):
            lit_search._safe_get(
                client,
                self.OPENALEX_URL,
                "openalex",
                params={"filter": "doi:10.1234/x"},
            )
        sent = client.get.call_args.kwargs["params"]
        assert sent["api_key"] == "secret-key"

    @patch.object(lit_search, "_rate_limit")
    def test_safe_get_withholds_key_from_crossref(self, mock_rl):
        """End to end: a CrossRef call carries no OpenAlex key."""
        client = MagicMock()
        resp = MagicMock()
        resp.status_code = 200
        resp.headers = {}
        resp.json.return_value = {"message": {}}
        client.get.return_value = resp
        with patch.object(lit_search, "OPENALEX_API_KEY", "secret-key"):
            lit_search._safe_get(
                client,
                self.CROSSREF_URL,
                "crossref",
                params={"query": "archaeology"},
            )
        sent = client.get.call_args.kwargs["params"]
        assert "api_key" not in sent


class TestSearch:
    """Tests for the search subcommand."""

    @patch.object(lit_search, "_safe_get")
    def test_crossref_and_openalex_merged(self, mock_get):
        """Results from both sources are merged and deduplicated."""
        mock_get.side_effect = [
            CROSSREF_SEARCH_RESPONSE,
            OPENALEX_SEARCH_RESPONSE,
        ]
        client = MagicMock()
        result = lit_search.cmd_search("FAIR vocabulary", client)
        # Paper A appears in both — should be deduped
        # Papers B and C are unique → 3 total
        assert len(result) == 3
        dois = [p.get("doi") for p in result if p.get("doi")]
        assert "10.1234/paper-a" in dois
        assert "10.1234/paper-b" in dois
        assert "10.5678/paper-c" in dois

    @patch.object(lit_search, "_safe_get")
    def test_respects_limit_after_dedup(self, mock_get):
        """Limit is enforced after deduplication."""
        mock_get.side_effect = [
            CROSSREF_SEARCH_RESPONSE,  # 2 papers
            OPENALEX_SEARCH_RESPONSE,  # 1 unique + 1 dup = 3 total
        ]
        client = MagicMock()
        result = lit_search.cmd_search("FAIR", client, limit=2)
        assert len(result) <= 2


# ============================================================================
# Tests: cmd_openalex_cited_by
# ============================================================================


OPENALEX_RESOLVE_RESPONSE = {
    "id": "https://openalex.org/W3113245274",
    "cited_by_count": 40,
}


OPENALEX_CITED_BY_RESPONSE = {
    "results": [
        {
            "id": "https://openalex.org/W111",
            "doi": "https://doi.org/10.9999/citer-1",
            "display_name": "Paper that cites target",
            "publication_year": 2023,
            "cited_by_count": 25,
            "authorships": [{"author": {"display_name": "Dan Brown"}}],
        },
    ]
}


class TestOpenAlexCitedBy:
    """Tests for the openalex-cited-by subcommand."""

    @patch.object(lit_search, "_safe_get")
    def test_returns_citing_papers(self, mock_get):
        """DOI resolves and citing papers are returned."""
        mock_get.side_effect = [
            OPENALEX_RESOLVE_RESPONSE,
            OPENALEX_CITED_BY_RESPONSE,
        ]
        client = MagicMock()
        result = lit_search.cmd_openalex_cited_by("10.1371/journal.pcbi.1009041", client)
        assert len(result) == 1
        assert result[0]["doi"] == "10.9999/citer-1"

    @patch.object(lit_search, "_safe_get")
    def test_doi_not_found_returns_empty(self, mock_get):
        """DOI resolution fails → empty list."""
        mock_get.return_value = None
        client = MagicMock()
        result = lit_search.cmd_openalex_cited_by("10.9999/nonexistent", client)
        assert result == []

    @patch.object(lit_search, "_safe_get")
    def test_no_citations_returns_empty(self, mock_get):
        """DOI resolves but no citing papers → empty list."""
        mock_get.side_effect = [
            OPENALEX_RESOLVE_RESPONSE,
            {"results": []},
        ]
        client = MagicMock()
        result = lit_search.cmd_openalex_cited_by("10.1371/journal.pcbi.1009041", client)
        assert result == []


# ============================================================================
# Tests: cmd_bibtex
# ============================================================================


SAMPLE_BIBTEX = (
    "@article{Walters_2023, title={Fabrication and errors in the "
    "bibliographic citations generated by ChatGPT}, author={Walters, "
    "William H. and Wilder, Esther Isabelle}, year={2023} }"
)


@pytest.fixture(autouse=True)
def _no_issue_dates(request, monkeypatch):
    """The BibTeX tests below are about the records. `TestBibtexIssueYear` is about the dates."""

    def nothing_to_say(dois, client):
        keys = [lit_search._doi_key(lit_search._bare_doi(doi) or doi) for doi in dois]
        return dict.fromkeys(keys, (None, None, None))

    name = getattr(request.cls, "__name__", "")
    if name.startswith("TestBibtex") and name != "TestBibtexIssueYear":
        monkeypatch.setattr(lit_search, "_issue_dates", nothing_to_say)


class TestBibtexIssueYear:
    """
    An entry gets the date of its printed issue, not of the day it went online.

    Seen on 24 December 2026: of 37 papers from real runs, CrossRef's BibTeX paired the online
    year with the volume of an issue printed a year later in 5.
    """

    ENTRY = (
        "@article{Smith_2024, title={A title}, volume={32}, number={2}, month=oct, "
        "year={2024}, DOI={10.1234/ABC} }"
    )

    def _bibtex(self, items: list[dict] | None, dois=("10.1234/abc",), entry: str = ENTRY):
        """Run `cmd_bibtex` with CrossRef giving these dates. Return the text and the requests."""
        asked: list[httpx.Request] = []

        def answer(request: httpx.Request) -> httpx.Response:
            asked.append(request)
            if request.url.path == "/works":
                if items is None:
                    return httpx.Response(503)
                return httpx.Response(200, json={"message": {"items": items}})
            return httpx.Response(200, text=entry)

        client = httpx.Client(transport=httpx.MockTransport(answer))
        with patch.object(lit_search, "_rate_limit"), patch("time.sleep"):
            return lit_search.cmd_bibtex(list(dois), client), asked

    @staticmethod
    def _dates(printed: list | None, online: list | None) -> dict:
        """One of CrossRef's items, with its DOI in another case than the one asked for."""
        dates = {"published-print": printed, "published-online": online}
        return {"DOI": "10.1234/ABC", **{k: {"date-parts": [v]} for k, v in dates.items() if v}}

    def test_the_online_date_gives_way_to_the_issues(self, caplog):
        text, _ = self._bibtex([self._dates([2025, 4], [2024, 10, 3])])
        assert "year = {2025}" in text and "month = {April}" in text
        assert "2024}" not in text.split("@")[1].split(",", 1)[1] and "October" not in text
        assert "@article{Smith_2024," in text  # the key is the registry's
        assert text.startswith("% The year of the printed issue. The registry's entry said 2024")
        assert "1 entries were given the year of their printed issue" in caplog.text
        assert caplog.messages[-1] == "bibtex: 1 of 1 DOIs produced an entry"  # read as the last
        assert lit_search._bibtex_record(text) is not None

    def test_the_dates_are_found_however_the_doi_is_written(self):
        for written in ("10.1234/Abc", "https://doi.org/10.1234/aBC"):
            text, _ = self._bibtex([self._dates([2025, 4], [2024, 10])], dois=[written])
            assert "year = {2025}" in text, written

    def test_a_back_issue_gets_the_year_it_was_printed(self):
        text, _ = self._bibtex([self._dates([1998, 6], [2024, 10])])
        assert "year = {1998}" in text and "month = {June}" in text

    def test_nothing_else_in_the_entry_changes(self):
        entry = (
            "@article{Lopez_2024, title={The {DNA} of {\\'e}lites: {$x^2$} & more}, "
            "author={L{\\'o}pez, J. and {World Health Organization}}, volume={32}, month=oct, "
            "year={2024}, url={http://dx.doi.org/10.1234/ABC} }"
        )
        before, _ = self._bibtex([self._dates(None, [2024, 10])], entry=entry)
        after, _ = self._bibtex([self._dates([2025, 4], [2024, 10])], entry=entry)
        redated = before.replace("{October}", "{April}").replace("year = {2024}", "year = {2025}")
        assert after.split("\n", 1)[1] == redated and "{DNA}" in after

    def test_an_entry_without_a_year_is_not_given_one(self):
        entry = "@article{Smith, title={A title}, volume={32}}"
        text, _ = self._bibtex([self._dates([2025, 4], [2024, 10])], entry=entry)
        assert "year" not in text and "%" not in text

    def test_a_month_that_is_not_known_is_left_out(self):
        text, _ = self._bibtex([self._dates([2025], [2024, 10])])
        assert "year = {2025}" in text and "month" not in text

    @pytest.mark.parametrize(
        ("printed", "online"),
        [([2024, 12], [2024, 10]), ([2024, 12], [2023, 10]), (None, [2024, 10]), (None, None)],
        ids=["same-year", "already-the-issue's", "only-online", "neither"],
    )
    def test_an_entry_that_needs_nothing_is_left_as_it_was(self, caplog, printed, online):
        text, _ = self._bibtex([self._dates(printed, online)])
        assert "year = {2024}" in text and "month = {October}" in text and "%" not in text
        assert caplog.messages == ["bibtex: 1 of 1 DOIs produced an entry"]

    @pytest.mark.parametrize(
        ("printed", "online", "entry"),
        [
            ([2025, 4], None, ENTRY),
            ([2025, 4], [2023, 3], ENTRY),
            ([2025, 4], [2024, 10], ENTRY.replace("month=oct", "date={2022-01-05}")),
            ([2025, 4], ["n.d."], ENTRY),
        ],
        ids=["only-print", "neither-year", "a-third-date", "online-date-unreadable"],
    )
    def test_a_year_that_nothing_explains_is_kept_and_said(self, caplog, printed, online, entry):
        """Only a person can say which is right, and nobody looks at what isn't marked."""
        text, _ = self._bibtex([self._dates(printed, online)], entry=entry)
        assert text.startswith("% CHECK THE YEAR: this entry says 202")
        assert "CrossRef gives 2025 for the printed issue" in text.split("\n")[0]
        assert "year = {2024}" in text and "NOT CHECKED" not in text
        assert "the years of 1 entries disagree with their printed issues" in caplog.text
        assert caplog.messages[-2].endswith(": 10.1234/abc")
        assert caplog.messages[-1] == "bibtex: 1 of 1 DOIs produced an entry"

    @pytest.mark.parametrize(
        "items", [None, "none", {"DOI": "10.1234/abc"}], ids=["no-answer", "text", "no-list"]
    )
    def test_if_the_dates_cannot_be_had_the_entry_stands_and_it_is_said(self, caplog, items):
        """In the file as well, since that is what someone cites from."""
        text, _ = self._bibtex(items)
        assert "year = {2024}" in text
        assert "the years of 1 entries were not checked: 10.1234/abc" in caplog.text
        assert text.startswith("% NOT CHECKED:") and "10.1234/abc" in text.split("\n")[0]
        assert caplog.messages[-1] == "bibtex: 1 of 1 DOIs produced an entry"

    def test_odd_items_are_passed_over(self):
        odd = [None, "x", {}, {"DOI": 5}, {"DOI": None, "published-print": 3}]
        text, _ = self._bibtex([*odd, self._dates([2025, 4], [2024, 10])])
        assert "year = {2025}" in text

    def test_one_failed_request_does_not_stop_the_others(self):
        dois = [f"10.1234/{n}" for n in range(lit_search._DATES_AT_ONCE + 1)]
        last = {**self._dates([2025, 4], [2024, 10]), "DOI": dois[-1]}
        answers = [None, {"message": {"items": [last]}}]
        with patch.object(lit_search, "_safe_get", side_effect=answers):
            assert lit_search._issue_dates(dois, MagicMock()) == {dois[-1]: (2025, 4, 2024)}

    @pytest.mark.parametrize("printed", [["n.d."], [20254], [None]], ids=str)
    def test_a_print_date_that_cannot_be_read_is_not_taken_for_none(self, printed):
        """The paper has an issue then, whose year may not be the entry's."""
        text, _ = self._bibtex([self._dates(printed, [2024, 10])])
        assert text.startswith("% NOT CHECKED:") and "year = {2024}" in text

    def test_a_full_date_goes_too_since_it_would_contradict_the_year(self):
        entry = self.ENTRY.replace("month=oct", "date={2024-10-03}")
        text, _ = self._bibtex([self._dates([2025, 4], [2024, 10])], entry=entry)
        assert "2024-10-03" not in text and "year = {2025}" in text and "{April}" in text

    def test_a_full_date_that_is_the_issues_is_kept(self):
        """It may give the day, which CrossRef's print date often lacks."""
        entry = self.ENTRY.replace("month=oct", "date={2025-04-17}")
        text, _ = self._bibtex([self._dates([2025, 4], [2024, 10])], entry=entry)
        assert "date = {2025-04-17}" in text and "year = {2025}" in text
        assert text.startswith("% The year of the printed issue.")

    @pytest.mark.parametrize("alone", ["date={2024-10-03}", "date={2024}"])
    def test_an_entry_with_only_a_date_gets_the_issues_year(self, alone):
        entry = f"@article{{Smith_2024, title={{A title}}, {alone}}}"
        text, _ = self._bibtex([self._dates([2025, 4], [2024, 10])], entry=entry)
        assert "date =" not in text and "year = {2025}" in text and "{April}" in text

    def test_the_month_of_an_issue_is_kept_if_only_the_date_was_wrong(self):
        entry = self.ENTRY.replace("year={2024}", "year={2025}, date={2024-10-03}")
        text, _ = self._bibtex([self._dates([2025], [2024, 10])], entry=entry)
        assert "date =" not in text and "year = {2025}" in text and "{October}" in text

    def test_a_paper_that_the_answer_leaves_out_is_named(self, caplog):
        """CrossRef gave its entry, so it knows the paper and should have given its dates."""
        text, _ = self._bibtex([])
        assert text.startswith("% NOT CHECKED:") and "10.1234/abc" in text.split("\n")[0]
        assert "the years of 1 entries were not checked" in caplog.text

    @pytest.mark.parametrize("dates", [200, 503])
    @pytest.mark.parametrize(
        ("status", "body", "named"),
        [
            (404, "", False),
            (503, "", True),
            (200, "no record", True),
            (200, "@misc{Other, title={T}, year={2020}, doi={10.9999/x}}", True),
        ],
        ids=["not-crossrefs", "server-error", "no-record", "another-papers"],
    )
    def test_an_entry_from_doi_org_is_named_unless_it_is_not_crossrefs(
        self, caplog, dates, status, body, named
    ):
        """Only CrossRef's word that it has no such paper shows that it has no issue there."""

        def answer(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/works":
                return httpx.Response(dates, json={"message": {"items": []}})
            if request.url.host == lit_search.CROSSREF_HOST:
                return httpx.Response(status, text=body)
            return httpx.Response(200, text="@misc{Data_2024, title={A dataset}, year={2024}}")

        client = httpx.Client(transport=httpx.MockTransport(answer))
        with patch.object(lit_search, "_rate_limit"), patch("time.sleep"):
            text = lit_search.cmd_bibtex(["10.5281/zenodo.1"], client)
        assert "@misc{Data_2024," in text and "FAILED" not in text
        assert text.startswith("% NOT CHECKED:") == named
        assert ("not checked: 10.5281/zenodo.1" in caplog.text) == named

    def test_many_papers_take_few_requests(self):
        dois = [f"10.1234/{n}" for n in range(lit_search._DATES_AT_ONCE + 5)]
        _, asked = self._bibtex([], dois=[*dois, "10.1234/a,b"])
        dates = [r for r in asked if r.url.path == "/works"]
        assert [r.url.params["filter"].count("doi:") for r in dates] == [40, 5]
        assert [r.url.params["rows"] for r in dates] == ["40", "5"]  # or most would be left out
        assert not any("a,b" in r.url.params["filter"] for r in dates)  # a comma ends a filter
        fields = {r.url.params["select"] for r in dates}
        assert fields == {"DOI,published-print,published-online"}

    @pytest.mark.parametrize("asked", ["10.1234/a,b", "https://doi.org/10.1234/a%2Cb"])
    def test_a_paper_that_cannot_be_asked_about_is_named(self, asked):
        entry = self.ENTRY.replace("10.1234/ABC", "10.1234/a,b")
        text, requests = self._bibtex([], dois=[asked], entry=entry)
        assert text.startswith("% NOT CHECKED:") and asked in text.split("\n")[0]
        assert not any(request.url.path == "/works" for request in requests)

    @pytest.mark.parametrize(
        ("field", "name"),
        [
            ("DOI={10.9999/another}", "10.9999/another"),
            ("DOI={https://doi.org/10.1234/%FF}", "https://doi.org/10.1234/%FF"),
            ("url={https://doi.org/10.9999/another}", "https://doi.org/10.9999/another"),
            ("DOI={10.9999/x}, url={https://doi.org/10.1234/abc}", "10.9999/x"),
        ],
        ids=["another", "unreadable", "only-a-link", "the-doi-counts"],
    )
    def test_an_entry_that_names_another_paper_is_not_taken(self, field, name):
        entry = self.ENTRY.replace("DOI={10.1234/ABC}", field)
        text, requests = self._bibtex([self._dates([2025, 4], [2024, 10])], entry=entry)
        assert text.startswith("% FAILED: 10.1234/abc") and "@article" not in text
        assert text.count(f"the record of another paper ({name})") == 2
        assert [request.url.host for request in requests][-1] == "doi.org"  # asked as well

    @pytest.mark.parametrize(
        ("asked", "written"),
        [
            ("10.1234/a_b", "10.1234/a\\_b"),
            ("10.1234/a_b", "https://doi.org/10.1234/A_B"),
            ("10.1234/a<b>c", "10.1234/a<b>c"),
        ],
    )
    def test_the_same_doi_written_otherwise_is_the_same_paper(self, asked, written):
        entry = self.ENTRY.replace("10.1234/ABC", written)
        text, _ = self._bibtex([{"DOI": asked}], dois=[asked], entry=entry)
        assert "@article{Smith_2024," in text and "%" not in text

    @pytest.mark.parametrize(
        "field",
        [
            "url={http://dx.doi.org/10.1234/ABC}",
            "url={https://publisher.example/10.9999/another}",
            "volume={1}",
            "DOI={10.1234/ABC}, url={https://doi.org/10.9999/another}",
        ],
        ids=["the-same-link", "a-publishers-link", "no-name", "the-doi-counts"],
    )
    def test_an_entry_that_names_no_other_paper_is_taken(self, field):
        entry = self.ENTRY.replace("DOI={10.1234/ABC}", field)
        text, _ = self._bibtex([self._dates([2024, 12], None)], entry=entry)
        assert "@article{Smith_2024," in text and "FAILED" not in text


class TestBibtex:
    """Tests for the bibtex subcommand."""

    @patch.object(lit_search, "_rate_limit")
    def test_single_doi_returns_entry(self, mock_rl):
        """Single DOI returns its BibTeX entry."""
        client = MagicMock()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.text = SAMPLE_BIBTEX
        client.get.return_value = mock_resp

        result = lit_search.cmd_bibtex(["10.1038/s41598-023-41032-5"], client)
        assert "Walters_2023" in result
        assert "Fabrication and errors" in result

    @patch.object(lit_search, "_rate_limit")
    def test_multiple_dois_concatenated(self, mock_rl):
        """Multiple DOIs return concatenated entries."""
        client = MagicMock()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.text = SAMPLE_BIBTEX
        client.get.return_value = mock_resp

        result = lit_search.cmd_bibtex(["10.1/a", "10.1/b", "10.1/c"], client)
        assert result.count("Walters_2023") == 3
        assert client.get.call_count == 3

    @patch.object(lit_search, "_rate_limit")
    def test_failed_doi_leaves_comment(self, mock_rl):
        """A 404 response leaves a comment marker, not blank."""
        client = MagicMock()
        mock_resp = MagicMock()
        mock_resp.status_code = 404
        client.get.return_value = mock_resp

        result = lit_search.cmd_bibtex(["10.9999/nonexistent"], client)
        assert "FAILED" in result
        assert "10.9999/nonexistent" in result

    @patch.object(lit_search, "_rate_limit")
    def test_mixed_success_and_failure(self, mock_rl):
        """One DOI succeeds, one fails — both represented in output."""
        client = MagicMock()
        good_resp = MagicMock()
        good_resp.status_code = 200
        good_resp.text = SAMPLE_BIBTEX
        bad_resp = MagicMock()
        bad_resp.status_code = 404
        # The failing DOI is asked for twice: CrossRef, then the DOI resolver.
        client.get.side_effect = [good_resp, bad_resp, bad_resp]

        result = lit_search.cmd_bibtex(["10.1/good", "10.1/bad"], client)
        assert "Walters_2023" in result
        assert "FAILED" in result

    @patch("time.sleep")
    @patch.object(lit_search, "_rate_limit")
    def test_network_error_leaves_comment(self, mock_rl, mock_sleep):
        """httpx network error leaves a comment marker.

        time.sleep MUST be patched: connection errors are retried with
        real backoff since fbe743c (~12 s unpatched)."""
        client = MagicMock()
        client.get.side_effect = httpx.ConnectError("refused")

        result = lit_search.cmd_bibtex(["10.9999/oops"], client)
        assert "FAILED" in result
        assert "10.9999/oops" in result


# ============================================================================
# Tests: Batch 9 — Cluster D pagination correctness (D-M4, D-M5, D-M6)
# ============================================================================


def _openalex_page(results, next_cursor):
    """Build an OpenAlex-shaped response page for pagination tests."""
    return {
        "results": results,
        "meta": {"next_cursor": next_cursor},
    }


def _openalex_work(idx: int, citations: int = 0) -> dict:
    """Synthesise a minimal OpenAlex work record for pagination tests."""
    return {
        "id": f"https://openalex.org/W{idx:06d}",
        "doi": f"https://doi.org/10.9999/page-{idx}",
        "display_name": f"Paper {idx}",
        "publication_year": 2024,
        "cited_by_count": citations,
        "authorships": [{"author": {"display_name": f"Author {idx}"}}],
    }


@pytest.mark.usefixtures("with_openalex_key")
class TestOpenAlexCursorPagination:
    """
    D-M6 pin: OpenAlex cursor pagination must use the API's documented
    `cursor=*` opaque-token mechanism, not page-number / offset paging,
    and must follow `meta.next_cursor` until exhausted or `limit` met.
    """

    @patch.object(lit_search, "_safe_get")
    def test_initial_request_uses_star_cursor(self, mock_get):
        """First request sets cursor=* — the OpenAlex initial token."""
        mock_get.return_value = _openalex_page(
            [_openalex_work(1)],
            next_cursor=None,
        )
        client = MagicMock()
        lit_search._openalex_paginate(
            client,
            "http://test/works",
            {"filter": "x"},
            limit=5,
        )
        # Inspect the params actually passed
        first_call_kwargs = mock_get.call_args_list[0].kwargs
        params = first_call_kwargs["params"]
        assert params["cursor"] == "*"
        # And we should NOT be using `page=` offset paging.
        assert "page" not in params

    @patch.object(lit_search, "_safe_get")
    def test_follows_next_cursor_to_completion(self, mock_get):
        """The helper follows meta.next_cursor across multiple pages."""
        mock_get.side_effect = [
            _openalex_page(
                [_openalex_work(i) for i in range(3)],
                next_cursor="cursor-page-2",
            ),
            _openalex_page(
                [_openalex_work(i) for i in range(3, 6)],
                next_cursor="cursor-page-3",
            ),
            _openalex_page(
                [_openalex_work(i) for i in range(6, 8)],
                next_cursor=None,
            ),
        ]
        client = MagicMock()
        results = lit_search._openalex_paginate(
            client,
            "http://test/works",
            {"filter": "x"},
            limit=100,
        )
        assert len(results) == 8
        # Subsequent requests pass the cursor returned by the previous
        # page — proving cursor-token threading.
        cursors_used = [call.kwargs["params"]["cursor"] for call in mock_get.call_args_list]
        assert cursors_used == ["*", "cursor-page-2", "cursor-page-3"]

    @patch.object(lit_search, "_safe_get")
    def test_limit_caps_total_results(self, mock_get):
        """The helper stops once `limit` results have been collected."""
        # Each page returns 50 records and a cursor; we ask for 75.
        mock_get.side_effect = [
            _openalex_page(
                [_openalex_work(i) for i in range(50)],
                next_cursor="page-2",
            ),
            _openalex_page(
                [_openalex_work(i) for i in range(50, 100)],
                next_cursor="page-3",
            ),
        ]
        client = MagicMock()
        results = lit_search._openalex_paginate(
            client,
            "http://test/works",
            {"filter": "x"},
            limit=75,
        )
        assert len(results) == 75

    @patch.object(lit_search, "_safe_get")
    def test_stops_on_repeated_cursor(self, mock_get):
        """A misbehaving API echoing the same cursor must not infinite-loop."""
        # API returns the same cursor over and over with one record each.
        mock_get.side_effect = [
            _openalex_page([_openalex_work(0)], next_cursor="stuck"),
            _openalex_page([_openalex_work(1)], next_cursor="stuck"),
            _openalex_page([_openalex_work(2)], next_cursor="stuck"),
        ]
        client = MagicMock()
        # The helper deduplicates seen cursors, so the second time it
        # encounters "stuck" it stops.
        results = lit_search._openalex_paginate(
            client,
            "http://test/works",
            {"filter": "x"},
            limit=100,
        )
        # First page (cursor=*) yields 1 record; second page
        # (cursor=stuck) yields another, then we refuse to chase
        # "stuck" again. So at most 2 records.
        assert len(results) <= 2

    @patch.object(lit_search, "_safe_get")
    def test_per_page_never_exceeds_api_max(self, mock_get):
        """`per_page` must never exceed OPENALEX_PER_PAGE_MAX (200)."""
        mock_get.return_value = _openalex_page(
            [_openalex_work(i) for i in range(200)],
            next_cursor=None,
        )
        client = MagicMock()
        lit_search._openalex_paginate(
            client,
            "http://test/works",
            {"filter": "x"},
            limit=10_000,
        )
        for call in mock_get.call_args_list:
            params = call.kwargs["params"]
            assert int(params["per_page"]) <= lit_search.OPENALEX_PER_PAGE_MAX

    @patch.object(lit_search, "_safe_get")
    def test_safe_get_failure_terminates(self, mock_get):
        """A `None` return from `_safe_get` stops the loop cleanly."""
        mock_get.return_value = None
        client = MagicMock()
        results = lit_search._openalex_paginate(
            client,
            "http://test/works",
            {"filter": "x"},
            limit=50,
        )
        assert results == []


@pytest.mark.usefixtures("with_openalex_key")
class TestCitationsLimitHonoured:
    """
    D-M6 pin: cmd_citations must return more than 50 results when the
    user asks for more and the API has them.
    """

    @patch.object(lit_search, "_safe_get")
    def test_citations_returns_more_than_50_when_requested(self, mock_get):
        """`--limit 100` returns ~100 results, not silently capped at 50."""
        # First call: S2 paper (no citations envelope to keep it simple)
        # Second call: OpenAlex DOI resolve
        # Subsequent calls: paginated `_safe_get` for the cursor walk
        s2_response = {**S2_PAPER, "citations": []}
        oa_resolve = {"id": "https://openalex.org/W123"}
        # Two pages of 50 OpenAlex citing papers → 100 records total.
        page_1 = _openalex_page(
            [_openalex_work(i, citations=100 - i) for i in range(50)],
            next_cursor="page-2",
        )
        page_2 = _openalex_page(
            [_openalex_work(i, citations=100 - i) for i in range(50, 100)],
            next_cursor=None,
        )
        mock_get.side_effect = [
            s2_response,
            oa_resolve,
            page_1,
            page_2,
        ]
        client = MagicMock()
        result = lit_search.cmd_citations(
            "10.1371/journal.pcbi.1009041",
            client,
            limit=100,
        )
        # Each OpenAlex paper has a unique DOI so no dedup collapse.
        assert len(result) == 100


@pytest.mark.usefixtures("with_openalex_key")
class TestOpenAlexCitedByLimitHonoured:
    """
    D-M6 pin: cmd_openalex_cited_by must paginate beyond the first 50.
    """

    @patch.object(lit_search, "_safe_get")
    def test_returns_more_than_50_when_requested(self, mock_get):
        """`--limit 75` returns 75 papers, not 50."""
        oa_resolve = {
            "id": "https://openalex.org/W123",
            "cited_by_count": 200,
        }
        page_1 = _openalex_page(
            [_openalex_work(i, citations=100 - i) for i in range(50)],
            next_cursor="page-2",
        )
        page_2 = _openalex_page(
            [_openalex_work(i, citations=100 - i) for i in range(50, 100)],
            next_cursor="page-3",
        )
        mock_get.side_effect = [oa_resolve, page_1, page_2]
        client = MagicMock()
        result = lit_search.cmd_openalex_cited_by(
            "10.1371/journal.pcbi.1009041",
            client,
            limit=75,
        )
        assert len(result) == 75


class TestReferencesLimitHonoured:
    """
    D-M5 pin: cmd_references' OpenAlex contribution must respect the
    user's `--limit`, not silently truncate at DEFAULT_CITATION_LIMIT (50).
    """

    @patch.object(lit_search, "_safe_get")
    def test_openalex_contribution_uses_limit_not_default(self, mock_get):
        """When --limit=100, OpenAlex resolves up to 100 referenced_works."""
        # 1) CrossRef returns no useful refs
        # 2) S2 returns no refs
        # 3) OpenAlex DOI resolve returns 100 referenced_works
        # 4) The paginated batch resolves them all
        crossref_empty = {"message": {}}
        s2_empty = {"references": []}
        oa_resolve = {
            "referenced_works": [f"https://openalex.org/W{i:06d}" for i in range(100)],
        }
        page_1 = _openalex_page(
            [_openalex_work(i) for i in range(100)],
            next_cursor=None,
        )
        mock_get.side_effect = [
            crossref_empty,
            s2_empty,
            oa_resolve,
            page_1,
        ]
        client = MagicMock()
        result = lit_search.cmd_references(
            "10.1371/journal.pcbi.1009041",
            client,
            limit=100,
        )
        # Each OpenAlex work has a unique DOI; no dedup loss.
        assert len(result) == 100

    @patch.object(lit_search, "_safe_get")
    def test_openalex_truncates_to_limit_not_default(self, mock_get):
        """
        Inverse of the bug: when `referenced_works` has 200 entries and
        the user asks for `--limit 30`, OpenAlex should request only 30,
        not the old hard-coded 50.
        """
        crossref_empty = {"message": {}}
        s2_empty = {"references": []}
        oa_resolve = {
            "referenced_works": [f"https://openalex.org/W{i:06d}" for i in range(200)],
        }
        page_1 = _openalex_page(
            [_openalex_work(i) for i in range(30)],
            next_cursor=None,
        )
        mock_get.side_effect = [
            crossref_empty,
            s2_empty,
            oa_resolve,
            page_1,
        ]
        client = MagicMock()
        result = lit_search.cmd_references(
            "10.1371/journal.pcbi.1009041",
            client,
            limit=30,
        )
        assert len(result) <= 30
        # Final result is capped at limit — pin the cap.
        # And we should not have asked OpenAlex to resolve more than 30
        # IDs; inspect the filter parameter on the paginated call.
        # Calls: CrossRef(0), S2(1), OpenAlex resolve(2), paginate page(3).
        paginate_call_params = mock_get.call_args_list[3].kwargs["params"]
        id_filter = paginate_call_params["filter"]
        # The filter is "openalex:id1|id2|..." — count the ids.
        ids_passed = id_filter.split(":", 1)[1].split("|")
        assert len(ids_passed) <= 30


class TestDedupeMergesAcrossPageBoundaries:
    """
    D-M4 pin: when the same record appears across two paginated pages
    (e.g., concurrent edits or sort-tie reorderings), `_deduplicate`
    must merge complementary fields, not emit two records.
    """

    def test_complementary_fields_are_merged_not_dropped(self):
        """
        CrossRef record on page 1 has DOI+year+title but no abstract;
        OpenAlex record on page 2 has DOI+abstract+citation_count but
        no year. The merged record retains both year and abstract.
        """
        page_one_record = {
            "doi": "10.1234/dup",
            "title": "Paper",
            "year": 2021,
            "authors": ["Smith"],
            "abstract": None,
            "citation_count": None,
            "source": "crossref",
        }
        page_two_record = {
            "doi": "10.1234/dup",
            "title": "Paper",
            "year": None,
            "authors": [],
            "abstract": "Long-form abstract text.",
            "citation_count": 42,
            "source": "openalex",
        }
        merged = lit_search._deduplicate([page_one_record, page_two_record])
        assert len(merged) == 1
        record = merged[0]
        assert record["year"] == 2021
        assert record["abstract"] == "Long-form abstract text."
        assert record["citation_count"] == 42

    def test_record_emitted_once_not_twice(self):
        """Two API responses for the same DOI collapse to one record."""
        page_one = [
            {"doi": "10.1234/a", "title": "A", "source": "crossref"},
            {"doi": "10.1234/b", "title": "B", "source": "crossref"},
        ]
        page_two = [
            # 'a' reappears on page 2 (e.g., concurrent edit shifts pos)
            {"doi": "10.1234/a", "title": "A", "source": "openalex"},
            {"doi": "10.1234/c", "title": "C", "source": "openalex"},
        ]
        result = lit_search._deduplicate(page_one + page_two)
        dois = sorted([p["doi"] for p in result])
        assert dois == ["10.1234/a", "10.1234/b", "10.1234/c"]
        # And the merged 'a' record carries both contributing sources.
        a_record = next(p for p in result if p["doi"] == "10.1234/a")
        sources = a_record.get("sources") or []
        assert "crossref" in sources
        assert "openalex" in sources

    def test_merge_preserves_when_one_record_has_extra_field(self):
        """
        Field present on only one record survives the merge — this is
        the heart of D-M4: complementary fields no longer dropped.
        """
        record_a = {
            "doi": "10.1234/x",
            "title": "X",
            "s2_id": "S2-XYZ",
            "abstract": None,
            "source": "s2",
        }
        record_b = {
            "doi": "10.1234/x",
            "title": "X",
            "abstract": "Abstract from CrossRef",
            "source": "crossref",
        }
        merged = lit_search._deduplicate([record_a, record_b])
        assert len(merged) == 1
        assert merged[0]["s2_id"] == "S2-XYZ"
        assert merged[0]["abstract"] == "Abstract from CrossRef"


# ============================================================================
# 0.4.1: results that one source alone found, and records with no DOI
#
# `cmd_search` and `cmd_references` appended one source's records after
# another's, deduplicated, and cut at the limit. A full page from CrossRef
# therefore pushed out every record that only OpenAlex had found, without a
# word (seen in real runs on 8 and 19 December 2026). Every DOI, title, and
# identifier below is invented.
# ============================================================================


def _crossref_item(name: str) -> dict:
    """A CrossRef search item whose DOI and title are built from `name`."""
    return {"DOI": f"10.1234/{name}", "title": [name], "author": []}


def _openalex_item(name: str, with_doi: bool = True) -> dict:
    """An OpenAlex work whose DOI, if it has one, and title are built from `name`."""
    return {
        "id": f"https://openalex.org/{name}",
        "doi": f"https://doi.org/10.1234/{name}" if with_doi else None,
        "display_name": name,
        "authorships": [],
    }


def _titles(papers: list[dict]) -> list[str]:
    """The titles of `papers`, in order."""
    return [paper["title"] for paper in papers]


class TestSearchKeepsEverySource:
    """Each source keeps its share of the places when the list is cut."""

    @staticmethod
    def _search(crossref: list[str], openalex: list[dict], limit: int) -> list[dict]:
        """Run `cmd_search` on the given CrossRef names and OpenAlex works."""
        with patch.object(lit_search, "_safe_get") as mock_get:
            mock_get.side_effect = [
                {"message": {"items": [_crossref_item(name) for name in crossref]}},
                {"results": openalex},
            ]
            return lit_search.cmd_search("a query", MagicMock(), limit=limit)

    def test_a_full_crossref_page_does_not_push_out_openalex(self):
        """The fault itself: ten from each source, none shared, a limit of ten."""
        result = self._search(
            [f"c{i}" for i in range(10)], [_openalex_item(f"o{i}") for i in range(10)], 10
        )
        assert _titles(result) == ["c0", "o0", "c1", "o1", "c2", "o2", "c3", "o3", "c4", "o4"]

    def test_a_paper_both_sources_found_comes_first(self):
        """Agreement counts: a shared paper outranks one that a single source put first."""
        result = self._search(
            ["c0", "c1", "shared"], [_openalex_item("o0"), _openalex_item("shared")], 2
        )
        assert _titles(result) == ["shared", "c0"]
        assert sorted(result[0]["sources"]) == ["crossref", "openalex"]

    def test_a_record_without_a_doi_keeps_its_rank(self):
        """A first-ranked work with no DOI isn't moved behind every record that has one."""
        result = self._search(
            ["c0", "c1", "c2"], [_openalex_item("no-doi", with_doi=False), _openalex_item("o1")], 3
        )
        assert _titles(result) == ["c0", "no-doi", "c1"]

    def test_one_source_failing_leaves_the_other_whole(self):
        """With OpenAlex down, CrossRef's order and number are unchanged."""
        with patch.object(lit_search, "_safe_get") as mock_get:
            mock_get.side_effect = [
                {"message": {"items": [_crossref_item(f"c{i}") for i in range(5)]}},
                None,
            ]
            result = lit_search.cmd_search("a query", MagicMock(), limit=5)
        assert _titles(result) == ["c0", "c1", "c2", "c3", "c4"]

    def test_a_repeat_within_one_source_is_not_agreement(self):
        """The same DOI twice in one source's list counts once, at its better rank."""
        result = self._search(["c0", "twice", "twice", "c3"], [_openalex_item("o0")], 4)
        assert _titles(result) == ["c0", "o0", "twice", "c3"]

    def test_the_log_says_how_many_were_cut(self, caplog):
        """A list cut short says so, with the number found, so a gap is never silent."""
        with caplog.at_level("INFO"):
            self._search(["c0", "c1"], [_openalex_item("o0"), _openalex_item("o1")], 3)
        assert "kept 3 of 4" in caplog.text

    def test_the_log_is_quiet_when_nothing_was_cut(self, caplog):
        """No such line when every record found is returned."""
        with caplog.at_level("INFO"):
            self._search(["c0"], [_openalex_item("o0")], 10)
        assert "kept" not in caplog.text

    def test_two_sources_without_dois_stay_apart(self):
        """Works with no DOI are never taken for one another, whichever rank they hold."""
        nameless = [_openalex_item("x", with_doi=False), _openalex_item("y", with_doi=False)]
        assert sorted(_titles(self._search(["c0"], nameless, 5))) == ["c0", "x", "y"]

    def test_crossrefs_fields_win_on_a_shared_paper(self):
        """The earlier source's title stands, even where the later one ranked it higher."""
        openalex = {**_openalex_item("shared"), "display_name": "OpenAlex's title"}
        result = self._search(["c0", "shared"], [openalex], 5)
        assert _titles(result) == ["shared", "c0"]


class TestLargeLimitsReachOpenAlex:
    """A limit over 200 takes several pages, in a form OpenAlex accepts."""

    @staticmethod
    def _run(limit: int, available: int) -> tuple[list[dict], list[dict]]:
        """
        Page through `available` works, as OpenAlex would hand them out.

        Returns:
            The parameters of each request, and the works returned.
        """
        requests: list[dict] = []

        def answer(client, url, source, params=None):
            requests.append(params)
            size = int(params["per_page"])
            if "page" in params:
                start = (int(params["page"]) - 1) * size
            else:
                start = 0 if params["cursor"] == "*" else int(params["cursor"])
            end = min(start + size, available)
            works = [_openalex_item(f"o{i}") for i in range(start, end)]
            return {"results": works, "meta": {"next_cursor": str(end)}}

        with patch.object(lit_search, "_safe_get", side_effect=answer):
            works = lit_search._openalex_paginate(MagicMock(), "http://test/works", {}, limit)
        return requests, works

    def test_without_a_key_pages_are_numbered_and_all_one_size(self):
        """OpenAlex answers HTTP 401 to a cursor past the first page without a key."""
        requests, works = self._run(limit=250, available=1000)
        assert [(r["page"], r["per_page"]) for r in requests] == [("1", "200"), ("2", "200")]
        assert not any("cursor" in r for r in requests)
        assert [w["display_name"] for w in works] == [f"o{i}" for i in range(250)]

    @pytest.mark.usefixtures("with_openalex_key")
    def test_with_a_key_the_cursor_is_followed(self):
        requests, works = self._run(limit=250, available=1000)
        assert [(r["cursor"], r["per_page"]) for r in requests] == [("*", "200"), ("200", "50")]
        assert [w["display_name"] for w in works] == [f"o{i}" for i in range(250)]

    def test_a_short_page_is_the_last(self):
        requests, works = self._run(limit=500, available=230)
        assert len(requests) == 2
        assert len(works) == 230

    def test_numbered_pages_stop_at_10_000_and_say_so(self, caplog):
        with caplog.at_level("WARNING"):
            requests, works = self._run(limit=10_100, available=20_000)
        assert (len(requests), len(works)) == (50, 10_000)
        assert "OPENALEX_API_KEY" in caplog.text

    def test_a_result_repeated_on_the_next_page_counts_once(self, caplog):
        """Results that tie can move between two requests, DOI or no DOI."""
        first = [_openalex_item(f"o{i}", with_doi=False) for i in range(200)]
        second = [first[199], *(_openalex_item(f"p{i}", with_doi=False) for i in range(199))]
        pages = [{"results": first}, {"results": second}]
        with patch.object(lit_search, "_safe_get", side_effect=pages), caplog.at_level("WARNING"):
            works = lit_search._openalex_paginate(MagicMock(), "http://test/works", {}, 300)
        assert len(works) == len({work["id"] for work in works}) == 300
        assert "1 result" in caplog.text

    def test_a_page_that_adds_nothing_ends_the_search(self, caplog):
        """The same page over and over must not fill the count, or run for ever."""
        page = {"results": [_openalex_item(f"o{i}") for i in range(200)]}
        with (
            patch.object(lit_search, "_safe_get", return_value=page) as get,
            caplog.at_level("WARNING"),
        ):
            works = lit_search._openalex_paginate(MagicMock(), "http://test/works", {}, 5000)
        assert (len(works), get.call_count) == (200, 2)
        assert "may be incomplete" in caplog.text

    @pytest.mark.usefixtures("with_openalex_key")
    def test_a_result_repeated_under_the_cursor_counts_once(self, caplog):
        """The same holds with a key: `openalex-cited-by` returns this list as it is."""
        first = [_openalex_item(f"o{i}", with_doi=False) for i in range(200)]
        second = [first[199], *(_openalex_item(f"p{i}", with_doi=False) for i in range(99))]
        pages = [
            {"results": first, "meta": {"next_cursor": "a"}},
            {"results": second, "meta": {"next_cursor": "b"}},
            {"results": second, "meta": {"next_cursor": "c"}},
        ]
        with patch.object(lit_search, "_safe_get", side_effect=pages), caplog.at_level("WARNING"):
            works = lit_search._openalex_paginate(MagicMock(), "http://test/works", {}, 300)
        assert len(works) == len({work["id"] for work in works}) == 299
        assert "may be incomplete" in caplog.text

    def test_a_failed_page_keeps_the_pages_before_it(self):
        """The first page's results survive the second one failing."""
        first = {"results": [_openalex_item(f"o{i}") for i in range(200)], "meta": {}}
        with patch.object(lit_search, "_safe_get", side_effect=[first, None]):
            works = lit_search._openalex_paginate(MagicMock(), "http://test/works", {}, 300)
        assert len(works) == 200


class TestDeduplicateKeepsOrder:
    """`_deduplicate` keeps records where they first appeared."""

    def test_records_without_a_doi_are_not_moved_to_the_end(self):
        papers = [
            {"doi": None, "title": "first", "source": "crossref"},
            {"doi": "10.1234/a", "title": "second", "source": "crossref"},
            {"doi": "", "title": "third", "source": "crossref"},
            {"doi": "10.1234/A", "title": "second again", "source": "openalex"},
            {"doi": "10.1234/b", "title": "fourth", "source": "openalex"},
        ]
        assert _titles(lit_search._deduplicate(papers)) == ["first", "second", "third", "fourth"]


class TestLimitMustBePositive:
    """A limit below one is refused before anything is asked of anyone.

    `--limit -1` used to slice "all but the last", so a long reference list
    was fetched almost whole.
    """

    @pytest.mark.parametrize("command", ["references", "citations", "search", "openalex-cited-by"])
    @pytest.mark.parametrize("limit", ["0", "-1"])
    def test_refused_without_a_request(self, command, limit, monkeypatch, capsys):
        monkeypatch.setattr(sys, "argv", ["lit-search", command, "10.1234/x", "--limit", limit])
        with patch.object(lit_search, "_request_with_retry") as request:
            with pytest.raises(SystemExit) as stopped:
                lit_search.main()
        assert stopped.value.code == 2
        assert "at least 1" in capsys.readouterr().err
        request.assert_not_called()


class TestReferencesKeepsEverySource:
    """A long reference list is cut fairly, and OpenAlex is asked in batches it accepts."""

    def test_openalex_references_keep_the_order_they_were_asked_in(self):
        """OpenAlex answers a batch in an order of its own, which says nothing."""

        def answer(client, url, source, params=None):
            if source == "crossref":
                return {"message": {}}
            if source == "s2":
                return None
            if "/works/doi:" in url:
                return {"referenced_works": [f"https://openalex.org/W{i}" for i in range(4)]}
            return {"results": [_openalex_item(f"W{i}") for i in (2, 0, 3, 1)], "meta": {}}

        with patch.object(lit_search, "_safe_get", side_effect=answer):
            result = lit_search.cmd_references("10.1234/x", MagicMock(), limit=4)
        assert _titles(result) == ["W0", "W1", "W2", "W3"]

    def test_a_shared_reference_takes_one_turn_and_keeps_every_field(self):
        """It is taken where it first comes up, with what each source knew about it."""
        crossref = [{"DOI": f"10.1234/{n}", "article-title": n} for n in ("c0", "shared")]
        with patch.object(lit_search, "_safe_get") as mock_get:
            mock_get.side_effect = [
                {"message": {"reference": crossref}},
                None,
                {"referenced_works": ["https://openalex.org/shared", "https://openalex.org/o1"]},
                {"results": [_openalex_item("shared"), _openalex_item("o1")]},
            ]
            result = lit_search.cmd_references("10.1234/x", MagicMock(), limit=10)
        assert _titles(result) == ["c0", "shared", "o1"]
        assert result[1]["openalex_id"] == "https://openalex.org/shared"
        assert sorted(result[1]["sources"]) == ["crossref", "openalex"]

    def test_a_long_crossref_list_does_not_push_out_the_others(self):
        """Every source is represented when the list is cut at the limit."""
        crossref = [{"DOI": f"10.1234/c{i}", "article-title": f"c{i}"} for i in range(6)]
        s2 = [
            {"paperId": f"s{i}", "title": f"s{i}", "externalIds": {"DOI": f"10.1234/s{i}"}}
            for i in range(6)
        ]
        with patch.object(lit_search, "_safe_get") as mock_get:
            mock_get.side_effect = [
                {"message": {"reference": crossref}},
                {"references": s2},
                {"referenced_works": [f"https://openalex.org/W{i}" for i in range(6)]},
                {"results": [_openalex_item(f"o{i}") for i in range(6)]},
            ]
            result = lit_search.cmd_references("10.1234/x", MagicMock(), limit=6)
        assert _titles(result) == ["c0", "s0", "o0", "c1", "s1", "o1"]

    @staticmethod
    def _ask(
        count: int, limit: int, refuse: str | None = None
    ) -> tuple[list[list[str]], list[dict]]:
        """
        Run `cmd_references` on a paper with `count` OpenAlex references.

        Args:
            count: how many `referenced_works` the paper has.
            limit: the limit asked for.
            refuse: an OpenAlex ID; the batch that holds it fails.

        Returns:
            The OpenAlex IDs asked for, one list per request, and the records
            returned.
        """
        batches: list[list[str]] = []

        def answer(client, url, source, params=None):
            if source == "crossref":
                return {"message": {}}
            if source == "s2":
                return None
            if "/works/doi:" in url:
                return {"referenced_works": [f"https://openalex.org/W{i}" for i in range(count)]}
            ids = [name.rsplit("/", 1)[-1] for name in params["filter"].split("|")]
            batches.append(ids)
            if refuse in ids:
                return None
            return {"results": [_openalex_item(name) for name in ids], "meta": {}}

        with patch.object(lit_search, "_safe_get", side_effect=answer):
            return batches, lit_search.cmd_references("10.1234/x", MagicMock(), limit=limit)

    def test_openalex_is_never_sent_more_than_100_ids(self):
        """OpenAlex answers HTTP 400 to 101 values or more; 120 used to resolve none."""
        batches, result = self._ask(count=176, limit=120)
        assert [len(batch) for batch in batches] == [100, 20]
        assert batches[0][0] == "W0" and batches[1][0] == "W100"
        assert len(result) == 120

    def test_the_log_gives_the_papers_own_total(self, caplog):
        """The references OpenAlex lists beyond the limit are counted, not hidden."""
        with caplog.at_level("INFO"):
            self._ask(count=176, limit=120)
        assert "resolved 120/120 references, of 176 listed" in caplog.text

    def test_one_batch_failing_keeps_the_others(self):
        """The references in the batches that answered are still returned."""
        _, result = self._ask(count=176, limit=176, refuse="W3")
        assert _titles(result) == [f"W{i}" for i in range(100, 176)]


# ============================================================================
# ET4 / ET17 / E3 / E18 / E19 — the transport layer and the missing shapes
#
# Every test above patches `_safe_get` or `client.get`, so the transport
# itself was unpinned: deleting per-host pacing (:262), ignoring
# `Retry-After` entirely (:395), and flattening or uncapping the backoff
# (:322, :324) all survived the suite (lens B, tranche 5, findings 4 and
# 17). And the Semantic Scholar credential was set on the shared client, so
# it went to CrossRef, DataCite, and OpenAlex on every call (lens A, 3).
#
# All keys, hostnames, and payloads below are invented.
# ============================================================================


class FakeResponse:
    """A minimal stand-in for ``httpx.Response``."""

    def __init__(self, status_code=200, payload=None, headers=None, text=""):
        """Store the status, JSON payload, headers, and body text."""
        self.status_code = status_code
        self._payload = payload if payload is not None else {}
        self.headers = headers or {}
        self.text = text

    def json(self):
        """Return the stored payload."""
        return self._payload


class RecordingClient:
    """An ``httpx.Client`` stand-in recording every ``get`` call."""

    def __init__(self, responses=None):
        """Queue ``responses`` (or always answer 200 with an empty body)."""
        self.calls = []
        self._responses = list(responses or [])

    def get(self, url, params=None, headers=None):
        """Record the call and return the next queued response."""
        self.calls.append({"url": url, "params": params, "headers": headers})
        if self._responses:
            return self._responses.pop(0)
        return FakeResponse()


@pytest.fixture
def no_real_sleep(monkeypatch):
    """Record every sleep instead of performing it."""
    slept: list[float] = []
    monkeypatch.setattr(lit_search.time, "sleep", slept.append)
    return slept


@pytest.fixture
def reset_pacing(monkeypatch):
    """Give each test a clean per-host pacing state."""
    monkeypatch.setattr(lit_search, "_last_request", {})


class TestPerHostPacing:
    """ET4 — the pacing floor, which deleting made the suite 17x faster."""

    def test_two_calls_to_one_host_are_spaced(self, monkeypatch, no_real_sleep, reset_pacing):
        """The second call sleeps at least the host's floor."""
        # A frozen clock well past zero: the first call to a host sees no
        # prior timestamp and must not sleep; the second sees the first.
        monkeypatch.setattr(lit_search.time, "monotonic", lambda: 1000.0)
        client = RecordingClient()
        url = f"https://{lit_search.CROSSREF_HOST}/works/10.1/a"

        lit_search._safe_get(client, url, "crossref")
        lit_search._safe_get(client, url, "crossref")

        floor = lit_search.HOST_MIN_INTERVAL[lit_search.CROSSREF_HOST]
        assert no_real_sleep, "no pacing sleep between two calls to one host"
        assert max(no_real_sleep) >= floor

    def test_different_hosts_are_not_paced_against_each_other(
        self, monkeypatch, no_real_sleep, reset_pacing
    ):
        """A CrossRef call must not wait on an OpenAlex one."""
        monkeypatch.setattr(lit_search.time, "monotonic", lambda: 1000.0)
        client = RecordingClient()

        lit_search._safe_get(client, f"https://{lit_search.CROSSREF_HOST}/works/1", "crossref")
        lit_search._safe_get(client, f"https://{lit_search.OPENALEX_HOST}/works/1", "openalex")

        assert no_real_sleep == [], no_real_sleep


class TestPacingBetweenProcesses:
    """
    Semantic Scholar's limit is on the key, and an agent runs this script once a paper.

    Each run used to start its own clock, so the floor held within a run and
    not between two.
    """

    HOST = lit_search.S2_HOST

    def _last(self, tmp_path: Path) -> Path:
        """Return the file that holds the time of the last request."""
        return tmp_path / "state" / "lit-search" / f"{self.HOST}.last"

    def test_a_new_process_waits_for_the_last_ones_request(
        self, tmp_path, monkeypatch, no_real_sleep, reset_pacing
    ):
        """A fresh start knows of a request that another process sent 0.4 seconds ago."""
        monkeypatch.setattr(lit_search.time, "time", lambda: 5000.0)
        self._last(tmp_path).parent.mkdir(parents=True)
        self._last(tmp_path).write_text("4999.600")
        lit_search._pace_host(self.HOST)
        assert no_real_sleep == [pytest.approx(lit_search.HOST_MIN_INTERVAL[self.HOST] - 0.4)]
        assert float(self._last(tmp_path).read_text()) == 5000.0

    def test_a_time_a_moment_ahead_is_still_a_recent_request(
        self, tmp_path, monkeypatch, no_real_sleep, reset_pacing
    ):
        """
        It once passed for a clock that was set back, and nobody waited.

        The time was kept rounded, so it could lie up to half a millisecond
        ahead of the next process in the queue.
        """
        monkeypatch.setattr(lit_search.time, "time", lambda: 5000.0)
        self._last(tmp_path).parent.mkdir(parents=True)
        self._last(tmp_path).write_text("5000.0004")
        lit_search._pace_host(self.HOST)
        assert no_real_sleep == [pytest.approx(lit_search.HOST_MIN_INTERVAL[self.HOST])]

    def test_the_time_is_kept_in_full(self, tmp_path, monkeypatch, no_real_sleep, reset_pacing):
        monkeypatch.setattr(lit_search.time, "time", lambda: 5000.123456)
        lit_search._pace_host(self.HOST)
        assert float(self._last(tmp_path).read_text()) == 5000.123456

    @pytest.mark.parametrize("last", ["", "4000.0", "9999.0", "not a time"])
    def test_no_wait_without_a_recent_request(
        self, last, tmp_path, monkeypatch, no_real_sleep, reset_pacing
    ):
        """Including a time in the future, which only means that the clock was set back."""
        monkeypatch.setattr(lit_search.time, "time", lambda: 5000.0)
        self._last(tmp_path).parent.mkdir(parents=True)
        self._last(tmp_path).write_text(last)
        lit_search._pace_host(self.HOST)
        assert no_real_sleep == []

    def test_an_unusable_folder_leaves_this_process_paced(
        self, tmp_path, monkeypatch, no_real_sleep, reset_pacing
    ):
        (tmp_path / "state").write_text("a file where the folder should be")
        monkeypatch.setattr(lit_search.time, "monotonic", lambda: 1000.0)
        lit_search._pace_host(self.HOST)
        lit_search._pace_host(self.HOST)
        assert no_real_sleep == [pytest.approx(lit_search.HOST_MIN_INTERVAL[self.HOST])]

    def test_other_hosts_keep_to_themselves(self, tmp_path, no_real_sleep, reset_pacing):
        """CrossRef's and OpenAlex's floors are for politeness, and need no file."""
        lit_search._pace_host(lit_search.CROSSREF_HOST)
        assert not (tmp_path / "state").exists()

    def test_processes_that_start_together_go_one_at_a_time(self, tmp_path):
        """
        Four real processes, a floor of 0.2 seconds, and no two turns closer than that.

        Each prints the last time that it read under the lock, which is the one it kept. A time
        taken after that would also measure how busy the machine is.
        """
        script = (
            "import sys, time; sys.path.insert(0, sys.argv[1]); import lit_search\n"
            "clock, seen = time.time, []\n"
            "time.time = lambda: seen.append(clock()) or seen[-1]\n"
            "for _ in range(2):\n"
            "    assert lit_search._wait_for_turn('a-host', 0.2); print(seen[-1], flush=True)"
        )
        folder = str(Path(lit_search.__file__).parent)
        running = [
            subprocess.Popen(
                [sys.executable, "-c", script, folder], stdout=subprocess.PIPE, text=True
            )
            for _ in range(4)
        ]
        times = sorted(float(t) for p in running for t in p.communicate(timeout=30)[0].split())
        assert len(times) == 8
        assert min(b - a for a, b in itertools.pairwise(times)) > 0.19


class TestRetryAfterAndBackoff:
    """ET4 / ET17 — the 429 contract and the shape of the backoff."""

    def test_retry_after_is_honoured_on_429(self, monkeypatch, no_real_sleep, reset_pacing):
        """A generous Retry-After wins over the exponential floor."""
        monkeypatch.setattr(lit_search.time, "monotonic", lambda: 1000.0)
        monkeypatch.setattr(lit_search, "MAX_BACKOFF", 120.0)
        monkeypatch.setattr(lit_search, "_backoff_delay", lambda attempt: 1.0)
        client = RecordingClient(
            [
                FakeResponse(429, headers={"Retry-After": "42"}),
                FakeResponse(200, {"ok": True}),
            ]
        )

        result = lit_search._safe_get(
            client, f"https://{lit_search.S2_HOST}/graph/v1/paper/x", "s2"
        )

        assert result == {"ok": True}
        assert 42.0 in no_real_sleep, no_real_sleep

    def test_backoff_grows_and_is_capped(self, monkeypatch):
        """ET17 — the delay is exponential, and never exceeds the cap."""
        monkeypatch.setattr(lit_search.random, "uniform", lambda a, b: 0.0)
        monkeypatch.setattr(lit_search, "BASE_BACKOFF", 2.0)
        monkeypatch.setattr(lit_search, "MAX_BACKOFF", 10.0)

        delays = [lit_search._backoff_delay(n) for n in range(5)]

        assert delays[0] == 2.0
        assert delays[1] == 4.0
        assert delays[2] == 8.0
        assert delays[1] > delays[0], "the backoff is flat, not exponential"
        assert all(d <= 10.0 for d in delays), delays
        assert delays[-1] == 10.0, "the cap is not applied"


class TestSemanticScholarRefusals:
    """
    With a key, a refusal by Semantic Scholar gets six attempts, and waits that stay short.

    Measured on 24 December 2026: it refused 17 of 32 requests that kept within the key's limit.
    """

    URL = f"https://{lit_search.S2_HOST}/graph/v1/paper/x"

    @pytest.fixture(autouse=True)
    def _settings(self, monkeypatch, reset_pacing):
        monkeypatch.setattr(lit_search, "S2_API_KEY", "synthetic-s2-key-not-a-secret")
        monkeypatch.setattr(lit_search, "MAX_RETRIES", 4)
        monkeypatch.setattr(lit_search, "S2_MAX_RETRIES", 6)
        monkeypatch.setattr(lit_search.random, "uniform", lambda a, b: 0.0)
        monkeypatch.setattr(lit_search, "_pace_host", lambda host: None)

    @staticmethod
    def _get(statuses: list[int], url: str = URL, source: str = "s2", **more: dict):
        """Look *url* up with these answers. Return the result and the number of requests."""
        answers = [
            FakeResponse(200, {"ok": True}) if status == 200 else FakeResponse(status, **more)
            for status in statuses
        ]
        client = RecordingClient(answers)
        return lit_search._safe_get(client, url, source), len(client.calls)

    def test_five_refusals_are_borne(self, no_real_sleep):
        assert self._get([429] * 5 + [200]) == ({"ok": True}, 6)
        assert no_real_sleep == [2.0, 4.0, 8.0, 8.0, 8.0]

    def test_the_sixth_ends_it_and_the_log_counts_them(self, no_real_sleep, caplog):
        assert self._get([429] * 7) == (None, 6)
        assert "s2: HTTP 429; giving up after 6 attempts." in caplog.text
        assert "retry 5/5" in caplog.text

    def test_without_a_key_there_are_four(self, no_real_sleep, monkeypatch, caplog):
        monkeypatch.setattr(lit_search, "S2_API_KEY", "")
        assert self._get([429] * 7) == (None, 4)
        assert "giving up after 4 attempts" in caplog.text

    def test_other_services_get_four_and_longer_waits(self, no_real_sleep, monkeypatch):
        url = f"https://{lit_search.CROSSREF_HOST}/works/x"
        assert self._get([429] * 7, url, "crossref") == (None, 4)
        monkeypatch.setattr(lit_search, "MAX_RETRIES", 6)
        no_real_sleep.clear()
        assert self._get([429] * 7, url, "crossref") == (None, 6)
        assert no_real_sleep == [2.0, 4.0, 8.0, 16.0, 32.0]

    def test_fewer_for_semantic_scholar_does_not_mean_fewer_for_others(
        self, no_real_sleep, monkeypatch
    ):
        monkeypatch.setattr(lit_search, "S2_MAX_RETRIES", 1)
        assert self._get([429] * 7) == (None, 1)
        url = f"https://{lit_search.CROSSREF_HOST}/works/x"
        assert self._get([429] * 7, url, "crossref") == (None, 4)

    def test_a_server_error_gets_four_even_after_refusals(self, no_real_sleep):
        assert self._get([503] * 7) == (None, 4)
        assert self._get([429, 429, 429, 429, 503, 200]) == (None, 5)

    def test_the_log_counts_the_requests_that_were_made(self, no_real_sleep, monkeypatch, caplog):
        """Not the number allowed: a refusal can come when other errors have used it up."""
        monkeypatch.setattr(lit_search, "S2_MAX_RETRIES", 1)
        assert self._get([503, 429, 200]) == (None, 2)
        assert "s2: HTTP 429; giving up after 2 attempts." in caplog.text

    @pytest.mark.parametrize("asked_for", ["59", "60"])
    def test_a_wait_within_the_limit_is_waited(self, no_real_sleep, asked_for):
        result = self._get([429, 200], headers={"Retry-After": asked_for})
        assert result == ({"ok": True}, 2) and no_real_sleep == [float(asked_for)]

    @pytest.mark.parametrize("asked_for", ["61", "58281", "Thu, 24 Dec 2099 12:00:00 GMT"])
    @pytest.mark.parametrize("source", ["s2", "crossref"])
    def test_a_longer_wait_than_allowed_ends_it(self, no_real_sleep, caplog, source, asked_for):
        """Asking again after a minute would be earlier than the service allows."""
        hosts = {"s2": lit_search.S2_HOST, "crossref": lit_search.CROSSREF_HOST}
        url = f"https://{hosts[source]}/x"
        result = self._get([429, 200], url, source, headers={"Retry-After": asked_for})
        assert result == (None, 1) and no_real_sleep == []
        assert "longer than the 60s allowed; giving up after 1 attempts" in caplog.text

    def test_a_date_that_is_near_is_waited_for(self, no_real_sleep, monkeypatch):
        monkeypatch.setattr(lit_search.time, "time", lambda: 1_798_113_600.0)
        soon = email.utils.formatdate(1_798_113_600 + 45, usegmt=True)
        result = self._get([429, 200], headers={"Retry-After": soon})
        assert result == ({"ok": True}, 2) and no_real_sleep == [45.0]

    def test_a_longer_wait_that_the_server_asks_for_is_kept(self, no_real_sleep):
        result, asked = self._get([429, 200], headers={"Retry-After": "42"})
        assert (result, asked) == ({"ok": True}, 2) and no_real_sleep == [42.0]

    @pytest.mark.parametrize(
        ("settings", "expected"),
        [
            ({}, (4, 6)),
            ({"LIT_SEARCH_MAX_RETRIES": "2"}, (2, 2)),
            ({"LIT_SEARCH_S2_MAX_RETRIES": "9"}, (4, 9)),
            ({"LIT_SEARCH_MAX_RETRIES": "3", "LIT_SEARCH_S2_MAX_RETRIES": "1"}, (3, 1)),
        ],
        ids=["neither", "all", "s2", "both"],
    )
    def test_the_numbers_come_from_the_environment(self, settings, expected):
        """Someone who asked for fewer attempts everywhere gets fewer here too."""
        code = "import lit_search as m; print(m.MAX_RETRIES, m.S2_MAX_RETRIES)"
        env = {k: v for k, v in os.environ.items() if not k.startswith("LIT_SEARCH_")}
        out = subprocess.run(
            [sys.executable, "-c", code],
            cwd=Path(lit_search.__file__).parent,
            env={**env, **settings, "PYTHONDONTWRITEBYTECODE": "1"},
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        assert tuple(map(int, out.split())) == expected


class TestCredentialScope:
    """E3 — the Semantic Scholar key goes to Semantic Scholar only."""

    def test_the_key_is_sent_to_semantic_scholar(self, monkeypatch, reset_pacing):
        """The S2 request carries x-api-key."""
        monkeypatch.setattr(lit_search, "S2_API_KEY", "synthetic-s2-key-not-a-secret")
        client = RecordingClient()

        lit_search._safe_get(client, f"https://{lit_search.S2_HOST}/graph/v1/paper/x", "s2")

        headers = client.calls[0]["headers"] or {}
        assert headers.get("x-api-key") == "synthetic-s2-key-not-a-secret"

    @pytest.mark.parametrize(
        "host",
        ["api.crossref.org", "api.openalex.org", "api.datacite.org"],
    )
    def test_the_key_is_never_sent_elsewhere(self, monkeypatch, reset_pacing, host):
        """CrossRef, OpenAlex, and DataCite see no Semantic Scholar key."""
        monkeypatch.setattr(lit_search, "S2_API_KEY", "synthetic-s2-key-not-a-secret")
        client = RecordingClient()

        lit_search._safe_get(client, f"https://{host}/works/10.1/a", host)

        headers = client.calls[0]["headers"] or {}
        assert "x-api-key" not in headers, headers

    def test_the_shared_client_carries_no_credential(self, monkeypatch):
        """The client's own headers must hold neither key."""
        monkeypatch.setattr(lit_search, "S2_API_KEY", "synthetic-s2-key-not-a-secret")
        client = lit_search._get_client()
        try:
            assert "x-api-key" not in client.headers
            assert "api_key" not in client.headers
        finally:
            client.close()

    def test_a_cross_host_redirect_cannot_carry_the_key(self):
        """The request hook strips the key from a non-S2 request."""
        request = httpx.Request(
            "GET",
            "https://api.crossref.org/works/10.1/a",
            headers={"x-api-key": "synthetic-s2-key-not-a-secret"},
        )

        lit_search._enforce_credential_scope(request)

        assert "x-api-key" not in request.headers

    def test_the_hook_leaves_a_genuine_s2_request_alone(self):
        """The same hook must not break the authenticated call."""
        request = httpx.Request(
            "GET",
            f"https://{lit_search.S2_HOST}/graph/v1/paper/x",
            headers={"x-api-key": "synthetic-s2-key-not-a-secret"},
        )

        lit_search._enforce_credential_scope(request)

        assert request.headers["x-api-key"] == ("synthetic-s2-key-not-a-secret")

    def test_the_client_installs_the_hook(self):
        """The scope guard must be wired into the shared client."""
        client = lit_search._get_client()
        try:
            hooks = client.event_hooks.get("request", [])
            assert lit_search._enforce_credential_scope in hooks
        finally:
            client.close()


class TestMissingAuthorShapes:
    """E19 and the fixture gaps lens B named."""

    def test_an_organisation_author_survives(self):
        """CrossRef's ``{"name": …}`` author must not vanish."""
        record = {
            "DOI": "10.9999/corporate",
            "title": ["A Corporate Report"],
            "author": [{"name": "The Synthetic Survey Consortium"}],
            "issued": {"date-parts": [[2031]]},
        }

        normalised = lit_search._normalise_crossref(record)

        assert normalised["authors"] == ["The Synthetic Survey Consortium"]

    def test_a_family_only_author_survives(self):
        """A mononym or family-only record keeps its author."""
        record = {
            "DOI": "10.9999/mononym",
            "title": ["A Mononymous Work"],
            "author": [{"family": "Marinova"}],
        }

        assert lit_search._normalise_crossref(record)["authors"] == ["Marinova"]

    def test_null_date_parts_yield_no_year(self):
        """``[[None]]`` must produce None, not a crash or a "None" year."""
        record = {
            "DOI": "10.9999/nodate",
            "title": ["Undated"],
            "issued": {"date-parts": [[None]]},
        }

        assert lit_search._normalise_crossref(record)["year"] is None

    def test_html_in_a_crossref_title_is_preserved_verbatim(self):
        """The normaliser is not a sanitiser; downstream strips markup."""
        record = {
            "DOI": "10.9999/markup",
            "title": ["Terraces <i>in situ</i>"],
        }

        assert lit_search._normalise_crossref(record)["title"] == ("Terraces <i>in situ</i>")

    def test_a_null_openalex_authorship_is_tolerated(self):
        """``authorships[].author: null`` must not raise."""
        record = {
            "id": "https://openalex.org/W1",
            "display_name": "A Work",
            "authorships": [{"author": None}, {"author": {"display_name": "Iva Marinova"}}],
        }

        normalised = lit_search._normalise_openalex(record)

        assert "Iva Marinova" in normalised["authors"]

    def test_an_empty_openalex_record_normalises(self):
        """``_normalise_openalex({})`` must return the common schema."""
        normalised = lit_search._normalise_openalex({})
        assert normalised["source"] == "openalex"
        assert normalised["authors"] == []


class TestBibtexKeyCollisions:
    """E18 — two works by one author in one year must not collide."""

    def test_a_repeated_key_is_suffixed(self):
        """The second entry gains a letter suffix."""
        seen: set[str] = set()
        first = lit_search._dedupe_bibtex_key("@article{Marinova2031,\n  title = {First},\n}", seen)
        second = lit_search._dedupe_bibtex_key(
            "@article{Marinova2031,\n  title = {Second},\n}", seen
        )

        assert "@article{Marinova2031," in first
        assert "@article{Marinova2031a," in second
        assert "{Second}" in second

    def test_distinct_keys_are_untouched(self):
        """A non-colliding entry is returned byte for byte."""
        seen: set[str] = set()
        entry = "@book{Dvorak2030,\n  title = {Only One},\n}"
        assert lit_search._dedupe_bibtex_key(entry, seen) == entry

    def test_cmd_bibtex_deduplicates_across_dois(self, reset_pacing):
        """Two DOIs whose entries share a key both survive the run."""
        client = RecordingClient(
            [
                FakeResponse(200, text="@article{Marinova2031,\n  title = {A},\n}"),
                FakeResponse(200, text="@article{Marinova2031,\n  title = {B},\n}"),
            ]
        )

        out = lit_search.cmd_bibtex(
            ["10.1/a", "10.1/b"],
            client,  # type: ignore[arg-type]
        )

        assert "@article{Marinova2031," in out
        assert "@article{Marinova2031a," in out


# ============================================================================
# Release review L1 (9 November 2026): credentials never reach the logs or
# the output. A real httpx client on a mock transport, so httpx's own logging
# runs as it would against the API; a synthetic key; no network.
# ============================================================================

SYNTHETIC_KEY = "synthetic-openalex-key-" + "0123456789abcdef"


def _client_on(handler) -> httpx.Client:
    """An httpx client that answers from `handler`, with the helper's own hooks."""
    return httpx.Client(
        transport=httpx.MockTransport(handler),
        event_hooks={"request": [lit_search._enforce_credential_scope]},
    )


@pytest.fixture
def keyed(monkeypatch):
    """A configured OpenAlex key, and no pacing or retry delays."""
    monkeypatch.setattr(lit_search, "OPENALEX_API_KEY", SYNTHETIC_KEY)
    monkeypatch.setattr(lit_search, "_last_request", {})
    monkeypatch.setattr(lit_search.time, "sleep", lambda seconds: None)


def test_l1_a_keyed_request_logs_no_key(keyed, caplog, capfd):
    import logging

    sent: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(str(request.url))
        return httpx.Response(200, json={"results": []})

    caplog.set_level(logging.DEBUG)
    with _client_on(answer) as client:
        data = lit_search._safe_get(
            client,
            f"https://{lit_search.OPENALEX_HOST}/works",
            "openalex",
            params={"search": "fair vocabularies"},
        )
    assert data == {"results": []}
    assert any(SYNTHETIC_KEY in url for url in sent), "the key should still be sent"
    assert SYNTHETIC_KEY not in caplog.text
    assert SYNTHETIC_KEY not in capfd.readouterr().err


def test_l1_a_failed_keyed_request_reports_no_key(keyed, caplog, capfd):
    import logging

    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"cannot reach {request.url}", request=request)

    caplog.set_level(logging.DEBUG)
    with _client_on(refuse) as client:
        data = lit_search._safe_get(
            client,
            f"https://{lit_search.OPENALEX_HOST}/works",
            "openalex",
            params={"search": "fair vocabularies"},
        )
    assert data is None
    assert "request failed" in caplog.text
    assert "api_key=<redacted>" in caplog.text
    assert SYNTHETIC_KEY not in caplog.text
    assert SYNTHETIC_KEY not in capfd.readouterr().err


def test_l1_exception_text_in_the_output_is_redacted(keyed):
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(
            f"cannot reach https://x.invalid/?api_key={SYNTHETIC_KEY}", request=request
        )

    with _client_on(refuse) as client:
        output = lit_search.cmd_bibtex(["10.1371/journal.pcbi.1009041"], client)
    assert "% FAILED" in output
    assert SYNTHETIC_KEY not in output


def test_l1_redact_covers_keys_and_api_key_parameters(monkeypatch):
    monkeypatch.setattr(lit_search, "S2_API_KEY", "synthetic-s2-key-42")
    text = f"x-api-key synthetic-s2-key-42 and ?q=a&api_key=other-value&b=c and {SYNTHETIC_KEY}"
    monkeypatch.setattr(lit_search, "OPENALEX_API_KEY", SYNTHETIC_KEY)
    clean = lit_search._redact(text)
    assert "synthetic-s2-key-42" not in clean
    assert "other-value" not in clean and "api_key=<redacted>&b=c" in clean
    assert SYNTHETIC_KEY not in clean


class TestCrossrefSubtitleAndReferenceCount:
    """CrossRef keeps a subtitle and a reference count in fields of their own.

    Found by a smoke test: `metadata` returned "Mobilization as Mediation"
    for a paper whose full title has a subtitle, while `bibtex` returned the
    full title, and it reported no CrossRef reference count at all.
    """

    def test_the_subtitle_is_joined_to_the_title(self):
        record = {
            "title": ["Mobilization as Mediation"],
            "subtitle": ["Implementing a Tablet-Based Recording System"],
        }
        assert lit_search._normalise_crossref(record)["title"] == (
            "Mobilization as Mediation: Implementing a Tablet-Based Recording System"
        )

    def test_a_title_that_already_holds_the_subtitle_is_left_alone(self):
        record = {"title": ["A Study: of two parts"], "subtitle": ["Of Two Parts"]}
        assert lit_search._normalise_crossref(record)["title"] == "A Study: of two parts"

    def test_a_trailing_colon_on_the_title_is_not_doubled(self):
        record = {"title": ["A Study:"], "subtitle": ["Part two"]}
        assert lit_search._normalise_crossref(record)["title"] == "A Study: Part two"

    @pytest.mark.parametrize("subtitle", [None, [], [""], ["  "], [None]])
    def test_a_missing_or_empty_subtitle_changes_nothing(self, subtitle):
        record = {"title": ["Plain title"], "subtitle": subtitle}
        assert lit_search._normalise_crossref(record)["title"] == "Plain title"

    def test_no_title_stays_none_even_with_a_subtitle(self):
        assert lit_search._normalise_crossref({"subtitle": ["Orphan"]})["title"] is None

    def test_the_crossref_reference_count_is_reported(self):
        record = {"title": ["T"], "references-count": 67}
        assert lit_search._normalise_crossref(record)["reference_count"] == 67
        assert lit_search._normalise_crossref({"title": ["T"]})["reference_count"] is None


SUBTITLE_CASES = [
    ("Disinformation", "Information", "Disinformation: Information"),
    ("Who were they?", "People of the plain", "Who were they? People of the plain"),
    ("Stop!", "A warning", "Stop! A warning"),
    ("A Study: of two parts", "Of Two Parts", "A Study: of two parts"),
    ("A Study \u2013 Of Two Parts", "of two parts", "A Study \u2013 Of Two Parts"),
    ("Same Words", "same words", "Same Words"),
    ("X: Strasse", "Stra\u00dfe", "X: Strasse"),  # folding changes the length
    ("A Study:", "Part two", "A Study: Part two"),
    # Greek: "The city", "One".
    (
        "\u0397 \u03c0\u03cc\u03bb\u03b7",
        "\u039c\u03b9\u03b1",
        "\u0397 \u03c0\u03cc\u03bb\u03b7: \u039c\u03b9\u03b1",
    ),
]


@pytest.mark.parametrize(("title", "subtitle", "expected"), SUBTITLE_CASES)
def test_title_and_subtitle_join_on_a_real_boundary(title, subtitle, expected):
    """Review finding R16: a suffix inside a word is not a repeated subtitle."""
    record = {"title": [title], "subtitle": [subtitle]}
    assert lit_search._normalise_crossref(record)["title"] == expected


class TestBibtexBeyondCrossref:
    """BibTeX for DOIs that CrossRef does not hold, and an honest count.

    Found by a smoke test: six of eight DOIs were arXiv preprints, CrossRef
    answered 404 for each, and the command reported success with a file of
    two entries.
    """

    @staticmethod
    def _client(answers):
        """A client whose `get` answers by the start of the address."""
        client = MagicMock()

        def get(url, **kwargs):
            response = MagicMock()
            for prefix, (status, text) in answers.items():
                if url.startswith(prefix):
                    response.status_code, response.text = status, text
                    return response
            raise AssertionError(f"unexpected request: {url}")

        client.get.side_effect = get
        return client

    @patch.object(lit_search, "_rate_limit")
    def test_a_doi_crossref_does_not_hold_is_fetched_from_the_resolver(self, mock_rl):
        client = self._client(
            {
                lit_search.CROSSREF_BASE: (404, ""),
                lit_search.DOI_RESOLVER: (200, "@misc{Arxiv_2024, title={A preprint}}"),
            }
        )
        result = lit_search.cmd_bibtex(["10.48550/arXiv.2409.13740"], client)
        assert "Arxiv_2024" in result and "FAILED" not in result
        resolver_call = client.get.call_args_list[-1]
        assert resolver_call.args[0] == "https://doi.org/10.48550/arXiv.2409.13740"
        assert resolver_call.kwargs["follow_redirects"] is True
        assert resolver_call.kwargs["headers"]["Accept"] == "application/x-bibtex"

    def test_the_resolver_leg_carries_no_contact_or_key_at_any_hop(self, monkeypatch, no_delays):
        """Review of 9f57dc2: the doi.org leg identifies the tool alone, at every redirect.

        CrossRef keeps the polite-pool contact address. Before, the resolver
        leg reused CrossRef's headers, so the address went to doi.org and on
        to wherever it redirected.
        """
        polite = "lit-scout/1.0 (mailto:someone@example.org)"
        monkeypatch.setattr(lit_search, "USER_AGENT", polite)
        monkeypatch.setattr(lit_search, "S2_API_KEY", "synthetic-s2-key-not-a-secret")
        monkeypatch.setattr(lit_search, "OPENALEX_API_KEY", SYNTHETIC_KEY)
        seen = []

        def handler(request):
            seen.append(request)
            host = request.url.host
            if host == lit_search.CROSSREF_HOST:
                return httpx.Response(404)
            if host == "doi.org":
                location = "https://data.crosscite.org/" + request.url.raw_path.decode()[1:]
                return httpx.Response(302, headers={"Location": location})
            if host == "data.crosscite.org":
                location = "https://api.datacite.org" + request.url.raw_path.decode()
                return httpx.Response(303, headers={"Location": location})
            if host == "api.datacite.org":
                return httpx.Response(200, text="@misc{Synthetic_2026, title={A record}}")
            raise AssertionError(f"unexpected request: {request.url}")

        client = httpx.Client(
            transport=httpx.MockTransport(handler),
            headers={"User-Agent": polite, "x-api-key": "synthetic-s2-key-not-a-secret"},
            event_hooks={"request": [lit_search._enforce_credential_scope]},
        )
        result = lit_search.cmd_bibtex(["10.5281/zenodo.24128012"], client)
        assert "Synthetic_2026" in result and "FAILED" not in result
        assert [r.url.host for r in seen] == [
            lit_search.CROSSREF_HOST,
            "doi.org",
            "data.crosscite.org",
            "api.datacite.org",
        ]
        assert seen[0].headers["user-agent"] == polite
        for hop in seen[1:]:
            assert hop.headers["user-agent"] == "lit-scout/1.0", hop.url
            assert "mailto" not in hop.headers["user-agent"]
            assert "x-api-key" not in hop.headers
            assert b"api_key" not in hop.url.query and b"mailto" not in hop.url.query
            assert SYNTHETIC_KEY not in str(hop.url)
            assert hop.headers["accept"] == "application/x-bibtex"

    @patch.object(lit_search, "_rate_limit")
    def test_the_resolver_is_not_asked_when_crossref_answers(self, mock_rl):
        client = self._client({lit_search.CROSSREF_BASE: (200, SAMPLE_BIBTEX)})
        lit_search.cmd_bibtex(["10.1038/s41598-023-41032-5"], client)
        assert client.get.call_count == 1

    @patch.object(lit_search, "_rate_limit")
    def test_the_closing_line_counts_entries_and_names_the_missing(self, mock_rl, caplog):
        client = self._client(
            {
                f"{lit_search.CROSSREF_BASE}/works/10.1%2Fgood": (200, SAMPLE_BIBTEX),
                lit_search.CROSSREF_BASE: (404, ""),
                lit_search.DOI_RESOLVER: (404, ""),
            }
        )
        with caplog.at_level("WARNING"):
            result = lit_search.cmd_bibtex(["10.1/good", "10.9/absent"], client)
        assert "% FAILED: 10.9/absent (CrossRef: HTTP 404; doi.org: HTTP 404)" in result
        assert "1 of 2 DOIs produced an entry; none for: 10.9/absent" in caplog.text

    @patch.object(lit_search, "_rate_limit")
    def test_the_closing_line_is_given_when_nothing_is_missing(self, mock_rl, caplog):
        client = self._client({lit_search.CROSSREF_BASE: (200, SAMPLE_BIBTEX)})
        with caplog.at_level("WARNING"):
            lit_search.cmd_bibtex(["10.1/a", "10.1/b"], client)
        assert "2 of 2 DOIs produced an entry" in caplog.text

    @patch.object(lit_search, "_rate_limit")
    def test_a_landing_page_is_not_written_as_an_entry(self, mock_rl, caplog):
        """A registry without BibTeX answers 200 with HTML; that is a miss."""
        client = self._client(
            {
                lit_search.CROSSREF_BASE: (404, ""),
                lit_search.DOI_RESOLVER: (200, "<!DOCTYPE html><html><body>Landing</body></html>"),
            }
        )
        with caplog.at_level("WARNING"):
            result = lit_search.cmd_bibtex(["10.5555/no-bibtex"], client)
        assert "<html" not in result
        assert (
            "% FAILED: 10.5555/no-bibtex (CrossRef: HTTP 404; doi.org: no complete BibTeX record)"
        ) in result
        assert "0 of 1 DOIs produced an entry; none for: 10.5555/no-bibtex" in caplog.text


class TestBibtexRecordValidation:
    """Review finding R22 (0.3.1): only a complete bibliographic record counts.

    A status 200 whose body merely starts with "@" was written to the file
    and counted as an entry, including BibTeX directives and records cut
    off before their closing brace.
    """

    @pytest.mark.parametrize(
        "text",
        [
            "@comment{No entry is available}",
            '@string{journal = "Example"}',
            '@preamble{"Example"}',
            "@",
            "@article{broken, title={Synthetic}",
            "@article{nofields}",
            "@article{, title={No key}}",
            "<!DOCTYPE html><html><body>@article{x, title={y}}",
            "% @article{commented, title={Out}}",
            "",
        ],
    )
    def test_not_a_record(self, text):
        assert lit_search._bibtex_record(text) is None

    @pytest.mark.parametrize(
        "text, key",
        [
            (SAMPLE_BIBTEX, "Walters_2023"),
            ("% made by a registry\n@article{Lead_2020, title={Leading comment}}", "Lead_2020"),
            ('@string{j = "J"}\n@article{After_2021, journal=j, title={x}}', "After_2021"),
            ("@misc(Paren_2022, title={Parentheses {nested}})", "Paren_2022"),
            ("  \n@Article{Case_2019,\n  title = {Mixed case}\n}\n", "Case_2019"),
        ],
    )
    def test_a_record(self, text, key):
        record = lit_search._bibtex_record(text)
        assert record is not None and key in record
        assert record.startswith("@")

    # Round 2 of the review: astra's exact cases, then R24.

    def test_a_quoted_parenthesis_is_not_a_closing_delimiter(self):
        record = lit_search._bibtex_record('@misc(key, title="A ) title", year=2024)')
        assert record is not None
        assert "A ) title" in record and "2024" in record

    def test_an_empty_value_is_not_a_field(self):
        assert lit_search._bibtex_record("@article{key, title=}") is None
        assert lit_search._bibtex_record("@article{key, title={}}") is None

    def test_an_empty_optional_field_is_dropped_not_the_record(self):
        """Review finding R25: note={} must not discard a usable record."""
        for empty in ("note={}", "abstract = {  }"):
            record = lit_search._bibtex_record(
                f"@article{{key, title={{Synthetic}}, year={{2024}}, {empty}}}"
            )
            assert record is not None
            assert "Synthetic" in record and "2024" in record
            assert "note" not in record and "abstract" not in record

    def test_a_string_macro_is_expanded_into_the_record(self):
        record = lit_search._bibtex_record(
            '@string{j="Synthetic Journal"}\n@article{key, journal=j}'
        )
        assert record is not None
        assert "Synthetic Journal" in record
        assert "@string" not in record.lower()

    def test_an_undefined_macro_is_not_a_record(self):
        assert lit_search._bibtex_record("@article{key, journal=undefinedmacro, title={x}}") is None

    def test_standard_months_and_datacite_types_are_kept(self):
        record = lit_search._bibtex_record(
            "@dataset{Zen_2024, title={A dataset}, year={2024}, month=sep}"
        )
        assert record is not None and record.startswith("@dataset{Zen_2024,")
        assert "September" in record

    def test_crossrefs_real_answer_with_month_sept_is_a_record(self):
        """CrossRef's own answer for this DOI, verbatim (11 Nov 2026): month=Sept."""
        real = (
            " @article{Walters_2023, title={Fabrication and errors in the bibliographic "
            "citations generated by ChatGPT}, volume={13}, ISSN={2045-2322}, "
            "url={http://dx.doi.org/10.1038/s41598-023-41032-5}, "
            "DOI={10.1038/s41598-023-41032-5}, number={1}, journal={Scientific Reports}, "
            "publisher={Springer Science and Business Media LLC}, author={Walters, William H. "
            "and Wilder, Esther Isabelle}, year={2023}, month=Sept }"
        )
        record = lit_search._bibtex_record(real)
        assert record is not None and "Walters_2023" in record
        assert "September" in record

    @pytest.mark.parametrize("month", ["Sep", "SEPT", "september", "June", "jul"])
    def test_month_macro_variants_are_known(self, month):
        record = lit_search._bibtex_record(f"@article{{k, title={{x}}, month={month}}}")
        assert record is not None

    def test_each_answer_gets_a_fresh_parser(self):
        """A parser object accumulates entries; two answers must not merge."""
        first = lit_search._bibtex_record("@article{First_2020, title={One}}")
        second = lit_search._bibtex_record("@article{Second_2021, title={Two}}")
        assert "First_2020" in first and "First_2020" not in second

    @patch.object(lit_search, "_rate_limit")
    def test_a_directive_from_both_sources_counts_as_missing(self, mock_rl, caplog):
        client = TestBibtexBeyondCrossref._client(
            {
                lit_search.CROSSREF_BASE: (200, "@comment{No entry is available}"),
                lit_search.DOI_RESOLVER: (200, "@article{broken, title={Synthetic}"),
            }
        )
        with caplog.at_level("WARNING"):
            result = lit_search.cmd_bibtex(["10.1/x"], client)
        assert "@comment" not in result and "broken" not in result
        assert "0 of 1 DOIs produced an entry; none for: 10.1/x" in caplog.text

    @patch.object(lit_search, "_rate_limit")
    def test_an_invalid_crossref_answer_falls_back_to_the_resolver(self, mock_rl):
        client = TestBibtexBeyondCrossref._client(
            {
                lit_search.CROSSREF_BASE: (200, '@preamble{"x"}'),
                lit_search.DOI_RESOLVER: (200, "@misc{Good_2024, title={From the resolver}}"),
            }
        )
        result = lit_search.cmd_bibtex(["10.1/x"], client)
        assert "Good_2024" in result and "FAILED" not in result
        assert client.get.call_count == 2


class TestBibtexFallbackAfterErrors:
    """Review finding R23 (0.3.1): a CrossRef error must not skip the resolver."""

    @patch("time.sleep")
    @patch.object(lit_search, "_rate_limit")
    def test_an_exhausted_crossref_connection_error_tries_the_resolver(
        self,
        mock_rl,
        mock_sleep,
        caplog,
    ):
        def get(url, **kwargs):
            if url.startswith(lit_search.CROSSREF_BASE):
                raise httpx.ConnectError("refused")
            response = MagicMock()
            response.status_code = 200
            response.text = "@misc{Datacite_2024, title={A DataCite record}}"
            return response

        client = MagicMock()
        client.get.side_effect = get
        with caplog.at_level("WARNING"):
            result = lit_search.cmd_bibtex(["10.48550/arXiv.2409.13740"], client)
        assert "Datacite_2024" in result and "FAILED" not in result
        urls = [c.args[0] for c in client.get.call_args_list]
        assert any(u.startswith(lit_search.DOI_RESOLVER) for u in urls)
        assert "1 of 1 DOIs produced an entry" in caplog.text

    @patch("time.sleep")
    @patch.object(lit_search, "_rate_limit")
    def test_errors_from_both_sources_are_both_named(self, mock_rl, mock_sleep):
        client = MagicMock()
        client.get.side_effect = httpx.ConnectError("refused")
        result = lit_search.cmd_bibtex(["10.9999/oops"], client)
        line = next(x for x in result.splitlines() if x.startswith("% FAILED"))
        assert "CrossRef: refused" in line and "doi.org: refused" in line


class TestDoiExists:
    """The resolution check the verifier relies on before marking a DOI FAIL.

    Astra's R33 and R34 (11 Nov 2026): only the DOI resolver's handle API
    may say a DOI does not exist, the DOI must reach it whole, and only a
    not-found answer about exactly that DOI is a negative. Everything else
    is unverifiable, never a FAIL. Shawn's design (11 Nov 2026): a DOI
    resolves only if its handle holds a URL, so the lookup asks for the URL
    values (`?type=URL`), and a registered handle without one is a state
    of its own.
    """

    @staticmethod
    def _answering(status, body, seen=None, **client_options):
        """A client whose every request gets `status` and `body`, recording requests."""

        def handler(request):
            if seen is not None:
                seen.append(request)
            if isinstance(body, (dict, list)):
                return httpx.Response(status, json=body)
            return httpx.Response(status, text=body)

        return httpx.Client(
            transport=httpx.MockTransport(handler),
            event_hooks={"request": [lit_search._enforce_credential_scope]},
            **client_options,
        )

    @staticmethod
    def _with_url(doi, url="https://landing.example.org/record/1"):
        """The handle API's answer for a DOI whose handle holds one URL value."""
        return {
            "responseCode": 1,
            "handle": doi,
            "values": [
                {"index": 1, "type": "URL", "data": {"format": "string", "value": url}},
            ],
        }

    @staticmethod
    def _catalogue(names, seen):
        """
        A client acting as a handle API that holds exactly the DOI names in `names`.

        Like the resolver, it percent-decodes the request's path once and
        answers about the name it decoded: found, with a URL, if `names`
        holds it, and otherwise not found, echoing that name. Every request
        is appended to `seen`.
        """

        def handler(request):
            seen.append(request)
            path = request.url.raw_path.split(b"?", 1)[0].decode("ascii")
            name = urllib.parse.unquote(path.removeprefix("/api/handles/"), errors="strict")
            if name in names:
                return httpx.Response(200, json=TestDoiExists._with_url(name))
            return httpx.Response(404, json={"responseCode": 100, "handle": name})

        return _client_on(handler)

    def test_an_arxiv_doi_crossref_lacks_resolves_at_the_resolver(self, reset_pacing):
        doi = "10.48550/arXiv.2303.08774"
        seen = []
        client = self._answering(200, self._with_url(doi, "https://arxiv.org/abs/2303.08774"), seen)
        result = lit_search.cmd_doi_exists(doi, client)
        assert result["state"] == "resolves"
        assert result["url"] == "https://arxiv.org/abs/2303.08774"
        assert seen[0].url.host == "doi.org"
        assert seen[0].url.raw_path == b"/api/handles/10.48550/arXiv.2303.08774?type=URL"
        assert seen[0].url.query == b"type=URL"

    def test_the_first_usable_url_value_is_returned(self, reset_pacing):
        doi = "10.1000/two"
        body = {
            "responseCode": 1,
            "handle": doi,
            "values": [
                {"index": 100, "type": "HS_ADMIN", "data": {"format": "admin", "value": {}}},
                {"index": 2, "type": "URL", "data": {"format": "string", "value": "  "}},
                {"index": 3, "type": "URL", "data": {"format": "string", "value": "https://b/"}},
                {"index": 4, "type": "URL", "data": {"format": "string", "value": "https://c/"}},
            ],
        }
        result = lit_search.cmd_doi_exists(doi, self._answering(200, body))
        assert result["state"] == "resolves" and result["url"] == "https://b/"

    def test_not_found_for_the_exact_doi_is_the_negative(self, reset_pacing):
        doi = "10.1016/not-real-zz9"
        client = self._answering(404, {"responseCode": 100, "handle": doi})
        result = lit_search.cmd_doi_exists(doi, client)
        assert result["state"] == "not_found" and result["url"] is None
        assert (result["http_status"], result["response_code"]) == (404, 100)

    def test_a_handle_with_no_url_value_is_registered_but_does_not_resolve(self, reset_pacing):
        """responseCode 200: the handle exists but holds no value of the type asked for.

        Review finding R38: the reason claims no more than the lookup read. A
        `?type=URL` lookup cannot show that the DOI has no way to resolve.
        """
        doi = "10.1000/empty"
        client = self._answering(200, {"responseCode": 200, "handle": doi, "values": []})
        result = lit_search.cmd_doi_exists(doi, client)
        assert result["state"] == "registered_no_url" and result["url"] is None
        assert (result["http_status"], result["response_code"]) == (200, 200)
        assert "no supported URL value" in result["reason"]
        assert "10320/loc" in result["reason"]
        assert "does not resolve" not in result["reason"]

    @pytest.mark.parametrize(
        "values",
        [
            None,
            [],
            [{"index": 100, "type": "HS_ADMIN", "data": {"format": "admin", "value": {}}}],
            [{"index": 1, "type": "URL", "data": {"format": "string", "value": ""}}],
            [{"index": 1, "type": "URL", "data": {"format": "string", "value": 42}}],
            [{"index": 1, "type": "URL", "data": "https://not-in-the-data-object/"}],
            [{"index": 1, "type": "EMAIL", "data": {"format": "string", "value": "a@b"}}],
            "not a list",
        ],
    )
    def test_found_without_a_usable_url_is_registered_but_does_not_resolve(
        self, reset_pacing, values
    ):
        """responseCode 1 whose values hold no URL with a non-empty string."""
        doi = "10.1000/no-url"
        body = {"responseCode": 1, "handle": doi}
        if values is not None:
            body["values"] = values
        result = lit_search.cmd_doi_exists(doi, self._answering(200, body))
        assert result["state"] == "registered_no_url" and result["url"] is None

    @pytest.mark.parametrize(
        "data",
        [
            {"format": "string", "value": "not a URL"},
            {"format": "string", "value": "/a/relative/path"},
            {"format": "string", "value": "//host.example/no-scheme"},
            {"format": "string", "value": "ftp://files.example.org/x"},
            {"format": "string", "value": "javascript:alert(1)"},
            {"format": "string", "value": "https://"},
            {"format": "string", "value": "https://[::1/unclosed"},
            {"format": "string", "value": "https://host.example:99999/"},
            {"format": "string", "value": "https://host.example/a b"},
            {"format": "string", "value": " https://host.example/"},
            {"format": "string", "value": "https://host.example/\x00"},
            {"format": "string", "value": "https://host.example/‮gpj.exe"},
            {"format": "string", "value": "https://host.example/<x>"},
            {"format": "base64", "value": base64.b64encode(b"not a URL").decode()},
            {"format": "base64", "value": "%%% not base64"},
            {"format": "hex", "value": "zz"},
            {"format": "hex", "value": "ff"},
            {"format": "admin", "value": "https://host.example/"},
            {"format": "rot13", "value": "uggcf://ubfg.rknzcyr/"},
            {"value": "https://host.example/"},
        ],
        ids=[
            "arbitrary-text",
            "relative",
            "no-scheme",
            "ftp",
            "javascript",
            "no-host",
            "unclosed-bracket",
            "bad-port",
            "space",
            "surrounding-space",
            "control",
            "bidi-override",
            "rfc3986-forbidden",
            "base64-arbitrary-text",
            "bad-base64",
            "bad-hex",
            "hex-not-utf8",
            "admin-format",
            "undocumented-format",
            "no-format",
        ],
    )
    def test_a_url_value_this_check_cannot_use_never_resolves(self, reset_pacing, data):
        """Review finding R38: the representation is validated before it is read.

        Before, any non-empty string passed, whatever `data.format` said. An
        unusable value is still no authoritative absence: `registered_no_url`,
        which the verifier keeps as unverifiable.
        """
        doi = "10.1000/odd-url"
        body = {
            "responseCode": 1,
            "handle": doi,
            "values": [
                {"index": 1, "type": "URL", "data": data},
            ],
        }
        result = lit_search.cmd_doi_exists(doi, self._answering(200, body))
        assert result["state"] == "registered_no_url" and result["url"] is None
        assert "no supported URL value" in result["reason"]
        assert "none of its 1 URL value(s)" in result["reason"]

    @pytest.mark.parametrize(
        ("data", "url"),
        [
            (
                {"format": "string", "value": "https://zenodo.org/doi/10.5281/zenodo.24128012"},
                "https://zenodo.org/doi/10.5281/zenodo.24128012",
            ),
            ({"format": "string", "value": "http://h.example/a?b=c#d"}, "http://h.example/a?b=c#d"),
            ({"format": "string", "value": "HTTPS://H.Example/P"}, "HTTPS://H.Example/P"),
            (
                {"format": "string", "value": "https://[2001:db8::1]:8443/x"},
                "https://[2001:db8::1]:8443/x",
            ),
            ({"format": "string", "value": "https://bücher.example/ä"}, "https://bücher.example/ä"),
            (
                {"format": "base64", "value": base64.b64encode(b"https://h.example/b64").decode()},
                "https://h.example/b64",
            ),
            ({"format": "hex", "value": b"https://h.example/hex".hex()}, "https://h.example/hex"),
        ],
        ids=["zenodo", "query-fragment", "upper-case", "ipv6-port", "iri", "base64", "hex"],
    )
    def test_a_well_formed_url_value_resolves(self, reset_pacing, data, url):
        """Documented string, base64, and hex values, decoded; the target is never fetched."""
        doi = "10.1000/good-url"
        seen = []
        body = {
            "responseCode": 1,
            "handle": doi,
            "values": [
                {"index": 1, "type": "URL", "data": data},
            ],
        }
        result = lit_search.cmd_doi_exists(doi, self._answering(200, body, seen))
        assert result["state"] == "resolves" and result["url"] == url
        assert "registration evidence only" in result["reason"]
        assert len(seen) == 1 and seen[0].url.host == "doi.org"

    def test_an_unusable_url_value_gives_way_to_a_usable_one(self, reset_pacing):
        doi = "10.1000/two-urls"
        body = {
            "responseCode": 1,
            "handle": doi,
            "values": [
                {"index": 1, "type": "URL", "data": {"format": "string", "value": "not a URL"}},
                {
                    "index": 2,
                    "type": "URL",
                    "data": {"format": "string", "value": "https://h.example/"},
                },
            ],
        }
        result = lit_search.cmd_doi_exists(doi, self._answering(200, body))
        assert result["state"] == "resolves" and result["url"] == "https://h.example/"

    @pytest.mark.parametrize("body", ["<html>Not found</html>", "", ["a", "list"]])
    def test_a_body_that_is_not_the_handle_json_is_unverifiable(self, reset_pacing, body):
        client = self._answering(404, body)
        result = lit_search.cmd_doi_exists("10.1016/x", client)
        assert result["state"] == "unverifiable"
        assert "JSON" in result["reason"]

    def test_an_answer_about_another_identifier_is_unverifiable(self, reset_pacing):
        client = self._answering(404, {"responseCode": 100, "handle": "10.1016/abc"})
        result = lit_search.cmd_doi_exists("10.1016/abc#def", client)
        assert result["state"] == "unverifiable"
        assert "different identifier" in result["reason"]

    def test_a_url_for_another_identifier_is_not_returned(self, reset_pacing):
        client = self._answering(200, self._with_url("10.1016/abc"))
        result = lit_search.cmd_doi_exists("10.1016/abc#def", client)
        assert result["state"] == "unverifiable" and result["url"] is None

    def test_a_missing_echo_is_unverifiable(self, reset_pacing):
        client = self._answering(404, {"responseCode": 100})
        assert lit_search.cmd_doi_exists("10.1016/x", client)["state"] == "unverifiable"

    def test_the_echo_is_compared_without_case(self, reset_pacing):
        client = self._answering(200, self._with_url("10.48550/ARXIV.2303.08774"))
        result = lit_search.cmd_doi_exists("10.48550/arXiv.2303.08774", client)
        assert result["state"] == "resolves"

    @pytest.mark.parametrize(
        ("asked", "echoed"),
        [
            ("10.1000/straße", "10.1000/strasse"),  # Unicode case folding: ß is ss
            ("10.1000/Ä", "10.1000/ä"),  # case outside the Basic Latin block
            ("10.1000/ä", "10.1000/Ä"),
            ("10.1000/k", "10.1000/K"),  # KELVIN SIGN, whose lower case is k
        ],
        ids=["sharp-s", "upper-umlaut", "lower-umlaut", "kelvin-sign"],
    )
    def test_case_is_ignored_in_the_basic_latin_block_only(self, reset_pacing, asked, echoed):
        """Review R34 follow-up: a not-found answer for a different name is no negative.

        DOI URI Scheme, chapter 3: DOI names are case-insensitive only in the
        Basic Latin block, so only A-Z match a-z.
        """
        client = self._answering(404, {"responseCode": 100, "handle": echoed})
        result = lit_search.cmd_doi_exists(asked, client)
        assert result["state"] == "unverifiable"
        assert "different identifier" in result["reason"]

    def test_basic_latin_case_is_ignored_beside_other_letters(self, reset_pacing):
        client = self._answering(200, self._with_url("10.1000/ÄBC"))
        assert lit_search.cmd_doi_exists("10.1000/Äbc", client)["state"] == "resolves"

    def test_reserved_characters_reach_the_resolver_whole(self, reset_pacing):
        doi = "10.1000/a#b?c=d%e f"
        seen = []
        client = self._answering(404, {"responseCode": 100, "handle": doi}, seen)
        result = lit_search.cmd_doi_exists(doi, client)
        assert seen[0].url.raw_path == (b"/api/handles/10.1000/a%23b%3Fc%3Dd%25e%20f?type=URL")
        assert seen[0].url.query == b"type=URL"
        assert result["state"] == "not_found"

    @pytest.mark.parametrize(
        "given",
        [
            "https://doi.org/10.1000/a%23b",
            "http://dx.doi.org/10.1000/a%23b",
            "doi:10.1000/a%23b",
            "DOI:10.1000/a%23b",
        ],
    )
    def test_an_encoded_link_or_doi_uri_is_decoded_once(self, reset_pacing, given):
        """Review R34 follow-up: a link's "%23" is an encoded "#", not a literal percent.

        Before, the payload was taken as a raw name and sent as "a%2523b", and
        the not-found answer for that different name was accepted.
        """
        seen = []
        result = lit_search.cmd_doi_exists(given, self._catalogue({"10.1000/a#b"}, seen))
        assert result["state"] == "resolves" and result["doi"] == "10.1000/a#b"
        assert [r.url.raw_path for r in seen] == [b"/api/handles/10.1000/a%23b?type=URL"]

    def test_a_link_is_decoded_exactly_once(self, reset_pacing):
        """An encoded literal percent ("%2523") in a link stays a literal percent."""
        seen = []
        client = self._catalogue({"10.1000/a%23b"}, seen)
        result = lit_search.cmd_doi_exists("https://doi.org/10.1000/a%2523b", client)
        assert result["state"] == "resolves" and result["doi"] == "10.1000/a%23b"
        assert seen[0].url.raw_path == b"/api/handles/10.1000/a%2523b?type=URL"

    def test_a_bare_name_with_a_literal_percent_is_never_decoded(self, reset_pacing):
        """A bare name is raw: its "%23" is part of the name, not an encoded "#"."""
        seen = []
        client = self._catalogue({"10.1000/a#b"}, seen)
        result = lit_search.cmd_doi_exists("10.1000/a%23b", client)
        assert result["doi"] == "10.1000/a%23b"
        assert seen[0].url.raw_path == b"/api/handles/10.1000/a%2523b?type=URL"
        assert result["state"] == "not_found"

    def test_a_link_whose_encoding_is_not_utf8_is_never_looked_up(self, reset_pacing):
        """A link's "%FF" is not UTF-8, so the link names no DOI to ask about.

        Decoding it with replacement would ask about a name holding U+FFFD.
        """
        seen = []
        client = self._catalogue({"10.1000/a�b"}, seen)
        result = lit_search.cmd_doi_exists("https://doi.org/10.1000/a%FFb", client)
        assert result["state"] == "unverifiable" and seen == []
        assert "UTF-8" in result["reason"]

    def test_a_doi_written_as_a_link_is_looked_up_bare(self, reset_pacing):
        seen = []
        client = self._answering(200, self._with_url("10.1000/1"), seen)
        result = lit_search.cmd_doi_exists("https://doi.org/10.1000/1", client)
        assert result["state"] == "resolves" and result["doi"] == "10.1000/1"
        assert seen[0].url.raw_path == b"/api/handles/10.1000/1?type=URL"

    def test_something_that_is_not_a_doi_is_never_looked_up(self, reset_pacing):
        seen = []
        client = self._answering(404, {"responseCode": 100, "handle": "x"}, seen)
        result = lit_search.cmd_doi_exists("arXiv:2303.08774", client)
        assert result["state"] == "unverifiable" and seen == []

    @pytest.mark.parametrize(
        ("status", "body"),
        [
            (404, {"responseCode": 1, "handle": "10.1016/x"}),
            (404, {"responseCode": 200, "handle": "10.1016/x"}),
            (200, {"responseCode": 100, "handle": "10.1016/x"}),
            (200, {"responseCode": True, "handle": "10.1016/x"}),
            (400, {"responseCode": 2, "handle": "10.1016/x"}),
            (302, {"responseCode": 1, "handle": "10.1016/x"}),
        ],
    )
    def test_an_unexpected_pairing_is_unverifiable(self, reset_pacing, status, body):
        client = self._answering(status, body)
        assert lit_search.cmd_doi_exists("10.1016/x", client)["state"] == "unverifiable"

    def test_a_rate_limit_after_retries_is_unverifiable(self, reset_pacing, no_real_sleep):
        seen = []
        client = self._answering(429, self._with_url("10.1016/x"), seen)
        result = lit_search.cmd_doi_exists("10.1016/x", client)
        assert result["state"] == "unverifiable" and result["http_status"] == 429
        assert result["url"] is None
        assert len(seen) == lit_search.MAX_RETRIES
        assert all(r.url.query == b"type=URL" for r in seen)

    def test_no_answer_is_unverifiable(self, reset_pacing, no_real_sleep):
        def handler(request):
            raise httpx.ConnectTimeout("timed out", request=request)

        result = lit_search.cmd_doi_exists("10.1016/x", _client_on(handler))
        assert result["state"] == "unverifiable"
        assert "ConnectTimeout" in result["reason"]

    def test_the_lookup_has_finite_timeouts_and_follows_no_redirect(self, reset_pacing):
        seen = []
        client = self._answering(302, self._with_url("10.1016/x"), seen)
        result = lit_search.cmd_doi_exists("10.1016/x", client)
        timeout = seen[0].extensions["timeout"]
        assert timeout["connect"] == 10.0 and timeout["read"] == 15.0
        assert len(seen) == 1 and result["state"] == "unverifiable"

    def test_the_lookup_carries_no_contact_address_or_key(self, reset_pacing, monkeypatch):
        """Neither the polite-pool address nor a stray key reaches doi.org."""
        monkeypatch.setattr(lit_search, "S2_API_KEY", "synthetic-s2-key-not-a-secret")
        monkeypatch.setattr(lit_search, "OPENALEX_API_KEY", SYNTHETIC_KEY)
        seen = []
        client = self._answering(
            200,
            self._with_url("10.1000/1"),
            seen,
            headers={
                "User-Agent": "lit-scout/1.0 (mailto:someone@example.org)",
                "x-api-key": "synthetic-s2-key-not-a-secret",
            },
        )
        assert lit_search.cmd_doi_exists("10.1000/1", client)["state"] == "resolves"
        request = seen[0]
        assert "mailto" not in request.headers["user-agent"]
        assert "x-api-key" not in request.headers
        assert b"api_key" not in request.url.query


# ============================================================================
# The registering agency's own record, as `metadata`'s last source (Shawn's
# design, 11 November 2026): read from doi.org by content negotiation when
# CrossRef, Semantic Scholar, and OpenAlex hold no record.
# ============================================================================

#: A CSL-JSON record as DataCite returned it for a Zenodo deposit on
#: 12 November 2026 (10.5281/zenodo.24128012), with its title and author
#: replaced by synthetic ones.
DATACITE_CSL = {
    "type": "article-journal",
    "id": "https://doi.org/10.5281/zenodo.24128012",
    "author": [{"family": "Synthetic", "given": "Author A."}],
    "issued": {"date-parts": [[2026, 11, 11]]},
    "container-title": "Zenodo",
    "DOI": "10.5281/ZENODO.24128012",
    "publisher": "Zenodo",
    "title": "A synthetic deposit no index holds yet",
    "URL": "https://zenodo.org/doi/10.5281/zenodo.24128012",
}

INDEX_HOSTS = (lit_search.CROSSREF_HOST, lit_search.S2_HOST, lit_search.OPENALEX_HOST)


@pytest.fixture
def no_delays(monkeypatch):
    """No pacing state carried between tests, and no real sleeps."""
    monkeypatch.setattr(lit_search, "_last_request", {})
    monkeypatch.setattr(lit_search.time, "sleep", lambda seconds: None)


def _agency_client(agency, seen, indexes=None, **client_options):
    """
    A client on a mock transport, with the helper's credential hook.

    The three indexes answer from `indexes` (host -> response), or 404 when
    absent. doi.org redirects to data.crosscite.org, which answers with
    `agency`: a dict or list is sent as JSON, a string as text, and an int
    as an empty body with that status. Every request is appended to `seen`.
    """
    indexes = indexes or {}

    def handler(request):
        seen.append(request)
        host = request.url.host
        if host in INDEX_HOSTS:
            return indexes.get(host) or httpx.Response(404, json={"status": "not found"})
        if host == "doi.org":
            location = "https://data.crosscite.org/" + request.url.raw_path.decode()[1:]
            return httpx.Response(302, headers={"Location": location})
        if host == "data.crosscite.org":
            if isinstance(agency, int):
                return httpx.Response(agency)
            if isinstance(agency, (dict, list)):
                return httpx.Response(200, json=agency)
            return httpx.Response(200, text=agency)
        raise AssertionError(f"unexpected request: {request.url}")

    return httpx.Client(
        transport=httpx.MockTransport(handler),
        event_hooks={"request": [lit_search._enforce_credential_scope]},
        **client_options,
    )


class TestAgencyRecordFallback:
    """`metadata` reads a CSL-JSON record through doi.org when no index holds one."""

    def test_the_agency_is_asked_when_no_index_has_a_record(self, no_delays):
        seen = []
        result = lit_search.cmd_metadata(
            "10.5281/zenodo.24128012", _agency_client(DATACITE_CSL, seen)
        )
        assert [r.url.host for r in seen] == [
            *INDEX_HOSTS,
            "doi.org",
            "data.crosscite.org",
        ]
        assert result["title"] == "A synthetic deposit no index holds yet"
        assert result["authors"] == ["Synthetic, Author A."]
        assert result["year"] == 2026
        # The record's own DOI as it gave it, kept apart from the DOI asked for.
        assert result["doi"] == "10.5281/ZENODO.24128012"
        assert result["requested_doi"] == "10.5281/zenodo.24128012"
        assert result["doi_check"] == "same"
        assert result["venue"] == "Zenodo"
        assert result["type"] == "article-journal"
        assert result["source"] == lit_search.DOI_CSL_SOURCE == "doi.org (content negotiation)"
        assert result["sources"] == [lit_search.DOI_CSL_SOURCE]
        assert result["citation_count"] is None and result["reference_count"] is None
        # The address that gave the final answer, not the one first asked.
        assert result["record_url"] == "https://data.crosscite.org/10.5281/zenodo.24128012"
        assert "error" not in result

    def test_a_record_naming_another_doi_cannot_establish_identity(self, no_delays):
        """Review finding R39: an identical bibliography under a different DOI.

        The record's title, authors, and year match the expected work, but
        it names another DOI, so it is a record of another identifier.
        """
        seen = []
        agency = {**DATACITE_CSL, "DOI": "10.5281/zenodo.99999999"}
        result = lit_search.cmd_metadata("10.5281/zenodo.24128012", _agency_client(agency, seen))
        assert result["title"] == "A synthetic deposit no index holds yet"
        assert result["authors"] == ["Synthetic, Author A."] and result["year"] == 2026
        assert result["doi"] == "10.5281/zenodo.99999999"
        assert result["requested_doi"] == "10.5281/zenodo.24128012"
        assert result["doi_check"] == "different"
        assert "cannot establish" in result["doi_check_note"]

    def test_a_record_naming_no_doi_keeps_its_metadata_but_is_not_bound(self, no_delays):
        """Review finding R39: the DOI asked for is never put in the record's place."""
        seen = []
        agency = {k: v for k, v in DATACITE_CSL.items() if k != "DOI"}
        result = lit_search.cmd_metadata("10.5281/zenodo.24128012", _agency_client(agency, seen))
        assert result["title"] == "A synthetic deposit no index holds yet"
        assert result["doi"] is None
        assert result["requested_doi"] == "10.5281/zenodo.24128012"
        assert result["doi_check"] == "absent"
        assert "cannot establish identity" in result["doi_check_note"]

    def test_the_agency_is_not_asked_when_an_index_has_a_record(self, no_delays):
        seen = []
        client = _agency_client(
            DATACITE_CSL,
            seen,
            indexes={lit_search.CROSSREF_HOST: httpx.Response(200, json=CROSSREF_WORK)},
        )
        result = lit_search.cmd_metadata("10.1371/journal.pcbi.1009041", client)
        assert result["sources"] == ["crossref"]
        assert all(r.url.host in INDEX_HOSTS for r in seen), [str(r.url) for r in seen]

    def test_the_request_asks_for_csl_json_and_carries_no_credential(self, no_delays, monkeypatch):
        monkeypatch.setattr(lit_search, "S2_API_KEY", "synthetic-s2-key-not-a-secret")
        monkeypatch.setattr(lit_search, "OPENALEX_API_KEY", SYNTHETIC_KEY)
        seen = []
        client = _agency_client(
            DATACITE_CSL,
            seen,
            headers={
                "User-Agent": "lit-scout/1.0 (mailto:someone@example.org)",
                "Accept": "application/json",
                "x-api-key": "synthetic-s2-key-not-a-secret",
            },
        )
        result = lit_search.cmd_metadata("10.1000/a#b", client)
        assert result["source"] == lit_search.DOI_CSL_SOURCE
        agency_requests = [r for r in seen if r.url.host not in INDEX_HOSTS]
        assert [r.url.host for r in agency_requests] == ["doi.org", "data.crosscite.org"]
        # Encoded once for the path, keeping "/": the "#" reaches doi.org.
        assert agency_requests[0].url.raw_path == b"/10.1000/a%23b"
        for request in agency_requests:
            assert request.headers["accept"] == "application/vnd.citationstyles.csl+json"
            assert "mailto" not in request.headers["user-agent"]
            assert "x-api-key" not in request.headers
            assert b"api_key" not in request.url.query
            assert b"mailto" not in request.url.query
        timeout = agency_requests[0].extensions["timeout"]
        assert timeout["connect"] == 10.0 and timeout["read"] == 30.0

    @pytest.mark.parametrize("given", ["https://doi.org/10.1000/a%23b", "doi:10.1000/a%23b"])
    def test_an_encoded_link_is_decoded_once_for_the_agency(self, no_delays, given):
        """Review R34 follow-up: the fallback reads its input as `doi-exists` does."""
        seen = []
        agency = {**DATACITE_CSL, "DOI": "10.1000/A#B"}
        result = lit_search.cmd_metadata(given, _agency_client(agency, seen))
        assert [r.url.raw_path for r in seen if r.url.host == "doi.org"] == [b"/10.1000/a%23b"]
        assert result["source"] == lit_search.DOI_CSL_SOURCE
        assert result["requested_doi"] == "10.1000/a#b"
        # The record's capitals differ only in A-Z, so it names the DOI asked for.
        assert result["doi"] == "10.1000/A#B" and result["doi_check"] == "same"

    def test_a_link_whose_encoding_is_not_utf8_is_not_sent_to_doi_org(self, no_delays):
        seen = []
        result = lit_search.cmd_metadata(
            "https://doi.org/10.1000/a%FFb", _agency_client(DATACITE_CSL, seen)
        )
        assert "error" in result
        assert all(r.url.host in INDEX_HOSTS for r in seen)

    @pytest.mark.parametrize(
        "agency",
        [
            "<html><body>A landing page</body></html>",
            "",
            404,
            500,
            ["a", "JSON", "list"],
            {"DOI": "10.5281/zenodo.24128012", "author": [{"family": "Untitled"}]},
            {**DATACITE_CSL, "title": "   "},
        ],
        ids=[
            "html",
            "empty-body",
            "http-404",
            "http-500",
            "json-list",
            "no-title",
            "blank-title",
        ],
    )
    def test_an_answer_that_is_not_a_titled_record_gives_no_metadata(self, no_delays, agency):
        seen = []
        result = lit_search.cmd_metadata("10.5281/zenodo.24128012", _agency_client(agency, seen))
        assert result == {"error": "No metadata found for DOI: 10.5281/zenodo.24128012"}

    def test_no_answer_from_doi_org_gives_no_metadata(self, no_delays):
        def handler(request):
            if request.url.host in INDEX_HOSTS:
                return httpx.Response(404)
            raise httpx.ConnectError("refused", request=request)

        with _client_on(handler) as client:
            result = lit_search.cmd_metadata("10.5281/zenodo.24128012", client)
        assert "error" in result

    def test_something_that_is_not_a_doi_is_not_sent_to_doi_org(self, no_delays):
        seen = []
        result = lit_search.cmd_metadata("arXiv:2303.08774", _agency_client(DATACITE_CSL, seen))
        assert "error" in result
        assert all(r.url.host in INDEX_HOSTS for r in seen)


class TestNormaliseCsl:
    """The CSL-JSON record in the shape the other sources produce."""

    def test_family_given_literal_and_single_part_names(self):
        raw = {
            "title": "T",
            "author": [
                {"family": "Kim", "given": "Kayoon"},
                {"literal": "The Synthetic Survey Consortium"},
                # JaLC, 12 November 2026: the whole name in `given` alone.
                {"given": "北本, 朝展"},
                {"family": "Gogh", "given": "Vincent", "non-dropping-particle": "van"},
                {"family": "Familyonly"},
                {},
                "not an object",
            ],
        }
        record = lit_search._normalise_csl(raw, "10.1/x")
        assert record["authors"] == [
            "Kim, Kayoon",
            "The Synthetic Survey Consortium",
            "北本, 朝展",
            "van Gogh, Vincent",
            "Familyonly",
        ]

    @pytest.mark.parametrize(
        ("issued", "year"),
        [
            ({"date-parts": [[2026, 11, 11]]}, 2026),
            ({"date-parts": [[2004]]}, 2004),
            ({"date-parts": [["1997", "3"]]}, 1997),
            ({"date-parts": [[None]]}, None),
            ({"date-parts": [[]]}, None),
            ({"date-parts": []}, None),
            ({"raw": "2004"}, None),
            (None, None),
        ],
    )
    def test_the_year_comes_from_the_issued_date_parts(self, issued, year):
        raw = {"title": "T"}
        if issued is not None:
            raw["issued"] = issued
        assert lit_search._normalise_csl(raw, "10.1/x")["year"] == year

    def test_the_venue_is_the_container_title_or_else_the_publisher(self):
        with_container = {"title": "T", "container-title": ["Journal"], "publisher": "P"}
        publisher_only = {"title": "T", "publisher": "東京大学"}
        assert lit_search._normalise_csl(with_container, "10.1/x")["venue"] == "Journal"
        assert lit_search._normalise_csl(publisher_only, "10.1/x")["venue"] == ("東京大学")
        assert lit_search._normalise_csl({"title": "T"}, "10.1/x")["venue"] is None

    def test_a_doi_differing_only_in_basic_latin_case_is_the_same(self):
        record = lit_search._normalise_csl(DATACITE_CSL, "10.5281/zenodo.24128012")
        assert record["doi"] == "10.5281/ZENODO.24128012"
        assert record["requested_doi"] == "10.5281/zenodo.24128012"
        assert record["doi_check"] == "same"

    def test_a_different_doi_in_the_record_stays_visible(self):
        record = lit_search._normalise_csl({"title": "T", "DOI": "10.9/other"}, "10.1/x")
        assert record["doi"] == "10.9/other" and record["requested_doi"] == "10.1/x"
        assert record["doi_check"] == "different"

    @pytest.mark.parametrize(
        ("record_doi", "asked"),
        [("10.1000/Ä", "10.1000/ä"), ("10.1000/STRASSE", "10.1000/straße")],
        ids=["umlaut", "sharp-s"],
    )
    def test_a_doi_differing_beyond_basic_latin_case_stays_visible(self, record_doi, asked):
        """Review R34 follow-up: only A-Z match a-z, so these are different DOIs."""
        record = lit_search._normalise_csl({"title": "T", "DOI": record_doi}, asked)
        assert record["doi"] == record_doi and record["doi_check"] == "different"

    def test_a_record_without_its_own_doi_is_not_given_the_doi_asked_for(self):
        """Review finding R39: a supplied DOI must not pass for one the record gave."""
        record = lit_search._normalise_csl({"title": "T"}, "10.1/x")
        assert record["doi"] is None and record["requested_doi"] == "10.1/x"
        assert record["doi_check"] == "absent"

    def test_a_subtitle_is_joined_to_the_title(self):
        raw = {"title": "Main title", "subtitle": ["A subtitle"]}
        assert lit_search._normalise_csl(raw, "10.1/x")["title"] == "Main title: A subtitle"

    def test_the_record_has_the_shape_of_the_other_sources(self):
        record = lit_search._normalise_csl(DATACITE_CSL, "10.5281/zenodo.24128012")
        crossref_shape = lit_search._normalise_crossref(CROSSREF_WORK["message"])
        assert set(crossref_shape) <= set(record)
        assert record["source"] == lit_search.DOI_CSL_SOURCE
        assert record["citation_count"] is None


class TestTargetUrlPercentEscapes:
    """Review finding R38, last part (GPT in Codex, lane astra, 12 Nov 2026): a registered
    target URL with a malformed percent escape is not a usable URL; valid escapes are."""

    @pytest.mark.parametrize(
        "url",
        [
            "https://%/",
            "https://host.example/%ZZ",
            "https://host.example/%",
            "https://ho%2st.example/",
            "https://host.example/a%2",
        ],
    )
    def test_a_malformed_escape_is_refused(self, url):
        assert lit_search._usable_url(url) is False

    @pytest.mark.parametrize(
        "url",
        [
            "https://host.example/a%25b",
            "https://host.example/a%23b",
            "https://host.example/caf%C3%A9",
            "https://host.example/%e2%82%ac",
        ],
    )
    def test_a_valid_escape_is_accepted(self, url):
        assert lit_search._usable_url(url) is True

    def test_a_refused_target_leaves_the_doi_registered_without_a_url(self, reset_pacing):
        doi = "10.1000/bad-escape"
        body = {
            "responseCode": 1,
            "handle": doi,
            "values": [
                {
                    "index": 1,
                    "type": "URL",
                    "data": {"format": "string", "value": "https://host.example/%ZZ"},
                },
            ],
        }
        client = TestDoiExists._answering(200, body)
        result = lit_search.cmd_doi_exists(doi, client)
        assert result["state"] == "registered_no_url" and result["url"] is None

    def test_a_bare_doi_keeps_its_literal_percent(self, reset_pacing):
        doi = "10.1000/a%ZZb"
        seen = []
        client = TestDoiExists._answering(404, {"responseCode": 100, "handle": doi}, seen)
        result = lit_search.cmd_doi_exists(doi, client)
        assert result["state"] == "not_found"
        assert seen[0].url.raw_path.split(b"?")[0].endswith(b"/10.1000/a%25ZZb")
