# Local validation — 2026-12-19

Python 3.12.3 on Linux, `LLM_MODE=mock`, real local SQLite, LangGraph, Google ADK, Streamlit and ChromaDB. No live banking or Gemini requests. The final test command was:

```bash
pytest -q -rs --tb=short --cov=app --cov-report=term-missing --cov-report=xml --junitxml=results.xml
```

**77 collected, 76 passed, 0 failed, 1 skipped in 116.57 seconds.** `app` statement coverage: 92% (1,249 statements, 102 missed). The MCP server runs in a subprocess and is not counted as covered by the parent. The excluded live Gemini test requires both a key and explicit opt-in; it did not pass or fail. Re-run locally for `results.xml` and `coverage.xml`.

| Test module | Passed | Evidence |
|---|---:|---|
| `test_api` | 10 | login, case scope, both runtimes, approval/rejection, conflicting writes |
| `test_controls` | 14 | rationale hardening, 10-scenario matrix, failed run recovery, comparison isolation, five injection exercises |
| `test_evidence` | 11 | stable fixtures, typed scoped reads, timeout backoff |
| `test_graph` | 6 | checkpoint consumption, competing resumes, conditional branches |
| `test_knowledge` | 11 | real Chroma indexing and reuse, chunk overlap, source validation, threshold, simulated malformed Gemini output |
| `test_mcp` | 1 | stdio discovery and scoped tool calls |
| `test_metrics` | 5 | null usage, agreement calculations and file exports |
| `test_parity` | 10 | all ten fixture pairs independently executed, identical business outputs |
| `test_security` | 6 | scrypt, JWT validity, limiter time window, capacity and concurrency |
| `test_ui` | 2 | Streamlit AppTest against in-process API: customer, analyst, review, comparison, audit and evaluation |

## Additional execution evidence

- `pip check` found no broken requirements. Imports of FastAPI, ADK, Google Gen AI, Streamlit, Chroma, LangGraph and LangChain succeeded. Ruff check passed and format check reported 31 files formatted.
- Seeding repeated without recreating users. Seven documents yielded **14 Chroma chunks** in revision `a8d38fe1db91a0132aacf091`. The local audit verification script reported `Audit chain verified`.
- Uvicorn returned HTTP 200 for `/health`, `/ready`, `/docs`, `/redoc`, `/openapi.json`. Streamlit `/_stcore/health` returned `ok`. UI tests simulate widget interactions; no manual visual sign-off.
- An HTTP submission based on the reference transaction produced run `RUN-16A5300803574DC0B0DE25B2D679E27A`. It paused for review. Customer review returned 403, analyst approval 200, replay 409. The case reached `routing_approved` with 30 audit events. This early smoke run used the temporary offline index before Chroma was installed. The complete test suite and comparison below used Chroma.
- Comparison `CMP-9F99AFCC840D41DBAE40DA71E511A8A2` on `BFS-FRD-1001`: LangGraph `2974.257 ms`, Google ADK `4264.726 ms`. Each returned five evidence IDs, six tool invocations, four citations (001, 005, 004, 006), high priority, `specialist_review`, and `pending_human_review`. Evidence, citation and missing-evidence Jaccard scores were 1.0. Zero model calls; token usage unavailable. One pair only, including cold imports and local disk activity. No performance superiority implied.
- JSON, CSV and Markdown evidence is under `reports/comparison_CMP-9F99AFCC840D41DBAE40DA71E511A8A2.*` in the demonstration workspace. Earlier failed dependency attempts remain in the local history. Generated reports and local databases are intentionally ignored by Git.

Unverified: live Gemini and remote LangSmith export, hosted GitHub Actions execution, Windows setup, production infrastructure and operational security. No claim of regulatory compliance or human review.
