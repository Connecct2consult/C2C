import { expect, test } from "@playwright/test";
import { newPerson, register } from "./helpers";

// Company tabs are loaded ahead of the click (useTabPreload in app-shell.tsx). That must never hide a
// person's own change, and nothing of a company may stay in the browser after logging out.
test("tabs loaded ahead show a person's own change, and log-out wipes them", async ({ page }) => {
  const company = `Preload Co ${Date.now()}`;
  await page.goto("/register");
  await register(page, newPerson("preload"));
  await page.getByLabel("Organization name").filter({ visible: true }).fill(company);
  await page.getByRole("button", { name: /create/i }).filter({ visible: true }).click();
  await expect(page).toHaveURL(/\/app\/orgs\//);

  const menu = page.getByRole("navigation", { name: company });
  const requests: string[] = [];
  page.on("request", (r) => r.url().includes("_rsc") && requests.push(new URL(r.url()).pathname));
  if (process.env.CI) await expect.poll(() => requests.some((p) => p.endsWith("/clients")), { timeout: 15_000 }).toBe(true);

  await menu.getByRole("link", { name: "Clients" }).click();
  await expect(page.getByText("No clients yet.")).toBeVisible(); // the overview has a "new client" link too
  await page.locator('a[href$="/clients/new"]').filter({ visible: true }).first().click();
  await page.getByLabel("Name").filter({ visible: true }).first().fill("Preload Client Demo");
  await page.getByRole("button", { name: /save|create|add/i }).filter({ visible: true }).first().click();
  await expect(page.getByText("Preload Client Demo").filter({ visible: true }).first()).toBeVisible();
  await menu.getByRole("link", { name: "Overview" }).click();
  await menu.getByRole("link", { name: "Clients" }).click();
  await expect(page.getByText("Preload Client Demo").filter({ visible: true }).first()).toBeVisible();

  await page.getByRole("button", { name: "Log out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByText(company)).toHaveCount(0); // hidden copies count too
  await page.goBack();
  await expect(page).toHaveURL(/\/login/);
  await expect(page.getByText(company)).toHaveCount(0);
});
