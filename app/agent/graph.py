from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from app.agent.prompts import GENERATE_SYSTEM, GRADE_SYSTEM, REWRITE_SYSTEM, ROUTE_SYSTEM, SMALLTALK_SYSTEM
from app.models import Principal
from app.retrieval.service import KnowledgeService


class RouteDecision(BaseModel):
    kind: str = Field(pattern="^(knowledge|smalltalk)$")


class GradeDecision(BaseModel):
    relevant: bool


class RewriteDecision(BaseModel):
    query: str


class GeneratedAnswer(BaseModel):
    answer: str
    citations: list[str]


class SmalltalkReply(BaseModel):
    answer: str


class AgentState(TypedDict, total=False):
    question: str
    query: str
    key_id: str
    team: str
    rewritten: bool
    excerpts: list[dict]
    answer: str
    citation_ids: list[str]
    citations: list[dict]
    outcome: str
    next: str


def build_graph(service: KnowledgeService, llm):
    refusal = service_refusal(service)

    def route(state: AgentState) -> dict:
        decision = llm.parse(
            RouteDecision,
            ROUTE_SYSTEM,
            state["question"],
            max_tokens=80,
        )
        kind = decision.kind
        if kind not in {"knowledge", "smalltalk"}:
            kind = "knowledge"
        return {"next": kind}

    def retrieve(state: AgentState) -> dict:
        principal = Principal(state["key_id"], state["team"])
        hits = service.search(principal, state["query"], top_k=5)
        excerpts = []
        for index, (chunk, score) in enumerate(hits, start=1):
            excerpts.append(
                {
                    "label": f"S{index}",
                    "chunk_id": chunk.chunk_id,
                    "score": score,
                    "text": chunk.text,
                    "citation": chunk.citation(),
                }
            )
        return {"excerpts": excerpts}

    def grade(state: AgentState) -> dict:
        if not state.get("excerpts"):
            return {"next": "refuse" if state.get("rewritten") else "rewrite"}
        packed = _pack(state["excerpts"])
        decision = llm.parse(
            GradeDecision,
            GRADE_SYSTEM,
            f"Question: {state['question']}\n\nExcerpts:\n{packed}",
            max_tokens=80,
        )
        if decision.relevant:
            return {"next": "generate"}
        return {"next": "refuse" if state.get("rewritten") else "rewrite"}

    def rewrite(state: AgentState) -> dict:
        decision = llm.parse(
            RewriteDecision,
            REWRITE_SYSTEM,
            state["question"],
            max_tokens=120,
        )
        query = decision.query.strip() or state["question"]
        return {"query": query, "rewritten": True}

    def generate(state: AgentState) -> dict:
        packed = _pack(state["excerpts"])
        decision = llm.parse(
            GeneratedAnswer,
            GENERATE_SYSTEM,
            f"Question: {state['question']}\n\nExcerpts:\n{packed}",
            max_tokens=700,
        )
        return {"answer": decision.answer.strip(), "citation_ids": decision.citations}

    def validate(state: AgentState) -> dict:
        excerpts = state.get("excerpts") or []
        by_label = {item["label"]: item for item in excerpts}
        by_chunk = {item["chunk_id"]: item for item in excerpts}
        chosen = []
        for raw in state.get("citation_ids") or []:
            token = raw.strip().strip("[]")
            item = by_label.get(token) or by_chunk.get(token)
            if item is None or item in chosen:
                if item is None:
                    return {"next": "refuse"}
                continue
            chosen.append(item)
        answer = (state.get("answer") or "").strip()
        if not answer or not chosen:
            return {"next": "refuse"}
        if service.answer_leaks(state["team"], answer):
            return {"next": "refuse"}
        return {
            "next": "done",
            "outcome": "answered",
            "citations": [item["citation"] for item in chosen],
            "answer": answer,
        }

    def refuse(state: AgentState) -> dict:
        return {
            "answer": refusal,
            "citations": [],
            "citation_ids": [],
            "outcome": "refused",
            "next": "done",
        }

    def smalltalk(state: AgentState) -> dict:
        decision = llm.parse(SmalltalkReply, SMALLTALK_SYSTEM, state["question"], max_tokens=80)
        answer = decision.answer.strip()
        return {"answer": answer, "citations": [], "outcome": "smalltalk", "next": "done"}

    graph = StateGraph(AgentState)
    graph.add_node("route", route)
    graph.add_node("retrieve", retrieve)
    graph.add_node("grade", grade)
    graph.add_node("rewrite", rewrite)
    graph.add_node("generate", generate)
    graph.add_node("validate", validate)
    graph.add_node("refuse", refuse)
    graph.add_node("smalltalk", smalltalk)
    graph.add_edge(START, "route")
    graph.add_conditional_edges("route", lambda state: state["next"], {"knowledge": "retrieve", "smalltalk": "smalltalk"})
    graph.add_edge("retrieve", "grade")
    graph.add_conditional_edges(
        "grade",
        lambda state: state["next"],
        {"generate": "generate", "rewrite": "rewrite", "refuse": "refuse"},
    )
    graph.add_edge("rewrite", "retrieve")
    graph.add_edge("generate", "validate")
    graph.add_conditional_edges("validate", lambda state: state["next"], {"done": END, "refuse": "refuse"})
    graph.add_edge("refuse", END)
    graph.add_edge("smalltalk", END)
    return graph.compile()


def service_refusal(service: KnowledgeService) -> str:
    settings_refusal = getattr(service, "refusal", None)
    return settings_refusal or (
        "I don't know. I couldn't find an answer to that in the documents available to you."
    )


def _pack(excerpts: list[dict]) -> str:
    blocks = []
    for item in excerpts:
        cite = item["citation"]
        blocks.append(
            f"[{item['label']}] {cite['title']} > {cite['section']} ({item['chunk_id']})\n{item['text']}"
        )
    return "\n\n".join(blocks)
