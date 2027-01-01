import { expect, test } from "@playwright/test";

import { openAs, openAsMaya, TOMAS } from "../signIn";
import { QUOTES_ARRIVE_MS } from "../waits";

test("the manager sends an RFQ and sees every quote arrive", async ({ page }) => {
  await openAsMaya(page, "/events/evt-001");
  const clock = page.getByRole("region", { name: "Event clock" });
  await expect(clock).toContainText("Jan 11, 2027, 9:00 AM");
  const send = page.getByRole("button", { name: "Approve and send" });
  await page.getByLabel("Invite Kestrel Cells").check();
  await page.getByLabel("Invite Hanbit Energy").check();
  await expect(send).toBeDisabled();

  await page.getByLabel("Invite Redwater Power").check();
  await expect(send).toBeDisabled();
  await page.getByLabel("Reason for inviting Redwater Power").fill("A second source in China");
  await expect(send).toBeEnabled();
  await page.getByLabel("Invite Redwater Power").uncheck();
  await page.getByLabel("Invite Mizuho Ridge Cells").check();
  await send.click();

  for (const [supplier, price] of [
    ["Kestrel Cells", "$3.01"],
    ["Hanbit Energy", "$3.28"],
    ["Mizuho Ridge Cells", "$3.42"],
  ]) {
    const thread = page.getByRole("region", { name: supplier });
    const opening = thread.getByRole("table", { name: "Prices by round" }).getByRole("row").nth(1);
    await expect(opening).toContainText(price, { timeout: QUOTES_ARRIVE_MS });
  }
  await expect(page.getByText("Negotiating", { exact: true })).toBeVisible();
  await expect(clock).toContainText(/Jan 1[234], 2027/);
  await expect(send).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Send again" })).toHaveCount(0);
});

test("a supplier that doesn't qualify can't be picked", async ({ page }) => {
  await openAs(page, TOMAS, "Tomas Rivera", "/events/evt-003");
  await expect(page.getByLabel("Invite Pearl Delta Frames")).toBeDisabled();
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
    await expect(page.getByRole("button", { name: "Approve and send" })).toHaveCount(0);
  });
}
