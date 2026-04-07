import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.settings import get_settings


class SessionConfig(BaseModel):
    session_id: str
    repo_path: str
    base_branch: str = "main"
    llm_provider: Literal["openai", "anthropic"] = "openai"
    model_id: str | None = None
    gsm_branch: str = Field(default="")  # gsm/<session_id>, set on first turn


def sessions_dir() -> Path:
    d = get_settings().data_dir / "sessions"
    d.mkdir(parents=True, exist_ok=True)
    return d


def session_config_path(session_id: str) -> Path:
    safe = session_id.replace("/", "").replace("..", "")
    return sessions_dir() / f"{safe}.json"


def load_session_config(session_id: str) -> SessionConfig | None:
    path = session_config_path(session_id)
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return SessionConfig.model_validate(data)


def save_session_config(config: SessionConfig) -> None:
    path = session_config_path(config.session_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(config.model_dump_json(indent=2), encoding="utf-8")


def update_session_config(session_id: str, **patch: Any) -> SessionConfig:
    existing = load_session_config(session_id)
    if existing is None:
        raise KeyError(f"Unknown session: {session_id}")
    data = existing.model_dump()
    data.update(patch)
    cfg = SessionConfig.model_validate(data)
    save_session_config(cfg)
    return cfg


def create_session_config(
    session_id: str,
    repo_path: str,
    base_branch: str,
    llm_provider: Literal["openai", "anthropic"],
    model_id: str | None,
) -> SessionConfig:
    cfg = SessionConfig(
        session_id=session_id,
        repo_path=repo_path,
        base_branch=base_branch,
        llm_provider=llm_provider,
        model_id=model_id,
    )
    save_session_config(cfg)
    return cfg
