# FinTrust investigation architecture

An investigation recommends **where a case should go next**. It does not establish fraud, issue a refund or approve its own recommendation. An analyst decides whether to accept that route.

## System boundary

```mermaid
flowchart LR
    Client[UI or API client] --> API["FastAPI /api/v1 · app/main.py"]
    API --> S["Case and review services · app/services.py"]
    S --> DB["SQLAlchemy and SQLite · app/database.py"]
    S --> R["Investigation runtime · app/runtime.py"]
    R --> G["LangGraph · app/graph.py"]
    R --> A["Google ADK · app/adk.py"]
    G --> C[(SQLite checkpoints)]
    G --> F["Shared stages · app/agents.py"]
    A --> F
    F --> E["Scoped evidence · app/evidence.py"]
    F --> K["Intake and policy retrieval · app/knowledge.py"]
    K --> P[(Policy index)]
    R --> V["InvestigationResult · app/schemas.py"]
    V --> S
```

`POST /api/v1/cases/{case_id}/investigations` selects `langgraph` or `google_adk`. Use the returned run ID to poll `GET /api/v1/investigations/{run_id}` and fetch its `/result`. The result distinguishes customer allegations from observed facts, links indicators to evidence IDs and records policy quotations. Neither a framework session nor the policy index is the system of record for case status.

## LangGraph execution

```mermaid
flowchart TD
    I[intake] --> E[evidence] --> R[risk] --> P[policy] --> T[report]
    I -->|invalid| X[Flag and end]
    V[Any stage] -->|validation failure| X
    V -->|recoverable error| Y[Retry same stage once]
    E -->|missing| M[evidence_gap] --> R
    P -->|no citations| N[policy_gap] --> T
    T --> H[approval interrupt]
    H --> S[(Snapshot keyed by run ID)]
    S -->|authorized resume| D{Decision}
    D -->|approve| A[approve]
    D -->|reject| B[reject]
```

`app/graph.py` merges stage updates into `Workflow.data`. A repeated recoverable failure raises rather than looping. The interrupt saves a serialized checkpointer in `graph_runs`; resume restores it and consumes the pending marker. This is separate from retrying a failed investigation.

## Google ADK execution

```mermaid
flowchart TD
    R[Runner] --> A[BaseAgent coordinator]
    A --> I[intake] --> E[evidence] --> K[risk] --> P[policy] --> T[report]
    E --> F[FunctionTool with ToolContext]
    F --> E
    S[Each specialist] -->|EventActions.state_delta| M[Run-scoped in-memory session]
    M -->|snapshot| S
    T --> O[Return final session state to runtime]
```

`app/adk.py` builds one `BaseAgent` specialist per stage. Only returned changes propagate to the next specialist. The service handles later review from persisted data, without needing a live ADK session.

## Analyst review

```mermaid
sequenceDiagram
    actor A as Analyst
    participant API as FastAPI
    participant S as Review service
    participant DB as Application SQLite
    participant G as LangGraph
    A->>API: POST /api/v1/cases/{case_id}/review
    API->>S: Authorized analyst, run ID, decision, rationale
    S->>DB: BEGIN IMMEDIATE
    S->>DB: Check case, pending status and current run
    alt Stale, mismatched or already reviewed
        S->>DB: Roll back
        S-->>API: Refuse review
    else Eligible
        S->>DB: Record review, update case and append audit event
        S->>DB: Commit
        opt LangGraph run
            S->>G: Resume pending checkpoint with persisted decision
        end
        S->>DB: Record continuation status
        S-->>API: Recorded decision
    end
    API-->>A: Review outcome
```

`BEGIN IMMEDIATE` acquires the SQLite write transaction before checking eligibility. A competing writer must wait or fail. The review primary key is the run ID, and the case ID is also unique. `review_guard` requires an analyst and the current pending, non-comparison run. `case_guard` checks the transition against the recorded decision. The graph checkpoint and application database are separate transactions. If interrupted between commits, check both records before recovery; do not assume a distributed rollback.

## Case lifecycle

```mermaid
stateDiagram-v2
    [*] --> submitted
    submitted --> investigating: start
    investigating --> investigation_failed: no usable result
    investigation_failed --> investigating: retry
    investigating --> pending_human_review: reviewable report
    pending_human_review --> routing_approved: analyst approves
    pending_human_review --> routing_rejected: analyst rejects
    routing_approved --> [*]
    routing_rejected --> [*]
```

Run status and case status answer different questions. A partial report can document unavailable evidence and still require review. A completed run does not mean a route has been approved.

## Logical data model

```mermaid
erDiagram
    CUSTOMER ||--o{ CASE_RECORD : submits
    CUSTOMER ||--o{ PAYMENT : owns
    PAYMENT ||--o{ CASE_RECORD : concerns
    PAYMENT ||--o| DEVICE : identifies
    PAYMENT ||--o| AUTHENTICATION : records
    CUSTOMER ||--o| DISPUTE_HISTORY : has
    CASE_RECORD ||--o| CONFIRMATION : receives
    CASE_RECORD ||--o{ INVESTIGATION_RUN : tracks
    INVESTIGATION_RUN ||--o{ RISK_INDICATOR : identifies
    INVESTIGATION_RUN ||--o{ POLICY_CITATION : quotes
    INVESTIGATION_RUN ||--o| RECOMMENDATION : proposes
    INVESTIGATION_RUN ||--o| REVIEW : receives
    ANALYST ||--o{ REVIEW : signs
    CASE_RECORD ||--o{ AUDIT_EVENT : references
```

These are logical joins, not physical table names. `app/database.py` uses SQLAlchemy over SQLite with JSON evidence payloads. The [data dictionary](data_dictionary.md) specifies keys and missing-row semantics. Audit events form a SHA-256 chain linking each event to its predecessor. SQLite triggers block updates and deletes. Chain verification can reveal inconsistent history; it cannot prove that a privileged operator has not replaced the entire database.

## Retrieval-augmented reporting

```mermaid
flowchart LR
    D[Versioned Markdown] --> C[Section chunks with source IDs]
    C --> E[Embeddings] --> I[(Revision-specific policy index)]
    Q[Intake category] --> K{Supported?}
    K -->|no| A[Abstain without citations]
    K -->|yes| B[Embed query]
    B --> R[Cosine ranking]
    I --> R
    R --> V[Resolve source passages and keep best per policy]
    V --> P[Category policy plus human gate and supporting policies]
    P --> T[Report with quoted citations]
    A --> T
```

Policy passages explain applicable rules, not what happened in a transaction. See [retrieval details](rag.md), [framework choices](framework_comparison.md) and [test results](test_report.md).
