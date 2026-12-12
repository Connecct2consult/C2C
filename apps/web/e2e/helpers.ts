import { expect, type Page } from "@playwright/test";
import { randomBytes } from "node:crypto";

/** A fresh synthetic person per test run (example.com is reserved; nothing is ever delivered). */
export function newPerson(label: string) {
  const id = randomBytes(3).toString("hex");
  return { email: `pw-${label}-${id}@example.com`, password: randomBytes(12).toString("base64url") };
}

export async function register(page: Page, person: { email: string; password: string }) {
  await page.getByLabel("Email").fill(person.email);
  await page.getByLabel("Password").fill(person.password);
  await page.getByRole("button", { name: "Create account" }).click();
}

export async function logIn(page: Page, person: { email: string; password: string }) {
  await page.getByLabel("Email").fill(person.email);
  await page.getByLabel("Password").fill(person.password);
  await page.getByRole("button", { name: "Log in" }).click();
}

export async function logOut(page: Page) {
  await page.getByRole("button", { name: "Log out" }).click();
  await expect(page).toHaveURL(/\/login$/);
}
