import { expect, test } from "@playwright/test";

import { openAsMaya } from "../signIn";

test("the events list leads to an event", async ({ page }) => {
  await openAsMaya(page, "/");
  await expect(page.getByRole("table", { name: "Events" }).locator("tbody tr")).toHaveCount(6);
  await page.getByRole("link", { name: "21700 cells for the spring build" }).click();

  await expect(page).toHaveURL(/\/events\/evt-001$/);
  const rfq = page.getByRole("region", { name: "Request for quotation" });
  await expect(rfq).toContainText("300,000");
  await expect(rfq).toContainText("5,000 mAh");
  await expect(rfq).toContainText("Jan 25, 2027");
  const limits = page.getByRole("region", { name: "Limits" });
  await expect(limits).toContainText("Confidential");
  await expect(limits).toContainText("$2.95");
});

test("the suppliers list leads to a profile", async ({ page }) => {
  await openAsMaya(page, "/suppliers");
  const rows = page.getByRole("table", { name: "Suppliers" }).locator("tbody tr");
  await expect(rows).toHaveCount(25);
  await expect(rows.filter({ hasText: "Blocked" })).toHaveCount(1);
  await expect(rows.filter({ hasText: "Blocked" })).toContainText("Pearl Delta Frames");

  await page.getByRole("link", { name: "Kestrel Cells" }).click();
  await expect(page.getByRole("region", { name: "Usual terms" })).toContainText("Net 30 days");
  await expect(page.getByRole("region", { name: "Risk and quality" })).toContainText(
    "Risk score, of 10034",
  );
  await expect(page.getByRole("region", { name: "Our spend" })).toContainText("2026");
  const orders = page.getByRole("table", { name: "Latest orders" }).locator("tbody tr");
  await expect(orders).toHaveCount(10);
});

test("an unknown event is explained", async ({ page }) => {
  await openAsMaya(page, "/events/evt-999");
  await expect(page.getByRole("alert")).toHaveText("There is no such event.");
});
