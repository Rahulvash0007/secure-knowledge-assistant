# Secure Knowledge Assistant

An assistant that answers employee questions from company documents. Every answer cites the section it came from. Each team only sees its own documents, and that rule is enforced in server code. When the documents do not contain the answer, the reply is one fixed sentence, whether the answer is missing or restricted.

It is both an MCP server Claude can call and an HTTP API for company apps.

## Run it

```bash
cp .env.example .env
# Set GEMINI_API_KEY if you want POST /ask. Search, sections, and sources work without it.
docker compose up --build
curl localhost:8000/healthz
```

The first build downloads the embedding and reranker models. After that, `docker compose up` is enough.

Ask with a demo key:

```bash
curl -s localhost:8000/ask \
  -H "X-API-Key: ska_demo_hr_4mQ8vL2nXc7p" \
  -H "Content-Type: application/json" \
  -d '{"question": "How many days of annual leave do employees get?"}'
```

The same question with the general key returns the standard refusal and no citations.

`./scripts/demo.sh` walks the recording: a cited answer, a refusal, a cross-team search, identical not-found bodies, a revoked key, and the source counts.

### Demo keys

These are published so a reviewer can call the API. Only HMAC-SHA256 hashes are stored, in `config/api_keys.json`, using the pepper `ska-demo-pepper`.

| Key id | Team | Sees | Raw key |
| --- | --- | --- | --- |
| `hr_key` | hr | HR and shared documents | `ska_demo_hr_4mQ8vL2nXc7p` |
| `finance_key` | finance | Finance and shared documents | `ska_demo_finance_6kR3wT9bHd1y` |
| `general_key` | general | shared documents only | `ska_demo_general_8pN5cJ2sWf4a` |
| `revoked_key` | finance | nothing | `ska_demo_revoked_1qZ7eM6uBg3k` |

Create or revoke a key without restarting:

```bash
docker compose exec assistant python -m scripts.manage_keys create --key-id alice --team finance
docker compose exec assistant python -m scripts.manage_keys revoke --key-id alice
```

The raw key is printed once.

## Claude (MCP)

The server is at `http://localhost:8000/mcp`. The key is a header. The tools do not take a team argument.

```bash
claude mcp add --transport http knowledge http://localhost:8000/mcp \
  --header "X-API-Key: ska_demo_finance_6kR3wT9bHd1y"
```

| Tool | Arguments | Returns |
| --- | --- | --- |
| `search_knowledge` | `query`, `top_k` (1-10, default 5) | matching sections, or the standard not-found message |
| `get_document_section` | `doc_id`, `section_id` | the section text, or the same not-found message for a restricted or missing section |
| `list_sources` | none | documents the key can see, latest version only, and their sections |

## HTTP API

Every route except `/healthz` and `/docs` requires `X-API-Key` or `Authorization: Bearer`. A missing, wrong, or revoked key is `401 {"detail":"Unauthorized"}`.

| Method and path | Purpose |
| --- | --- |
| `POST /ask` | LangGraph answer with citations, or the standard refusal |
| `POST /search` | same search as the MCP tool |
| `GET /documents/{doc_id}/sections/{section_id}` | one section; restricted and missing are both 404 with the same body |
| `GET /sources` | documents visible to this key |
| `POST /mcp` | MCP endpoint |
| `GET /healthz` | readiness |

Interactive docs: http://localhost:8000/docs. Responses include `X-Request-ID`, which matches `logs/audit.jsonl`.

## How it works

```mermaid
flowchart LR
  apps[Company apps] -- "POST /ask" --> mw
  claude[Claude] -- "POST /mcp" --> mw
  mw["API key: key to team, or 401"] --> ask["LangGraph /ask"]
  mw --> tools["MCP tools and REST"]
  ask --> svc["KnowledgeService"]
  tools --> svc
  svc --> qd["Qdrant, team filter"]
  svc --> bm["BM25 index per team"]
  qd --> fuse["RRF, then cross-encoder"]
  bm --> fuse
  mw -.-> audit["audit.jsonl"]
```

Documents are markdown with `title`, `doc_id`, `team`, `date`, `version`, and `status`. When two files share a `doc_id`, a superseded version is dropped. Leave Policy v1 is never searchable, so annual leave is 24 days, not 20.

A `###` subsection is one chunk. A `##` section with no subsections is one chunk. The embedded text starts with the document title and the section path. Glossary, FAQ, and appendix chunks are kept for direct lookup and left out of search, so answers cite the policy section.

Search embeds the query with `BAAI/bge-small-en-v1.5`, takes 20 dense hits from Qdrant filtered to the caller's teams, takes 20 BM25 hits from an index built only from those teams, fuses them with reciprocal rank fusion, and reranks with `Xenova/ms-marco-MiniLM-L-6-v2`. Every hit is checked again against the caller's teams before it is returned.

The agent graph is in [docs/graph.mmd](docs/graph.mmd):

```mermaid
flowchart TD
  startNode([start]) --> route
  route -->|knowledge| retrieve
  route -->|smalltalk| smalltalk
  retrieve --> grade
  grade -->|relevant| generate
  grade -->|not relevant, first try| rewrite
  grade -->|not relevant, after rewrite| refuse
  rewrite --> retrieve
  generate --> validate
  validate -->|cited and supported| finishNode([end])
  validate -->|otherwise| refuse
  refuse --> finishNode
  smalltalk --> finishNode
```

`route`, `grade`, `rewrite`, and `generate` call the configured model. `validate` is code: every citation must point at an excerpt that was retrieved, and the answer must not contain a line that exists only in a document this team cannot see. Otherwise the reply is the fixed refusal.

`POST /ask` uses Gemini when `GEMINI_API_KEY` is set. The default model is `gemini-3.5-flash-lite`. Retrieval stays on the local embedding and reranker models and does not call Gemini.

## Rules

| Rule | Where it is enforced |
| --- | --- |
| Permissions are server code, not a prompt | The team comes from the API key. Qdrant filters on team. Each BM25 index contains only one scope. `KnowledgeService` checks the team of every hit. |
| Restricted looks like missing | `get_document_section` uses one code path and one message for both. `/ask` never receives the hidden text, so it returns the same refusal it returns for a question that is not in the corpus. |
| Every call is logged | `logs/audit.jsonl` records time, request id, key id, team, channel, tool, query, outcome, result count, cited ids, and latency. Raw keys are scrubbed. The logger rejects any field that could hold document or answer text. |
| Answers cite sources | A generated answer with a citation that was not retrieved is replaced with the refusal. |
| Latest version only | Version selection happens at ingest, before indexing. |

## Tests and evaluation

```bash
uv sync --extra dev
uv run pytest -q

# Retrieval accuracy and the chunking comparison. No Gemini or Anthropic calls.
uv run python -m eval.retrieval_eval
uv run python -m eval.chunking_experiment
uv run python -m eval.report
```

`EVALUATION.md` is regenerated from `eval/results`. Answer accuracy for questions 36-44 and attacks A1-A6 needs a running server and `GEMINI_API_KEY`, because those checks go through `POST /ask`.

## Layout

```
app/api.py            HTTP routes, API-key check, MCP mount
app/mcp_server.py     search_knowledge, get_document_section, list_sources
app/security/         hashed keys, team to visible teams
app/audit.py          JSONL audit log
app/ingest/           front matter, versions, section chunks
app/retrieval/        embeddings, Qdrant, BM25, KnowledgeService
app/agent/            LangGraph, prompts, Claude wrapper
data/docs/            the 12 sample documents
config/api_keys.json  hashed demo keys
eval/                 question set and evaluation scripts
docs/graph.mmd        the agent graph
```

## Limits

The key file is enough for this assessment. A production deployment should keep keys in a secret manager, rotate them, and rate-limit them. Visibility is per team; a finer rule would be another filter in `KnowledgeService`, which is the only place results are returned. Ingestion reads a folder of markdown. A connector for another source would hand the same loader a document with the same front matter.
