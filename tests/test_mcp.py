import asyncio
import json
import sys
from pathlib import Path

import pytest


def test_synthetic_stdio_demo():
    pytest.importorskip("mcp")
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "app.mcp_demo"],
        cwd=str(Path(__file__).resolve().parents[1]),
    )
    tx = ("transaction_id", "TXN-98765", "TXN-98766")
    tools = {
        "get_transaction_details": tx,
        "get_device_details": tx,
        "get_authentication_evidence": tx,
        "get_customer_dispute_history": ("customer_id", "CUST-1024", "CUST-1025"),
        "get_customer_confirmations": ("case_id", "BFS-FRD-1001", "BFS-FRD-1002"),
    }

    async def smoke():
        async with stdio_client(params) as streams, ClientSession(*streams) as session:
            await session.initialize()
            listed = await session.list_tools()
            assert {tool.name for tool in listed.tools} == {*tools, "retrieve_banking_policy"}

            async def call(name, args):
                result = await session.call_tool(name, args)
                assert not result.isError, result.content
                return json.loads(result.content[0].text)

            for name, (key, approved, unrelated) in tools.items():
                row = await call(name, {key: approved})
                assert row[key] == approved and row["evidence_id"]
                denied = await call(name, {key: unrelated})
                assert set(denied) == {"error"} and denied["error"].endswith("unavailable")

            policy = await call("retrieve_banking_policy", {})
            assert policy["policy_citations"][0]["document_id"] == "FT-POL-001"

    asyncio.run(asyncio.wait_for(smoke(), timeout=60))
