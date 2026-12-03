export const glossary: [string, string][] = [
  ["Workload identity", "A name and a credential for a running program (an agent, a job, a service), rather than for a person. The program proves who it is without a shared password."],
  ["SPIFFE ID", "A URI such as spiffe://p32.test/agent/research-reader. It names a workload inside a trust domain. The name is stable across restarts; the credential behind it is short-lived."],
  ["Trust domain", "The administrative boundary a SPIFFE ID belongs to. Here it is p32.test. An ID outside the domain is refused at registry load time."],
  ["Attestation", "Evidence that the process asking for a token really is the registered workload. Selectors such as namespace, service account and image are compared with the registry entry."],
  ["Selector", "One attested fact about a workload, for example k8s:service_account=research-reader. A mismatch is reported by key only, never by value."],
  ["Client credentials grant", "The OAuth 2.0 flow in which a confidential client, not a user, asks for an access token with its own credentials. Agents use this shape for machine-to-machine access."],
  ["Short-lived token", "A credential that expires in seconds or minutes. If it leaks, the window for misuse is small. Lifetimes here run from 5 to 300 seconds, capped per workload."],
  ["Audience (aud)", "The resource a token is meant for. Each tool here has its own audience, p32://tools/<name>. A token for one tool is refused by every other tool."],
  ["Scope", "A permission string in the token, such as tickets.read. Each tool needs exactly one scope, checked at the resource."],
  ["Least privilege", "A token carries only the scope its tool needs, and a workload holds grants only for the tools it runs. Anything else is denied by default."],
  ["Scope escalation", "An attempt to obtain a scope the tool does not need, or a tool the workload was never granted. The broker refuses it before signing."],
  ["Task binding", "The token records the task it was issued for. A call that presents a different X-Task-Id is refused, so a token cannot be reused across tasks."],
  ["Token expiry", "The exp claim. At exp the token is refused, even if its signature is valid. Expiry is exact here: leeway is zero by default."],
  ["Key ID (kid)", "A header that names which published key signed the token. Verifiers select the key by kid and refuse unknown ones."],
  ["RS256", "RSA signature with SHA-256. The broker signs with a private key and publishes only the public key set. Verifiers accept RS256 alone."],
  ["Token fingerprint", "The first 12 hex digits of a SHA-256 over the token. It identifies a token in logs and audit without revealing it, and cannot be used to replay it."],
  ["Token non-disclosure", "The rule that a token is shown once, in the issuance response, and is never stored, logged, traced or put in metrics in full."],
  ["Idempotency key", "A caller-chosen key for a side effect. The same key with the same body replays the stored result; the same key with another body is a conflict."],
  ["Unknown remote outcome", "A side effect whose acknowledgement was lost. It may have happened. The tool records the state as unknown and reconciles before posting again."],
  ["Confused deputy", "A service that uses its own authority on behalf of a caller who is not allowed to act. Audience binding and per-tool scope limit that risk."],
  ["Data minimisation", "Returning only the fields a task needs. Customer reads here omit email and phone, so an agent never receives contact details it does not need."],
  ["Managed identity", "An Azure identity the platform owns and rotates for a workload. The workload asks the Instance Metadata Service for a token, so no secret is stored in code or configuration."],
  ["Deny by default", "A request is refused unless a rule grants it. An unknown identity, tool, scope or audience each end the request."],
];

export const tools: [string, string, string][] = [
  ["FastAPI and Uvicorn", "The HTTP host. Routes declare summaries, tags and error responses, so the OpenAPI document is complete.", "Runtime"],
  ["Pydantic v2", "Request and response contracts that forbid unknown fields. A typo or a smuggled tenant_id fails validation.", "Contracts"],
  ["PyJWT with cryptography", "RS256 signing and verification. The algorithm allowlist, kid, issuer, audience and expiry are checked explicitly.", "Security"],
  ["SPIFFE and SPIRE (concepts)", "The naming and attestation model. The fixture registry plays the attestor; SPIRE would perform attestation in production.", "Identity"],
  ["Azure Managed Identity (production path)", "The attestation source for Azure workloads, through IMDS. Documented in deploy/azure; not reachable in fixture mode.", "Cloud identity"],
  ["Microsoft Entra workload identity (production path)", "The token issuer for production. Entra signs and Entra's JWKS verifies. Documented, not live.", "Cloud identity"],
  ["SQLAlchemy 2 async and asyncpg", "Tenant-scoped reads and writes for issued-token metadata, audit events and idempotency records.", "Data"],
  ["PostgreSQL 16", "Durable audit and idempotency state. Tokens are never a column in any table.", "Data"],
  ["OpenTelemetry", "Spans for issuance and invocation, exported to Jaeger when OTEL_EXPORTER_OTLP_ENDPOINT is set.", "Observability"],
  ["Prometheus client", "Counters for issuance, refusals by stage and code, tool outcomes and retries. Labels never carry tokens.", "Observability"],
  ["React 18, Vite and TypeScript", "The lifecycle animation, the identity matrix and the Knowledge Base.", "Frontend"],
  ["nginx (unprivileged)", "Serves the UI and proxies /api. It adds the control-plane key server side, so the browser never holds it.", "Edge"],
  ["Vitest, Testing Library and Playwright", "Unit tests for the logic and quiz, and browser capture of the screenshots.", "Testing"],
];

export type Question = { prompt: string; options: string[]; correct: number; explanation: string };

export const quizzes: Record<string, Question[]> = {
  "Workload identity and attestation": [
    {
      prompt: "What does a SPIFFE ID name in this project?",
      options: ["A human user's login", "A workload inside the trust domain, such as an agent", "A database connection string", "A single tool's URL"],
      correct: 1,
      explanation: "A SPIFFE ID such as spiffe://p32.test/agent/research-reader names a workload. The name is stable; the credential behind it is short-lived.",
    },
    {
      prompt: "Why should an agent not hold a long-lived API secret for each tool?",
      options: ["Secrets are slower than tokens", "A leaked secret stays valid for a long time and is hard to scope per task", "Secrets cannot be hashed", "Tools refuse secrets"],
      correct: 1,
      explanation: "A static secret usually grants broad access for a long time. Workload identity issues short-lived, narrowly scoped tokens instead, so a leak has a small window.",
    },
    {
      prompt: "What is attestation in this design?",
      options: ["Signing the tool's response", "Evidence that the calling process is the registered workload", "Encrypting the token payload", "A user approving each call"],
      correct: 1,
      explanation: "Attestation checks the workload's selectors, such as namespace, service account and image, against the registry entry before any token is signed.",
    },
    {
      prompt: "A workload presents an unknown SPIFFE ID. What happens?",
      options: ["The broker issues a token with no scope", "The request is refused as unknown_identity", "The broker registers it automatically", "The tool runs in read-only mode"],
      correct: 1,
      explanation: "The registry is the trust anchor. An unregistered ID cannot be attested, so no token is issued. Nothing is registered on the fly.",
    },
    {
      prompt: "When a selector does not match, what does the API reveal?",
      options: ["The expected and presented values", "Only the mismatched selector keys", "The registry file path", "Nothing about the workload at all"],
      correct: 1,
      explanation: "The refusal names the keys that differ, never the values. Echoing values would tell an attacker what the registry expects.",
    },
    {
      prompt: "Which pattern describes the agent's request for a token in OAuth terms?",
      options: ["Authorization code with a user consent screen", "Client credentials, where the workload authenticates as itself", "Implicit grant in a browser", "Password grant with a shared user"],
      correct: 1,
      explanation: "A workload has no user to consent. The client credentials pattern lets a confidential client, here the attested workload, ask for a token with its own identity.",
    },
    {
      prompt: "Why is the trust domain checked when the registry loads?",
      options: ["To speed up attestation", "So an identity outside the domain can never be registered", "To compress the registry", "To rotate keys"],
      correct: 1,
      explanation: "Loading fails if any entry lies outside p32.test. A foreign identity cannot slip into the registry and later obtain tokens.",
    },
  ],
  "Short-lived tokens and expiry": [
    {
      prompt: "What bounds the lifetime of a token here?",
      options: ["The caller's requested ttl alone", "The global maximum, the workload's maximum and the minimum", "The tool's default timeout", "The browser session length"],
      correct: 1,
      explanation: "The policy takes the requested ttl, enforces the global bounds, and clamps it to the workload's own maximum. The applied lifetime is returned.",
    },
    {
      prompt: "What does the exp claim mean at the resource?",
      options: ["The token may be renewed silently", "The token is refused at or after that instant, even with a valid signature", "The token is logged then discarded", "The token becomes read-only"],
      correct: 1,
      explanation: "Expiry is checked on every use. At exp the token is refused, whatever its signature says. Renewal requires a new attested request.",
    },
    {
      prompt: "Why is leeway zero by default in this project?",
      options: ["Clocks never drift", "Short lifetimes would otherwise be extended by the tolerance window", "Leeway is not supported by PyJWT", "Only refunds are time-limited"],
      correct: 1,
      explanation: "A 30-second leeway on a 5-second token would double its life. Zero leeway keeps expiry exact, which the tests verify at the boundary.",
    },
    {
      prompt: "A token expires in the middle of a multi-step task. What is the right behaviour?",
      options: ["Keep using it until the task ends", "Request a new token bound to the same task, after re-attestation", "Edit exp in the payload", "Share the token with a sibling agent"],
      correct: 1,
      explanation: "The agent asks again. The broker re-attests the workload and issues a fresh, task-bound token. Editing claims breaks the signature.",
    },
    {
      prompt: "What is in the issuance response, and what is stored?",
      options: ["The token is stored and returned on every read", "The token is returned once; only its fingerprint and claims are stored", "Only the fingerprint is returned", "Nothing is returned; the tool reads the registry"],
      correct: 1,
      explanation: "The caller receives the token once. The broker keeps the jti, claims and a 12-digit fingerprint, so it can audit use without holding a credential.",
    },
    {
      prompt: "A request asks for a 2-second token. The policy minimum is 5 seconds. What happens?",
      options: ["The broker silently grants 5 seconds", "The request is refused as ttl_out_of_range", "The token is issued for 2 seconds", "The request is queued"],
      correct: 1,
      explanation: "Out-of-range lifetimes are refused, not adjusted. A silent change would hide a misconfigured caller.",
    },
    {
      prompt: "Why does the UI count down to expiry?",
      options: ["Decoration only", "To show the lifecycle's final stage, and to demonstrate a refusal after exp", "To refresh the token automatically", "To measure network latency"],
      correct: 1,
      explanation: "The countdown makes expiry visible. After exp, a use attempt is refused with token_expired, which is the behaviour the adversarial tests check.",
    },
  ],
  "Audience and scope binding": [
    {
      prompt: "What does the aud claim bind a token to?",
      options: ["The user's browser", "One tool resource, such as p32://tools/read_ticket", "Every tool in the tenant", "The database schema"],
      correct: 1,
      explanation: "Each tool has its own audience. A token minted for read_ticket names that audience, so the other tools refuse it.",
    },
    {
      prompt: "A read_ticket token is presented to issue_refund. Which code results?",
      options: ["insufficient_scope", "wrong_audience", "token_expired", "tenant_mismatch"],
      correct: 1,
      explanation: "The audience check comes before the scope check. The token is for another tool, so it is refused as wrong_audience with 401.",
    },
    {
      prompt: "A workload asks for the scope payments.refund while requesting read_ticket. What happens?",
      options: ["The broker adds the scope", "The request is refused as scope_escalation", "The token is issued with tickets.read", "The tool is rerouted to refunds"],
      correct: 1,
      explanation: "A tool needs exactly one scope. Any other scope is escalation, refused before signing. The broker never widens a request.",
    },
    {
      prompt: "The scope claim is edited from tickets.read to payments.refund in a copied token. What happens?",
      options: ["It works, because the scope is plain text", "The signature no longer verifies, so the token is refused", "The tool ignores scope", "The token is re-signed automatically"],
      correct: 1,
      explanation: "The claims are covered by the RS256 signature. Any edit breaks it, and the resource refuses the token as token_invalid.",
    },
    {
      prompt: "Why is the task identifier part of the token?",
      options: ["To count tasks for billing", "So a token issued for one task cannot be used for another", "To pick the database shard", "It is decorative"],
      correct: 1,
      explanation: "The task_id claim must match the X-Task-Id header on every call. A mismatch is refused as task_mismatch, limiting reuse across tasks.",
    },
    {
      prompt: "The partner-bot workload asks for an acme-corp agent's token. Which control applies?",
      options: ["Tenant mismatch refusal", "Automatic cross-tenant sharing", "A warning in the audit log only", "The token is issued but read-only"],
      correct: 0,
      explanation: "The caller's tenant must equal the workload's tenant. A partner key cannot obtain an acme identity's token, and the refusal is audited.",
    },
    {
      prompt: "Which principle does the one-scope-per-tool rule implement?",
      options: ["Availability", "Least privilege, deny by default", "Eventual consistency", "Caching"],
      correct: 1,
      explanation: "Each tool needs one permission and each workload holds only the grants it needs. Everything else is denied, so an error grants nothing.",
    },
  ],
  "Unknown outcomes, logging and the Azure path": [
    {
      prompt: "A refund's acknowledgement is lost after the ledger committed it. What does the tool do?",
      options: ["Retries the post at once", "Records the key as unknown and reports unknown_remote_outcome", "Reports success", "Deletes the audit row"],
      correct: 1,
      explanation: "A write may have happened. The tool does not retry blindly. It records the state as unknown and tells the caller to reconcile with the same key.",
    },
    {
      prompt: "The client retries a refund with the same key and body. What prevents a double charge?",
      options: ["The client sleeps for a minute", "The ledger and the idempotency record are consulted before any new post", "The body is ignored", "The key is rotated"],
      correct: 1,
      explanation: "An unknown state is reconciled against the ledger. If the refund exists it is returned as replayed; a second post happens only when nothing was committed.",
    },
    {
      prompt: "Where must tokens never appear?",
      options: ["In the issuance response body only", "In logs, spans, metrics, audit rows and stored tables", "In the OpenAPI examples", "In the test fixtures"],
      correct: 1,
      explanation: "The one legitimate appearance is the issuance response. Logs, spans, metrics, audit and tables carry only a fingerprint and claims, and the tests check each surface.",
    },
    {
      prompt: "What does the log filter do with a JWT-shaped string?",
      options: ["Nothing, it is public", "Replaces it with [REDACTED] before any handler formats it", "Encrypts it", "Sends it to the audit table"],
      correct: 1,
      explanation: "The redaction filter scrubs each record's message. A stray token in a log line is masked before it reaches a handler.",
    },
    {
      prompt: "In production, how would an Azure workload be attested in place of the fixture registry?",
      options: ["By sharing an API key in an environment variable", "Through Azure Managed Identity and the IMDS endpoint", "By reading the browser cookie", "By trusting the IP address alone"],
      correct: 1,
      explanation: "A managed identity needs no stored secret. The workload obtains evidence from IMDS, and the broker maps the identity to a registry entry. This is documented, not live here.",
    },
    {
      prompt: "Why does this project record fingerprints rather than the tokens themselves?",
      options: ["Fingerprints are faster to compute", "A fingerprint identifies a token for audit without giving anyone a usable credential", "Databases cannot store long strings", "Fingerprints are required by OAuth"],
      correct: 1,
      explanation: "A truncated SHA-256 correlates events without revealing the bearer value. Storing the token would turn every database read into a credential leak.",
    },
    {
      prompt: "A tool times out on a read. What is the bounded behaviour?",
      options: ["Retry forever until it works", "Retry within one total deadline, then return dependency_timeout", "Return the cached token", "Crash the process"],
      correct: 1,
      explanation: "Reads retry a fixed number of times inside one deadline. When the budget is spent the caller gets a retryable dependency_timeout instead of a hang.",
    },
  ],
};

export const trackNames = Object.keys(quizzes);
