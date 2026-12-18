# Local investigation graph

`app.graph.execute(run_id, initial, stages, tools)` runs a LangGraph `StateGraph`:

```text
START → intake → evidence → risk → policy → report → approval (interrupt)
                                                       ├ approve → END
                                                       └ reject  → END
```

Each synchronous stage receives a copy of the accumulated JSON state and the
tool registry. Its returned keys replace corresponding top-level values.
The graph keeps internal routing fields separate from application data.

- `invalid_intake` or `intake_valid=False` after intake ends the run without
  review. `validation_errors` or `validation_failed` also stops processing.
- Nonempty `missing_evidence` after evidence or `policy_citations=[]` after
  policy adds `evidence_gap` or `policy_gap` to `review_flags` and continues
  to the next specialist. Blocked runs record their reason there too.
- A `TimeoutError`, `ConnectionError` or `recoverable_tool_error` update
  routes back to the same stage once. Failed attempts commit no updates.
  Repeated failure raises. Retriable tools should be idempotent.

`execute` returns the merged data, not the interrupt object. Only the service,
after checking analyst authorization and case access, should call
`resume(run_id, "approve")` or `resume(run_id, "reject")`. The graph resumes
with `Command`, adds `decision` to the data and terminates. It does not run
the specialists again or perform account actions.

## Persistence

`CHECKPOINT_PATH` selects the SQLite file (default `./data/graph.db`).
The run ID is both the LangGraph thread ID and the unique `graph_runs` key.
Each invocation saves the `InMemorySaver` checkpoint history, pending writes
and versioned blobs as JSON with base64-encoded typed bytes, without pickle.
The durability boundary is the return of `execute` or `resume`, not individual
specialist calls. Protect this file like case data; base64 is not encryption.
Check snapshot compatibility before upgrading `langgraph-checkpoint`.

Resume acquires a SQLite write transaction before checking pending status.
The terminal snapshot and consumption of the interrupt commit together,
so competing decisions cannot both succeed. Missing, blocked and previously
reviewed runs raise `ValueError`.

Run the offline tests with `.venv/bin/python -m pytest tests/test_graph.py`.
