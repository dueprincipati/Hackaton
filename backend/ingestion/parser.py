"""
Parse PDF and DOCX files into plain text + metadata dict.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import TypedDict


class ParsedDocument(TypedDict):
    text: str
    page_count: int
    filename: str
    format: str  # "pdf" | "docx"


def parse_file(file_path: str) -> ParsedDocument:
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix == ".pdf":
        return _parse_pdf(path)
    elif suffix == ".docx":
        return _parse_docx(path)
    else:
        raise ValueError(f"Unsupported file format: {suffix}")


def _parse_pdf(path: Path) -> ParsedDocument:
    import fitz  # PyMuPDF

    doc = fitz.open(str(path))
    pages: list[str] = []

    for page in doc:
        pages.append(page.get_text("text"))

    doc.close()
    full_text = "\n\n".join(pages)

    return ParsedDocument(
        text=_normalise(full_text),
        page_count=len(pages),
        filename=path.name,
        format="pdf",
    )


def _parse_docx(path: Path) -> ParsedDocument:
    from docx import Document

    doc = Document(str(path))
    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]

    return ParsedDocument(
        text=_normalise("\n\n".join(paragraphs)),
        page_count=0,   # DOCX has no fixed page count
        filename=path.name,
        format="docx",
    )


def _normalise(text: str) -> str:
    """Remove excessive whitespace while preserving paragraph separators."""
    text = re.sub(r"\r\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()
