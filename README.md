## Game Studio Manager

This program uses different AI agents to perform critical support roles for game development. It is designed to be generic enough to support most game projects.

It includes:
- A minimal web UI to chat with multiple role-based agents.
  - All chat history is logged to local JSONL files.
- The ability to configure a local git repository where the agents can read and write files, with changes automatically committed on a dedicated branch for each chat session.

### Support Roles

A specialized agent exists for each of the following support roles:

| Name       | Description                                             |
|-----------|---------------------------------------------------------|
| Producer  | keeps schedule, milestones, scope sane                  |
| Editor    | improves prose, dialogue, pacing, readability           |
| Archivist | owns story/series/franchise bible and continuity        |
| Analyst   | handles market research, positioning, launch timing     |
| Coordinator | turns ideas into vendor-ready briefs, tracks deliveries |

---

### Prerequisites

- **Python** 3.10+ (for the backend)
- **Node.js** 18+ and **npm** (for the frontend)
- An **OpenAI API key** (and optionally an Anthropic API key for Claude)
- A local folder that is already a **git repository** for your game project

> The app talks to the models via the API (per-token billing). A ChatGPT subscription alone is not enough; you still need an API key.

---

### 1. Backend setup

From the repository root:

```bash
cd backend
cp .env.example .env
```

Edit `backend/.env` and set at least:

```bash
OPENAI_API_KEY=sk-...
LLM_PROVIDER=openai        # or 'anthropic' if you configure Claude instead
# Optional defaults:
# DEFAULT_GIT_REPO=/absolute/path/to/your/game-repo
# DATA_DIR=/absolute/path/for/session/logs-and-metadata
```

- `DEFAULT_GIT_REPO` (optional) should be an **absolute path to a local git repo** on your machine, e.g. `/home/you/projects/my-game`. If omitted, you can set the repo path from the UI per session.
- `DATA_DIR` (optional) is where the backend writes JSON/JSONL logs and session metadata. If you do not set it, it defaults to `data/` under this repo.

Install backend dependencies (user site-packages is fine):

```bash
pip install --user fastapi uvicorn pydantic-settings openai>=1.56 anthropic>=0.40
```

Run the backend:

```bash
cd backend
PYTHONPATH=. uvicorn app.main:app --reload --host 127.0.0.1 --port 8765
```

You can sanity check it with:

```bash
curl http://127.0.0.1:8765/health
```

You should see:

```json
{\"status\": \"ok\"}
```

---

### 2. Frontend setup

From the repository root:

```bash
cd frontend
npm install
```

Run the Vite dev server:

```bash
npm run dev
```

By default this serves the UI on `http://localhost:5173`. The Vite dev server is configured to proxy `/api` and `/health` to the backend at `http://127.0.0.1:8765`, so **make sure the backend is running first**.

---

### 3. Using the app

1. Open the frontend in your browser: `http://localhost:5173`.
2. In **Session settings**:
   - Enter the absolute path to your game project repo (must already be a git repo).
   - Optionally adjust the base branch (default is `main`) and LLM provider/model.
   - Click **“Save session to server”**. This persists a session configuration and will cause the backend to work on a branch named `gsm/<sessionId>` inside your game repo.
3. Pick an **agent role** (Producer, Editor, Archivist, Analyst, Coordinator) and start chatting.

On each user message:
- The backend:
  - Ensures the `gsm/<sessionId>` branch exists and is checked out in your game repo.
  - Lets the chosen agent read and write files under that repo via safe tools (`list_dir`, `read_file`, `write_file`).
  - If there are staged changes after the turn, creates a commit in that branch.
- The UI:
  - Shows the assistant reply.
  - Shows a small commit line when a commit SHA is returned.
  - Lets you expand tool call details to see which files were read/written.

All turns and tool activity are recorded as JSONL under `data/logs/` (or `DATA_DIR/logs/` if overridden), so you can inspect or replay sessions later.

---

### 4. Notes and safety

- The model **never** runs arbitrary shell commands. It can only use a small set of file tools on the configured repo.
- Git operations (`checkout`, `add`, `commit`) are done by the backend and are scoped to the game repo you point it at.
- Each chat session uses its own branch `gsm/<sessionId>`, so you can review and merge changes into your main branch with your normal git workflow.