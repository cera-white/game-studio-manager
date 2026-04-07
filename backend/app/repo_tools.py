import json
from pathlib import Path


class RepoToolError(RuntimeError):
    pass


def _safe_relative(repo: Path, rel: str) -> Path:
    if not rel or rel.startswith("/") or ".." in Path(rel).parts:
        raise RepoToolError(f"Invalid path: {rel!r}")
    target = (repo / rel).resolve()
    repo_r = repo.resolve()
    try:
        target.relative_to(repo_r)
    except ValueError as e:
        raise RepoToolError("Path escapes repository") from e
    return target


def tool_schemas() -> list[dict]:
    return [
        {
            "name": "list_dir",
            "description": "List files and subdirectories in a directory under the repo root (empty path = root).",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Relative path from repo root, e.g. 'docs' or ''.",
                    }
                },
                "required": ["path"],
            },
        },
        {
            "name": "read_file",
            "description": "Read full text of a file under the repository root.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative path from repo root."},
                },
                "required": ["path"],
            },
        },
        {
            "name": "write_file",
            "description": "Create or overwrite a file under the repo root with the given UTF-8 text.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["path", "content"],
            },
        },
    ]


def execute_tool(repo: Path, name: str, arguments: dict) -> str:
    if name == "list_dir":
        rel = arguments.get("path", "") or ""
        d = _safe_relative(repo, rel) if rel else repo.resolve()
        if not d.is_dir():
            return json.dumps({"error": f"Not a directory: {rel}"})
        names = sorted(p.name for p in d.iterdir())
        return json.dumps({"entries": names})

    if name == "read_file":
        rel = arguments["path"]
        f = _safe_relative(repo, rel)
        if not f.is_file():
            return json.dumps({"error": f"Not a file: {rel}"})
        return f.read_text(encoding="utf-8", errors="replace")

    if name == "write_file":
        rel = arguments["path"]
        content = arguments["content"]
        f = _safe_relative(repo, rel)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(content, encoding="utf-8")
        return json.dumps({"ok": True, "path": rel})

    return json.dumps({"error": f"Unknown tool: {name}"})
