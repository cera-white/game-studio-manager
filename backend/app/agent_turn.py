from pathlib import Path
from typing import Any

from app import chat_log
from app.git_ops import commit_if_dirty
from app.llm.base import LLMClient
from app.llm.types import ChatMessage, ToolDefinition
from app.prompts import get_system_prompt
from app.repo_tools import execute_tool, tool_schemas
from app.settings import get_settings


def _schemas_to_definitions() -> list[ToolDefinition]:
    return [
        ToolDefinition(
            name=s["name"],
            description=s["description"],
            parameters=s["parameters"],
        )
        for s in tool_schemas()
    ]


def run_chat_turn(
    *,
    session_id: str,
    repo: Path,
    agent_role: str,
    user_message: str,
    llm: LLMClient,
    model: str,
    max_tool_rounds: int | None = None,
) -> dict[str, Any]:
    max_rounds = (
        max_tool_rounds
        if max_tool_rounds is not None
        else get_settings().max_tool_rounds
    )
    system = get_system_prompt(agent_role)
    messages: list[ChatMessage] = [
        ChatMessage(role="system", content=system),
        *chat_log.read_transcript_messages(session_id),
        ChatMessage(role="user", content=user_message),
    ]

    chat_log.append_log_event(
        session_id,
        {"type": "user", "content": user_message, "agent_role": agent_role},
    )

    tools = _schemas_to_definitions()
    touched_paths: list[Path] = []
    ui_tool_trace: list[dict[str, Any]] = []

    rounds = 0
    final_text = ""
    completed = False

    while rounds < max_rounds:
        rounds += 1
        step = llm.complete(messages, tools, model=model)
        if step.has_tools:
            chat_log.append_log_event(
                session_id,
                {
                    "type": "assistant",
                    "content": step.text,
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "name": tc.name,
                            "arguments": tc.arguments,
                        }
                        for tc in step.tool_calls
                    ],
                },
            )
            messages.append(
                ChatMessage(
                    role="assistant",
                    content=step.text,
                    tool_calls=step.tool_calls,
                )
            )
            for tc in step.tool_calls:
                result = execute_tool(repo, tc.name, tc.arguments)
                if tc.name == "write_file":
                    p = tc.arguments.get("path")
                    if isinstance(p, str):
                        touched_paths.append((repo / p).resolve())
                preview = result if len(result) <= 500 else result[:500] + "…"
                ui_tool_trace.append(
                    {
                        "name": tc.name,
                        "arguments": tc.arguments,
                        "result_preview": preview,
                    }
                )
                chat_log.append_log_event(
                    session_id,
                    {
                        "type": "tool",
                        "tool_call_id": tc.id,
                        "name": tc.name,
                        "content": result,
                    },
                )
                messages.append(
                    ChatMessage(
                        role="tool",
                        content=result,
                        tool_call_id=tc.id,
                        name=tc.name,
                    )
                )
        else:
            final_text = step.text or ""
            chat_log.append_log_event(
                session_id,
                {"type": "assistant", "content": final_text, "tool_calls": None},
            )
            messages.append(ChatMessage(role="assistant", content=final_text))
            completed = True
            break

    if not completed:
        final_text = "(Stopped: maximum tool rounds reached without a final reply.)"

    commit_msg = f"gsm: session {session_id[:8]} update ({agent_role})"
    rel_touch: list[Path] | None = None
    if touched_paths:
        rel_touch = []
        root = repo.resolve()
        for p in touched_paths:
            try:
                rel_touch.append(p.relative_to(root))
            except ValueError:
                pass
    commit_sha = commit_if_dirty(
        repo, commit_msg, paths=rel_touch if rel_touch else None
    )
    if commit_sha:
        chat_log.append_log_event(
            session_id,
            {"type": "git_commit", "sha": commit_sha, "message": commit_msg},
        )

    return {
        "assistant_message": final_text,
        "tool_trace": ui_tool_trace,
        "commit_sha": commit_sha,
        "tool_rounds_used": rounds,
        "completed": completed,
    }
