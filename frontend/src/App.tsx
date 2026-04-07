import { useCallback, useEffect, useState, type CSSProperties } from "react";
import {
  type ChatResponse,
  createSession,
  fetchConfig,
  fetchSessionLog,
  sendChat,
  type ServerConfig,
} from "./api";

const AGENTS = [
  "Producer",
  "Editor",
  "Archivist",
  "Analyst",
  "Coordinator",
] as const;

const SESSION_KEY = "gsm_session_id";

type UiMsg =
  | { kind: "user"; text: string; agent: string }
  | {
      kind: "assistant";
      text: string;
      tools?: { name: string; args: Record<string, unknown> }[] | null;
    }
  | { kind: "commit"; sha: string; message?: string };

function logEventsToUi(rows: unknown[]): UiMsg[] {
  const out: UiMsg[] = [];
  for (const row of rows) {
    if (!row || typeof row !== "object") continue;
    const e = row as Record<string, unknown>;
    if (e.type === "user" && typeof e.content === "string") {
      out.push({
        kind: "user",
        text: e.content,
        agent: typeof e.agent_role === "string" ? e.agent_role : "?",
      });
    } else if (e.type === "assistant") {
      const tc = e.tool_calls;
      let tools: { name: string; args: Record<string, unknown> }[] | undefined;
      if (Array.isArray(tc)) {
        tools = tc.map((t) => {
          const o = t as Record<string, unknown>;
          return {
            name: String(o.name ?? ""),
            args: (o.arguments as Record<string, unknown>) ?? {},
          };
        });
      }
      out.push({
        kind: "assistant",
        text: typeof e.content === "string" ? e.content : "",
        tools: tools?.length ? tools : undefined,
      });
    } else if (e.type === "git_commit" && typeof e.sha === "string") {
      out.push({
        kind: "commit",
        sha: e.sha,
        message: typeof e.message === "string" ? e.message : undefined,
      });
    }
  }
  return out;
}

function newSessionId(): string {
  return crypto.randomUUID();
}

export function App() {
  const [config, setConfig] = useState<ServerConfig | null>(null);
  const [sessionId, setSessionId] = useState<string>(() => {
    return sessionStorage.getItem(SESSION_KEY) || newSessionId();
  });
  const [repoPath, setRepoPath] = useState("");
  const [baseBranch, setBaseBranch] = useState("main");
  const [provider, setProvider] = useState<"openai" | "anthropic">("openai");
  const [modelId, setModelId] = useState("");
  const [agent, setAgent] = useState<(typeof AGENTS)[number]>("Producer");
  const [messages, setMessages] = useState<UiMsg[]>([]);
  const [input, setInput] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [sessionReady, setSessionReady] = useState(false);

  useEffect(() => {
    sessionStorage.setItem(SESSION_KEY, sessionId);
  }, [sessionId]);

  useEffect(() => {
    fetchConfig()
      .then((c) => {
        setConfig(c);
        setBaseBranch(c.git_base_branch);
        setProvider(c.llm_provider);
        setModelId(
          c.llm_provider === "openai" ? c.openai_model : c.anthropic_model
        );
        if (c.default_git_repo) setRepoPath(c.default_git_repo);
      })
      .catch((e: Error) => setError(e.message));
  }, []);

  const loadHistory = useCallback(async () => {
    try {
      const log = await fetchSessionLog(sessionId);
      setMessages(logEventsToUi(log));
      setError(null);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, [sessionId]);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  const saveSession = async () => {
    setError(null);
    try {
      await createSession({
        session_id: sessionId,
        repo_path: repoPath,
        base_branch: baseBranch || undefined,
        llm_provider: provider,
        model_id: modelId.trim() || null,
      });
      setSessionReady(true);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e));
      setSessionReady(false);
    }
  };

  const onSend = async () => {
    const text = input.trim();
    if (!text || loading) return;
    setInput("");
    setError(null);
    setLoading(true);
    setMessages((m) => [
      ...m,
      { kind: "user", text, agent },
    ]);
    try {
      const res: ChatResponse = await sendChat({
        session_id: sessionId,
        agent_role: agent,
        message: text,
      });
      setMessages((m) => [
        ...m,
        {
          kind: "assistant",
          text: res.assistant_message,
          tools: res.tool_trace?.length
            ? res.tool_trace.map((t) => ({
                name: t.name,
                args: t.arguments,
              }))
            : undefined,
        },
      ]);
      if (res.commit_sha) {
        setMessages((m) => [
          ...m,
          { kind: "commit", sha: res.commit_sha! },
        ]);
      }
      setSessionReady(true);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e));
      setMessages((m) => {
        const copy = [...m];
        const last = copy[copy.length - 1];
        if (last?.kind === "user" && last.text === text) copy.pop();
        return copy;
      });
    } finally {
      setLoading(false);
    }
  };

  const newChatSession = () => {
    const id = newSessionId();
    setSessionId(id);
    setMessages([]);
    setSessionReady(false);
    setError(null);
  };

  return (
    <div>
      <header
        style={{
          borderBottom: "1px solid #2a2f38",
          paddingBottom: "1rem",
          marginBottom: "1rem",
        }}
      >
        <h1 style={{ margin: "0 0 0.25rem", fontWeight: 600, fontSize: "1.35rem" }}>
          Game Studio Manager
        </h1>
        <p style={{ margin: 0, color: "#9aa0a6", fontSize: "0.9rem" }}>
          Chat with role agents; changes commit on branch{" "}
          <code style={{ color: "#c9d1d9" }}>gsm/&lt;session&gt;</code> in your
          repo.
        </p>
      </header>

      <section
        style={{
          background: "#1a1d23",
          padding: "1rem",
          borderRadius: "8px",
          marginBottom: "1rem",
          border: "1px solid #2a2f38",
        }}
      >
        <h2 style={{ margin: "0 0 0.75rem", fontSize: "1rem" }}>Session settings</h2>
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            gap: "0.75rem",
          }}
        >
          <label style={{ gridColumn: "1 / -1" }}>
            <span style={{ display: "block", fontSize: "0.8rem", color: "#9aa0a6" }}>
              Git repo (absolute path)
            </span>
            <input
              value={repoPath}
              onChange={(e) => setRepoPath(e.target.value)}
              style={inputStyle}
              placeholder="/path/to/game-repo"
            />
          </label>
          <label>
            <span style={{ display: "block", fontSize: "0.8rem", color: "#9aa0a6" }}>
              Base branch
            </span>
            <input
              value={baseBranch}
              onChange={(e) => setBaseBranch(e.target.value)}
              style={inputStyle}
            />
          </label>
          <label>
            <span style={{ display: "block", fontSize: "0.8rem", color: "#9aa0a6" }}>
              LLM provider
            </span>
            <select
              value={provider}
              onChange={(e) =>
                setProvider(e.target.value as "openai" | "anthropic")
              }
              style={inputStyle}
            >
              <option value="openai">OpenAI</option>
              <option value="anthropic">Anthropic (Claude)</option>
            </select>
          </label>
          <label style={{ gridColumn: "1 / -1" }}>
            <span style={{ display: "block", fontSize: "0.8rem", color: "#9aa0a6" }}>
              Model id
            </span>
            <input
              value={modelId}
              onChange={(e) => setModelId(e.target.value)}
              style={inputStyle}
              placeholder={
                provider === "openai" ? "gpt-4o-mini" : "claude-sonnet-4-20250514"
              }
            />
          </label>
        </div>
        <div style={{ marginTop: "0.75rem", display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
          <button type="button" style={btnStyle} onClick={() => void saveSession()}>
            Save session to server
          </button>
          <button type="button" style={btnSecondary} onClick={() => void loadHistory()}>
            Reload log
          </button>
          <button type="button" style={btnSecondary} onClick={newChatSession}>
            New session id
          </button>
        </div>
        <p style={{ fontSize: "0.75rem", color: "#6e7681", margin: "0.5rem 0 0" }}>
          Session id: <code>{sessionId}</code>
          {sessionReady ? " · saved" : ""}
          {config ? ` · config loaded` : ""}
        </p>
      </section>

      {error && (
        <div
          style={{
            background: "#3d1f1f",
            border: "1px solid #c93c37",
            padding: "0.75rem",
            borderRadius: "6px",
            marginBottom: "1rem",
          }}
        >
          {error}
        </div>
      )}

      <section>
        <div style={{ marginBottom: "0.75rem", display: "flex", alignItems: "center", gap: "0.75rem" }}>
          <label style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
            <span style={{ fontSize: "0.9rem", color: "#9aa0a6" }}>Agent</span>
            <select
              value={agent}
              onChange={(e) =>
                setAgent(e.target.value as (typeof AGENTS)[number])
              }
              style={{ ...inputStyle, margin: 0, width: "auto" }}
            >
              {AGENTS.map((a) => (
                <option key={a} value={a}>
                  {a}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div
          style={{
            minHeight: "240px",
            maxHeight: "55vh",
            overflowY: "auto",
            border: "1px solid #2a2f38",
            borderRadius: "8px",
            padding: "0.75rem",
            background: "#16181d",
            marginBottom: "0.75rem",
          }}
        >
          {messages.length === 0 ? (
            <p style={{ color: "#6e7681", margin: 0 }}>No messages yet.</p>
          ) : (
            messages.map((msg, i) => <MessageBubble key={i} msg={msg} />)
          )}
        </div>

        <div style={{ display: "flex", gap: "0.5rem", alignItems: "flex-end" }}>
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                void onSend();
              }
            }}
            rows={3}
            placeholder="Message… (Enter to send, Shift+Enter newline)"
            style={{
              ...inputStyle,
              flex: 1,
              resize: "vertical",
              minHeight: "4rem",
              fontFamily: "inherit",
            }}
          />
          <button
            type="button"
            style={{ ...btnStyle, alignSelf: "stretch" }}
            disabled={loading}
            onClick={() => void onSend()}
          >
            {loading ? "…" : "Send"}
          </button>
        </div>
      </section>
    </div>
  );
}

function MessageBubble({ msg }: { msg: UiMsg }) {
  if (msg.kind === "user") {
    return (
      <div style={{ marginBottom: "0.75rem", textAlign: "right" }}>
        <div style={{ fontSize: "0.7rem", color: "#6e7681", marginBottom: "0.2rem" }}>
          {msg.agent} (you)
        </div>
        <div
          style={{
            display: "inline-block",
            textAlign: "left",
            background: "#1f3d5c",
            padding: "0.5rem 0.75rem",
            borderRadius: "8px",
            maxWidth: "85%",
            whiteSpace: "pre-wrap",
          }}
        >
          {msg.text}
        </div>
      </div>
    );
  }
  if (msg.kind === "assistant") {
    return (
      <div style={{ marginBottom: "0.75rem" }}>
        <div style={{ fontSize: "0.7rem", color: "#6e7681", marginBottom: "0.2rem" }}>
          Assistant
        </div>
        <div
          style={{
            background: "#252a32",
            padding: "0.5rem 0.75rem",
            borderRadius: "8px",
            whiteSpace: "pre-wrap",
          }}
        >
          {msg.text}
          {msg.tools && msg.tools.length > 0 && (
            <details style={{ marginTop: "0.5rem", fontSize: "0.85rem" }}>
              <summary style={{ cursor: "pointer", color: "#9aa0a6" }}>
                Tool calls ({msg.tools.length})
              </summary>
              <ul style={{ margin: "0.35rem 0 0", paddingLeft: "1.1rem" }}>
                {msg.tools.map((t, j) => (
                  <li key={j} style={{ marginBottom: "0.25rem" }}>
                    <code>{t.name}</code>
                    <pre
                      style={{
                        margin: "0.25rem 0 0",
                        fontSize: "0.75rem",
                        overflow: "auto",
                        background: "#1a1d23",
                        padding: "0.35rem",
                        borderRadius: "4px",
                      }}
                    >
                      {JSON.stringify(t.args, null, 2)}
                    </pre>
                  </li>
                ))}
              </ul>
            </details>
          )}
        </div>
      </div>
    );
  }
  return (
    <div
      style={{
        fontSize: "0.8rem",
        color: "#7ee787",
        marginBottom: "0.5rem",
      }}
    >
      Commit: <code>{msg.sha.slice(0, 7)}</code>
      {msg.message && (
        <span style={{ color: "#9aa0a6" }}> — {msg.message}</span>
      )}
    </div>
  );
}

const inputStyle: CSSProperties = {
  width: "100%",
  marginTop: "0.2rem",
  padding: "0.4rem 0.5rem",
  borderRadius: "6px",
  border: "1px solid #3d444f",
  background: "#0d0f12",
  color: "#e8eaed",
  fontSize: "0.95rem",
};

const btnStyle: CSSProperties = {
  padding: "0.45rem 0.9rem",
  borderRadius: "6px",
  border: "none",
  background: "#238636",
  color: "#fff",
  cursor: "pointer",
  fontWeight: 500,
};

const btnSecondary: CSSProperties = {
  ...btnStyle,
  background: "#30363d",
  color: "#e8eaed",
};
