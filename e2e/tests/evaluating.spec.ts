import { expect, test } from "@playwright/test";

import { HELEN, openAs } from "../signIn";
import { NEGOTIATIONS_END_MS } from "../waits";

test("an evaluation is stopped, and the baseline runs to the scoreboard", async ({ page }) => {
  test.setTimeout(NEGOTIATIONS_END_MS + 60_000);
  await openAs(page, HELEN, "Helen Okafor", "/simulations");
  const newest = page.getByRole("region", { name: "Baseline, evaluation set" });
  const start = page.getByRole("button", { name: "Start evaluation" });

  await start.click();
  await expect(newest.getByRole("status")).toHaveText("Running");
  await expect(newest.getByRole("table", { name: "Events" }).locator("tbody tr")).toHaveCount(6);
  await newest.getByRole("button", { name: "Stop" }).click();
  await expect(newest.getByRole("status")).toHaveText("Stopped");

  // The tests' made-up held-out set has one event
  await page.getByLabel("Test events").selectOption("Held-out set");
  await start.click();
  const followed = page.getByRole("region", { name: "Baseline, held-out set" });
  await expect(followed.getByRole("status")).toHaveText("Running");
  await expect(followed.getByRole("status")).toHaveText("Finished", {
    timeout: NEGOTIATIONS_END_MS,
  });

  await page.getByRole("link", { name: "Scoreboard" }).click();
  const rows = page.getByRole("table", { name: "Evaluations" }).locator("tbody tr");
  await expect(rows).toHaveCount(2);
  await expect(rows.nth(0)).toContainText("Finished");
  await expect(rows.nth(1)).toContainText("Stopped");
  await rows.nth(0).getByRole("link", { name: "Baseline" }).click();
  await expect(page.getByRole("table", { name: "Goals" })).toContainText("1 of 1");
  await expect(page.getByText("messages and hidden limits of the held-out set")).toBeVisible();
  await expect(page.locator(".recharts-bar-rectangle path").first()).toBeVisible();
});

test("the judge grades an evaluation of the agents", async ({ page }) => {
  test.setTimeout(NEGOTIATIONS_END_MS + 60_000);
  await openAs(page, HELEN, "Helen Okafor", "/simulations");
  await page.getByLabel("Who negotiates").selectOption("Agents");
  await page.getByLabel("Test events").selectOption("Held-out set");
  await page.getByRole("button", { name: "Start evaluation" }).click();
  const followed = page.getByRole("region", { name: "Agents, held-out set" });
  await expect(followed.getByRole("status")).toHaveText("Finished", {
    timeout: NEGOTIATIONS_END_MS,
  });

  await followed.getByRole("link", { name: "See its results" }).click();
  const judge = page.getByRole("region", { name: "The judge's grades" });
  await expect(judge).toContainText("Recommendations, average of 1 to 55.0", { timeout: 60_000 });
  await expect(judge).toContainText("Messages, average of 1 to 54.0");
  await expect(judge.getByText("The judge is at work")).toHaveCount(0, { timeout: 60_000 });
});

test("three ways of advising on the same awards are compared", async ({ page }) => {
  test.setTimeout(NEGOTIATIONS_END_MS + 60_000);
  await openAs(page, HELEN, "Helen Okafor", "/simulations");
  await page.getByLabel("Test events").selectOption("Fixed awards");
  await page.getByRole("button", { name: "Start evaluation" }).click();
  const followed = page.getByRole("region", { name: "Agents, fixed awards" });
  await expect(followed.getByRole("status")).toHaveText("Running");
  // All 192 would take minutes. By 30, the first try of every award is over
  await expect(followed).toContainText(/([3-9]\d|1\d\d) of 192 answers given/, {
    timeout: NEGOTIATIONS_END_MS,
  });
  await followed.getByRole("button", { name: "Stop" }).click();
  await expect(followed.getByRole("status")).toHaveText("Stopped");

  await followed.getByRole("link", { name: "See its results" }).click();
  const each = page.getByRole("table", { name: "Each award" }).locator("tbody tr");
  await expect(each).toHaveCount(8);
  await expect(each.filter({ hasText: "0.09%" })).toContainText("Monterrey Empaque");
  const close = page.getByRole("table", { name: "Close awards, within 2%" });
  await expect(close.locator("tbody tr")).toHaveCount(3);
  await expect(close).toContainText("Analyst with a review");
});
