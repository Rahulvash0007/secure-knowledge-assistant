"""Compare chapter chunks and subsection chunks on handbook questions 15-35."""

import json
import re
import time
from pathlib import Path

from app.config import get_settings
from app.models import Principal
from app.retrieval.embedder import FastEmbedEmbedder
from app.retrieval.service import KnowledgeService
from eval.cases import ANSWERABLE

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "eval" / "results" / "chunking.json"


def _group_covered(hits, group: list[str], mode: str) -> bool:
    for chunk, _score in hits:
        if chunk.chunk_id in group:
            return True
        for item in group:
            if not item.startswith("all-employee-handbook#"):
                continue
            number = item.split("#", 1)[1].split("-", 1)[0]
            if re.match(rf"^{re.escape(number)}\.", chunk.section):
                return True
    return False


def _score(service: KnowledgeService, cases: list[dict], mode: str) -> dict:
    chapter_hits = 0
    subsection_hits = 0
    sizes = []
    rows = []
    for case in cases:
        hits = service.search(Principal("general_key", "general"), case["question"], top_k=5)
        section_ids = [chunk.section_id for chunk, _score in hits]
        covered = all(_group_covered(hits, group, mode) for group in case["citations"])
        exact = all(
            any(chunk.chunk_id in group for chunk, _score in hits) for group in case["citations"]
        )
        chapter_hits += covered
        subsection_hits += exact
        rows.append({"id": case["id"], "chapter": covered, "subsection": exact, "top": section_ids})
    for chunk in service.chunks:
        if chunk.doc_id == "all-employee-handbook" and chunk.kind == "detail":
            sizes.append(len(chunk.text.split()))
    count = len(cases) or 1
    return {
        "avg_words": round(sum(sizes) / len(sizes), 1) if sizes else 0,
        "chapter_at_5": chapter_hits / count,
        "subsection_at_5": subsection_hits / count,
        "rows": rows,
    }


def main() -> None:
    settings = get_settings()
    embedder = FastEmbedEmbedder(settings.embed_model, settings.rerank_model)
    cases = [case for case in ANSWERABLE if case["part"] in {"B", "C"}]
    started = time.perf_counter()
    subsection = KnowledgeService.build(settings, embedder=embedder, mode="subsection", memory=True)
    chapter = KnowledgeService.build(settings, embedder=embedder, mode="chapter", memory=True)
    report = {
        "questions": [case["id"] for case in cases],
        "subsection": _score(subsection, cases, "subsection"),
        "chapter": _score(chapter, cases, "chapter"),
        "seconds": round(time.perf_counter() - started, 1),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        "chapter",
        f"{report['chapter']['chapter_at_5']:.1%}",
        "subsection-id",
        f"{report['subsection']['subsection_at_5']:.1%}",
    )


if __name__ == "__main__":
    main()
