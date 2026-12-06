// Captures the running UI into ../docs/screenshots. Run with: node scripts/screenshots.mjs
// Requires the UI on P32_BASE_URL (default http://127.0.0.1:5232) and Chromium from Playwright.
import { chromium, expect } from "@playwright/test";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";

const base = process.env.P32_BASE_URL || "http://127.0.0.1:5232";
const out = process.env.P32_SCREENSHOT_DIR || resolve(dirname(fileURLToPath(import.meta.url)), "../../docs/screenshots");

const browser = await chromium.launch();
const shots = [];
const page = await browser.newPage({ viewport: { width: 1440, height: 1100 }, reducedMotion: "reduce" });
await page.goto(base);

async function shot(name, fullPage = true) {
  await expect(page.locator("main h1")).toBeVisible();
  await page.screenshot({ path: `${out}/${name}.png`, fullPage });
  shots.push(name);
}

await page.getByRole("heading", { name: "Token Lifecycle" }).waitFor();
await shot("token-lifecycle-initial");

await page.getByRole("button", { name: "Request and attest token" }).click();
await page.getByText(/Live token:/).waitFor({ timeout: 10000 });
await shot("token-lifecycle-issued");

await page.getByRole("button", { name: /^Use token on/ }).click();
await page.getByRole("status").filter({ hasText: /succeeded/ }).waitFor({ timeout: 10000 });
await shot("token-lifecycle-used");

await page.getByRole("button", { name: /expect scope_escalation/ }).click();
await expect(page.locator(".attempt-list li").filter({ hasText: "Escalate scope to payments.refund" })).toContainText("403 scope_escalation");
await shot("token-lifecycle-escalation-refused");

await page.getByRole("button", { name: "Identities & Scopes" }).click();
await page.getByRole("heading", { name: "Identities & Scopes" }).waitFor();
await page.getByRole("table", { name: "Scope matrix" }).waitFor();
await shot("identities-scopes");

await page.getByRole("button", { name: "Tokens & Audit" }).click();
await page.getByRole("table", { name: "Audit events" }).waitFor();
await shot("tokens-audit");

await page.getByRole("button", { name: "About this Project" }).click();
await page.getByRole("heading", { name: "About this Project" }).waitFor();
await shot("about-project");

await page.getByRole("button", { name: "Code Explained" }).click();
await page.getByText("Read the code that is actually running").waitFor();
await page.getByRole("tab", { name: "broker.py" }).click();
await page.getByText("Request, attest, issue.").waitFor();
await expect(page.locator(".source-code")).toContainText("class TokenBroker");
await shot("code-explained");

await page.getByRole("button", { name: "Check My Understanding" }).click();
await page.getByRole("heading", { name: "Check My Understanding" }).waitFor();
const questions = page.locator("article.question");
await expect(questions.nth(6)).toBeVisible();
const count = await questions.count();
expect(count).toBeGreaterThanOrEqual(7);
for (let index = 0; index < count; index += 1) await questions.nth(index).getByRole("button").first().click();
await page.getByRole("button", { name: `Check all ${count} answers` }).click();
await expect(page.locator(".quiz-score[role='status']")).toContainText(`/ ${count} correct`);
await shot("check-my-understanding");

await browser.close();
console.log(`captured ${shots.length} screenshots: ${shots.join(", ")}`);
