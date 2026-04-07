from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app import chat_log
from app.agent_turn import run_chat_turn
from app.git_ops import GitError, ensure_session_branch, validate_git_repo
from app.llm.factory import get_llm_client
from app.session_store import (
    SessionConfig,
    create_session_config,
    load_session_config,
    save_session_config,
)
from app.settings import get_settings

app = FastAPI(title="Game Studio Manager", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ServerConfigResponse(BaseModel):
    default_git_repo: str | None
    git_base_branch: str
    llm_provider: Literal["openai", "anthropic"]
    openai_model: str
    anthropic_model: str


class CreateSessionRequest(BaseModel):
    session_id: str
    repo_path: str
    base_branch: str | None = None
    llm_provider: Literal["openai", "anthropic"] | None = None
    model_id: str | None = None


class ChatRequest(BaseModel):
    session_id: str
    agent_role: str
    message: str


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/config", response_model=ServerConfigResponse)
def api_config() -> ServerConfigResponse:
    s = get_settings()
    return ServerConfigResponse(
        default_git_repo=str(s.default_git_repo)
        if s.default_git_repo
        else None,
        git_base_branch=s.git_base_branch,
        llm_provider=s.llm_provider,
        openai_model=s.openai_model,
        anthropic_model=s.anthropic_model,
    )


@app.post("/api/sessions")
def create_session(body: CreateSessionRequest) -> dict[str, bool]:
    s = get_settings()
    try:
        validate_git_repo(Path(body.repo_path))
    except GitError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    create_session_config(
        body.session_id,
        repo_path=str(Path(body.repo_path).expanduser().resolve()),
        base_branch=body.base_branch or s.git_base_branch,
        llm_provider=body.llm_provider or s.llm_provider,
        model_id=body.model_id,
    )
    return {"ok": True}


@app.get("/api/sessions/{session_id}/log")
def get_session_log(session_id: str) -> list[dict[str, Any]]:
    return chat_log.read_session_log(session_id)


@app.post("/api/chat")
def chat(body: ChatRequest) -> dict[str, Any]:
    cfg = load_session_config(body.session_id)
    if cfg is None:
        raise HTTPException(
            status_code=400,
            detail="Unknown session. Create one with POST /api/sessions first.",
        )

    s = get_settings()
    repo = Path(cfg.repo_path)
    try:
        validate_git_repo(repo)
    except GitError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    branch = ensure_session_branch(repo, body.session_id, cfg.base_branch)
    if cfg.gsm_branch != branch:
        cfg = cfg.model_copy(update={"gsm_branch": branch})
        save_session_config(cfg)

    provider = cfg.llm_provider
    if provider == "openai":
        model = cfg.model_id or s.openai_model
        try:
            llm = get_llm_client(
                "openai",
                openai_api_key=s.openai_api_key,
                anthropic_api_key=s.anthropic_api_key,
            )
        except ValueError as e:
            raise HTTPException(status_code=500, detail=str(e)) from e
    else:
        model = cfg.model_id or s.anthropic_model
        try:
            llm = get_llm_client(
                "anthropic",
                openai_api_key=s.openai_api_key,
                anthropic_api_key=s.anthropic_api_key,
            )
        except ValueError as e:
            raise HTTPException(status_code=500, detail=str(e)) from e

    try:
        result = run_chat_turn(
            session_id=body.session_id,
            repo=repo,
            agent_role=body.agent_role,
            user_message=body.message,
            llm=llm,
            model=model,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"LLM error: {e!s}") from e

    result["session_branch"] = branch
    result["model"] = model
    result["provider"] = provider
    return result


def create_app() -> FastAPI:
    return app
