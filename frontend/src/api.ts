const apiBase = "";

export type ServerConfig = {
  default_git_repo: string | null;
  git_base_branch: string;
  llm_provider: "openai" | "anthropic";
  openai_model: string;
  anthropic_model: string;
};

function formatDetail(j: unknown): string | null {
  if (j && typeof j === "object" && "detail" in j) {
    const d = (j as { detail: unknown }).detail;
    if (typeof d === "string") return d;
    return JSON.stringify(d);
  }
  return null;
}

function errorFromText(text: string): string {
  try {
    return formatDetail(JSON.parse(text)) || text;
  } catch {
    return text;
  }
}

async function readErrorBody(r: Response): Promise<string> {
  const text = await r.text();
  return errorFromText(text);
}

export async function fetchConfig(): Promise<ServerConfig> {
  const r = await fetch(`${apiBase}/api/config`);
  const text = await r.text();
  if (!r.ok) throw new Error(errorFromText(text));
  return JSON.parse(text) as ServerConfig;
}

export async function createSession(body: {
  session_id: string;
  repo_path: string;
  base_branch?: string;
  llm_provider?: "openai" | "anthropic";
  model_id?: string | null;
}): Promise<void> {
  const r = await fetch(`${apiBase}/api/sessions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(await readErrorBody(r));
}

export type ChatResponse = {
  assistant_message: string;
  tool_trace: {
    name: string;
    arguments: Record<string, unknown>;
    result_preview: string;
  }[];
  commit_sha: string | null;
  tool_rounds_used: number;
  completed: boolean;
  session_branch: string;
  model: string;
  provider: string;
};

export async function sendChat(body: {
  session_id: string;
  agent_role: string;
  message: string;
}): Promise<ChatResponse> {
  const r = await fetch(`${apiBase}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const text = await r.text();
  if (!r.ok) throw new Error(errorFromText(text));
  return JSON.parse(text) as ChatResponse;
}

export async function fetchSessionLog(session_id: string): Promise<unknown[]> {
  const r = await fetch(`${apiBase}/api/sessions/${encodeURIComponent(session_id)}/log`);
  const text = await r.text();
  if (!r.ok) throw new Error(errorFromText(text));
  return JSON.parse(text) as unknown[];
}
