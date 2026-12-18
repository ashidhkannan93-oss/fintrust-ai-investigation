# Offline MCP demo

With the optional `mcp` Python SDK installed, configure a local MCP client to
launch `python -m app.mcp_demo` from the repository root using the project
environment. FastMCP speaks MCP over stdin/stdout; it opens no HTTP port.
Run `python -m pytest -q tests/test_mcp.py` to exercise it with the SDK client.

This read-only training demo exposes one checked-in synthetic case,
`BFS-FRD-1001`. It does not need database seeding, application credentials,
a model key or network access. Policy retrieval uses mock embeddings and a
temporary local index of fictional policies, not the application's stored index.

| Tool | Arguments |
| --- | --- |
| `get_transaction_details`, `get_device_details`, `get_authentication_evidence` | `{"transaction_id":"TXN-98765"}` |
| `get_customer_dispute_history` | `{"customer_id":"CUST-1024"}` |
| `get_customer_confirmations` | `{"case_id":"BFS-FRD-1001"}` |
| `retrieve_banking_policy` | `{}` (fixed unauthorized-payment query) |

Other identifiers cannot select another case. A well-formed unrelated ID
returns an `error` object instead of evidence. There is no user authentication
or production authorization here. Do not send real customer data or expose this
process as a shared service.
