import re
from collections import defaultdict

from rank_bm25 import BM25Okapi

from app.models import Chunk


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


class BM25Index:
    def __init__(self, chunks: list[Chunk]) -> None:
        self.chunks = chunks
        corpus = [tokenize(chunk.embed_text) for chunk in chunks]
        self.engine = BM25Okapi(corpus) if corpus else None

    def rank(self, query: str, limit: int) -> list[str]:
        if self.engine is None or not self.chunks:
            return []
        scores = self.engine.get_scores(tokenize(query))
        ranked = sorted(range(len(scores)), key=lambda index: scores[index], reverse=True)
        return [self.chunks[index].chunk_id for index in ranked[:limit] if scores[index] > 0]


def reciprocal_rank_fusion(rankings: list[list[str]], k: int = 60) -> list[str]:
    scores: dict[str, float] = defaultdict(float)
    for ranking in rankings:
        for position, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] += 1.0 / (k + position)
    return sorted(scores, key=scores.__getitem__, reverse=True)
