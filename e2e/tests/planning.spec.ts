import { expect, test } from "@playwright/test";

import { openAsMaya } from "../signIn";
import { AGENTS_ANSWER_MS } from "../waits";

test("a typed request becomes an RFQ that the manager approves", async ({ page }) => {
  await openAsMaya(page, "/events");
  await page.getByLabel("What do you need").fill("We need 21700 cells for the summer build.");
  await page.getByRole("button", { name: "Start event" }).click();

  const question = page.getByRole("region", { name: "The planner needs to know" });
  await expect(question).toContainText("How many do you need?", { timeout: AGENTS_ANSWER_MS });
  await question.getByLabel("Your answer").fill("20,000");
  await question.getByRole("button", { name: "Send answer" }).click();

  const rfq = page.getByRole("region", { name: "Request for quotation" });
  await expect(rfq.getByLabel("Quantity")).toHaveValue("20000", { timeout: AGENTS_ANSWER_MS });
  await expect(rfq).toContainText("POL-2.3");
  // Suggested only while the seeded orders are recent
  for (const [price, amount] of [
    ["Budget", "70000"],
    ["Target", "2.70"],
    ["Walk-away", "3.00"],
    ["Floor", "2.00"],
  ])
    await page.getByLabel(price).fill(amount);

  await rfq.getByLabel("Quantity").fill("5000");
  await expect(page.getByLabel("Invite Hanbit Energy")).toBeDisabled();
  await expect(page.getByLabel("Reason for going on when only 2")).toBeVisible();
  await rfq.getByLabel("Quantity").fill("25000");
  for (const supplier of ["Hanbit Energy", "Mizuho Ridge Cells", "Solenne Cellules"])
    await page.getByLabel(`Invite ${supplier}`).check();
  await page.getByRole("button", { name: "Approve and send" }).click();
  await expect(rfq).toContainText("25,000");
  await expect(page.getByText("0 of 3 suppliers have quoted.")).toBeVisible();
});
