import uuid
from pathlib import Path

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, FieldCondition, Filter, MatchAny, PointStruct, VectorParams

from app.models import Chunk

_COLLECTION = "knowledge"


class VectorIndex:
    def __init__(self, location: str | None, path: Path | None) -> None:
        if location == ":memory:":
            self.client = QdrantClient(":memory:")
        elif location:
            self.client = QdrantClient(url=location)
        else:
            assert path is not None
            path.mkdir(parents=True, exist_ok=True)
            self.client = QdrantClient(path=str(path))

    def rebuild(self, chunks: list[Chunk], vectors: list[list[float]]) -> None:
        if not vectors:
            raise ValueError("no vectors to index")
        if self.client.collection_exists(_COLLECTION):
            self.client.delete_collection(_COLLECTION)
        self.client.create_collection(
            _COLLECTION,
            vectors_config=VectorParams(size=len(vectors[0]), distance=Distance.COSINE),
        )
        points = [
            PointStruct(
                id=str(uuid.uuid5(uuid.NAMESPACE_URL, chunk.chunk_id)),
                vector=vector,
                payload={"chunk_id": chunk.chunk_id, "team": chunk.team},
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        self.client.upsert(_COLLECTION, points)

    def search(self, vector: list[float], teams: tuple[str, ...], limit: int) -> list[str]:
        found = self.client.query_points(
            collection_name=_COLLECTION,
            query=vector,
            query_filter=Filter(
                must=[FieldCondition(key="team", match=MatchAny(any=list(teams)))]
            ),
            limit=limit,
        )
        return [point.payload["chunk_id"] for point in found.points if point.payload]
