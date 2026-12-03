import { useEffect, useState } from "react";
import { ArrowRight, BookOpen, CheckCircle2, Code2, Fingerprint, KeyRound, Layers, ShieldCheck, XCircle } from "lucide-react";
import { apiFetch } from "./api";
import { glossary, tools } from "./knowledge-data";
import type { CodeModuleView } from "./types";

export const sourceModules = [
  "config", "contracts", "errors", "lifecycle", "broker", "policy", "verifier", "invocation",
  "spiffe_registry", "azure_managed_identity", "local_signing", "entra_workload",
  "tool_read_ticket", "tool_read_customer_record", "tool_issue_refund",
  "resilience", "payments", "redaction", "auth", "db", "main",
] as const;

const moduleCaptions: Record<string, string> = {
  config: "Settings from the environment. Fixture mode is the default; Azure values are documented, not live.",
  contracts: "Versioned request and response models. Unknown fields are refused, and the example request is attached here.",
  errors: "The error envelope and the stable taxonomy: code, HTTP status, retryable flag and category.",
  lifecycle: "The state machine: request, attest, issue, use, expire. Invalid transitions raise.",
  broker: "Request, attest, issue. Every denial is audited with its stage, and the token is returned once.",
  policy: "Deterministic issuance rules: tenant, tool grant, scope escalation, lifetime bounds.",
  verifier: "Bearer checks at the resource: RS256 only, kid, signature, issuer, audience, expiry, not-before.",
  invocation: "The use path: verify, check scope and task binding, run the tool under a deadline, audit the result.",
  spiffe_registry: "Fixture identity source. Attestation matches selectors and reports keys, never values.",
  azure_managed_identity: "Production path for Azure. Refuses in fixture mode with source_unavailable.",
  local_signing: "Fixture issuer. An RS256 key generated in memory and never written to disk.",
  entra_workload: "Production issuer path for Entra. Refuses to sign locally.",
  tool_read_ticket: "A read tool. Its audience and scope are declared; arguments forbid extra fields.",
  tool_read_customer_record: "A minimised read. Contact details are not part of the result.",
  tool_issue_refund: "A side effect. It requires an Idempotency-Key and reconciles unknown outcomes.",
  resilience: "Read retries inside one deadline. Writes are never retried blindly.",
  payments: "Fixture ledger with two fault shapes: hang before commit, or commit and lose the acknowledgement.",
  redaction: "Masks tokens and secret-named fields in logs, responses and audit detail.",
  auth: "X-API-Key to tenant, caller and role. Constant-time comparison of keys.",
  db: "Tenant-scoped persistence: issued-token metadata, audit events and idempotency records.",
  main: "Routes, the error handlers and the allowlist that the Code Explained tab reads.",
};

/** The lifecycle as an infographic: five stations, and a token that moves along them. */
export function LifecycleInfographic() {
  const stations = ["Request", "Attest", "Issue", "Use", "Expire"];
  return (
    <figure className="card flow-figure lifecycle-figure" aria-label="Five lifecycle stations for a workload token">
      <svg viewBox="0 0 940 230" role="img" aria-labelledby="life-info-title">
        <title id="life-info-title">Request, attest, issue, use and expire. A token moves along the stations and is refused after expiry.</title>
        <path className="flow-track" d="M90 96 H850" />
        <circle className="token-dot" r="9" cy="96" cx="90">
          <animate attributeName="cx" values="90;850" dur="7s" repeatCount="indefinite" />
        </circle>
        {stations.map((label, index) => {
          const x = 90 + index * 190;
          return (
            <g key={label}>
              <circle cx={x} cy={96} r={30} className={index === 4 ? "node-back" : "node-step"} />
              <text x={x} y={101} textAnchor="middle" className="svg-label">{index + 1}</text>
              <text x={x} y={152} textAnchor="middle" className="svg-caption">{label}</text>
            </g>
          );
        })}
        <text x={470} y={196} textAnchor="middle" className="svg-caption">a refusal at any station ends the path; the expire station refuses every later use</text>
        <text x={470} y={216} textAnchor="middle" className="svg-caption">the token is shown once and is never stored; the broker keeps only its fingerprint and claims</text>
      </svg>
      <figcaption>The animation is a demonstration of the sequence. It is disabled when the viewer asks for reduced motion.</figcaption>
    </figure>
  );
}

/** One token, three tools: only the tool named in the audience accepts it. */
export function AudienceFigure() {
  const rows: [string, string, boolean][] = [
    ["read_ticket", "tickets.read", true],
    ["read_customer_record", "wrong_audience", false],
    ["issue_refund", "wrong_audience", false],
  ];
  return (
    <figure className="card audience-figure" aria-label="A token is accepted only by the tool named in its audience">
      <div className="audience-token"><KeyRound size={18} className="teal" /><span>token aud = p32://tools/read_ticket</span></div>
      <ul className="audience-list">
        {rows.map(([tool, verdict, ok]) => (
          <li key={tool} className={ok ? "ok" : "no"}>
            {ok ? <CheckCircle2 size={16} /> : <XCircle size={16} />}
            <code>{tool}</code>
            <span>{ok ? "accepted: scope tickets.read checked" : `refused: ${verdict}`}</span>
          </li>
        ))}
      </ul>
      <figcaption>Audience is checked before scope. A token meant for one tool is worthless at the others.</figcaption>
    </figure>
  );
}

/** Attestation: selectors are compared with the registry before any signature is made. */
export function AttestationFigure() {
  return (
    <figure className="card attest-figure" aria-label="Selectors are matched with the registry before a token is signed">
      <div className="attest-row">
        <div className="attest-box"><Fingerprint size={18} /><strong>Workload</strong><small>presents selectors</small></div>
        <ArrowRight size={18} className="flow-arrow" />
        <div className="attest-box"><ShieldCheck size={18} /><strong>Registry</strong><small>compares every key</small></div>
        <ArrowRight size={18} className="flow-arrow" />
        <div className="attest-box"><KeyRound size={18} /><strong>Broker</strong><small>signs only on match</small></div>
      </div>
      <figcaption>A mismatch is attestation_failed and names the key only. An unknown SPIFFE ID is unknown_identity.</figcaption>
    </figure>
  );
}

export function Architecture() {
  return (
    <div className="architecture" aria-label="Four stages: attest the workload, issue the token, enforce on use, record">
      {[
        ["01", "Attest", "Selectors match the registry entry"],
        ["02", "Issue", "RS256, one audience, one scope, short exp"],
        ["03", "Use", "Audience, scope and task checked per call"],
        ["04", "Record", "Fingerprint and claims in the audit trail"],
      ].map(([number, title, caption], index) => (
        <div className="arch-pair" key={number}>
          <div className={`arch-node node-${index}`}><span>{number}</span><strong>{title}</strong><small>{caption}</small></div>
          {index < 3 && <ArrowRight className="flow-arrow" size={18} />}
        </div>
      ))}
    </div>
  );
}

export default function Knowledge({ page, module, setModule }: {
  page: string; module: string; setModule: (module: string) => void;
}) {
  const [source, setSource] = useState<CodeModuleView | null>(null);
  const [sourceError, setSourceError] = useState("");

  useEffect(() => {
    if (page !== "Code Explained") return;
    setSourceError("");
    apiFetch<CodeModuleView>(`/api/v1/code/${module}`)
      .then((body) => setSource(body))
      .catch((failure: unknown) => setSourceError(failure instanceof Error ? failure.message : "Could not load source"));
  }, [page, module]);

  return (
    <section className="fade-in">
      <div className="section-heading">
        <span className="eyebrow">KNOWLEDGE BASE / P32</span>
        <h1>{page}</h1>
        <p>How an agent earns a short-lived, audience-bound credential, and how each tool checks it.</p>
      </div>
      {page === "About this Project" && <>
        <article className="hero knowledge-hero">
          <div>
            <span className="pill">WORKLOAD IDENTITY</span>
            <h2>Name the workload.<br />Prove it.<br />Lend it one tool for minutes.</h2>
            <p>An agent is a SPIFFE-style workload. It is attested against a registry, and the broker issues an RS256 token bound to one audience, one scope, one task and a short lifetime. The tool verifies all four on every call. Nothing is granted by default.</p>
          </div>
          <KeyRound size={100} strokeWidth={1} aria-hidden="true" />
        </article>
        <Architecture />
        <LifecycleInfographic />
        <div className="knowledge-grid">
          <AttestationFigure />
          <AudienceFigure />
        </div>
        <div className="knowledge-grid">
          <article className="card"><ShieldCheck className="teal" /><h2>Short-lived by design</h2>
            <p>Lifetimes run from 5 to 300 seconds, capped per workload. Expiry is exact and checked at every use.</p></article>
          <article className="card"><BookOpen className="teal" /><h2>Shown once, never stored</h2>
            <p>The issuance response carries the token. Storage, logs, spans and metrics get the fingerprint and claims only.</p></article>
          <article className="card"><Layers className="teal" /><h2>Failures are results</h2>
            <p>Each refusal has a stable code. Unknown remote outcomes are reconciled through an idempotency key, not retried blindly.</p></article>
          <article className="card"><CheckCircle2 className="teal" /><h2>What is not claimed</h2>
            <p>This is a fixture deployment with a local signing key. Live Azure Managed Identity and Entra issuance are documented, not verified.</p></article>
        </div>
      </>}
      {page === "Term Glossary" && <div className="glossary-grid">{glossary.map(([term, definition], index) =>
        <article className="card" key={term}><span className="term-number">{String(index + 1).padStart(2, "0")}</span>
          <h2>{term}</h2><p>{definition}</p></article>)}</div>}
      {page === "Tools & Frameworks" && <div className="tools-grid">{tools.map(([name, description, tag]) =>
        <article className="card tool-card" key={name}><span className="tag">{tag}</span><Layers size={24} className="teal" />
          <h2>{name}</h2><p>{description}</p></article>)}</div>}
      {page === "Code Explained" && <>
        <div className="card code-intro"><Code2 className="teal" /><div><h2>Read the code that is actually running</h2>
          <p>These are allowlisted backend modules, read from the API. Keys, environment files and configuration values are never exposed.</p></div></div>
        <div className="tabs" role="tablist" aria-label="Source modules">{sourceModules.map((name) =>
          <button key={name} role="tab" aria-selected={module === name} className={module === name ? "selected" : ""} onClick={() => setModule(name)}>{name}.py</button>)}</div>
        <div className="code-caption">{moduleCaptions[module]}</div>
        {sourceError && <div className="error-banner" role="alert">{sourceError}</div>}
        <pre className="source-code"><code>{source?.source ?? "Loading source..."}</code></pre>
      </>}
    </section>
  );
}
