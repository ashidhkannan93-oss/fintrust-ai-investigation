# FinTrust Bank

**AI Investigation and Dispute Resolution Portal** — a local, fictional training bank. A customer disputes a payment; a specialist gathers evidence, highlights uncertainty and proposes a review queue. Only an authenticated analyst can accept or reject **routing**. There is no facility to decide fraud, close cases, restrict accounts, move funds or refund a payment.

The goal is to reduce manual evidence gathering without allowing an unreliable model to control case disposition. Gemini can select allegation categories and sentence references, not write database fields or invoke arbitrary tools. Deterministic code evaluates device recognition, competing claims, transfer and duplicate indicators, and policy coverage. The report preserves allegations separately from bank records. A prior dispute never establishes wrongdoing.

## Local setup

Use **Python 3.12** (tested on Linux), a virtual environment, and the repository root as working directory. No cloud account is needed for mock mode. The first installation needs access to PyPI.

```bash
python -m venv .venv
source .venv/bin/activate
# Windows PowerShell instead: .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pip check
```

The dev requirements include the pinned application requirements, Ruff, Pytest, coverage and optional MCP SDK. Runtime only: `python -m pip install -r requirements.txt`. Copy `.env.example` to `.env` **only if absent**. Defaults work without the file.

```bash
python -m scripts.seed_database
python -m scripts.ingest_policies
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The seeder securely prompts for new local passwords for `customer`, `analyst`, `auditor`, `admin`. Use separate passwords of 12–256 characters. Seeding again preserves users and existing case states. For a new disposable POSIX demo only, substitute `python -m scripts.seed_database --generate`: this writes random passwords once to the ignored, owner-only `data/local-demo.json`. Keep this file private. The current workspace was initialized this way. Never reuse those credentials. Only password hashes are stored in SQLite.

In another activated terminal:

```bash
streamlit run ui/streamlit_app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true
```

- [Portal](http://localhost:8501) · [Swagger](http://localhost:8000/docs) · [ReDoc](http://localhost:8000/redoc) · [Readiness](http://localhost:8000/ready)
- Use one API worker. On startup unfinished investigations are marked failed and retryable; pending reviews survive restarts. Avoid reload during active work.
- Keep the UI and API local. Use fictional text only, never real identifiers, passwords or payment information.

## Configuration

`LLM_MODE=mock` uses extractive rules and deterministic NumPy token vectors with **persistent Chroma**. It makes no Gemini calls. The API, UI and comparison exports identify mode. In `live` set `GEMINI_API_KEY` locally and re-run policy ingestion. Both engines use the same Google Gen AI client with `vertexai=False`. Defaults for blank model names are `GEMINI_MODEL=gemini-3.8-flash` and `GEMINI_EMBEDDING_MODEL=gemini-embedding-2`. Verify availability for your account before use. Live mode sends synthetic complaint excerpts and policy text externally and can incur costs. Invalid credentials, timeouts, malformed output and index failures never trigger mock substitution.

`DATABASE_URL`, `CHECKPOINT_PATH` and `CHROMA_PERSIST_DIRECTORY` select local stores. `JWT_SECRET_KEY` defaults to a random process-local secret; restarts invalidate tokens. For persistence supply a private random secret of at least 32 bytes. `ACCESS_TOKEN_EXPIRE_MINUTES` defaults to 30. `GEMINI_TIMEOUT_MS` defaults to 15000. See [retrieval](docs/rag.md) for scoring and indexing. LangSmith is off; setting both `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` opts into per-run timing/count/status export only. Automatic payload tracing is disabled.

## Investigation and review

In Swagger execute `POST /api/v1/auth/login` with the local username and password. Paste just the returned access token into **Authorize**; never share it. Customers can create and list their own cases. Analysts use `POST /api/v1/cases/BFS-FRD-1001/investigations` with `{"framework":"langgraph"}` or `{"framework":"google_adk"}`. Poll `GET /api/v1/investigations/{run_id}`. The report is an immutable snapshot at the review gate; the case and run statuses reflect subsequent routing.

Submit `POST /api/v1/cases/{case_id}/review` with the current `investigation_run_id`, `decision` (`approve` or `reject`) and `rationale` (10–1500 trimmed characters, including five letters or digits). Use comparison to run both frameworks on the same case without touching routing. Comparison runs have no review authority.

```bash
python -m scripts.run_comparison --case-id BFS-FRD-1001
python -m scripts.verify_audit
```

The first command requires the running API and prompts for the local analyst password. Find JSON, CSV and Markdown reports under `reports/`. Results are per execution, not production benchmarks.

## Architecture and code map

```text
ui/                   Streamlit, REST only
app/main.py            FastAPI endpoints, JWT, RBAC and request limits
app/database.py        SQLAlchemy models, SQLite transitions and audit chain
app/services.py        runs, review, recovery, isolated comparison
app/schemas.py         controlled Pydantic request/report contracts
app/runtime.py         common ABC and factory
app/graph.py, adk.py   independent LangGraph and Google ADK orchestration
app/agents.py          shared specialists and deterministic recommendations
app/evidence.py        case-scoped read-only tools
app/knowledge.py       Google Gen AI, LangChain documents, Chroma retrieval
app/metrics.py         pandas and NumPy comparison metrics
app/mcp_demo.py        synthetic-only stdio FastMCP adapter
data/                  ten fixtures, seven fictional policies, ignored local stores
scripts/               initialization, comparison export and verification
tests/                 isolated API, security, parity, MCP and Streamlit tests
.github/workflows/     mock-mode CI, no deployments
docs/                  diagrams, operating guides and evidence
```

## Verification

```bash
ruff check .
ruff format --check .
pytest -v --tb=short
pytest --cov=app --cov-report=term-missing --cov-fail-under=80 -m "not live"
```

Mock tests use temporary DBs and isolated policy stores. For explicit live opt-in set `RUN_LIVE_TESTS=1`, both model names and `GEMINI_API_KEY` and run `pytest -m live`. Tests do not run paid calls by default.

## Limits and troubleshooting

- `401`: sign in again. `403`: check the role and owner. `409`: refresh and use the current pending run, not a comparison ID. `422`: check the JSON fields and rationale.
- `503`: check `/ready`, dependency imports and seeding. For `investigation_failed`, inspect the sanitized run error and audit events, correct the dependency and submit a new run. A pending continuation retries on startup; do not submit a second review.
- For a fresh demo, configure new DB and checkpoint paths, then seed. Do not delete an existing audit history. Changing the embedding model or policy body selects a new index revision.
- SQLite and a local SHA-256 chain offer demonstration-level tamper evidence, not WORM storage. A privileged file owner can replace either database. Staff read access is bank-wide; there is no production assignment, dual control, encryption at rest, token revocation service or durable job queue.

See [end-to-end run guide](END_TO_END_RUN_GUIDE.md), [demo](docs/demo_guide.md), [API](docs/api_reference.md), [architecture](docs/architecture.md), [data](docs/data_dictionary.md), [security](docs/security_design.md), [framework comparison](docs/framework_comparison.md), [training](docs/training_mapping.md), [MCP](docs/mcp.md), [worklog](docs/devin_worklog.md), [test evidence](docs/test_report.md) and [assessment](docs/self_assessment.md).
