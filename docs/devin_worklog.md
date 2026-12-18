# Engineering log

**Assignment:** Enhance the Banking Investigation API to enforce a mandatory analyst review rationale and prevent repeated or unauthorized approval of the same investigation.

## Execution checklist

- [x] Inspect empty repository, Python and package cache. Define DTOs, snapshots, review invariants, fixture cases and shared stage interfaces.
- [x] Implement SQLite models, case API, credentials, fixture loading, tool boundaries and hash-linked events.
- [x] Implement extractive Gemini intake and deterministic mock, policy lifecycle, chunking, Chroma persistence, source checks and abstention.
- [x] Exercise graph retries and durable pause/resume, then ADK event/state and function-tool execution. Check parity on every fixture.
- [x] Test customer and analyst portal flows, harden review controls and inspect new-file diffs.
- [x] Provide mock CI, operating guides and local execution evidence. No remote deployment or Git push.
- [ ] Verify Gemini provider behavior with approved live credentials and opt-in.

Delegated work used separate coding and exploration agents for architecture, fixtures/backend, security, RAG/Gemini, LangGraph, Google ADK, frontend, QA, DevOps and read-only code review. The coordinating session implemented API integration, persistence, review and recovery; ran local integration tests and reconciled the changes. This was automated review, **not** review by a human.

## Review change

Only the current actionable pending investigation may be reviewed. The reviewer must be an authenticated analyst, not an arbitrary field. A decision needs a reason even on rejection. The test plan was to reproduce insufficient input validation, exercise simultaneous conflicting reviews and verify both storage and runtime continuation after recovery.

| Module | Change or check |
|---|---|
| `app/schemas.py` | Forbid extra decision fields, trim rationale, require 10–1500 characters including at least five alphanumerics |
| `app/main.py`, `app/security.py` | Verify signed identity and load current role, reject non-analysts, audit denials |
| `app/services.py`, `app/database.py` | Acquire SQLite write lock before checking status and run ID, reject comparison runs, flush unique review before guarded state transition, commit with audit |
| `app/graph.py`, `app/runtime.py` | Consume one pending interrupt; reconcile a previously committed matching decision without replay |
| `tests/test_api.py`, `tests/test_controls.py`, `tests/test_graph.py` | Validate rejection, replay, concurrency, denial, stale version, recovery and continuation |

**Reproduction:** The baseline accepted `!!!!!!------` as a rationale. The new test expected 422 and observed 200; the initial controls run was 1 failed, 11 passed. Length validation alone allowed punctuation. Added the alphanumeric validator. Four targeted regression cases passed after the fix, including simultaneous approve/reject. The final full suite was 76 passed, one explicit live skip, zero failures. See [test report](test_report.md). Text checks enforce a minimum, not the quality of an analyst's reasoning.

## Integration findings

- Initial package cache lacked ADK, Chroma and Streamlit. The first online resolution showed ADK 1.22 required FastAPI below 0.124. Reconciled pins using ADK 2.17.1, retested actual imports and replaced deprecated `SequentialAgent` with a `BaseAgent` coordinator. Removed temporary NumPy-only retrieval after successful real Chroma tests.
- Added unavailable-ADK preflight, normalized framework enum to string before checkpointing, rejected chunked request bodies and surfaced continuation failure separately from the recorded review. A failed continuation retries on restart. Existing authenticated analyst decisions remain authoritative.
- Reviewed untracked paths and no-index diffs for the new repository. Secrets, DBs, caches, reports and generated test artifacts are excluded. No irreversible data cleanup performed.
- Retained intentionally isolated comparisons after approval, and allowed repeated classroom submissions against the same payment. Only one review per case is permitted. Staff-wide reads and one analyst initiating and reviewing a run are deliberate local assumptions, not production separation of duties.

## Reference checks

[ADK custom agents](https://github.com/google/adk-docs/blob/main/docs/agents/custom-agents.md), [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts), [Chroma clients](https://docs.trychroma.com/reference/python/client), [Streamlit AppTest](https://docs.streamlit.io/develop/api-reference/app-testing/st.testing.v1.apptest), [Gemini model lifecycle](https://ai.google.dev/gemini-api/docs/deprecations) and [Gemini embeddings](https://ai.google.dev/gemini-api/docs/embeddings). Local SDK signatures and import checks complemented online references. Online checks followed the initial offline implementation rather than preceding it.
