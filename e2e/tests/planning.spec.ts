import { expect, test } from "@playwright/test";

import { PASSWORD } from "../settings";
import { HELEN, openAsMaya, submitSignIn } from "../signIn";
import { AGENTS_ANSWER_MS, NEGOTIATIONS_END_MS } from "../waits";

test("a typed request becomes an award that was reviewed, with people deciding only the RFQ and the award", async ({
  page,
}) => {
  test.setTimeout(NEGOTIATIONS_END_MS + 60_000);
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
    ["Budget", "85000"],
    ["Target", "3.00"],
    ["Walk-away", "3.40"],
    ["Floor", "2.00"],
  ])
    await page.getByLabel(price).fill(amount);

  await rfq.getByLabel("Quantity").fill("5000");
  await expect(page.getByLabel("Reason for going on when only 2")).toBeVisible();
  await expect(page.getByRole("row", { name: /Hanbit Energy/ })).toContainText("Minimum order is");
  await rfq.getByLabel("Quantity").fill("25000");
  await expect(page.getByLabel("Reason for going on when only 2")).toHaveCount(0);
  await page.getByRole("button", { name: "Approve RFQ" }).click();
  await expect(rfq).toContainText("25,000");
  await expect(page.getByRole("table", { name: "Negotiations" })).toBeVisible({
    timeout: AGENTS_ANSWER_MS,
  });

  const award = page.getByRole("region", { name: "Award", exact: true });
  await expect(award).toContainText("the procurement director must approve it", {
    timeout: NEGOTIATIONS_END_MS,
  });
  await expect(award.getByRole("button", { name: "Approve award" })).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Recommendation" })).toContainText(
    "has the lowest total cost",
  );
  await expect(page.getByRole("table", { name: "Total cost" })).toBeVisible();

  const review = page.getByRole("region", { name: "Award review" });
  await review.getByRole("button", { name: "Review this award" }).click();
  await expect(review).toContainText("This agrees with the analyst", { timeout: AGENTS_ANSWER_MS });
  await expect(review).toContainText("Asked for by Maya Lindqvist");
  await expect(review).toContainText("Route: Cost \u2192 Supplier risk \u2192 Policy");

  await page.getByRole("button", { name: "Sign out" }).click();
  await submitSignIn(page, HELEN, PASSWORD);
  await award.getByRole("button", { name: "Approve award" }).click();
  await expect(page.getByRole("region", { name: /Awarded to/ })).toContainText("Helen Okafor");
  await expect(review).toContainText("Shared view reached");
  await expect(page.getByRole("region", { name: "Cost of model calls" })).toContainText(
    "Award review, policy",
  );
});
