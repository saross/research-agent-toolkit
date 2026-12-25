"""
Read a scanned PDF with Tesseract, when it has no text of its own.

What comes out is a machine's reading of a picture. A quotation checked
against it is checked against that reading, not against the paper, so the
agents are told to look at the pages themselves.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from .pages import as_pages, draw, read_pdf
from .settings import ProblemError

LONGEST = 3500  # pixels on the longer side: 300 to the inch for A4


def tesseract_version() -> str:
    """Return the version of Tesseract. Raises ProblemError when it isn't installed."""
    program = shutil.which("tesseract")
    if program is None:
        raise ProblemError("reading a scan needs Tesseract (https://tesseract-ocr.github.io/)")
    done = subprocess.run([program, "--version"], capture_output=True, text=True, check=False)
    return (done.stdout or done.stderr).splitlines()[0]


def read_scan(source: Path, language: str, rotate: dict[int, int]) -> list[dict]:
    """
    Return the pages of a scanned PDF as Tesseract reads them.

    Args:
        source: the PDF.
        language: Tesseract's name for the language, such as `eng`.
        rotate: degrees to turn a page before reading it, by page_index.
    """
    tesseract_version()
    count = len(read_pdf("text", source).get("pages", []))
    pages = []
    with tempfile.TemporaryDirectory() as folder:
        picture = Path(folder) / "page.png"
        for number in range(count):
            draw(source, number, picture, LONGEST, rotate=rotate.get(number, 0))
            done = subprocess.run(
                ["tesseract", str(picture), "stdout", "-l", language],
                capture_output=True,
                text=True,
                check=False,
            )
            if done.returncode:
                raise ProblemError(
                    f"Tesseract failed on page_index {number}: {done.stderr.strip()}"
                )
            pages.append({"text": done.stdout, "raised": False})
    return as_pages(pages)
