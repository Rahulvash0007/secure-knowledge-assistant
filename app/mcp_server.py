"""MCP tools. The caller's team comes from the API key on the request, never from an argument."""

from fastapi import FastAPI
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from app.tools import get_document_section as read_section
from app.tools import list_sources as read_sources
from app.tools import search_knowledge as run_search


def mount_mcp(api: FastAPI) -> None:
    mcp = MCPServer("Secure Knowledge Assistant")

    @mcp.tool(name="search_knowledge")
    async def search_knowledge(query: str, top_k: int = 5) -> dict:
        """Search the documents this caller's key is allowed to see."""
        return run_search(api.state.service, api.state.audit, query, top_k)

    @mcp.tool(name="get_document_section")
    async def get_document_section(doc_id: str, section_id: str) -> dict:
        """Return one section. A restricted section looks the same as a missing one."""
        return read_section(api.state.service, api.state.audit, doc_id, section_id)

    @mcp.tool(name="list_sources")
    async def list_sources() -> dict:
        """List the documents and sections visible to this caller's key."""
        return read_sources(api.state.service, api.state.audit)

    http = mcp.streamable_http_app(
        streamable_http_path="/mcp",
        json_response=True,
        stateless_http=True,
        host="0.0.0.0",
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    api.router.routes.extend(http.router.routes)
    api.state.mcp_lifespan = http.router.lifespan_context
