import re
from pathlib import Path

import yaml

from app.models import Document


def load_documents(docs_dir: Path) -> list[Document]:
    paths = sorted(docs_dir.glob("*.md"))
    if not paths:
        raise FileNotFoundError(f"No markdown documents in {docs_dir}")
    return [_read(path) for path in paths]


def _read(path: Path) -> Document:
    raw = path.read_text(encoding="utf-8")
    if not raw.startswith("---"):
        raise ValueError(f"{path.name} is missing front matter")
    _, front, body = raw.split("---", 2)
    meta = yaml.safe_load(front) or {}
    required = ("title", "doc_id", "team", "date", "version", "status")
    missing = [key for key in required if not meta.get(key)]
    if missing:
        raise ValueError(f"{path.name} is missing {', '.join(missing)}")
    return Document(
        title=str(meta["title"]),
        doc_id=str(meta["doc_id"]),
        team=str(meta["team"]),
        date=str(meta["date"]),
        version=str(meta["version"]),
        status=str(meta["status"]),
        body=body.strip(),
        source=path.name,
    )


def version_key(version: str) -> tuple[int, ...]:
    parts = [int(piece) for piece in re.findall(r"\d+", version)]
    return tuple(parts) or (0,)


def select_current(documents: list[Document]) -> list[Document]:
    """Keep the newest version of each doc_id and drop anything marked superseded."""
    grouped: dict[str, list[Document]] = {}
    for document in documents:
        grouped.setdefault(document.doc_id, []).append(document)
    chosen: list[Document] = []
    for items in grouped.values():
        usable = [item for item in items if not item.status.lower().startswith("superseded")]
        pool = usable or items
        pool.sort(key=lambda item: (version_key(item.version), item.date))
        chosen.append(pool[-1])
    chosen.sort(key=lambda item: item.doc_id)
    return chosen
