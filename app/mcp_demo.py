"""Standalone stdio demo for the synthetic BFS-FRD-1001 fixture only."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from mcp.server.fastmcp import FastMCP

from app.evidence import Evidence

FIXTURES = Path(__file__).resolve().parents[1] / "data" / "fixtures"


def _row(dataset, key, value):
    rows = json.loads((FIXTURES / f"{dataset}.json").read_text(encoding="utf-8"))
    (match,) = (row for row in rows if row[key] == value)
    return match


def _serve(store):
    # Configure this dedicated process before importing the policy backend.
    os.environ.update(LLM_MODE="mock", CHROMA_PERSIST_DIRECTORY=store, PYTHON_DOTENV_DISABLED="1")
    from app import knowledge
    from app.agents import retrieve_banking_policy

    if knowledge.MODE != "mock" or knowledge.STORE != store:
        raise RuntimeError("Demo requires an isolated offline policy index")

    case = _row("cases", "case_id", "BFS-FRD-1001")
    tx = case["transaction_id"]
    evidence = Evidence(
        {
            "case": case,
            "transaction": _row("transactions", "transaction_id", tx),
            "device": _row("devices", "transaction_id", tx),
            "authentication": _row("authentication_events", "transaction_id", tx),
            "history": _row("dispute_history", "customer_id", case["customer_id"]),
            "confirmation": _row("customer_confirmations", "case_id", case["case_id"]),
        }
    )
    server = FastMCP("FinTrust synthetic reference case")
    for tool in (
        evidence.get_transaction_details,
        evidence.get_device_details,
        evidence.get_authentication_evidence,
        evidence.get_customer_dispute_history,
        evidence.get_customer_confirmations,
    ):
        server.add_tool(tool)

    @server.tool(name="retrieve_banking_policy")
    def reference_policy() -> dict:
        """Retrieve fictional policy for the reference payment only."""
        return retrieve_banking_policy(
            query="unauthorized payment investigation authentication device review",
            allegation_type=case["allegation_type"],
        )

    server.run(transport="stdio")


if __name__ == "__main__":
    with TemporaryDirectory(prefix="fintrust-mcp-") as directory:
        _serve(directory)
