from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-5"
    key_pepper: str = "ska-demo-pepper"
    docs_dir: Path = Path("data/docs")
    keys_path: Path = Path("config/api_keys.json")
    audit_path: Path = Path("logs/audit.jsonl")
    qdrant_path: Path = Path("data/qdrant")
    qdrant_url: str = ""
    embed_model: str = "BAAI/bge-small-en-v1.5"
    rerank_model: str = "Xenova/ms-marco-MiniLM-L-6-v2"
    # Cross-encoder logit. Hits at or below this score are dropped.
    # Left low so borderline handbook sections still reach the grader.
    rerank_min_score: float = -2.0
    refusal: str = (
        "I don't know. I couldn't find an answer to that in the documents available to you."
    )


def get_settings() -> Settings:
    return Settings()
