"""Optional opt-in export of aggregate execution metadata only."""

import os
from datetime import UTC, datetime
from langsmith import Client
from app.config import EXPORT_METRICS


def export(run):
    if not EXPORT_METRICS or not os.getenv("LANGSMITH_API_KEY"):
        return
    try:
        client = Client(auto_batch_tracing=False, timeout_ms=3000)
        client.create_run(
            name="FinTrust investigation",
            run_type="chain",
            inputs={k: run[k] for k in ("framework", "llm_mode")},
            outputs={k: run[k] for k in ("elapsed_ms", "tool_count", "llm_count", "status")},
            start_time=datetime.fromisoformat(run["started_at"]),
            end_time=datetime.now(UTC),
        )
    except Exception:
        # Optional telemetry must not change a committed investigation.
        return
