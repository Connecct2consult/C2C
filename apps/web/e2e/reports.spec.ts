import { expect, test } from "@playwright/test";
import { newPerson, register } from "./helpers";

const SHOTS = process.env.E2E_SCREENSHOT_DIR; // set locally to keep screenshots for a visual check

test("an owner makes a report from real records, follows a number to its record and its definition, then deletes it", async ({
  page,
}) => {
  test.setTimeout(120_000);
  const field = (label: string | RegExp) => page.getByLabel(label).filter({ visible: true });
  const tag = Date.now().toString(36);
  const owner = newPerson("report-owner");
  const orgName = `Report Co ${tag}`;
  const title = `Payroll review ${tag}`;

  await page.goto("/register");
  await register(page, owner);
  await field("Organization name").fill(orgName);
  await page.getByRole("button", { name: "Create organization" }).click();
  await expect(page.getByRole("heading", { level: 1, name: orgName })).toBeVisible();
  const menu = page.getByRole("navigation", { name: `${orgName} menu` });

  // One real record to count.
  await menu.getByRole("link", { name: "Service requests" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Service requests" })).toBeVisible();
  await page.getByRole("link", { name: "New service request" }).click();
  await field("Title").fill(title);
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByRole("row", { name: new RegExp(title) })).toBeVisible();

  // Make a report for the last 30 days.
  await menu.getByRole("link", { name: "Reports" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Reports" })).toBeVisible();
  await expect(page.getByText("No reports yet.")).toBeVisible();
  await page.getByRole("link", { name: "New report" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "New report" })).toBeVisible();
  await page.getByRole("button", { name: "This month so far" }).click();
  await expect(field("Report name")).toHaveValue("This month so far");
  await page.getByRole("button", { name: "Last 30 days" }).click();
  await page.getByRole("button", { name: "Make report" }).click();

  await expect(page).toHaveURL(/\/reports\/[\w-]+$/);
  await expect(page.getByRole("heading", { level: 1, name: "Last 30 days" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Service requests added (1)" })).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/report.png`, fullPage: true });

  // A number's record opens its own page.
  await page.getByRole("link", { name: title }).click();
  await expect(page).toHaveURL(/\/requests\/[\w-]+$/);
  await page.goBack();
  await expect(page.getByRole("heading", { level: 1, name: "Last 30 days" })).toBeVisible();

  // Its definition is one click away.
  await page.getByRole("link", { name: "How these numbers are calculated" }).first().click();
  await expect(page).toHaveURL(/\/app\/metrics#reports\.created$/);
  await expect(page.getByRole("heading", { level: 1, name: "How numbers are calculated" })).toBeVisible();
  await expect(page.locator('[id="reports.created"]')).toContainText("Added in the period");
  // A customer does not see the definitions of C2C's own staff numbers.
  await expect(page.getByRole("heading", { level: 2, name: "Administration" })).toHaveCount(0);
  await page.goBack();
  await expect(page.getByRole("heading", { level: 1, name: "Last 30 days" })).toBeVisible();

  // Delete it (the owner may); the records stay.
  await page.getByLabel("Yes, delete this report").check();
  await page.getByRole("button", { name: "Delete report" }).click();
  await expect(page).toHaveURL(/\/reports$/);
  await expect(page.getByText("No reports yet.")).toBeVisible();
  await menu.getByRole("link", { name: "Service requests" }).click();
  await expect(page.getByRole("row", { name: new RegExp(title) })).toBeVisible();
});
