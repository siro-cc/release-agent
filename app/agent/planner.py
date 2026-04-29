import json
from typing import Any
import os
from app.agent.prompts import SYSTEM_PROMPT
from app.agent.tool_registry import RELEASE_AGENT_TOOLS, dispatch_tool_call
from app.schemas import AgentReleaseResponse, ToolCallTrace
from app.config import settings
from openai import OpenAI


class ReleaseAgentError(RuntimeError):
    pass


def _extract_function_calls(response: Any) -> list[Any]:
    calls = []
    for item in response.output:
        if getattr(item, "type", None) == "function_call":
            calls.append(item)

    return calls


def _get_output_text(response: Any) -> str:
    text = getattr(response, "output_text", None)
    if text:
        return text

    chunks: list[str] = []
    for item in response.output:
        if getattr(item, "type", None) == "message":
            for content in getattr(item, "content", []) or []:
                if getattr(content, "type", None) == "output_text":
                    chunks.append(content.text)

    return "\n".join(chunks).strip()


def run_release_agent(user_input: str, debug: bool = False) -> AgentReleaseResponse:
    if not settings.openai_api_key:
        raise ReleaseAgentError("OPENAI_API_KEY is not configured")

    client = OpenAI(
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url,
    )

    input_items: list[dict[str, Any]] = [
        {
            "role": "user",
            "content": user_input,
        }
    ]

    traces: list[ToolCallTrace] = []
    tools = _build_tools()

    print("===== TOOLS SENT TO MODEL =====")
    print(json.dumps(tools, ensure_ascii=False, indent=2))
    print("================================")
    max_steps = 6
    for _ in range(max_steps):
        response = client.responses.create(
            model=settings.openai_model,
            instructions=SYSTEM_PROMPT,
            input=input_items,
            tools=tools,
            parallel_tool_calls=False,
        )

        function_calls = _extract_function_calls(response)

        if not function_calls:
            answer = _get_output_text(response)
            return AgentReleaseResponse(
                answer=answer,
                tool_calls=traces if debug else [],
            )

        input_items.extend(response.output)

        for call in function_calls:
            tool_name = call.name
            arguments_json = call.arguments

            tool_output = dispatch_tool_call(
                tool_name=tool_name,
                arguments_json=arguments_json,
            )

            try:
                arguments = json.loads(arguments_json or "{}")
            except json.JSONDecodeError:
                arguments = {}

            traces.append(
                ToolCallTrace(
                    tool_name=tool_name,
                    arguments=arguments,
                    output=tool_output,
                )
            )

            input_items.append(
                {
                    "type": "function_call_output",
                    "call_id": call.call_id,
                    "output": json.dumps(tool_output, ensure_ascii=False),
                }
            )

    return AgentReleaseResponse(
        answer=(
            "Agent 未能在最大工具调用步数内完成发布规划。"
            "请检查用户输入是否包含 namespace、deployment 和 target_image。"
        ),
        tool_calls=traces if debug else [],
    )


def _build_tools() -> list[dict[str, Any]]:
    """
    - validate_image_tag / get_deployment / generate_release_plan 仍走本地 function calling
    - get_rollout_status / diff_manifest 可走 MCP
    """
    mcp_server_url = os.getenv("MCP_SERVER_URL")

    function_tools = [
        tool
        for tool in RELEASE_AGENT_TOOLS
        if tool["name"] not in {"diff_manifest", "get_rollout_status"}
    ]

    if not mcp_server_url:
        return RELEASE_AGENT_TOOLS

    return [
        *function_tools,
        {
            "type": "mcp",
            "server_label": "release_agent_mcp",
            "server_description": (
                "Read-only kubernetes release tools."
                "Provides rollout status and manifest diff for dev/test namespace."
            ),
            "server_url": mcp_server_url,
            "require_approval": "never",
            "allowed_tools": [
                "get_rollout_status",
                "diff_manifest",
            ],
        },
    ]
