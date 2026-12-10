from dataclasses import dataclass


NOT_FOUND = "No matching document or section was found."


@dataclass(frozen=True)
class Document:
    title: str
    doc_id: str
    team: str
    date: str
    version: str
    status: str
    body: str
    source: str


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    doc_id: str
    title: str
    team: str
    date: str
    version: str
    section_id: str
    section: str
    path: str
    text: str
    kind: str

    @property
    def embed_text(self) -> str:
        return f"{self.title} > {self.path}\n\n{self.text}"

    def citation(self) -> dict:
        return {
            "doc_id": self.doc_id,
            "title": self.title,
            "version": self.version,
            "section_id": self.section_id,
            "section": self.section,
        }

    def search_hit(self, score: float) -> dict:
        snippet = self.text.strip()
        if len(snippet) > 500:
            snippet = snippet[:500].rstrip() + "…"
        return {
            **self.citation(),
            "date": self.date,
            "score": round(score, 4),
            "snippet": snippet,
        }


@dataclass(frozen=True)
class Principal:
    key_id: str
    team: str


@dataclass(frozen=True)
class AuthDecision:
    principal: Principal | None
    failure: str | None
    key_id: str | None
