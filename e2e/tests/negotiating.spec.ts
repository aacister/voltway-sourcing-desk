import { expect, test } from "@playwright/test";

import { openAs, TOMAS } from "../signIn";
import { AGENTS_ANSWER_MS, QUOTES_ARRIVE_MS } from "../waits";

const NEGOTIATION_ENDS_MS = 60_000; // Three more rounds, each up to 3 simulated days
const EVENT = "/events/evt-002";

test("the manager sends an RFQ and watches a negotiation start by itself and finish", async ({
  page,
}) => {
  test.setTimeout(QUOTES_ARRIVE_MS + NEGOTIATION_ENDS_MS + 20_000);
  await openAs(page, TOMAS, "Tomas Rivera", EVENT);
  await page.getByRole("button", { name: "Approve RFQ" }).click();

  await page.getByRole("button", { name: "Formosa Torque" }).click({ timeout: AGENTS_ANSWER_MS });
  const thread = page.getByRole("region", { name: "Formosa Torque" });
  await expect(thread).toContainText("Nothing is accepted yet", {
    timeout: QUOTES_ARRIVE_MS + NEGOTIATION_ENDS_MS,
  });
  await expect(thread).toContainText("Round 4 of 6");
  await expect(thread.getByRole("table", { name: "Prices by round" }).getByRole("row")).toHaveCount(
    5,
  );
  await expect(thread.getByText("Ours alone, never sent")).toHaveCount(4);
});
