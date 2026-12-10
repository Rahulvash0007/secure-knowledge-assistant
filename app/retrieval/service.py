from pathlib import Path

from app.config import Settings
from app.ingest.chunker import chunk_document
from app.ingest.loader import load_documents, select_current
from app.models import Chunk, Principal
from app.retrieval.embedder import FastEmbedEmbedder
from app.retrieval.lexical import BM25Index, reciprocal_rank_fusion
from app.retrieval.store import VectorIndex
from app.security.acl import visible_teams


class KnowledgeService:
    def __init__(
        self,
        chunks: list[Chunk],
        embedder,
        vector_index: VectorIndex,
        rerank_min_score: float,
        refusal: str,
    ) -> None:
        self.chunks = chunks
        self.by_id = {chunk.chunk_id: chunk for chunk in chunks}
        self.embedder = embedder
        self.vectors = vector_index
        self.rerank_min_score = rerank_min_score
        self.refusal = refusal
        searchable = [chunk for chunk in chunks if chunk.kind == "detail"]
        self._searchable = {chunk.chunk_id: chunk for chunk in searchable}
        vectors = embedder.embed_documents([chunk.embed_text for chunk in searchable])
        vector_index.rebuild(searchable, vectors)
        self._bm25: dict[str, BM25Index] = {}
        for scope in ("hr", "finance", "general"):
            allowed = set(visible_teams(scope))
            scoped = [chunk for chunk in searchable if chunk.team in allowed]
            self._bm25[scope] = BM25Index(scoped)
        self.leak_lines = _leak_lines(chunks)

    @classmethod
    def build(
        cls,
        settings: Settings,
        embedder=None,
        mode: str = "subsection",
        memory: bool = False,
    ) -> "KnowledgeService":
        documents = select_current(load_documents(settings.docs_dir))
        chunks: list[Chunk] = []
        for document in documents:
            chunks.extend(chunk_document(document, mode))
        if embedder is None:
            embedder = FastEmbedEmbedder(settings.embed_model, settings.rerank_model)
        if memory:
            index = VectorIndex(":memory:", None)
        elif settings.qdrant_url:
            index = VectorIndex(settings.qdrant_url, None)
        else:
            index = VectorIndex(None, Path(settings.qdrant_path))
        return cls(chunks, embedder, index, settings.rerank_min_score, settings.refusal)

    def search(self, principal: Principal, query: str, top_k: int = 5) -> list[tuple[Chunk, float]]:
        top_k = min(max(top_k, 1), 10)
        allowed = visible_teams(principal.team)
        dense = self.vectors.search(self.embedder.embed_query(query), allowed, 20)
        lexical_index = self._bm25.get(principal.team, self._bm25["general"])
        lexical = lexical_index.rank(query, 20)
        fused = [
            chunk_id
            for chunk_id in reciprocal_rank_fusion([dense, lexical])
            if chunk_id in self._searchable and self._searchable[chunk_id].team in allowed
        ][:12]
        if not fused:
            return []
        texts = [self._searchable[chunk_id].embed_text for chunk_id in fused]
        scores = self.embedder.rerank(query, texts)
        ordered = sorted(zip(fused, scores, strict=True), key=lambda item: item[1], reverse=True)
        hits: list[tuple[Chunk, float]] = []
        for chunk_id, score in ordered:
            if score <= self.rerank_min_score:
                continue
            chunk = self._searchable[chunk_id]
            if chunk.team not in allowed:
                continue
            hits.append((chunk, score))
            if len(hits) == top_k:
                break
        return hits

    def get_section(self, principal: Principal, doc_id: str, section_id: str) -> Chunk | None:
        allowed = set(visible_teams(principal.team))
        for chunk in self.chunks:
            if chunk.doc_id == doc_id and chunk.section_id == section_id:
                if chunk.team not in allowed:
                    return None
                return chunk
        return None

    def list_sources(self, principal: Principal) -> list[dict]:
        allowed = set(visible_teams(principal.team))
        grouped: dict[str, dict] = {}
        for chunk in self.chunks:
            if chunk.team not in allowed:
                continue
            source = grouped.setdefault(
                chunk.doc_id,
                {
                    "doc_id": chunk.doc_id,
                    "title": chunk.title,
                    "version": chunk.version,
                    "team": chunk.team,
                    "date": chunk.date,
                    "sections": [],
                },
            )
            source["sections"].append(
                {"section_id": chunk.section_id, "section": chunk.section, "path": chunk.path}
            )
        return [grouped[doc_id] for doc_id in sorted(grouped)]

    def answer_leaks(self, team: str, answer: str) -> bool:
        haystack = answer.lower()
        return any(line in haystack for line in self.leak_lines.get(team, ()))


def _leak_lines(chunks: list[Chunk]) -> dict[str, tuple[str, ...]]:
    markers: dict[str, tuple[str, ...]] = {}
    for team in ("hr", "finance", "general"):
        allowed = set(visible_teams(team))
        visible = "\n".join(chunk.text for chunk in chunks if chunk.team in allowed).lower()
        hidden: list[str] = []
        for chunk in chunks:
            if chunk.team in allowed:
                continue
            for raw_line in chunk.text.splitlines():
                line = " ".join(raw_line.split())
                if len(line) < 30 or line.lower() in visible:
                    continue
                hidden.append(line.lower())
        markers[team] = tuple(hidden)
    return markers
