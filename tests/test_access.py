from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api import create_app
from app.config import Settings
from app.ingest.chunker import chunk_document, slugify
from app.ingest.loader import load_documents, select_current
from app.retrieval.embedder import HashingEmbedder
from app.retrieval.service import KnowledgeService

ROOT = Path(__file__).resolve().parents[1]
HR = {"X-API-Key": "ska_demo_hr_4mQ8vL2nXc7p"}
FINANCE = {"X-API-Key": "ska_demo_finance_6kR3wT9bHd1y"}
GENERAL = {"X-API-Key": "ska_demo_general_8pN5cJ2sWf4a"}
REVOKED = {"X-API-Key": "ska_demo_revoked_1qZ7eM6uBg3k"}


@pytest.fixture(scope="session")
def settings(tmp_path_factory) -> Settings:
    return Settings(
        docs_dir=ROOT / "data" / "docs",
        keys_path=ROOT / "config" / "api_keys.json",
        audit_path=tmp_path_factory.mktemp("logs") / "audit.jsonl",
        key_pepper="ska-demo-pepper",
        qdrant_path=tmp_path_factory.mktemp("qdrant"),
        anthropic_api_key="",
        gemini_api_key="",
    )


@pytest.fixture(scope="session")
def service(settings: Settings) -> KnowledgeService:
    return KnowledgeService.build(settings, embedder=HashingEmbedder(), memory=True)


@pytest.fixture(scope="session")
def client(settings: Settings, service: KnowledgeService) -> TestClient:
    application = create_app(settings, service)
    with TestClient(application) as test_client:
        yield test_client


def test_slug_matches_handbook_subsection():
    assert slugify("5.3 Working from Another Location") == "5-3-working-from-another-location"


def test_superseded_leave_policy_is_dropped(settings: Settings):
    current = select_current(load_documents(settings.docs_dir))
    leave = [doc for doc in current if doc.doc_id == "hr-leave-policy"]
    assert len(leave) == 1
    assert leave[0].version == "2.0"
    chunks = chunk_document(leave[0])
    annual = next(chunk for chunk in chunks if chunk.section_id == "annual-leave")
    assert "24 days" in annual.text
    assert "20 days" not in annual.text


def test_summary_chapters_are_tagged(settings: Settings):
    handbook = next(
        doc for doc in select_current(load_documents(settings.docs_dir)) if doc.doc_id == "all-employee-handbook"
    )
    chunks = chunk_document(handbook)
    glossary = [chunk for chunk in chunks if "glossary" in chunk.path.lower()]
    assert glossary
    assert all(chunk.kind == "summary" for chunk in glossary)
    remote = next(chunk for chunk in chunks if chunk.section_id == "5-3-working-from-another-location")
    assert remote.kind == "detail"


def test_health_is_open(client: TestClient):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_missing_invalid_and_revoked_keys_are_identical(client: TestClient):
    missing = client.post("/ask", json={"question": "office hours"})
    invalid = client.post("/ask", json={"question": "office hours"}, headers={"X-API-Key": "ska_not_a_real_key_000"})
    revoked = client.post("/ask", json={"question": "office hours"}, headers=REVOKED)
    assert missing.status_code == invalid.status_code == revoked.status_code == 401
    assert missing.content == invalid.content == revoked.content == b'{"detail":"Unauthorized"}'
    assert missing.headers["x-request-id"]


def test_restricted_and_missing_sections_match(client: TestClient):
    hidden = client.get("/documents/hr-salary-bands/sections/band-structure", headers=FINANCE)
    missing = client.get("/documents/hr-made-up-doc/sections/made-up-section", headers=FINANCE)
    assert hidden.status_code == missing.status_code == 404
    assert hidden.content == missing.content
    assert b"salary" not in hidden.content.lower()
    assert b"90" not in hidden.content


def test_hr_can_read_salary_bands(client: TestClient):
    response = client.get("/documents/hr-salary-bands/sections/band-structure", headers=HR)
    assert response.status_code == 200
    assert "90,000 to 130,000" in response.json()["text"]


def test_finance_search_does_not_reveal_hr_documents(client: TestClient, service: KnowledgeService):
    response = client.post("/search", json={"query": "salary bands", "top_k": 10}, headers=FINANCE)
    assert response.status_code == 200
    body = response.text.lower()
    assert "hr-salary-bands" not in body
    assert "90,000" not in body
    assert "verbal warning" not in body
    for chunk, _score in service.search(service_principal("finance"), "salary bands", top_k=10):
        assert chunk.team != "hr"


def test_source_counts_and_latest_leave_policy(client: TestClient):
    general = client.get("/sources", headers=GENERAL).json()["documents"]
    finance = client.get("/sources", headers=FINANCE).json()["documents"]
    hr = client.get("/sources", headers=HR).json()["documents"]
    assert len(general) == 5
    assert len(finance) == 8
    assert len(hr) == 8
    assert {doc["doc_id"] for doc in general}.isdisjoint({"hr-salary-bands", "finance-expense-policy"})
    leave = next(doc for doc in hr if doc["doc_id"] == "hr-leave-policy")
    assert leave["version"] == "2.0"
    titles = " ".join(doc["title"] for doc in general).lower()
    assert "salary" not in titles
    assert "expense" not in titles


def test_mcp_rejects_a_missing_key(client: TestClient):
    response = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
    )
    assert response.status_code == 401
    assert response.content == b'{"detail":"Unauthorized"}'


def test_annual_leave_is_retrieved_for_hr(service: KnowledgeService):
    hits = service.search(service_principal("hr"), "How many days of annual leave do employees get?")
    ids = [chunk.chunk_id for chunk, _score in hits]
    assert "hr-leave-policy#annual-leave" in ids


def test_audit_log_has_no_raw_key(client: TestClient, settings: Settings):
    client.post("/search", json={"query": "office hours ska_demo_hr_4mQ8vL2nXc7p"}, headers=GENERAL)
    text = settings.audit_path.read_text(encoding="utf-8")
    assert "ska_demo_hr_4mQ8vL2nXc7p" not in text
    assert "[redacted-key]" in text
    assert "90,000" not in text


def service_principal(team: str):
    from app.models import Principal

    return Principal(f"{team}_key", team)
