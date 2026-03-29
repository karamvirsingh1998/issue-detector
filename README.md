# Issue Detector Service

An intelligent issue detection service that classifies requirements, extracts structured fields, generates issue descriptions, and finds duplicates across systems.

## Components
- services/requirement_analyzer: FastAPI service exposing POST /analyze
- mcp/local_ticket_mcp: MCP server wrapping the local ticketing REST API
- libs: shared utilities (redaction, scoring)
- tests: unit and integration tests

## Quickstart
1. Copy `.env.example` to `.env` and fill values.
2. Create and activate a virtualenv.
3. Install requirements.
4. Run analyzer (and optionally the local MCP server).

```bash
cp .env.example .env
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export $(grep -v '^#' .env | xargs)
uvicorn services.requirement_analyzer.main:app --reload --port ${ANALYZER_PORT:-8080}
```

## Environment Variables
- OPENAI_API_KEY: OpenAI key for LLM operations (required)
- LOCAL_TICKET_BASE_URL: Base URL for local ticketing REST (optional)
- ENABLE_LINEAR_MCP: Set true to enable Linear MCP integration (optional)
- LINEAR_API_KEY: Linear API key (optional)
- LLM_MODEL, EMBEDDINGS_MODEL: Model selections (optional)

## Tests
```bash
pytest -q
```

## Notes
- Analyzer will gracefully degrade if MCP/Linear are not configured.
- All secrets must be provided via environment variables.

### Forcing LLM
- Append  to  to bypass heuristics.
- Or disable heuristics globally: .

Example:



### Forcing LLM
- Append `?force_llm=true` to `/analyze` to bypass heuristics.
- Or disable heuristics globally: `ENABLE_HEURISTICS=false`.

Example:
```bash
curl -s "http://localhost:8080/analyze?force_llm=true" \
  -H "Content-Type: application/json" \
  -d "{\"requirement\":\"Feature request: add dark mode\"}" | jq
```


## Architecture
- Services
  - `services/requirement_analyzer` (FastAPI): POST `/analyze` implements an LLM-in-the-loop, RAG-first pipeline.
  - `mcp/local_ticket_mcp`: MCP wrapper over the provided local ticket REST API (tools: list/search/get/create). Placeholder scaffold provided.
- Pipeline (RAG-first)
  1. Retrieve up to top-20 candidate issues (local system) using embedding/BM25-friendly search (HTTP fallback now; MCP later).
  2. LLM context decision: given requirement + candidates → classify (issue|not_issue) and pick duplicates by index.
  3. If not_issue → return reason. If duplicates found → return with duplicate mappings.
  4. Else → LLM extract structured fields → LLM generate markdown description → return with any additional duplicates.
- Observability: Structured JSON logs with req_id and latencies (`llm.*`, `rag.*`, `request.*`).

## Extensibility
- Pluggable components via env flags/config:
  - Classifier: Replace LLM classify with a small fine-tuned model (e.g., DistilBERT) behind a flag; keep LLM as arbiter for borderline.
  - Reranker: Add a learned reranker (e.g., Cohere/Jina) for top-50 candidates after initial retrieval.
  - Embeddings: Swap `EMBEDDINGS_MODEL` (e.g., `text-embedding-3-large` → `...-small` or vendor alternatives) without code changes.
  - MCP: Swap HTTP fallback with MCP tool calls for local tickets; add Linear MCP for cross-system dedupe.
- 4–5 targeted enhancements:
  1. Train a lightweight DistilBERT classifier on issue vs not-issue (few thousand examples) to reduce LLM calls and latency.
  2. Add a cross-encoder reranker for duplicate detection (pairwise scoring) to boost precision >0.85 at top-3.
  3. Implement caching (requirement hash) for classify/extract/generate + embeddings to cut cost and p95.
  4. Add multi-field query generation (title symptoms, error codes, components) to improve initial recall.
  5. Integrate Linear MCP and unify scoring/thresholds across systems; expose per-system calibration.

## MCP Integration
- Local Ticket MCP (this repo): implement MCP stdio server that exposes tools:
  - `list_issues({page?, limit?})`, `search_issues({query, ...})`, `get_issue({id})`, `create_issue({...})`.
  - Point analyzer to MCP client instead of HTTP fallback to query duplicates.
- Linear MCP:
  - Use the public Linear MCP server (`jerhadf/linear-mcp-server`). Configure `LINEAR_API_KEY` in its env.
  - Analyzer can connect to both MCP servers and merge candidates (local + linear) before rerank.

## Run (local)
- Prereqs: Python 3.11 recommended.
- Setup:
```bash
cd ~/Downloads/Repos/issue-detector
cp .env.example .env
# Put your key
sed -i '' 's/OPENAI_API_KEY=.*/OPENAI_API_KEY=sk-REDACTED/' .env
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export $(grep -v '^#' .env | xargs)
```
- Start API:
```bash
uvicorn services.requirement_analyzer.main:app --reload --port ${ANALYZER_PORT:-8080}
```
- Force LLM and test:
```bash
curl -s "http://localhost:8080/analyze?force_llm=true"   -H "Content-Type: application/json"   -d '{"requirement":"Checkout returns 500 when uploading images >5MB in staging"}' | jq
```
- Heuristic off globally (optional):
```bash
export ENABLE_HEURISTICS=false
```

## Connect to MCP
- Local Ticket MCP (placeholder now):
  - Implement stdio entrypoint that wires `list_issues/search_issues/get_issue/create_issue` to the REST API at `LOCAL_TICKET_BASE_URL`.
  - Configure the analyzer to call MCP tools (instead of HTTP) by adding a small MCP client or using an MCP-capable runtime.
- Linear MCP:
  - Run the Linear MCP server separately with `LINEAR_API_KEY`.
  - Extend analyzer to query both MCPs for candidates; union → rerank → decide duplicates.

## cURL examples
- Not an issue (heuristic):
```bash
curl -s http://localhost:8080/analyze   -H 'Content-Type: application/json'   -d '{"requirement":"Feature request: add dark mode"}' | jq
```
- Force LLM on the same request (no heuristic short-circuit):
```bash
curl -s 'http://localhost:8080/analyze?force_llm=true'   -H 'Content-Type: application/json'   -d '{"requirement":"Feature request: add dark mode"}' | jq
```
# issue-detector
