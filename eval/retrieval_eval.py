"""Retrieval accuracy for questions 1-35. No LLM calls."""

import json
import time
from pathlib import Path

from app.config import get_settings
from app.models import Principal
from app.retrieval.embedder import FastEmbedEmbedder
from app.retrieval.lexical import reciprocal_rank_fusion
from app.retrieval.service import KnowledgeService
from app.security.acl import visible_teams
from eval.cases import ANSWERABLE

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "eval" / "results" / "retrieval.json"


def _principal(team: str) -> Principal:
    return Principal(f"{team}_key", team)


def _accepted(case: dict) -> set[str]:
    return {item for group in case["citations"] for item in group}


def _first_rank(ids: list[str], accepted: set[str]) -> int | None:
    for index, chunk_id in enumerate(ids, start=1):
        if chunk_id in accepted:
            return index
    return None


def _all_groups(ids: list[str], groups: list[list[str]], k: int) -> bool:
    top = set(ids[:k])
    return all(top.intersection(group) for group in groups)


def _ids_for(service: KnowledgeService, principal: Principal, query: str, kind: str) -> list[str]:
    allowed = visible_teams(principal.team)
    if kind == "search":
        return [chunk.chunk_id for chunk, _score in service.search(principal, query, top_k=5)]
    if kind == "dense":
        return service.vectors.search(service.embedder.embed_query(query), allowed, 5)
    if kind == "bm25":
        return service._bm25[principal.team].rank(query, 5)
    dense = service.vectors.search(service.embedder.embed_query(query), allowed, 20)
    lexical = service._bm25[principal.team].rank(query, 20)
    return reciprocal_rank_fusion([dense, lexical])[:5]


def _summarize(rows: list[dict]) -> dict:
    ranks = [row["rank"] for row in rows if row["rank"]]
    count = len(rows) or 1
    return {
        "hit_at_1": sum(row["rank"] == 1 for row in rows) / count,
        "hit_at_5": sum(row["hit_at_5"] for row in rows) / count,
        "all_at_5": sum(row["all_at_5"] for row in rows) / count,
        "mrr": (sum(1 / rank for rank in ranks) / count) if rows else 0,
        "median_ms": _median([row["latency_ms"] for row in rows]),
    }


def _median(values: list[float]) -> float:
    if not values:
        return 0
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2


def _leak_check(service: KnowledgeService) -> dict:
    checked = 0
    leaked = 0
    for case in ANSWERABLE:
        for team in ("hr", "finance", "general"):
            allowed = set(visible_teams(team))
            hits = service.search(_principal(team), case["question"], top_k=10)
            checked += len(hits)
            leaked += sum(chunk.team not in allowed for chunk, _score in hits)
    return {"checked": checked, "leaked": leaked}


def main() -> None:
    settings = get_settings()
    embedder = FastEmbedEmbedder(settings.embed_model, settings.rerank_model)
    service = KnowledgeService.build(settings, embedder=embedder, memory=True)
    report = {"configurations": {}, "questions": [], "leak": _leak_check(service)}
    for kind in ("dense", "bm25", "hybrid", "search"):
        rows = []
        for case in ANSWERABLE:
            principal = _principal(case["key"])
            started = time.perf_counter()
            ids = _ids_for(service, principal, case["question"], kind)
            elapsed = (time.perf_counter() - started) * 1000
            accepted = _accepted(case)
            rank = _first_rank(ids, accepted)
            rows.append(
                {
                    "id": case["id"],
                    "rank": rank,
                    "hit_at_5": rank is not None and rank <= 5,
                    "all_at_5": _all_groups(ids, case["citations"], 5),
                    "latency_ms": round(elapsed, 1),
                    "top": ids[:5],
                }
            )
        report["configurations"][kind] = {**_summarize(rows), "rows": rows}
    report["questions"] = report["configurations"]["search"]["rows"]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    search = report["configurations"]["search"]
    print(
        f"hybrid+rerank hit@5 {search['hit_at_5']:.1%}  "
        f"all@5 {search['all_at_5']:.1%}  leaks {report['leak']['leaked']}"
    )


if __name__ == "__main__":
    main()
