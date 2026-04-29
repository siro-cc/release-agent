import json
from typing import Any, Callable

from app.tools.k8s_tools import get_deployment, get_rollout_status
from app.tools.manifest_tools import diff_manifest
from app.tools.release_tools import generate_release_plan, validate_image_tag


RELEASE_AGENT_TOOLS = [
    {
        "type": "function",
        "name": "get_deployment",
        "description": "Get current Kubernetes Deployment status by namespace and deployment name.",
        "parameters": {
            "type": "object",
            "properties": {
                "namespace": {
                    "type": "string",
                    "description": "Kubernetes namespace, only dev or test are allowed.",
                },
                "deployment": {
                    "type": "string",
                    "description": "Kubernetes Deployment name, for example user-service.",
                },
            },
            "required": ["namespace", "deployment"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "get_rollout_status",
        "description": "Get rollout status of a Kubernetes Deployment.",
        "parameters": {
            "type": "object",
            "properties": {
                "namespace": {
                    "type": "string",
                    "description": "Kubernetes namespace, only dev or test are allowed.",
                },
                "deployment": {
                    "type": "string",
                    "description": "Kubernetes Deployment name.",
                },
            },
            "required": ["namespace", "deployment"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "validate_image_tag",
        "description": "Validate whether an image tag is safe and versioned for release.",
        "parameters": {
            "type": "object",
            "properties": {
                "image": {
                    "type": "string",
                    "description": "Container image with explicit tag, for example nginx:1.26.",
                },
            },
            "required": ["image"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "diff_manifest",
        "description": "Compare current Deployment image with target image.",
        "parameters": {
            "type": "object",
            "properties": {
                "namespace": {
                    "type": "string",
                    "description": "Kubernetes namespace.",
                },
                "deployment": {
                    "type": "string",
                    "description": "Kubernetes Deployment name.",
                },
                "target_image": {
                    "type": "string",
                    "description": "Target image for release.",
                },
            },
            "required": ["namespace", "deployment", "target_image"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "generate_release_plan",
        "description": "Generate a dry-run release plan with prechecks, risks, steps, rollback plan, and approval requirement.",
        "parameters": {
            "type": "object",
            "properties": {
                "namespace": {
                    "type": "string",
                    "description": "Target Kubernetes namespace.",
                },
                "deployment": {
                    "type": "string",
                    "description": "Target Deployment name.",
                },
                "target_image": {
                    "type": "string",
                    "description": "Target image for release.",
                },
            },
            "required": ["namespace", "deployment", "target_image"],
            "additionalProperties": False,
        },
        "strict": True,
    },
]


def _to_dict(result: Any) -> dict[str, Any]:
    if hasattr(result, "model_dump"):
        return result.model_dump()
    if isinstance(result, dict):
        return result
    return {"result": result}


def _safe_call(fn: Callable[..., Any], arguments: dict[str, Any]) -> dict[str, any]:
    try:
        result = fn(**arguments)
        return _to_dict(result)
    except Exception as exc:
        return {
            "error": str(exc),
            "error_type": type(exc).__name__,
        }


def dispatch_tool_call(tool_name: str, arguments_json: str) -> dict[str, Any]:
    try:
        arguments = json.loads(arguments_json or "{}")
    except json.JSONDecodeError as e:
        return {
            "error": f"invalid JSON arguments:{str(e)}",
            "error_type": "JSONDecodeError",
        }

    tool_map: dict[str, Callable[..., Any]] = {
        "get_deployment": get_deployment,
        "get_rollout_status": get_rollout_status,
        "validate_image_tag": validate_image_tag,
        "diff_manifest": diff_manifest,
        "generate_release_plan": generate_release_plan,
    }

    fn = tool_map.get(tool_name)

    if fn is None:
        return {
            "error": f"unknown tool: {tool_name}",
            "error_type": "UnknownTool",
        }

    return _safe_call(fn, arguments)
