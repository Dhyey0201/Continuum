import { expect, test } from "@playwright/test";

const FAMILY_TRIP_TEXT =
  "I'm visiting my parents Saturday, since my presentation is Friday. Remind me to book a train Friday evening.";

test("captures, edits and confirms a decision from a sample scenario", async ({ page }) => {
  await page.goto("/");

  await page.getByRole("button", { name: FAMILY_TRIP_TEXT }).click();

  const draft = page.getByRole("heading", { name: "Review the draft" });
  await expect(draft).toBeVisible();
  await expect(page.getByText("Demo data · family-trip")).toBeVisible();

  const titleInput = page.getByRole("textbox", { name: "Decision", exact: true });
  await expect(titleInput).toHaveValue("Visit parents Saturday");
  await titleInput.fill("Visit parents this weekend");

  await page.getByRole("button", { name: "Save decision" }).click();

  await expect(page.getByText("Decision saved.")).toBeVisible();
  await expect(page.getByText(/Visit parents this weekend/)).toBeVisible();
});

test("shows a clear message when the text has no scripted draft", async ({ page }) => {
  await page.goto("/");

  await page
    .getByRole("textbox", { name: "Describe a decision" })
    .fill("Something totally unscripted happens today.");
  await page.getByRole("button", { name: "Draft decision" }).click();

  await expect(page.getByText("sample scenarios")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Review the draft" })).toHaveCount(0);
});
