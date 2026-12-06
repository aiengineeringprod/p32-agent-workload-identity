import { expect, test } from "@playwright/test";
import { execFileSync } from "node:child_process";

test.afterAll(() => {
  execFileSync(process.execPath, ["scripts/screenshots.mjs"], { stdio: "pipe", env: process.env });
});

test.describe("P32 workload identity UI", () => {
  test("the lifecycle issues a bound token, uses it, and refuses a scope escalation", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Token Lifecycle" })).toBeVisible();
    await page.getByRole("button", { name: "Request and attest token" }).click();
    await expect(page.getByText(/Live token:/)).toBeVisible();
    await expect(page.getByText("[token redacted]")).toBeVisible();
    await page.getByRole("button", { name: /^Use token on/ }).click();
    await expect(page.getByRole("status").filter({ hasText: /succeeded/ })).toBeVisible();
    await page.getByRole("button", { name: /expect scope_escalation/ }).click();
    await expect(page.getByText("scope_escalation").first()).toBeVisible();
  });

  test("the navigation lists the Knowledge Base in order and the quiz at the bottom", async ({ page }) => {
    await page.goto("/");
    const labels = await page.locator(".sidebar .nav-item span:not(.nav-indicator)").allTextContents();
    const knowledge = labels.slice(labels.indexOf("About this Project"), labels.indexOf("API Explorer") + 1);
    expect(knowledge).toEqual(["About this Project", "From the Book", "Code Explained", "Tools & Frameworks", "Term Glossary", "API Explorer"]);
    expect(labels[labels.length - 1]).toBe("Check My Understanding");
  });

  test("Code Explained shows the allowlisted broker module", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Code Explained" }).click();
    await page.getByRole("tab", { name: "broker.py" }).click();
    await expect(page.getByText("class TokenBroker")).toBeVisible();
  });

  test("Check My Understanding grades seven answers and resets", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Check My Understanding" }).click();
    const grade = page.getByRole("button", { name: "Check all 7 answers" });
    await expect(grade).toBeDisabled();
    const questions = page.locator("article.question");
    for (let index = 0; index < 7; index += 1) {
      await questions.nth(index).locator(".answers button").first().click();
    }
    await grade.click();
    await expect(page.getByRole("status")).toContainText("correct");
    await page.getByRole("button", { name: /Try again/ }).click();
    await expect(page.getByRole("status")).toHaveCount(0);
  });

  test("API Explorer lists the live operations including token issuance", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "API Explorer" }).click();
    await expect(page.getByRole("cell", { name: "/api/v1/tokens", exact: true }).first()).toBeVisible();
  });
});
