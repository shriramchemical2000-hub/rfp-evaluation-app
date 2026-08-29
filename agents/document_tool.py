"""
Document Tool
-------------
Responsibility: extract clean text from an uploaded supplier RFP PDF.
This is a pure extraction utility - it does no judging or scoring.
"""

import fitz  # PyMuPDF


def extract_text_from_pdf(file_bytes: bytes) -> str:
    """
    Extract text from a PDF given as raw bytes (e.g. from a Streamlit
    file_uploader object). Returns the concatenated, whitespace-cleaned
    text of every page.
    """
    text_parts = []
    with fitz.open(stream=file_bytes, filetype="pdf") as doc:
        for page in doc:
            text_parts.append(page.get_text())
    raw_text = "\n".join(text_parts)
    return _clean_text(raw_text)


def _clean_text(text: str) -> str:
    lines = [line.strip() for line in text.splitlines()]
    lines = [line for line in lines if line]  # drop empty lines
    return "\n".join(lines)


def extract_text_from_path(path: str) -> str:
    """Convenience wrapper for extracting from a file on disk (used by tests/seed data)."""
    with open(path, "rb") as f:
        return extract_text_from_pdf(f.read())
