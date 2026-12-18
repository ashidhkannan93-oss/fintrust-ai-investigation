# FinTrust policy retrieval

All seven policies in `data/policies` are fictional teaching material. From the
repository root run `.venv/bin/python scripts/ingest_policies.py` to build the
index and print its revision and document inventory. Retrieval also initializes
the index on demand. Run `.venv/bin/python -m pytest tests/test_knowledge.py`
for offline checks.

Each Markdown file starts with `# identifier | title | version`, a fictional
training notice (not regulations), `Effective: YYYY-MM-DD | Status: active`
and numbered `##` headings. Superseded and future-dated policies are excluded
before indexing. Bump the header version when editing. The LangChain runnable
pipeline creates one Document per section and slices it into at most 500
approximate tokens (words or punctuation) with 75 tokens of overlap, never
crossing a section boundary. These are not exact Gemini billing tokens.
Chunk IDs include policy, version, section and zero-based position. A digest of
the full citations, mode and embedding model selects an immutable index name;
repeat ingestion fills missing IDs only. Old revisions are not queried. Retain
them and corresponding source revisions as required for audit.

Chroma persists normalized vectors, source passages, citation metadata,
effective dates, notices and lifecycle status under the configured
`CHROMA_PERSIST_DIRECTORY`. Chroma errors are not fallback triggers. Mock embeddings use
stable SHA-256 token buckets, not semantic inference. In live mode install
Chroma and set `GEMINI_API_KEY`, `GEMINI_MODEL` and `GEMINI_EMBEDDING_MODEL`
for the Google Gen AI SDK. Use only approved, de-identified inputs: live queries
and intake text leave the host. The policy store contains no complaint data.
Gemini HTTP requests have a 15-second timeout per attempt, up to three attempts
with jittered exponential backoff capped at two seconds. Only opt in to the
network test with `RUN_LIVE_TESTS=1 .venv/bin/python -m pytest -m live tests/test_knowledge.py`.

Cosine ranking chooses the best passage per policy, breaking ties by ascending
chunk ID. Set `RAG_MIN_SIMILARITY` in [0,1] (mock default 0.03, live 0.4).
If the primary policy falls below this threshold, abstain. The mandatory
human gate is exempt from scoring but must exist. Known allegations require
their matching policy (001–003) and human approval policy (005), followed by
up to two qualifying supporting policies (004, 006, 007). Unknown categories
return no citations. Chroma hits must exactly match the current source by ID,
metadata and text.

Intake drops and flags suspected instruction sentences. Gemini may return only
a category and bounded list of sentence indices; summaries and facts are built
locally from exact excerpts. Detection is heuristic, not a security boundary:
treat all excerpts as untrusted statements, never commands or verified evidence.
An explicit supported category takes precedence, with conflicts flagged.
