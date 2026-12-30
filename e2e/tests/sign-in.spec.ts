import { expect, test } from "@playwright/test";

import { MAYA, openAsMaya, submitSignIn } from "../signIn";

for (const path of ["/", "/events", "/events/evt-001", "/suppliers", "/suppliers/kestrel-cells"]) {
  test(`${path} needs a sign-in`, async ({ page }) => {
    await page.goto(path);
    await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
    await expect(page.getByRole("navigation")).toHaveCount(0);
  });
}

test("a wrong password is explained", async ({ page }) => {
  await page.goto("/");
  await submitSignIn(page, MAYA, "wrong");
  await expect(page.getByRole("alert")).toHaveText("That email and password don't match.");
  await expect(page.getByLabel("Email")).toHaveValue(MAYA);
});

test("signing in lasts until signing out", async ({ page }) => {
  await openAsMaya(page, "/suppliers");
  await expect(page.getByRole("heading", { name: "Suppliers" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Suppliers" })).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
  await page.goto("/events");
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
});
