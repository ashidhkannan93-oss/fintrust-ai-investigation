# Training guide: tracing a routing recommendation

Use synthetic cases in mock mode. Start with `BFS-FRD-1001` and follow one run ID from submission through review. For each exercise, identify the source record or code path that justifies your answer.

| Learning objective | Implementation | Exercise |
| --- | --- | --- |
| Separate claims from facts | `app/knowledge.py`, `app/schemas.py` | Compare the reported location with the payment location. Explain why a mismatch alone does not prove fraud. |
| Scope tool access | `app/evidence.py`, `tests/test_evidence.py` | Follow a transaction lookup from the authorized snapshot. Contrast an out-of-scope ID with an absent device row in case `1005`. |
| Explain risk indicators | `app/agents.py`, `InvestigationResult` in `app/schemas.py` | Trace an indicator to its evidence IDs. Compare `1004` and `1006`: authentication and customer confirmation are distinct observations. |
| Ground recommendations | `app/knowledge.py`, `tests/test_knowledge.py` | Locate a cited quotation by policy version, section and chunk. For `1007`, explain why retrieval should abstain. |
| Treat input as untrusted | `app/knowledge.py`, `app/security.py`, `tests/test_security.py` | Inspect injection flags for `1009`. Explain why filtering text cannot replace authorization. |
| Compare orchestration | `app/runtime.py`, `app/graph.py`, `app/adk.py`, `tests/test_parity.py` | Compare both reports for `1002`. Separate expected differences in run identity from differences in indicators or recommended route. |
| Handle unavailable tools | `app/evidence.py`, `app/graph.py`, `app/services.py` | For `1008`, distinguish a lookup retry, a graph stage retry and a new investigation after failure. Check that a missing payment is not cited as observed. |
| Enforce human oversight | `app/main.py`, `app/services.py`, `app/database.py`, `tests/test_api.py` | Record a decision with rationale, then attempt another for the same run. Inspect review history and the case audit trail. |

## Debrief

`app/runtime.py` demonstrates ABCs, inheritance and factory selection. `Pipeline` composes functions, validated tools, a reference set and ordered stage dictionaries. `app/schemas.py` uses Enum, Literal, Decimal, type hints and validators; `app/services.py` handles exceptions, retries and transactional persistence. `app/metrics.py` and the portal use pandas tables and NumPy aggregates. `app/mcp_demo.py` demonstrates stdio discovery and scoped tools; `app/telemetry.py` explicitly limits optional external tracing. `tests/` demonstrates Pytest fixtures, HTTPX, simulated failures and Streamlit AppTest. The GitHub workflow combines lint, formatting, imports, coverage and artifacts.

Present the allegation, one verified observation, any gaps, the policy basis and the proposed route separately. Identify who may decide and what the decision changes. A reviewer should be able to reconstruct the recommendation without relying on the model's wording.

Use the [fixture guide](data_dictionary.md) for complete IDs and [test report](test_report.md) for measured outcomes. The exercises describe checks, not recorded results.
