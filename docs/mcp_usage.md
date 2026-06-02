# MCP Usage

EvoToolAgent exposes a Model Context Protocol (MCP) stdio server for safe tool access.

## Server

```bash
python scripts/mcp_server.py
```

## Safe Tool Exposure

The MCP server exposes airline tools through a controlled interface. Dangerous write tools (cancel_order, change_seat, execute_upgrade) are not directly exposed — they must go through the `airline_chat` endpoint which enforces pending confirmation.

## Eval

```bash
python scripts/run_mcp_tools_eval.py
```

See [docs/mcp_integration.md](mcp_integration.md) for detailed integration documentation.
