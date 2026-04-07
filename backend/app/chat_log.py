import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.llm.types import ChatMessage, ToolCall
from app.settings import get_settings


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def log_dir() -> Path:
    d = get_settings().data_dir / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def session_log_path(session_id: str) -> Path:
    # disallow path traversal
    safe = session_id.replace("/", "").replace("..", "")
    return log_dir() / f"{safe}.jsonl"


def append_log_event(session_id: str, event: dict[str, Any]) -> None:
    path = session_log_path(session_id)
    line = json.dumps({**event, "ts": _utc_iso()}, ensure_ascii=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def read_session_log(session_id: str) -> list[dict[str, Any]]:
    path = session_log_path(session_id)
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


def read_transcript_messages(session_id: str) -> list[ChatMessage]:
    """Rebuild user/assistant/tool messages from JSONL (no system prompt; caller prepends)."""
    messages: list[ChatMessage] = []
    for row in read_session_log(session_id):
        t = row.get("type")
        if t == "user":
            messages.append(ChatMessage(role="user", content=row.get("content") or ""))
        elif t == "assistant":
            raw_calls = row.get("tool_calls")
            tool_calls = None
            if raw_calls:
                tool_calls = [
                    ToolCall(
                        id=c["id"],
                        name=c["name"],
                        arguments=c.get("arguments") or {},
                    )
                    for c in raw_calls
                ]
            messages.append(
                ChatMessage(
                    role="assistant",
                    content=row.get("content"),
                    tool_calls=tool_calls,
                )
            )
        elif t == "tool":
            messages.append(
                ChatMessage(
                    role="tool",
                    content=row.get("content") or "",
                    tool_call_id=row.get("tool_call_id"),
                    name=row.get("name"),
                )
            )
    return messages
