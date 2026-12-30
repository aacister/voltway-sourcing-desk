import { expect, type Page } from "@playwright/test";

import { PASSWORD } from "./settings";

export const MAYA = "maya.lindqvist@voltway.example";

/** Fills in the sign-in form and sends it. */
export async function submitSignIn(page: Page, email: string, password: string): Promise<void> {
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

/** Opens a page as Maya, the battery cells manager. */
export async function openAsMaya(page: Page, path: string): Promise<void> {
  await page.goto(path);
  await submitSignIn(page, MAYA, PASSWORD);
  await expect(page.getByText("Maya Lindqvist, category manager")).toBeVisible();
}
