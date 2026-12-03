import { useEffect, useState } from "react";
import { CheckCircle2, KeyRound, Play, RotateCcw, ShieldAlert, Timer, Zap } from "lucide-react";
import { apiFetch, ApiFailure } from "./api";
import {
  RAIL,
  RAIL_LABELS,
  buildTokenBody,
  defaultArguments,
  describeError,
  formatCountdown,
  isExpired,
  maskToken,
  needsIdempotencyKey,
  newTaskId,
  nodeState,
  remainingSeconds,
  scopeFor,
  toolsFor,
} from "./lifecycle-logic";
import { usePrefersReducedMotion } from "./usePrefersReducedMotion";
import type { Attempt, Identity, InvokeResult, Stage, ToolInfo, TokenIssued } from "./types";

const STEP_MS = 650;

export default function Lifecycle() {
  const [identities, setIdentities] = useState<Identity[]>([]);
  const [tools, setTools] = useState<ToolInfo[]>([]);
  const [loadError, setLoadError] = useState("");
  const [agentId, setAgentId] = useState("");
  const [tool, setTool] = useState("");
  const [task, setTask] = useState(() => newTaskId());
  const [ttl, setTtl] = useState(12);
  const [issued, setIssued] = useState<TokenIssued | null>(null);
  const [lit, setLit] = useState<Stage[]>([]);
  const [now, setNow] = useState(() => Date.now());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [attempts, setAttempts] = useState<Attempt[]>([]);
  const [lastUse, setLastUse] = useState<InvokeResult | null>(null);
  const reduced = usePrefersReducedMotion();

  useEffect(() => {
    Promise.all([apiFetch<Identity[]>("/api/v1/identities"), apiFetch<ToolInfo[]>("/api/v1/tools")])
      .then(([ids, catalogue]) => {
        setIdentities(ids);
        setTools(catalogue);
        setAgentId(ids[0]?.spiffe_id ?? "");
      })
      .catch((failure: unknown) => setLoadError(failure instanceof Error ? failure.message : "Could not load"));
  }, []);

  const identity = identities.find((item) => item.spiffe_id === agentId);
  const allowedTools = toolsFor(identity);

  useEffect(() => {
    if (identity && !allowedTools.includes(tool)) setTool(allowedTools[0] ?? "");
  }, [agentId, identities]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!issued) return undefined;
    const timer = window.setInterval(() => setNow(Date.now()), 250);
    return () => window.clearInterval(timer);
  }, [issued]);

  const expiresMs = issued ? issued.claims.exp * 1000 : 0;
  const expired = issued ? isExpired(expiresMs, now) : false;
  const remaining = issued ? remainingSeconds(expiresMs, now) : 0;
  const rail: Stage[] = expired && !lit.includes("expired") ? [...lit, "expired"] : lit;
  const current: Stage | null = rail.length ? rail[rail.length - 1] : null;

  const animate = (stages: Stage[]) => {
    if (reduced) {
      setLit(stages);
      return;
    }
    setLit([]);
    stages.forEach((_stage, index) => {
      window.setTimeout(() => setLit(stages.slice(0, index + 1)), (index + 1) * STEP_MS);
    });
  };

  const record = (label: string, outcome: Attempt["outcome"], code: string, status: number) =>
    setAttempts((previous) => [{ label, outcome, code, status }, ...previous].slice(0, 12));

  const request = async (scopes: string[] = [], label = "Request and attest") => {
    if (!identity) return;
    setBusy(true);
    setError("");
    try {
      const body = buildTokenBody({ identity, tool, task, ttl, scopes });
      const response = await apiFetch<TokenIssued>("/api/v1/tokens", undefined, {
        method: "POST",
        body: JSON.stringify(body),
      });
      setIssued(response);
      setLastUse(null);
      setNow(Date.now());
      animate(["requested", "attested", "issued"]);
      record(label, "accepted", "issued", 201);
    } catch (failure) {
      const code = failure instanceof ApiFailure ? failure.code : "network_error";
      const status = failure instanceof ApiFailure ? failure.status : 0;
      setError(describeError(code));
      record(label, "refused", code, status);
      if (!scopes.length) setIssued(null);
    } finally {
      setBusy(false);
    }
  };

  const useToken = async (targetTool: string, label: string) => {
    if (!issued) return;
    setBusy(true);
    setError("");
    try {
      const headers: Record<string, string> = { "X-Task-Id": issued.claims.task_id };
      if (needsIdempotencyKey(targetTool)) headers["Idempotency-Key"] = `demo-${issued.claims.jti.slice(0, 8)}-${Date.now()}`;
      const response = await apiFetch<InvokeResult>(`/api/v1/tools/${targetTool}/invoke`, issued.token, {
        method: "POST",
        body: JSON.stringify({ arguments: defaultArguments(targetTool) }),
        headers,
      });
      setLastUse(response);
      record(label, "accepted", response.outcome, 200);
      setLit((previous) => (previous.includes("used") ? previous : [...previous.filter((s) => s !== "expired"), "used"]));
    } catch (failure) {
      const code = failure instanceof ApiFailure ? failure.code : "network_error";
      const status = failure instanceof ApiFailure ? failure.status : 0;
      setError(describeError(code));
      record(label, "refused", code, status);
      setLastUse(null);
    } finally {
      setBusy(false);
    }
  };

  const otherTool = tools.find((item) => issued && item.name !== issued.claims.tool)?.name ?? "";
  const forget = () => {
    setIssued(null);
    setLit([]);
    setLastUse(null);
    setError("");
    setTask(newTaskId());
  };

  return (
    <section className="fade-in lifecycle-page">
      <div className="section-heading">
        <span className="eyebrow">WORKSPACE / WORKLOAD IDENTITY</span>
        <h1>Token Lifecycle</h1>
        <p>Request, attest, issue, use and expire. Each token is bound to one agent, one task and one tool, and lives for seconds.</p>
      </div>
      {loadError && <div className="error-banner" role="alert">{loadError}</div>}

      <div className="card lifecycle-rail-card" aria-label="Token lifecycle rail">
        <div className={`rail ${reduced ? "reduced" : ""}`} data-testid="lifecycle-rail">
          <div className="rail-line" aria-hidden="true" />
          {issued && !reduced && <span className="rail-dot" aria-hidden="true" key={lit.length} />}
          {RAIL.map((stage, index) => {
            const state = nodeState(stage, rail, current);
            return (
              <div key={stage} className={`rail-node ${state} stage-${stage}`}
                data-stage={stage} data-state={state} aria-current={current === stage ? "step" : undefined}>
                <span className="rail-index">{index + 1}</span>
                <strong>{RAIL_LABELS[stage]}</strong>
                <small>
                  {stage === "requested" && "agent asks for one tool"}
                  {stage === "attested" && "selectors match the registry"}
                  {stage === "issued" && "RS256, one audience, short exp"}
                  {stage === "used" && "tool checks audience, scope, task"}
                  {stage === "expired" && (expired ? "refused after exp" : "exp is enforced at every use")}
                </small>
              </div>
            );
          })}
        </div>
        <p className="rail-caption">
          {issued
            ? expired
              ? "The token has passed exp. Every further use is refused with token_expired."
              : `Live token: ${formatCountdown(remaining)} left. Lifetime applied: ${issued.ttl_applied} seconds.`
            : "No token yet. Choose an agent and a tool, then request one."}
        </p>
      </div>

      <div className="lifecycle-grid">
        <form className="card lifecycle-form" onSubmit={(event) => { event.preventDefault(); void request(); }}>
          <h2><KeyRound size={17} className="teal" /> Ask for a token</h2>
          <label>Agent identity
            <select id="agent" value={agentId} onChange={(event) => setAgentId(event.target.value)}>
              {identities.map((item) => <option key={item.spiffe_id} value={item.spiffe_id}>{item.display_name}</option>)}
            </select>
          </label>
          <label>Tool (audience)
            <select id="tool" value={tool} onChange={(event) => setTool(event.target.value)}>
              {allowedTools.map((name) => <option key={name} value={name}>{name}</option>)}
            </select>
          </label>
          <div className="scope-chips" aria-label="Scope granted for this tool">
            <span className="muted">Scope for this tool</span>
            <code className="scope-chip">{scopeFor(identity, tool) || "none"}</code>
          </div>
          <label>Task ID
            <input id="task" value={task} onChange={(event) => setTask(event.target.value)} />
          </label>
          <label>Lifetime (seconds)
            <input id="ttl" type="range" min={5} max={60} value={ttl} onChange={(event) => setTtl(Number(event.target.value))} />
            <span className="ttl-readout">{ttl} s</span>
          </label>
          <button className="primary" disabled={busy || !identity || !tool}>
            <Play size={15} /> {busy ? "Working..." : "Request and attest token"}
          </button>
        </form>

        <div className="card lifecycle-token">
          <h2><Timer size={17} className="teal" /> The token in memory</h2>
          {issued ? (
            <>
              <p className="token-mask" aria-label="Masked token">{maskToken(issued.token)}</p>
              <dl className="claims">
                <dt>sub</dt><dd><code>{issued.claims.sub}</code></dd>
                <dt>aud</dt><dd><code>{issued.claims.aud}</code></dd>
                <dt>scope</dt><dd>{issued.claims.scope.map((item) => <span key={item} className="scope-chip">{item}</span>)}</dd>
                <dt>task</dt><dd><code>{issued.claims.task_id}</code></dd>
                <dt>jti</dt><dd><code>{issued.claims.jti.slice(0, 12)}...</code></dd>
                <dt>fingerprint</dt><dd><code>{issued.fingerprint}</code></dd>
                <dt>expires</dt><dd className={expired ? "bad-text" : ""}>{expired ? "expired" : formatCountdown(remaining)}</dd>
              </dl>
              <div className="token-actions">
                <button className="primary" disabled={busy || expired} onClick={() => void useToken(issued.claims.tool, `Use on ${issued.claims.tool}`)}>
                  <Zap size={15} /> Use token on {issued.claims.tool}
                </button>
                <button className="secondary" disabled={busy || !otherTool} onClick={() => void useToken(otherTool, `Audience test: ${otherTool}`)}>
                  <ShieldAlert size={15} /> Use on {otherTool} (expect wrong_audience)
                </button>
                <button className="secondary" disabled={busy || expired}
                  onClick={() => void request(["payments.refund"], "Escalate scope to payments.refund")}>
                  <ShieldAlert size={15} /> Ask for payments.refund (expect scope_escalation)
                </button>
                <button className="secondary" disabled={busy} onClick={forget}><RotateCcw size={15} /> Forget token</button>
              </div>
              {expired && <p className="explanation">Expired. Use it once more above to watch the resource refuse it, or request a new token.</p>}
            </>
          ) : (
            <p className="muted-copy">The broker returns the token once. This page keeps it in memory only, shows a masked form, and never stores it.</p>
          )}
          {error && <div className="error-inline" role="alert">{error}</div>}
          {lastUse && (
            <div className="result-banner ok" role="status">
              <strong><CheckCircle2 size={14} /> {lastUse.tool} {lastUse.outcome}</strong>
              <p>Attempts: {lastUse.attempts}. Result: {JSON.stringify(lastUse.result).slice(0, 180)}</p>
            </div>
          )}
        </div>
      </div>

      <div className="card attempt-log">
        <h2>Attempts in this session</h2>
        {attempts.length === 0 && <p className="muted-copy">Requests and uses appear here with their refusal codes.</p>}
        <ol className="attempt-list">
          {attempts.map((attempt, index) => (
            <li key={`${attempt.label}-${index}`} className={attempt.outcome}>
              <strong>{attempt.label}</strong> <span className={`status-chip ${attempt.outcome === "accepted" ? "good" : "bad"}`}>{attempt.status || "net"} {attempt.code}</span>
            </li>
          ))}
        </ol>
      </div>

      <div className="card scope-legend">
        <h2>Scopes for each agent identity</h2>
        <p className="muted-copy">The full matrix, with selectors and lifetimes, is on the Identities &amp; Scopes page. Anything outside these grants is denied.</p>
        <ul className="plain-list">
          {identities.map((item) => (
            <li key={item.spiffe_id}>
              <code>{item.spiffe_id.replace("spiffe://p32.test/", "")}</code>
              {Object.entries(item.tool_scopes).map(([name, scopes]) => (
                <span key={name} className="scope-chip">{name}: {scopes.join(", ")}</span>
              ))}
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
