import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.agent.ask import answer_question
from app.agent.graph import build_graph
from app.agent.llm import LLMClient, LLMNotConfigured
from app.audit import AuditLog
from app.config import Settings, get_settings
from app.context import channel_var, principal_var, request_id_var
from app.models import NOT_FOUND
from app.retrieval.service import KnowledgeService
from app.security.auth import KeyStore
from app.tools import get_document_section, list_sources, search_knowledge

logger = logging.getLogger("ska")

_OPEN = {"/healthz", "/docs", "/openapi.json", "/redoc"}


class AskBody(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


class SearchBody(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=10)


def create_app(settings: Settings | None = None, service: KnowledgeService | None = None):
    settings = settings or get_settings()
    audit = AuditLog(settings.audit_path)
    keys = KeyStore(settings.keys_path, settings.key_pepper)
    api = FastAPI(title="Secure Knowledge Assistant")

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        api.state.settings = settings
        api.state.audit = audit
        api.state.keys = keys
        api.state.service = service or KnowledgeService.build(settings)
        api.state.llm = LLMClient(settings)
        api.state.graph = build_graph(api.state.service, api.state.llm)
        mcp_lifespan = getattr(api.state, "mcp_lifespan", None)
        if mcp_lifespan is not None:
            async with mcp_lifespan(api):
                yield
        else:
            yield

    api.router.lifespan_context = lifespan

    @api.get("/healthz")
    def healthz() -> dict:
        return {"status": "ok"}

    @api.post("/ask")
    def ask(body: AskBody):
        principal = principal_var.get()
        assert principal is not None
        try:
            result = answer_question(
                api.state.service,
                api.state.llm,
                audit,
                principal,
                body.question,
                graph=api.state.graph,
            )
        except LLMNotConfigured as exc:
            raise HTTPException(status_code=503, detail="The answer service is not configured.") from exc
        except Exception as exc:
            logger.exception("ask failed")
            raise HTTPException(
                status_code=502, detail="The assistant could not complete the request."
            ) from exc
        return {"answer": result["answer"], "citations": result["citations"]}

    @api.post("/search")
    def search(body: SearchBody) -> dict:
        return search_knowledge(api.state.service, audit, body.query, body.top_k)

    @api.get("/documents/{doc_id}/sections/{section_id}")
    def section(doc_id: str, section_id: str):
        payload = get_document_section(api.state.service, audit, doc_id, section_id)
        if not payload["found"]:
            return JSONResponse(status_code=404, content={"detail": NOT_FOUND})
        return {key: value for key, value in payload.items() if key not in {"found", "message"}}

    @api.get("/sources")
    def sources() -> dict:
        return list_sources(api.state.service, audit)

    from app.mcp_server import mount_mcp

    mount_mcp(api)
    return _Auth(api, keys, audit)


class _Auth:
    def __init__(self, app: FastAPI, keys: KeyStore, audit: AuditLog) -> None:
        self.app = app
        self.keys = keys
        self.audit = audit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        if path in _OPEN or path.startswith("/docs"):
            await self.app(scope, receive, send)
            return
        started = time.perf_counter()
        request_id = str(uuid.uuid4())
        headers = {name.decode().lower(): value.decode() for name, value in scope.get("headers", [])}
        raw = headers.get("x-api-key")
        if not raw:
            authorization = headers.get("authorization", "")
            if authorization.lower().startswith("bearer "):
                raw = authorization[7:].strip()
        decision = self.keys.verify(raw)
        request_token = request_id_var.set(request_id)
        principal_token = principal_var.set(decision.principal)
        channel_token = channel_var.set("mcp" if path.startswith("/mcp") else "rest")

        async def send_with_id(message):
            if message["type"] == "http.response.start":
                header_list = list(message.get("headers") or [])
                header_list.append((b"x-request-id", request_id.encode()))
                message = {**message, "headers": header_list}
            await send(message)

        try:
            if decision.principal is None:
                self.audit.write(
                    key_id=decision.key_id,
                    team="",
                    channel=channel_var.get(),
                    tool=_tool_for(path),
                    query="",
                    outcome="unauthorized",
                    latency_ms=(time.perf_counter() - started) * 1000,
                )
                body = b'{"detail":"Unauthorized"}'
                await send_with_id(
                    {
                        "type": "http.response.start",
                        "status": 401,
                        "headers": [
                            (b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode()),
                        ],
                    }
                )
                await send({"type": "http.response.body", "body": body})
                return
            await self.app(scope, receive, send_with_id)
        finally:
            request_id_var.reset(request_token)
            principal_var.reset(principal_token)
            channel_var.reset(channel_token)


def _tool_for(path: str) -> str:
    if path.startswith("/ask"):
        return "ask"
    if path.startswith("/search"):
        return "search_knowledge"
    if path.startswith("/sources"):
        return "list_sources"
    if path.startswith("/documents"):
        return "get_document_section"
    if path.startswith("/mcp"):
        return "mcp"
    return "http"


app = create_app()
