# Framework and retrieval choices

## Two orchestrators, one investigation contract

Both adapters run intake, evidence, risk, policy and report stages. The framework controls how work advances; it does not choose the allegation, own the evidence or authorize a review. `app/schemas.py` defines the shared result.

| Design question | [LangGraph](langgraph.md) | [Google ADK](adk.md) |
| --- | --- | --- |
| What determines the next step? | `StateGraph` conditional edges, including gap flags and early exits | A custom coordinator executes `BaseAgent` specialists in registration order |
| How do changes propagate? | Stage updates merge into `Workflow.data`; retry and decision are separate fields | A specialist emits `EventActions.state_delta` into a run-specific session |
| How are tools invoked? | Stages receive the approved callable mapping | Bound `FunctionTool` calls run with the specialist's `ToolContext` |
| What happens on errors? | The graph retries specified recoverable stage errors once; validation failures can end the graph | Exceptions propagate to the caller; the adapter adds no graph-style retry loop |
| Where does review wait? | An interrupt and SQLite snapshot support single-use `Command(resume=...)` | The pipeline returns; application storage holds the report for review |
| What needs maintenance? | Conditional paths, checkpoint serialization and resume compatibility | Stage ordering, event state keys and the sync-to-async tool bridge |

Choose the graph when the workflow itself must pause and resume at an explicit decision node. Choose the ADK adapter when specialists follow a fixed order and the service can own the entire review step. These are properties of **these adapters**, not limits on either SDK. LangChain runnables support document preparation; they are not a third investigation runner.

## Policy index alternatives

| Option | What it provides | Implications for this application |
| --- | --- | --- |
| FAISS | A library for vector similarity search, with exact and approximate index types | A local implementation would need to associate vector IDs with source text and metadata, persist revisions and validate citation mappings. |
| Chroma | A vector database with collections containing IDs, embeddings, documents and metadata | The configured persistent store keeps quoted passages with vectors. Revision-specific collections separate corpus and embedding changes. |
| Weaviate | A vector database with object properties, filters and hybrid keyword/vector search | A shared deployment could serve multiple clients. It would require deployment, access controls, schema management and a decision about how to validate hybrid ranking. |

Only Chroma is integrated among these three. Both modes use Chroma. Mock embeddings use deterministic token hashing; they do not demonstrate semantic retrieval quality.

Changing the store must preserve source identity, versioned quotations, required policy selection and abstention on unsupported categories. For example, a nearest-neighbor result alone must not displace the mandatory human approval policy. See [RAG details](rag.md).

## How to evaluate the choices

`tests/test_parity.py` compares separately persisted runs on the same fixtures, including missing evidence and abstention. Agreement is not proof of correctness: both adapters can share a faulty rule. Check reports against fixture records and policy text as well. For measured results and coverage, consult [test_report.md](test_report.md); no speed, cost or quality ranking follows from the architecture alone.

One local mock pair on 1001 measured 2974.257 ms for LangGraph and 4264.726 ms for ADK, including imports and audit writes. All ten pairs passed deterministic parity. Both runtimes expose the same local stage trace, counts, failure class and retry indicator; comparison reports exclude unavailable token usage rather than estimating it.
