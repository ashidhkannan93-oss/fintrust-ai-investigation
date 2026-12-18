# Internal checklist, not an official grade

Weights reproduce the proposed rubric. No marks awarded for unverified features. See [test report](test_report.md) for the executed suite and sample sizes.

| Area | Weight | Implementation | Observed evidence / outstanding work |
|---|---:|---|---|
| Architecture and Python | 10 | `app/runtime.py`, `services.py`, `schemas.py` | Both implementations exercised. Ruff clean; no independent human maintainability review. |
| FastAPI and Pydantic | 10 | `app/main.py`, `schemas.py` | 10 API tests, 200 on documentation endpoints. Not every response has a dedicated typed DTO. |
| Gemini and prompting | 10 | `app/knowledge.py` | Strict sentence selection and malformed-output tests. Live test skipped. |
| Embeddings, RAG, citations | 15 | `app/knowledge.py`, `data/policies` | 14 actual Chroma chunks, source/threshold tests. Live embeddings not measured. |
| LangGraph | 10 | `app/graph.py` | Six graph tests plus parity. Snapshot format depends on pinned saver implementation. |
| ADK | 10 | `app/adk.py` | Real runner, event state, tool invocation and human review tests. Full mid-run session replay not provided. |
| Security, review, audit | 15 | `security.py`, `database.py`, `services.py` | Authorization, concurrency, stale decision, database triggers and audit verification passed. Local trust model only. |
| Testing and reliability | 10 | `tests/` | 92% app statement coverage, 10 parity pairs. External provider faults simulated. |
| UI and comparison | 5 | `ui/streamlit_app.py`, `app/metrics.py` | Two AppTest workflows and three export formats. Manual mobile/desktop review outstanding. |
| Engineering and CI | 5 | `.github/workflows/ci.yml`, `docs/devin_worklog.md` | Local verification and regression evidence; hosted CI not run. |
