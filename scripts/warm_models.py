"""Download the embedding and reranker weights so the image starts without a network."""

from app.config import get_settings
from app.retrieval.embedder import FastEmbedEmbedder


def main() -> None:
    settings = get_settings()
    FastEmbedEmbedder(settings.embed_model, settings.rerank_model)
    print(f"cached {settings.embed_model} and {settings.rerank_model}")


if __name__ == "__main__":
    main()
