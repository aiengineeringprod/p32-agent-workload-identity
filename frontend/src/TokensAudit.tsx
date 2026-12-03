import { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { apiFetch } from "./api";
import type { AuditEvent, IssuedToken } from "./types";

const shortId = (value: string) => `${value.slice(0, 10)}...`;

/** Issued-token metadata and the audit trail for the tenant. Neither view can show a token. */
export default function TokensAudit() {
  const [tokens, setTokens] = useState<IssuedToken[]>([]);
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [error, setError] = useState("");
  const [filter, setFilter] = useState<"all" | "deny" | "allow">("all");

  const load = useCallback(() => {
    Promise.all([apiFetch<IssuedToken[]>("/api/v1/tokens"), apiFetch<AuditEvent[]>("/api/v1/audit")])
      .then(([issued, audit]) => {
        setTokens(issued);
        setEvents(audit);
        setError("");
      })
      .catch((failure: unknown) => setError(failure instanceof Error ? failure.message : "Could not load"));
  }, []);

  useEffect(() => load(), [load]);

  const visible = events.filter((event) => filter === "all" || event.decision === filter);

  return (
    <section className="fade-in">
      <div className="section-heading">
        <span className="eyebrow">WORKSPACE / WORKLOAD IDENTITY</span>
        <h1>Tokens &amp; Audit</h1>
        <p>Every issuance and every refusal is audited with its code and policy version. Only fingerprints and claims are stored; the tokens are not.</p>
      </div>
      <div className="filter-row">
        <button className="secondary" onClick={load}><RefreshCw size={14} /> Refresh</button>
        <label>Decision
          <select value={filter} onChange={(event) => setFilter(event.target.value as "all" | "deny" | "allow")}>
            <option value="all">All decisions</option>
            <option value="allow">Allowed</option>
            <option value="deny">Denied</option>
          </select>
        </label>
      </div>
      {error && <div className="error-banner" role="alert">{error}</div>}

      <h2 className="subhead">Issued tokens (metadata only)</h2>
      <div className="table-wrap">
        <table className="data-table" aria-label="Issued tokens">
          <thead>
            <tr><th>jti</th><th>Agent</th><th>Tool</th><th>Scope</th><th>Task</th><th>Status</th><th>Uses</th><th>Fingerprint</th></tr>
          </thead>
          <tbody>
            {tokens.length === 0 && <tr><td colSpan={8} className="muted-copy">No tokens issued yet.</td></tr>}
            {tokens.map((token) => (
              <tr key={token.jti}>
                <td><code>{shortId(token.jti)}</code></td>
                <td><code>{token.subject.replace("spiffe://p32.test/", "")}</code></td>
                <td>{token.tool}</td>
                <td><code>{token.scopes.join(" ")}</code></td>
                <td><code>{token.task_id}</code></td>
                <td><span className={`status-chip ${token.status === "active" ? "open" : "closed"}`}>{token.status}</span></td>
                <td>{token.use_count}</td>
                <td><code>{token.fingerprint}</code></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h2 className="subhead">Audit events</h2>
      <div className="table-wrap">
        <table className="data-table" aria-label="Audit events">
          <thead>
            <tr><th>When</th><th>Action</th><th>Decision</th><th>Code</th><th>Actor</th><th>Resource</th><th>Policy</th></tr>
          </thead>
          <tbody>
            {visible.length === 0 && <tr><td colSpan={7} className="muted-copy">No events for this filter.</td></tr>}
            {visible.map((event) => (
              <tr key={event.id}>
                <td>{new Date(event.created_at).toLocaleTimeString()}</td>
                <td><code>{event.action}</code></td>
                <td><span className={`status-chip ${event.decision === "allow" ? "good" : "bad"}`}>{event.decision}</span></td>
                <td><code>{event.code}</code></td>
                <td>{event.actor}</td>
                <td><code>{event.resource.length > 42 ? `${event.resource.slice(0, 42)}...` : event.resource}</code></td>
                <td><code>{event.policy_version}</code></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
