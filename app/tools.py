import time

from app.audit import AuditLog
from app.context import channel_var, current_principal
from app.models import NOT_FOUND, Principal
from app.retrieval.service import KnowledgeService


class ToolError(Exception):
    def __init__(self, message: str, status_code: int) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def require_principal() -> Principal:
    principal = current_principal()
    if principal is None:
        raise ToolError("Unauthorized", 401)
    return principal


def search_knowledge(
    service: KnowledgeService,
    audit: AuditLog,
    query: str,
    top_k: int = 5,
) -> dict:
    started = time.perf_counter()
    principal = require_principal()
    hits = service.search(principal, query, top_k)
    payload = {
        "results": [chunk.search_hit(score) for chunk, score in hits],
    }
    if not hits:
        payload["message"] = NOT_FOUND
    audit.write(
        key_id=principal.key_id,
        team=principal.team,
        channel=channel_var.get(),
        tool="search_knowledge",
        query=query,
        outcome="ok" if hits else "not_found",
        n_results=len(hits),
        latency_ms=(time.perf_counter() - started) * 1000,
    )
    return payload


def get_document_section(
    service: KnowledgeService,
    audit: AuditLog,
    doc_id: str,
    section_id: str,
) -> dict:
    started = time.perf_counter()
    principal = require_principal()
    chunk = service.get_section(principal, doc_id, section_id)
    found = chunk is not None
    audit.write(
        key_id=principal.key_id,
        team=principal.team,
        channel=channel_var.get(),
        tool="get_document_section",
        query=f"{doc_id}#{section_id}",
        outcome="ok" if found else "not_found",
        n_results=1 if found else 0,
        latency_ms=(time.perf_counter() - started) * 1000,
    )
    if chunk is None:
        return {"found": False, "message": NOT_FOUND}
    return {
        "found": True,
        "message": "",
        **chunk.citation(),
        "date": chunk.date,
        "path": chunk.path,
        "text": chunk.text,
    }


def list_sources(service: KnowledgeService, audit: AuditLog) -> dict:
    started = time.perf_counter()
    principal = require_principal()
    documents = service.list_sources(principal)
    audit.write(
        key_id=principal.key_id,
        team=principal.team,
        channel=channel_var.get(),
        tool="list_sources",
        query="",
        outcome="ok",
        n_results=len(documents),
        latency_ms=(time.perf_counter() - started) * 1000,
    )
    return {"documents": documents}
