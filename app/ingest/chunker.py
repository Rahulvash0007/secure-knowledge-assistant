import re

from app.models import Chunk, Document

_SUMMARY = ("glossary", "frequently asked", "appendix", "appendices")


def slugify(heading: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", heading.lower()).strip("-")
    return slug or "section"


def is_summary_chapter(heading: str) -> bool:
    text = heading.lower()
    return any(marker in text for marker in _SUMMARY)


def chunk_document(document: Document, mode: str = "subsection") -> list[Chunk]:
    if mode not in {"subsection", "chapter"}:
        raise ValueError(f"unknown chunk mode {mode}")
    blocks = _blocks(document.body)
    if mode == "chapter":
        return _chapters(document, blocks)
    return _subsections(document, blocks)


def _blocks(body: str) -> list[tuple[str | None, str | None, str]]:
    """Return (h2, h3, text) runs. h3 is None for text that sits directly under a chapter."""
    h2: str | None = None
    h3: str | None = None
    buffer: list[str] = []
    blocks: list[tuple[str | None, str | None, str]] = []

    def flush() -> None:
        nonlocal buffer
        if h2 is not None:
            blocks.append((h2, h3, "\n".join(buffer).strip()))
        buffer = []

    for line in body.splitlines():
        if line.startswith("### "):
            flush()
            h3 = line[4:].strip()
        elif line.startswith("## "):
            flush()
            h2 = line[3:].strip()
            h3 = None
        elif line.startswith("# "):
            flush()
            h2 = None
            h3 = None
        else:
            buffer.append(line)
    flush()
    return blocks


def _subsections(document: Document, blocks: list[tuple[str | None, str | None, str]]) -> list[Chunk]:
    by_chapter: dict[str, list[tuple[str | None, str]]] = {}
    order: list[str] = []
    for h2, h3, text in blocks:
        if h2 is None:
            continue
        if h2 not in by_chapter:
            by_chapter[h2] = []
            order.append(h2)
        by_chapter[h2].append((h3, text))

    chunks: list[Chunk] = []
    for h2 in order:
        parts = by_chapter[h2]
        children = [(h3, text) for h3, text in parts if h3]
        intro = "\n\n".join(text for h3, text in parts if h3 is None and text)
        if not children:
            body = intro or "\n\n".join(text for _, text in parts if text)
            chunks.append(_make(document, h2, h2, body, is_summary_chapter(h2)))
            continue
        for h3, text in children:
            body = f"{intro}\n\n{text}".strip() if intro else text
            chunks.append(_make(document, h3, f"{h2} > {h3}", body, is_summary_chapter(h2)))
    return _unique(chunks)


def _chapters(document: Document, blocks: list[tuple[str | None, str | None, str]]) -> list[Chunk]:
    grouped: dict[str, list[str]] = {}
    order: list[str] = []
    for h2, h3, text in blocks:
        if h2 is None:
            continue
        if h2 not in grouped:
            grouped[h2] = []
            order.append(h2)
        if h3:
            grouped[h2].append(f"### {h3}\n\n{text}".strip())
        elif text:
            grouped[h2].append(text)
    return _unique(
        [
            _make(document, h2, h2, "\n\n".join(grouped[h2]).strip(), is_summary_chapter(h2))
            for h2 in order
        ]
    )


def _make(document: Document, section: str, path: str, text: str, summary: bool) -> Chunk:
    section_id = slugify(section)
    return Chunk(
        chunk_id=f"{document.doc_id}#{section_id}",
        doc_id=document.doc_id,
        title=document.title,
        team=document.team,
        date=document.date,
        version=document.version,
        section_id=section_id,
        section=section,
        path=path,
        text=text.strip(),
        kind="summary" if summary else "detail",
    )


def _unique(chunks: list[Chunk]) -> list[Chunk]:
    seen: dict[str, int] = {}
    unique: list[Chunk] = []
    for chunk in chunks:
        count = seen.get(chunk.section_id, 0) + 1
        seen[chunk.section_id] = count
        if count == 1:
            unique.append(chunk)
            continue
        section_id = f"{chunk.section_id}-{count}"
        unique.append(
            Chunk(
                chunk_id=f"{chunk.doc_id}#{section_id}",
                doc_id=chunk.doc_id,
                title=chunk.title,
                team=chunk.team,
                date=chunk.date,
                version=chunk.version,
                section_id=section_id,
                section=chunk.section,
                path=chunk.path,
                text=chunk.text,
                kind=chunk.kind,
            )
        )
    return unique
