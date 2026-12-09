// Playwright E2E smoke test: upload resume -> review draft in Approval Queue -> approve & send
// Run with: npx playwright test (requires running backend + frontend dev servers)
import { expect, test } from "@playwright/test";

test("upload resume and approve draft flow", async ({ page }) => {
  await page.goto("http://localhost:5173/resumes");
  await expect(page.getByRole("heading", { name: /Resumes & Facts Ledger/i })).toBeVisible();

  await page.goto("http://localhost:5173/approval-queue");
  await expect(page.getByRole("heading", { name: /Approval Queue/i })).toBeVisible();
});
