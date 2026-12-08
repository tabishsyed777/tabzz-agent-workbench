import { useState, useEffect, FormEvent, Fragment } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";
type Row = {
  id: number;
  stage: number;
  sha: string;
  manifest: string;
  created: string;
};
type Log = {
  seq: number;
  stage: number;
  kind: string;
  message: string;
  time: string;
};
type Project = {
  id: string;
  name: string;
  prompt: string;
  mode: string;
  state: string;
  step: number;
  error: string;
  control: string;
  repairs: number;
  artifacts: Row[];
  events: Log[];
  tests: { id: number; report: string }[];
  attempts: {
    id: number;
    stage: number;
    result: string | null;
    started: string;
  }[];
};
type Worker = {
  id: number;
  model: string;
  tokens: number;
  timeout: number;
  enabled: number;
};
type Settings = {
  workers: Worker[];
  roles: string[];
  templates: { stage: number; body: string }[];
};
const roles = [
  "Independent reviewer",
  "Lead developer",
  "Feature developer",
  "Integration developer",
  "Testing engineer",
  "Final review",
];
export async function api(path: string, options?: RequestInit) {
  const r = await fetch(path, options);
  if (!r.ok) {
    const e = await r.json().catch(() => ({}));
    throw Error(
      typeof e.detail === "string"
        ? e.detail
        : "Request failed (" + r.status + ")",
    );
  }
  return r.json();
}
function json(method: string, body: unknown) {
  return {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
}
const base = "/api/projects";
function App() {
  const [auth, A] = useState(false),
    [page, P] = useState("Workbench"),
    [list, L] = useState<Project[]>([]),
    [id, I] = useState(""),
    [p, D] = useState<Project | null>(null),
    [error, E] = useState(""),
    [status, S] = useState(""),
    [filter, F] = useState(""),
    [settings, G] = useState<Settings | null>(null),
    [mode, M] = useState("simulation"),
    [busy, B] = useState(false);
  async function attempt(fn: () => Promise<void>) {
    E("");
    S("");
    B(true);
    try {
      await fn();
    } catch (e) {
      E(String((e as Error).message));
    } finally {
      B(false);
    }
  }
  async function refresh() {
    L(await api(base));
    G(await api("/api/settings"));
  }
  useEffect(() => {
    api("/api/health")
      .then(() => A(true))
      .catch(() => {});
  }, []);
  useEffect(() => {
    if (auth) refresh().catch((e) => E(e.message));
  }, [auth]);
  useEffect(() => {
    if (!id) return;
    let active = true;
    D(null);
    let seq = 0;
    async function update() {
      const data = await api(base + "/" + id);
      const last = data.events.at(-1)?.seq ?? 0;
      if (active && last >= seq) {
        seq = last;
        D(data);
        L((prev) => prev.map((x) => (x.id === id ? data : x)));
      }
    }
    update().catch((e) => E(e.message));
    const stream = new EventSource(base + "/" + id + "/events");
    stream.onmessage = () => update().catch((e) => E(e.message));
    return () => {
      active = false;
      stream.close();
    };
  }, [id]);
  async function create(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    if (!(form.get("upload") as File)?.size) form.delete("upload");
    await attempt(async () => {
      const { id } = await api(base, { method: "POST", body: form });
      await refresh();
      I(id);
      P("Project");
      await api(base + "/" + id + "/start", { method: "POST" });
    });
  }
  function controls() {
    if (!p) return null;
    const acts: Record<string, string[]> = {
      CREATED: ["start", "cancel"],
      RUNNING: ["pause", "cancel"],
      QUEUED: ["pause", "cancel"],
      PAUSED: ["resume", "cancel"],
      FAILED: ["retry", "cancel"],
      BLOCKED: ["retry", "cancel"],
      AWAITING_APPROVAL: ["approve", "cancel"],
    };
    return (acts[p.state] ?? []).map((a) => (
      <button
        key={a}
        disabled={busy || !!p.control}
        onClick={() =>
          attempt(async () => {
            if (
              a === "approve" &&
              !window.confirm("Approve delivery of this final snapshot?")
            )
              return;
            await api(base + "/" + id + "/" + a, { method: "POST" });
            D(await api(base + "/" + id));
          })
        }
      >
        {a === "approve" ? "Approve delivery" : a}
      </button>
    ));
  }
  if (!auth)
    return (
      <main className="login">
        <span className="brand">◈ Tabzz Agent Workbench</span>
        <h1>Open your workbench</h1>
        <p>Enter the local access token printed by the startup script.</p>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const token = new FormData(e.currentTarget).get("token");
            attempt(async () => {
              await api("/login", json("POST", { token }));
              A(true);
            });
          }}
        >
          <label>
            Access token
            <input type="password" name="token" required autoComplete="off" />
          </label>
          <button>Unlock workbench</button>
        </form>
        <Alert text={error} />
      </main>
    );
  return (
    <div className="layout">
      <aside>
        <div className="brand">◈ Tabzz Agent Workbench</div>
        <nav>
          {[
            "Workbench",
            "Projects",
            "Workers",
            "Prompt templates",
            ...(id
              ? ["Project", "Artifacts", "Test reports", "Execution logs"]
              : []),
          ].map((x) => (
            <button
              key={x}
              className={page === x ? "selected" : ""}
              onClick={() => P(x)}
            >
              {x}
            </button>
          ))}
        </nav>
        <small>Local workspace</small>
      </aside>
      <main>
        <header>
          <span>Engineering workspace</span>
          <b>● &nbsp; Local</b>
        </header>
        <Alert text={error} />
        {status && <p role="status">{status}</p>}
        {page === "Workbench" && (
          <>
            <h1>Start a project</h1>
            <p>
              Give your workers a brief and follow each handoff through final
              review.
            </p>
            <form onSubmit={create}>
              <label>
                Project name
                <input
                  name="name"
                  required
                  maxLength={100}
                  placeholder="Inventory service"
                />
              </label>
              <label>
                Master prompt
                <textarea
                  name="prompt"
                  required
                  rows={6}
                  maxLength={16000}
                  placeholder="Describe what to build and how you will verify it."
                />
              </label>
              <section className="pair">
                <label>
                  Source ZIP
                  <input type="file" accept=".zip" name="upload" />
                </label>
                <label>
                  Execution mode
                  <select
                    name="mode"
                    value={mode}
                    onChange={(e) => M(e.target.value)}
                  >
                    <option value="simulation">
                      Simulation · free local fixtures
                    </option>
                    <option value="live">Live · billed API calls</option>
                  </select>
                </label>
              </section>
              <section className="pair">
                <label>
                  Repair limit
                  <input
                    type="number"
                    name="cap"
                    min="0"
                    max="5"
                    defaultValue="3"
                  />
                </label>
                {mode === "simulation" && (
                  <label>
                    Simulation scenario
                    <select name="fixture">
                      <option value="standard">Successful handoff</option>
                      <option value="repair">Acceptance test fails once</option>
                      <option value="failure">Developer fails once</option>
                    </select>
                  </label>
                )}
              </section>
              {mode === "live" && (
                <label>
                  <input type="checkbox" required /> I authorize API usage for
                  this project.
                </label>
              )}
              <button disabled={busy}>Start project →</button>
            </form>
          </>
        )}
        {page === "Projects" && (
          <>
            <h1>Projects</h1>
            {list.length === 0 && <p>No projects yet.</p>}
            {list.map((x) => (
              <button
                className="row"
                key={x.id}
                onClick={() => {
                  I(x.id);
                  P("Project");
                }}
              >
                <strong>{x.name}</strong>
                <span>
                  {x.mode} · {x.state}
                </span>
              </button>
            ))}
          </>
        )}
        {page === "Project" && p && (
          <>
            <div className="eyebrow">{p.mode} mode</div>
            <h1>{p.name}</h1>
            <p>{p.prompt}</p>
            <section className="strip">
              <strong>{p.state.replaceAll("_", " ")}</strong>
              <span>
                {p.step} / 6 stages · {p.repairs}{" "}
                {p.repairs === 1 ? "repair" : "repairs"}
              </span>
            </section>
            <Alert text={p.error} />
            {p.control && (
              <p>Requested {p.control.toLowerCase()} at next stage boundary</p>
            )}
            <div className="actions">{controls()}</div>
            <h2>Worker activity</h2>
            {roles.map((role, i) => {
              const a = p.attempts.filter((v) => v.stage === i).at(-1);
              return (
                <div className="row" key={role}>
                  <span className="number">
                    {i === 5 ? "01" : "0" + (i + 1)}
                  </span>
                  <div>
                    <strong>{role}</strong>
                    <small>
                      {a
                        ? "Started " + a.started + " UTC"
                        : "Waiting for handoff"}
                    </small>
                  </div>
                  <span>
                    {a?.result
                      ? "Snapshot saved"
                      : a && i === p.step
                        ? p.state
                        : "Queued"}
                  </span>
                </div>
              );
            })}
          </>
        )}
        {page === "Artifacts" && p && (
          <>
            <h1>Artifact history</h1>
            {!p.artifacts.length && <p>No snapshots yet.</p>}
            {p.artifacts.map((a) => (
              <article key={a.id}>
                <strong>{roles[a.stage]}</strong>
                <small>{a.created} UTC</small>
                <code>{a.sha}</code>
                <details>
                  <summary>Inspect manifest</summary>
                  <pre>{JSON.stringify(JSON.parse(a.manifest), null, 2)}</pre>
                </details>
                {a.stage !== 5 || p.state === "COMPLETED" ? (
                  <a href={base + "/" + id + "/artifacts/" + a.id}>
                    Download ZIP
                  </a>
                ) : (
                  <small>Awaiting approval</small>
                )}
              </article>
            ))}
          </>
        )}
        {page === "Test reports" && p && (
          <>
            <h1>Test reports</h1>
            {!p.tests.length && <p>No verifier results recorded.</p>}
            {p.tests.map((t) => (
              <article key={t.id}>
                <pre>{JSON.stringify(JSON.parse(t.report), null, 2)}</pre>
              </article>
            ))}
          </>
        )}
        {page === "Execution logs" && p && (
          <>
            <h1>Execution logs</h1>
            <label>
              Search events
              <input value={filter} onChange={(e) => F(e.target.value)} />
            </label>
            <button
              onClick={() => {
                const u = URL.createObjectURL(
                  new Blob([JSON.stringify(p.events, null, 2)]),
                );
                const a = document.createElement("a");
                a.href = u;
                a.download = "events.json";
                a.click();
                setTimeout(() => URL.revokeObjectURL(u), 500);
              }}
            >
              Export logs
            </button>
            {p.events
              .filter((e) =>
                JSON.stringify(e).toLowerCase().includes(filter.toLowerCase()),
              )
              .map((e) => (
                <article key={e.seq}>
                  <small>
                    {e.time} · {roles[e.stage]}
                  </small>
                  <strong>{e.kind}</strong>
                  <p>{e.message}</p>
                </article>
              ))}
          </>
        )}
        {page === "Workers" && settings && (
          <>
            <h1>Worker connections</h1>
            {settings.workers.map((w) => (
              <form
                key={w.id}
                onSubmit={(e) => {
                  e.preventDefault();
                  const f = new FormData(e.currentTarget);
                  const key = f.get("key");
                  attempt(async () => {
                    await api(
                      "/api/workers/" + w.id,
                      json("PUT", {
                        model: f.get("model"),
                        enabled: f.has("enabled"),
                        tokens: Number(f.get("tokens")),
                        timeout: Number(f.get("timeout")),
                        ...(f.has("remove") ? { key: "" } : key ? { key } : {}),
                      }),
                    );
                    S("Configuration saved");
                    await refresh();
                  });
                }}
              >
                <h2>
                  Claude {w.id} · {roles[w.id - 1]}
                </h2>
                <label>
                  Model ID
                  <input name="model" defaultValue={w.model} />
                </label>
                <label>
                  Replace API key
                  <input
                    type="password"
                    name="key"
                    autoComplete="new-password"
                  />
                </label>
                <div className="pair">
                  <label>
                    Token budget
                    <input
                      type="number"
                      name="tokens"
                      defaultValue={w.tokens}
                    />
                  </label>
                  <label>
                    Timeout (seconds)
                    <input
                      type="number"
                      name="timeout"
                      defaultValue={w.timeout}
                    />
                  </label>
                </div>
                <label>
                  <input
                    type="checkbox"
                    name="enabled"
                    defaultChecked={!!w.enabled}
                  />{" "}
                  Enabled
                </label>
                <label>
                  <input type="checkbox" name="remove" /> Remove saved key
                </label>
                <div className="actions">
                  <button>Save connection</button>
                  <button
                    type="button"
                    onClick={() =>
                      attempt(async () => {
                        const r = await api("/api/workers/" + w.id + "/test", {
                          method: "POST",
                        });
                        S("Model lookup verified for " + r.model);
                      })
                    }
                  >
                    Test saved connection
                  </button>
                </div>
              </form>
            ))}
          </>
        )}
        {page === "Prompt templates" && settings && (
          <>
            <h1>Prompt templates</h1>
            {settings.templates.map((t) => (
              <Fragment key={t.stage}>
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    const body = new FormData(e.currentTarget).get("body");
                    attempt(async () => {
                      await api(
                        "/api/templates/" + t.stage,
                        json("PUT", { body }),
                      );
                      S("Template saved");
                    });
                  }}
                >
                  <label>
                    {roles[t.stage]}
                    <textarea
                      name="body"
                      rows={3}
                      defaultValue={t.body}
                      required
                    />
                  </label>
                  <button>Save template</button>
                </form>
              </Fragment>
            ))}
          </>
        )}
      </main>
    </div>
  );
}
function Alert({ text }: { text: string }) {
  return text ? (
    <p className="alert" role="alert">
      {text}
    </p>
  ) : null;
}
const root = document.getElementById("root");
if (root) createRoot(root).render(<App />);
export { App };
