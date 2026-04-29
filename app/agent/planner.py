import json
from typing import Any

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

    max_steps = 6
    for _ in range(max_steps):
        response = client.responses.create(
            model=settings.openai_model,
            instructions=SYSTEM_PROMPT,
            input=input_items,
            tools=RELEASE_AGENT_TOOLS,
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
