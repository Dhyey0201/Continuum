import { expect, type Page, test } from "@playwright/test";

const FAMILY_TRIP_TEXT =
  "I'm visiting my parents Saturday, since my presentation is Friday. Remind me to book a train Friday evening.";

async function reset(page: Page, scenario: string) {
  const response = await page.request.post("/api/demo/reset", { data: { scenario } });
  expect(response.status(), await response.text()).toBe(204);
}

function scenario(page: Page, name: string) {
  return page.getByRole("region", { name });
}

test("capture, change, review and revise against the real engine", async ({ page }) => {
  await page.goto("/demo");
  await page.getByRole("button", { name: "Clear demo data" }).click();
  await expect(page.getByText("Cleared. No decisions or reviews remain.")).toBeVisible();

  await page.goto("/");
  await page.getByRole("button", { name: FAMILY_TRIP_TEXT }).click();
  await expect(page.getByRole("heading", { name: "Review the draft" })).toBeVisible();
  await expect(page.getByText(/Demo data ·/)).toHaveCount(0);
  await page.getByRole("button", { name: "Save decision" }).click();
  await expect(page.getByText("Decision saved.")).toBeVisible();
  await expect(page.getByText("Saved by the engine.", { exact: false })).toBeVisible();

  await page.goto("/demo");
  const family = scenario(page, "Friday became Saturday");
  await family.getByRole("button", { name: "Send the change" }).click();
  await expect(family.getByText("Needs review", { exact: true })).toBeVisible();
  await family.getByRole("button", { name: "Send the change" }).click();
  await expect(family.getByText(/Replay: already recorded/)).toBeVisible();

  await page.goto("/reviews");
  await expect(page.getByText("Confirmed change")).toHaveCount(1);
  await expect(page.getByText("since my presentation is Friday").first()).toBeVisible();
  await expect(page.getByText("The presentation has been moved to Saturday morning.").first()).toBeVisible();

  await page.getByRole("link", { name: "Review decision" }).click();
  await expect(page.getByText("needs review", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Revise this decision" }).click();
  await page.getByLabel("Title").fill("Visit parents Sunday");
  await page.getByLabel("Effective date").fill("2026-10-18");
  await page.getByRole("button", { name: "Mark invalidated" }).first().click();
  await page.getByLabel("Why are you making this change?").fill("Move my trip to Sunday.");
  await page.getByRole("button", { name: "Save revision" }).click();
  await expect(page.getByRole("heading", { name: "Visit parents Sunday" })).toBeVisible();
  await expect(page.getByText(/Version 2/)).toBeVisible();

  await page.goto("/reviews");
  await expect(page.getByText("No alerts.")).toBeVisible();
  await page.goto("/graph");
  await expect(page.getByText("Visit parents Sunday").first()).toBeVisible();
});

test("a possible change can be dismissed with a reason", async ({ page }) => {
  await reset(page, "study-deadline");
  await page.goto("/demo");
  const study = scenario(page, "Maybe rescheduled");
  await study.getByRole("button", { name: "Send the change" }).click();
  await expect(study.getByText("Possible change", { exact: true })).toBeVisible();

  await page.goto("/reviews");
  await expect(page.getByText("Possible change — please confirm").first()).toBeVisible();
  await page.getByRole("button", { name: "Dismiss" }).click();
  await page.getByLabel("Reason for dismissing").fill("Still confirmed by email.");
  await page.getByRole("button", { name: "Confirm dismiss" }).click();
  await expect(page.getByText("Review dismissed.", { exact: false })).toBeVisible();
});

test("an unrelated change raises no review", async ({ page }) => {
  await reset(page, "negative-unrelated-event");
  await page.goto("/demo");
  const unrelated = scenario(page, "Unrelated event");
  await unrelated.getByRole("button", { name: "Send the change" }).click();
  await expect(unrelated.getByText("No impact", { exact: true })).toBeVisible();

  await page.goto("/reviews");
  await expect(page.getByText("No alerts.")).toBeVisible();
});

test("the MCP trace panel calls the real MCP server", async ({ page }) => {
  await reset(page, "family-trip");
  await page.goto("/");
  await page.getByRole("button", { name: "Call continuum.list_pending_reviews" }).click();
  const panel = page.getByRole("region", { name: /real MCP server/ });
  await expect(panel.getByText("Success")).toBeVisible();
  await expect(panel.getByText(/^MCP \d{4}-\d{2}-\d{2}$/)).toBeVisible();
});
