# FinTrust REST guide

`http://localhost:8000/openapi.json` is the machine-readable contract. Use `/docs` or `/redoc` for interactive/reference views. `/health` reports mode, ADK installation and selected store; `/ready` checks SQL access, seeding and live configuration, not remote model availability. Other paths below use `/api/v1`. JSON only; keep requests under 16 KiB. Each request has a server-generated correlation ID. The local limiter allows 15 logins and 600 other requests per host per minute.

| Method and path | Access | Purpose |
|---|---|---|
| POST `/auth/login` | public | JSON username and password to short-lived bearer token |
| GET `/auth/me` | authenticated | Current username, role and linked customer ID |
| POST `/cases` | customer | Create a dispute, 201; the server resolves the customer and payment |
| GET `/cases`, `/cases/{case_id}`, `/cases/{case_id}/status` | owner or staff | List, validated case record and current status |
| POST `/cases/{case_id}/investigations` | analyst | 202; choose `langgraph` or `google_adk` |
| GET `/investigations`, `/cases/{case_id}/investigations` | staff | Recorded runs, including comparisons |
| GET `/investigations/{run_id}`, `/result`, `/trace` | staff | Poll a run, read its immutable recommendation or inspect stage/tool events; suffixes attach to the run URL |
| GET `/reviews/pending` | analyst | Actionable queue |
| POST `/cases/{case_id}/review` | analyst | One routing review for the pending current run |
| GET `/cases/{case_id}/reviews`, `/cases/{case_id}/evidence` | staff | Review records or fresh scoped evidence reads |
| GET `/cases/{case_id}/audit`, `/audit/events` | staff | Case or global append-only event history |
| POST `/cases/{case_id}/compare` | analyst | Synchronous pair of non-actionable runs; no decision or case transition |
| GET `/comparisons/{comparison_id}`, `/policies` | staff | Saved comparison or active fictional policy metadata |

Staff means analyst, auditor or administrator. Customers cannot see internal reports. Audit, case and investigation lists and the review queue take `offset` (default 0) and `limit` (1–500, default 100). The policy inventory and one-review history are bounded.

### Swagger example

After login, use Authorize with the token alone. As customer POST `/cases`:

```json
{"transaction_id":"TXN-98765","complaint_text":"I did not authorize this payment.","allegation_type":"unauthorized","customer_reported_location":"Bengaluru"}
```

As analyst POST `/cases/BFS-FRD-1001/investigations` with `{"framework":"google_adk"}`. Expect `{"run_id":"RUN-…","status":"investigating","llm_mode":"mock"}`. Replace the example ID below with the returned ID when the status becomes `pending_human_review`.

```json
{"investigation_run_id":"RUN-EXAMPLE","decision":"approve","rationale":"The device and authentication gaps warrant specialist review."}
```

The reviewer is derived from the token. The response includes `reviewer_id`, `timestamp` and `continuation_status`. A committed route decision cannot be resubmitted even if continuation needs recovery. Errors include `error` and `correlation_id`: 401 authentication, 403 role/ownership, 404 unknown record, 409 invalid state, 413 payload limit, 422 schema, 429 rate limit or 503 dependency. A failed background run exposes an error class, not provider diagnostics.
