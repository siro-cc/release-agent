import os
from typing import Any

from dotenv import load_dotenv
from mcp.server import FastMCP

from app.tools.k8s_tools import get_rollout_status as k8s_get_rollout_status
from app.tools.manifest_tools import diff_manifest as local_diff_manifest

load_dotenv()

mcp = FastMCP(
    "release-agent-mcp",
    stateless_http=True,
    json_response=True,
)


@mcp.tool()
def get_rollout_status(namespace: str, deployment: str) -> dict[str, Any]:
    """
    Get rollout status for a kubernetes deployment

    This is a read-only MCP tool.
    It does not execute rollout restart, rollback, patch,or apply.
    """
    result = k8s_get_rollout_status(
        namespace=namespace,
        deployment=deployment,
    )

    return result.model_dump()


@mcp.tool()
def diff_manifest(
        namespace: str,
        deployment: str,
        target_image: str,
) -> dict[str, Any]:
    """
    Compare current Deployment image with target image.
    This is a read-only MCP tool.
    It only returns diff information and does not modify the cluster.
    """
    result = local_diff_manifest(
        namespace=namespace,
        deployment=deployment,
        target_image=target_image,
    )
    return result.model_dump()


@mcp.tool()
def server_info() -> dict[str, Any]:
    """
    Return MCP server metadata for debugging.
    """

    return {
        "name": "release-agent-mcp",
        "tools": [
            "get_rollout_status",
            "diff_manifest",
        ],
        "side_effects": "read-only",
        "allowed_namespace": [
            "dev",
            "test",
        ],
        "denied_namespace": [
            "prod",
        ],
    }


if __name__ == '__main__':
    mcp.settings.host = os.getenv("MCP_HOST", "127.0.0.1")
    mcp.settings.port = int(os.getenv("MCP_PORT", "8001"))

    mcp.run(transport="streamable-http")
