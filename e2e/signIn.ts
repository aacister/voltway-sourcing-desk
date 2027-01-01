import { expect, type Page } from "@playwright/test";

import { PASSWORD } from "./settings";

export const HELEN = "helen.okafor@voltway.example";
export const MAYA = "maya.lindqvist@voltway.example";
export const PRIYA = "priya.nair@voltway.example";
export const TOMAS = "tomas.rivera@voltway.example";

/** Fills in the sign-in form and sends it. */
export async function submitSignIn(page: Page, email: string, password: string): Promise<void> {
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

/** Opens a page as one of the users, and waits until it knows who they are. */
export async function openAs(page: Page, email: string, name: string, path: string): Promise<void> {
  await page.goto(path);
  await submitSignIn(page, email, PASSWORD);
  await expect(page.getByRole("banner")).toContainText(name);
}

/** Opens a page as Maya, the battery cells manager. */
export async function openAsMaya(page: Page, path: string): Promise<void> {
  await openAs(page, MAYA, "Maya Lindqvist, category manager", path);
}
