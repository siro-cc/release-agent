#!/usr/bin/env bash
set -euo pipefail

export MCP_HOST="${MCP_HOST:-127.0.0.1}"
export MCP_PORT="${MCP_PORT:-8001}"

python -m app.mcp_server
