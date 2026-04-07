import subprocess
from pathlib import Path


class GitError(RuntimeError):
    pass


def _run_git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=check,
    )


def validate_git_repo(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    if not resolved.is_dir():
        raise GitError(f"Not a directory: {resolved}")
    r = _run_git(resolved, "rev-parse", "--is-inside-work-tree", check=False)
    if r.returncode != 0 or r.stdout.strip() != "true":
        raise GitError(f"Not a git repository: {resolved}")
    return resolved


def session_branch_name(session_id: str) -> str:
    safe = session_id.replace("/", "-").replace(" ", "")[:80]
    return f"gsm/{safe}"


def ensure_session_branch(repo: Path, session_id: str, base_branch: str) -> str:
    """Checkout gsm/<session>, creating from base_branch if needed."""
    branch = session_branch_name(session_id)
    existing = _run_git(
        repo, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}", check=False
    )
    if existing.returncode == 0:
        _run_git(repo, "checkout", branch)
        return branch
    base_ok = _run_git(repo, "rev-parse", "--verify", base_branch, check=False)
    if base_ok.returncode == 0:
        _run_git(repo, "checkout", base_branch)
        _run_git(repo, "checkout", "-b", branch)
    else:
        _run_git(repo, "checkout", "-b", branch)
    return branch


def worktree_dirty(repo: Path) -> bool:
    r = _run_git(repo, "status", "--porcelain")
    return bool(r.stdout.strip())


def commit_if_dirty(repo: Path, message: str, paths: list[Path] | None = None) -> str | None:
    """
    Stage changes and commit if the index is non-empty.
    If paths given, only those (relative to repo).
    Returns commit sha or None if nothing to commit.
    """
    if paths:
        for p in paths:
            rel = p.resolve().relative_to(repo.resolve(), walk_up=False)
            _run_git(repo, "add", "--", str(rel))
    else:
        _run_git(repo, "add", "-A")
    staged = _run_git(repo, "diff", "--cached", "--quiet", check=False)
    if staged.returncode == 0:
        return None
    _run_git(repo, "commit", "-m", message)
    r = _run_git(repo, "rev-parse", "HEAD")
    return r.stdout.strip()


def get_head_sha(repo: Path) -> str:
    r = _run_git(repo, "rev-parse", "HEAD")
    return r.stdout.strip()
