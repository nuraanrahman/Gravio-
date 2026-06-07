"""
chunker.py — splits raw text into overlapping DocumentChunk pieces.

Same approach as m2-day1 / capstone: RecursiveCharacterTextSplitter respects
sentence/paragraph boundaries, tiktoken counts tokens, and a leading markdown
heading (## Title) is captured as `section_header` for citations.
"""
import tiktoken
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.models.schemas import DocumentChunk

_enc = tiktoken.get_encoding("cl100k_base")


def chunk_text(
    text: str,
    source_file: str,
    chunk_size: int = 800,
    overlap: int = 100,
) -> list[DocumentChunk]:
    splitter = RecursiveCharacterTextSplitter(
        separators=["\n\n", "\n", ". ", "! ", "? ", ", ", " ", ""],
        chunk_size=chunk_size,
        chunk_overlap=overlap,
        length_function=len,
    )
    raw_chunks = splitter.split_text(text)

    chunks: list[DocumentChunk] = []
    search_from = 0

    for idx, piece in enumerate(raw_chunks):
        char_start = text.find(piece, search_from)
        if char_start == -1:
            char_start = text.find(piece)
        char_end = char_start + len(piece) if char_start != -1 else 0

        section_header = None
        for line in piece.splitlines():
            if line.strip().startswith("#"):
                section_header = line.strip().lstrip("#").strip()
                break

        chunks.append(DocumentChunk(
            text=piece,
            token_count=len(_enc.encode(piece)),
            source_file=source_file,
            chunk_index=idx,
            char_start=max(char_start, 0),
            char_end=max(char_end, 0),
            section_header=section_header,
        ))

        if char_start != -1:
            search_from = char_start + max(1, len(piece) - overlap)

    return chunks
