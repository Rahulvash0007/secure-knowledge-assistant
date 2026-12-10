import math
import re


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


class HashingEmbedder:
    """Deterministic stand-in for tests. Production uses FastEmbedEmbedder."""

    dim = 256

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)

    def rerank(self, query: str, texts: list[str]) -> list[float]:
        wanted = set(_tokens(query))
        scores = []
        for text in texts:
            overlap = len(wanted & set(_tokens(text)))
            scores.append(overlap / (len(wanted) or 1))
        return scores

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * self.dim
        for token in _tokens(text):
            vector[hash(token) % self.dim] += 1.0
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]


class FastEmbedEmbedder:
    def __init__(self, embed_model: str, rerank_model: str) -> None:
        from fastembed import TextEmbedding
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        self.model = TextEmbedding(embed_model)
        self.reranker = TextCrossEncoder(rerank_model)
        probe = next(self.model.embed(["dimension probe"]))
        self.dim = len(probe)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [vector.tolist() for vector in self.model.embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        return next(self.model.query_embed([text])).tolist()

    def rerank(self, query: str, texts: list[str]) -> list[float]:
        scores = []
        for item in self.reranker.rerank(query, texts):
            if isinstance(item, (int, float)):
                scores.append(float(item))
            else:
                scores.append(float(getattr(item, "score")))
        return scores
