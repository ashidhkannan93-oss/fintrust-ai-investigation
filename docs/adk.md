# Google ADK investigation runner

`app.adk.execute(run_id, initial, stages, tools)` is synchronous. It requires
`google-adk==2.17.1` at execution time. Imports are lazy; a missing SDK raises
an import error rather than switching to another execution engine. The custom
agents need no model, API key, or network connection.

Each call creates an isolated `InMemorySessionService` session keyed by
`run_id`. A `Runner` drives a custom `BaseAgent` coordinator whose specialists
follow the insertion order of `stages`: intake, evidence, risk, policy, report.
Each synchronous stage receives `(state, tools)` and returns a dictionary of
changed top-level keys. The state is a snapshot: only returned updates are
committed. Each specialist emits an ADK event with its name as author and
the updates as `EventActions.state_delta`. The next specialist sees the merged
session state. Use JSON-safe values and ordinary session keys, avoiding ADK's
reserved `temp:`, `user:` and `app:` prefixes.

The caller supplies only approved read-only functions in `tools`. Each bound
function is registered as a `FunctionTool` under its mapping key. Stages run
in a worker thread and call tools by keyword, for example
`tools["lookup"](case_id=state["case_id"])`. The adapter submits the real
`FunctionTool.run_async` call to the runner's loop with the current specialist's
`ToolContext` and returns its dictionary result. Stage and tool exceptions
propagate to the caller.

After consuming the event stream, `execute` reads back and returns the full
session state. The session and event history are ephemeral. The caller owns
database persistence and any subsequent human review.
