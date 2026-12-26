import { expect, test } from "@playwright/test";
import { newPerson, register } from "./helpers";

const SHOTS = process.env.E2E_SCREENSHOT_DIR; // set locally to keep screenshots for a visual check

/** Financial records (E5-6): add, refuse, totals per currency, change and delete. Made-up amounts. */
test("an owner keeps income and expenses, with a total per currency", async ({ page }) => {
  test.setTimeout(180_000);
  const orgName = `Books Co ${Date.now().toString(36)}`;
  await page.goto("/register");
  await register(page, newPerson("finance-owner"));
  await page.getByLabel("Organization name").filter({ visible: true }).fill(orgName);
  await page.getByRole("button", { name: "Create organization" }).click();
  await expect(page.getByRole("heading", { level: 1, name: orgName })).toBeVisible();
  const orgId = page.url().match(/orgs\/([0-9a-f-]{36})/)![1];
  const list = `/app/orgs/${orgId}/finance`;
  const seen = (text: string) => page.getByText(text).filter({ visible: true });

  await page.getByRole("link", { name: "Financial records" }).filter({ visible: true }).first().click();
  await expect(page).toHaveURL(new RegExp(`${list}$`));
  await expect(seen("No income or expenses are entered for this period.")).toBeVisible();

  const fill = async (kind: string, category: string, amount: string, currency: string) => {
    await page.goto(`${list}/new`);
    await page.getByLabel("Income or expense").filter({ visible: true }).selectOption(kind);
    await page.getByLabel("Category").filter({ visible: true }).fill(category);
    await page.getByLabel("Amount").filter({ visible: true }).fill(amount);
    await page.getByLabel("Currency").filter({ visible: true }).fill(currency);
    await page.getByRole("button", { name: "Add", exact: true }).filter({ visible: true }).click();
  };

  // A wrong amount is refused and what was typed stays.
  await fill("income", "Consulting", "12.345", "USD");
  await expect(seen("Give an amount above zero with at most two decimals")).toBeVisible();
  await expect(page.getByLabel("Category").filter({ visible: true })).toHaveValue("Consulting");
  await expect(page.getByLabel("Income or expense").filter({ visible: true })).toHaveValue("income");
  await page.getByLabel("Amount").filter({ visible: true }).fill("1,000.10");
  await page.getByRole("button", { name: "Add", exact: true }).filter({ visible: true }).click();
  await expect(page).toHaveURL(new RegExp(`${list}$`));

  await fill("income", "Workshops", "0.20", "USD");
  await expect(page).toHaveURL(new RegExp(`${list}$`));
  await fill("expense", "Rent", "400", "USD");
  await expect(page).toHaveURL(new RegExp(`${list}$`));
  await fill("income", "Consulting", "900", "eur");
  await expect(page).toHaveURL(new RegExp(`${list}$`));

  // One total per currency, exact, never added together.
  const totals = page.getByRole("region", { name: /^Totals from/ }).filter({ visible: true });
  const usd = totals.getByRole("listitem").filter({ hasText: "USD" });
  await expect(usd).toContainText("1,000.30");
  await expect(usd).toContainText("600.30");
  await expect(totals.getByRole("listitem").filter({ hasText: "EUR" })).toContainText("900.00");
  await expect(page.getByText("1,900.30")).toHaveCount(0);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/finance-list.png`, fullPage: true });

  // On a phone the tables scroll inside their own box, never the page.
  await page.setViewportSize({ width: 375, height: 812 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/finance-phone.png`, fullPage: true });
  await page.setViewportSize({ width: 1280, height: 800 });

  // Change it, then delete it (only after ticking the box).
  await page.getByRole("link", { name: "Rent" }).filter({ visible: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Expense: Rent" })).toBeVisible();
  await page.getByLabel("Amount").filter({ visible: true }).fill("450.25");
  await page.getByRole("button", { name: "Save changes" }).filter({ visible: true }).click();
  await expect(page).toHaveURL(new RegExp(`${list}$`));
  await expect(usd).toContainText("550.05");
  await page.getByRole("link", { name: "Rent" }).filter({ visible: true }).click();
  const remove = page.getByRole("button", { name: "Delete record" }).filter({ visible: true });
  await expect(remove).toBeDisabled();
  await page.getByLabel(/Yes, delete this record/).filter({ visible: true }).check();
  await remove.click();
  await expect(page).toHaveURL(new RegExp(`${list}$`));
  await expect(page.getByRole("link", { name: "Rent" }).filter({ visible: true })).toHaveCount(0);
  await expect(seen("3 records in this period").first()).toBeVisible();
});
