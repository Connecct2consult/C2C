import { expect, test } from "@playwright/test";
import { newPerson, register } from "./helpers";

const SHOTS = process.env.E2E_SCREENSHOT_DIR; // set locally to keep screenshots for a visual check

test("an owner sees the company's credits, its AI use and every change", async ({ page }) => {
  const tag = Date.now().toString(36);
  const owner = newPerson("credits-owner");
  const orgName = `Credits Co ${tag}`;

  await page.goto("/register");
  await register(page, owner);
  await page.getByLabel("Organization name").filter({ visible: true }).fill(orgName);
  await page.getByRole("button", { name: "Create organization" }).click();
  await expect(page.getByRole("heading", { level: 1, name: orgName })).toBeVisible();

  await page.getByRole("navigation", { name: `${orgName} menu` }).getByRole("link", { name: "Credits & usage" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Credits & usage" })).toBeVisible();
  // A new company starts with 5 introductory credits, none used.
  const available = page.getByRole("definition").first();
  await expect(available).toHaveText("5");
  await expect(page.getByText("No AI work yet.", { exact: true })).toBeVisible();
  const history = page.getByRole("table", { name: "Credit history" });
  await expect(history.getByRole("cell", { name: /Credits given/ })).toContainText("Introductory credits");
  await expect(history.getByRole("cell", { name: "+5" })).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/credits.png`, fullPage: true });

  // The definition of every number is one click away.
  await page.getByRole("link", { name: "How credits are counted →" }).click();
  await expect(page.getByRole("heading", { level: 2, name: "Credits and AI use" })).toBeVisible();
});
