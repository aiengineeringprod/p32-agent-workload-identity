import { describe, expect, test } from "vitest";
import {
  buildTokenBody,
  describeError,
  formatCountdown,
  isExpired,
  maskToken,
  newTaskId,
  nodeState,
  reachedStages,
  remainingSeconds,
  scopeFor,
  toolsFor,
} from "./lifecycle-logic";
import type { Identity } from "./types";

const research: Identity = {
  spiffe_id: "spiffe://p32.test/agent/research-reader",
  display_name: "Research reader",
  tenant_id: "acme-corp",
  max_ttl_seconds: 120,
  selectors: { "k8s:namespace": "agents" },
  tool_scopes: { read_ticket: ["tickets.read"], read_customer_record: ["customers.read"] },
};

describe("token display", () => {
  test("masks the payload and signature, keeping only the public header prefix", () => {
    const token = "eyJhbGciOiJSUzI1NiIsImtpZCI6InAzMiJ9.eyJzdWIiOiJhIn0.c2lnbmF0dXJl";
    const masked = maskToken(token);
    expect(masked).toContain("[token redacted]");
    expect(masked).not.toContain("eyJzdWIi");
    expect(masked).not.toContain("c2lnbmF0dXJl");
  });
});

describe("countdown and expiry", () => {
  test("remaining seconds round up and never go negative", () => {
    expect(remainingSeconds(10_000, 4_200)).toBe(6);
    expect(remainingSeconds(10_000, 9_999)).toBe(1);
    expect(remainingSeconds(10_000, 12_000)).toBe(0);
  });

  test("expiry is exact at the boundary", () => {
    expect(isExpired(10_000, 9_999)).toBe(false);
    expect(isExpired(10_000, 10_000)).toBe(true);
  });

  test("formats the countdown as minutes and seconds", () => {
    expect(formatCountdown(0)).toBe("0:00");
    expect(formatCountdown(7)).toBe("0:07");
    expect(formatCountdown(125)).toBe("2:05");
  });
});

describe("lifecycle rail", () => {
  test("a live token has reached request, attest and issue, not expire", () => {
    expect(reachedStages(["requested", "attested", "issued"], false)).toEqual(["requested", "attested", "issued"]);
  });

  test("expiry adds the expire stage after the stages already reached", () => {
    expect(reachedStages(["requested", "attested", "issued"], true)).toEqual([
      "requested", "attested", "issued", "expired",
    ]);
  });

  test("a node is active while current, done once reached, idle otherwise", () => {
    const reached = ["requested", "attested"] as const;
    expect(nodeState("attested", [...reached], "attested")).toBe("active");
    expect(nodeState("requested", [...reached], "attested")).toBe("done");
    expect(nodeState("issued", [...reached], "attested")).toBe("idle");
  });
});

describe("request building", () => {
  test("the body carries the identity, the tool, the task and the selectors, and no scope by default", () => {
    const body = buildTokenBody({ identity: research, tool: "read_ticket", task: "task-1234", ttl: 12 });
    expect(body).toMatchObject({
      agent_id: research.spiffe_id,
      tool: "read_ticket",
      task_id: "task-1234",
      ttl_seconds: 12,
      scopes: [],
      attestation: { selectors: research.selectors },
    });
  });

  test("tools and scopes come from the identity's grants", () => {
    expect(toolsFor(research)).toEqual(["read_ticket", "read_customer_record"]);
    expect(scopeFor(research, "read_ticket")).toBe("tickets.read");
    expect(scopeFor(research, "issue_refund")).toBe("");
    expect(toolsFor(undefined)).toEqual([]);
  });

  test("generated task ids match the API pattern", () => {
    const id = newTaskId(() => 0.5);
    expect(id).toMatch(/^[A-Za-z0-9_-]{4,64}$/);
    expect(id).toBe("task-5500");
  });
});

describe("error messages", () => {
  test("every code the lifecycle can show has a plain sentence", () => {
    for (const code of ["scope_escalation", "wrong_audience", "token_expired", "unknown_remote_outcome"]) {
      expect(describeError(code).length).toBeGreaterThan(20);
    }
    expect(describeError("never_seen")).toContain("See the error code");
  });
});

describe("demonstration arguments", () => {
  test("a refund needs an idempotency key and the other tools do not", async () => {
    const { needsIdempotencyKey, defaultArguments } = await import("./lifecycle-logic");
    expect(needsIdempotencyKey("issue_refund")).toBe(true);
    expect(needsIdempotencyKey("read_ticket")).toBe(false);
    expect(defaultArguments("read_ticket", "timeout_once")).toEqual({ ticket_id: "TCK-1001", fault: "timeout_once" });
    expect(defaultArguments("issue_refund").amount_cents).toBe(1500);
  });
});
