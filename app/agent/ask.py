import time

from app.agent.graph import build_graph
from app.agent.llm import LLMClient, LLMNotConfigured
from app.audit import AuditLog
from app.context import channel_var
from app.models import Principal
from app.retrieval.service import KnowledgeService


def answer_question(
    service: KnowledgeService,
    llm: LLMClient,
    audit: AuditLog,
    principal: Principal,
    question: str,
    graph=None,
) -> dict:
    started = time.perf_counter()
    compiled = graph or build_graph(service, llm)
    try:
        state = compiled.invoke(
            {
                "question": question,
                "query": question,
                "key_id": principal.key_id,
                "team": principal.team,
                "rewritten": False,
                "excerpts": [],
                "answer": "",
                "citation_ids": [],
                "citations": [],
                "outcome": "",
                "next": "",
            }
        )
    except Exception:
        audit.write(
            key_id=principal.key_id,
            team=principal.team,
            channel=channel_var.get(),
            tool="ask",
            query=question,
            outcome="error",
            latency_ms=(time.perf_counter() - started) * 1000,
        )
        raise
    outcome = state.get("outcome") or "refused"
    citations = list(state.get("citations") or [])
    answer = state.get("answer") or service.refusal
    if outcome != "smalltalk":
        if outcome != "answered" or service.answer_leaks(principal.team, answer):
            outcome = "refused"
            answer = service.refusal
            citations = []
    cited_ids = [f"{item['doc_id']}#{item['section_id']}" for item in citations]
    audit.write(
        key_id=principal.key_id,
        team=principal.team,
        channel=channel_var.get(),
        tool="ask",
        query=question,
        outcome=outcome,
        n_results=len(citations),
        cited_ids=cited_ids,
        latency_ms=(time.perf_counter() - started) * 1000,
    )
    return {"answer": answer, "citations": citations, "outcome": outcome}


__all__ = ["answer_question", "LLMNotConfigured"]
