"""
pdf_parser.py — extracts plain text from uploaded PDF files so they can flow
through the same chunk → embed → store pipeline as pasted text.
"""
from io import BytesIO

from pypdf import PdfReader


def extract_text_from_pdf(file_bytes: bytes) -> str:
    """Concatenates per-page text. Raises ValueError if the PDF has no extractable text."""
    reader = PdfReader(BytesIO(file_bytes))
    pages = [page.extract_text() or "" for page in reader.pages]
    text = "\n\n".join(p.strip() for p in pages if p.strip())
    if not text.strip():
        raise ValueError("No extractable text found in PDF (it may be scanned/image-only)")
    return text
