import { expect, test } from "@playwright/test";

import { openAs, openAsMaya, PRIYA, TOMAS } from "../signIn";
import { AGENTS_ANSWER_MS, QUOTES_ARRIVE_MS } from "../waits";

test("the manager sends an RFQ and sees every quote arrive", async ({ page }) => {
  await openAsMaya(page, "/events/evt-001");
  const clock = page.getByRole("region", { name: "Event clock" });
  await expect(clock).toContainText("Jan 11, 2027, 9:00 AM");
  await page.getByRole("button", { name: "Approve RFQ" }).click();

  const shortlist = page.getByRole("region", { name: "Shortlist" });
  await expect(shortlist).toContainText("Its risk score is 62.", { timeout: AGENTS_ANSWER_MS });
  await expect(shortlist.getByText("Not invited")).toHaveCount(1);
  const negotiations = page.getByRole("table", { name: "Negotiations" });
  await expect(negotiations.locator("tbody tr")).toHaveCount(4);
  await expect(page.getByText("4 of 4 suppliers have quoted.")).toBeVisible({
    timeout: QUOTES_ARRIVE_MS,
  });
  for (const [supplier, price] of [
    ["Kestrel Cells", "$3.01"],
    ["Hanbit Energy", "$3.28"],
    ["Mizuho Ridge Cells", "$3.42"],
  ]) {
    await page.getByRole("button", { name: supplier }).click();
    const thread = page.getByRole("region", { name: supplier });
    const opening = thread.getByRole("table", { name: "Prices by round" }).getByRole("row").nth(1);
    await expect(opening).toContainText(price);
  }
  await expect(clock).toContainText(/Jan \d\d, 2027/);
  await expect(page.getByRole("button", { name: "Send again" })).toHaveCount(0);
});

test("the manager leaves a supplier out", async ({ page }) => {
  await openAs(page, PRIYA, "Priya Nair", "/events/evt-004");
  await page.getByRole("button", { name: "Approve RFQ" }).click();
  const rows = page.getByRole("table", { name: "Negotiations" }).locator("tbody tr");
  await expect(rows).not.toHaveCount(0, { timeout: AGENTS_ANSWER_MS });
  await rows.first().getByRole("button").click();
  await page.getByLabel("Reason for leaving this supplier out").fill("We had trouble with them.");
  await page.getByRole("button", { name: "Leave out" }).click();
  await expect(rows.first()).toContainText("Left out");
  await expect(page.getByText("Left out: We had trouble with them.")).toBeVisible();
});

test("a supplier that doesn't qualify is marked, with the reason", async ({ page }) => {
  await openAs(page, TOMAS, "Tomas Rivera", "/events/evt-003");
  await expect(page.getByRole("row", { name: /Pearl Delta Frames/ })).toContainText(
    "Blocked (POL-3.3)",
  );
});

for (const [who, email, name] of [
  ["the director", "helen.okafor@voltway.example", "Helen Okafor"],
  ["another category's manager", TOMAS, "Tomas Rivera"],
]) {
  test(`${who} can't approve`, async ({ page }) => {
    await openAs(page, email, name, "/events/evt-005");
    await expect(page.getByRole("region", { name: "Request for quotation" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Approve RFQ" })).toHaveCount(0);
  });
}

test("the manager ends an event without an award", async ({ page }) => {
  await openAs(page, TOMAS, "Tomas Rivera", "/events/evt-006");
  await page.getByLabel("Reason for ending this event").fill("We no longer need these.");
  await page.getByRole("button", { name: "End event" }).click();
  await expect(page.getByRole("region", { name: "Ended without an award" })).toContainText(
    "We no longer need these.",
  );
  await expect(page.getByRole("button", { name: "Approve RFQ" })).toHaveCount(0);
});
