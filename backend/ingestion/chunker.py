"""
Clause-aware text chunker.
Strategy:
  1. Try to split on numbered/lettered clause headings (e.g. "1.", "Article 2", "Section 3").
  2. Fall back to LangChain RecursiveCharacterTextSplitter for unstructured text.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from langchain_text_splitters import RecursiveCharacterTextSplitter


# Matches typical contract clause headers:
# "1.", "1.1", "Article 2", "Section 3", "CLAUSE 4", "A.", "(a)"
_CLAUSE_HEADER_RE = re.compile(
    r"(?m)^(?:"
    r"(?:Article|Section|Clause|ARTICLE|SECTION|CLAUSE)\s+\d+[\.\d]*"  # Article 1, Section 2.1
    r"|\d+(?:\.\d+)*\."                                                  # 1., 1.1., 2.3.
    r"|[A-Z]\."                                                          # A., B.
    r"|\([a-z]\)"                                                        # (a), (b)
    r")"
)

_FALLBACK_SPLITTER = RecursiveCharacterTextSplitter(
    chunk_size=800,
    chunk_overlap=100,
    separators=["\n\n", "\n", ". ", " "],
)


@dataclass
class TextChunk:
    text: str
    chunk_index: int
    source: str   # "clause" | "fallback"


def chunk_document(text: str, contract_id: str) -> list[TextChunk]:
    """Split a contract text into chunks suitable for embedding."""
    splits = _clause_split(text)

    if len(splits) >= 3:
        # Good clause structure detected
        chunks: list[TextChunk] = []
        for i, s in enumerate(splits):
            s = s.strip()
            if not s:
                continue
            # If a single clause is very long, further split it
            if len(s) > 1200:
                sub = _FALLBACK_SPLITTER.split_text(s)
                for j, sub_chunk in enumerate(sub):
                    chunks.append(TextChunk(text=sub_chunk, chunk_index=len(chunks), source="clause"))
            else:
                chunks.append(TextChunk(text=s, chunk_index=len(chunks), source="clause"))
        return chunks
    else:
        # Fallback: recursive character splitter
        parts = _FALLBACK_SPLITTER.split_text(text)
        return [TextChunk(text=p, chunk_index=i, source="fallback") for i, p in enumerate(parts)]


def _clause_split(text: str) -> list[str]:
    """Split text at clause header boundaries. Returns raw sections."""
    positions = [m.start() for m in _CLAUSE_HEADER_RE.finditer(text)]

    if not positions:
        return [text]

    sections: list[str] = []
    if positions[0] > 0:
        sections.append(text[: positions[0]])

    for i, pos in enumerate(positions):
        end = positions[i + 1] if i + 1 < len(positions) else len(text)
        sections.append(text[pos:end])

    return sections
