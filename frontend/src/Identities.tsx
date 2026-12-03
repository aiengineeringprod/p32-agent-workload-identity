import { useEffect, useState } from "react";
import { Fingerprint, ShieldCheck } from "lucide-react";
import { apiFetch } from "./api";
import type { Identity, ToolInfo } from "./types";

/** Agent identities of the caller's tenant, with the scope each tool needs and the grant each workload holds. */
export default function Identities() {
  const [identities, setIdentities] = useState<Identity[]>([]);
  const [tools, setTools] = useState<ToolInfo[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([apiFetch<Identity[]>("/api/v1/identities"), apiFetch<ToolInfo[]>("/api/v1/tools")])
      .then(([ids, catalogue]) => {
        setIdentities(ids);
        setTools(catalogue);
      })
      .catch((failure: unknown) => setError(failure instanceof Error ? failure.message : "Could not load identities"));
  }, []);

  return (
    <section className="fade-in">
      <div className="section-heading">
        <span className="eyebrow">WORKSPACE / WORKLOAD IDENTITY</span>
        <h1>Identities &amp; Scopes</h1>
        <p>Each agent is a SPIFFE-style workload with its own selectors, a lifetime ceiling and a grant per tool. Blank cells are denied.</p>
      </div>
      {error && <div className="error-banner" role="alert">{error}</div>}

      <h2 className="subhead">Scope matrix</h2>
      <div className="table-wrap">
        <table className="data-table" aria-label="Scope matrix">
          <thead>
            <tr>
              <th scope="col">Agent</th>
              {tools.map((tool) => <th scope="col" key={tool.name}>{tool.name}<small className="th-sub">needs {tool.required_scope}</small></th>)}
              <th scope="col">Max lifetime</th>
            </tr>
          </thead>
          <tbody>
            {identities.map((identity) => (
              <tr key={identity.spiffe_id}>
                <th scope="row">{identity.display_name}<small className="th-sub">{identity.tenant_id}</small></th>
                {tools.map((tool) => {
                  const granted = identity.tool_scopes[tool.name];
                  return (
                    <td key={tool.name}>
                      {granted ? <span className="scope-chip granted">{granted.join(", ")}</span> : <span className="denied">denied</span>}
                    </td>
                  );
                })}
                <td>{identity.max_ttl_seconds} s</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="identity-grid">
        {identities.map((identity) => (
          <article className="card identity-card" key={identity.spiffe_id}>
            <span className="tag"><Fingerprint size={13} /> {identity.tenant_id}</span>
            <h2>{identity.display_name}</h2>
            <code className="spiffe-id">{identity.spiffe_id}</code>
            <h3 className="mini-head">Attested selectors</h3>
            <ul className="selector-list">
              {Object.entries(identity.selectors).map(([key, value]) => <li key={key}><code>{key}</code> = <code>{value}</code></li>)}
            </ul>
            <p className="muted-copy"><ShieldCheck size={14} className="teal" /> The selectors are compared with the registry at attestation. A mismatch names the key only.</p>
          </article>
        ))}
      </div>
    </section>
  );
}
