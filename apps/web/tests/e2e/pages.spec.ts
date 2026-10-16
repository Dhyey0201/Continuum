import { expect, test } from "@playwright/test";

// Playwright's webServer pins ENGINE_BASE_URL to an unreachable address (see
// playwright.config.ts), so these pages deterministically hit their "can't reach the
// engine" path here — the same path they take in CI, which doesn't run services/engine either.
// A full integration pass against a live engine + Postgres needs that stack running and
// belongs in a separate suite once it's wired into CI.

test("decision library shows an honest error when the engine is unreachable", async ({ page }) => {
  await page.goto("/decisions");
  await expect(page.getByText("Couldn't reach the engine.")).toBeVisible();
});

test("graph page shows an honest error when the engine is unreachable", async ({ page }) => {
  await page.goto("/graph");
  await expect(page.getByText("Couldn't reach the engine.")).toBeVisible();
});

test("decision detail page shows an honest error when the engine is unreachable", async ({
  page,
}) => {
  await page.goto("/decisions/00000000-0000-4000-8000-000000000000");
  await expect(page.getByText("Couldn't reach the engine.")).toBeVisible();
});

test("reviews page shows an honest error when the engine is unreachable", async ({ page }) => {
  await page.goto("/reviews");
  await expect(page.getByText("Couldn't reach the engine.")).toBeVisible();
});
