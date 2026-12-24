import { expect, test } from "@playwright/test";
import { enableMfa, logIn, logOut, newPerson, register, setStaffRole } from "./helpers";

const SHOTS = process.env.E2E_SCREENSHOT_DIR; // set locally to keep screenshots for a visual check

test("staff start a plan for a company; the client sees its terms and gets the month's credits", async ({ page }) => {
  test.setTimeout(120_000);
  const orgName = `Plans Co ${Date.now().toString(36)}`;
  const client = newPerson("plan-client");
  await page.goto("/register");
  await register(page, client);
  await page.getByLabel("Organization name").filter({ visible: true }).fill(orgName);
  await page.getByRole("button", { name: "Create organization" }).click();
  await expect(page.getByRole("heading", { level: 1, name: orgName })).toBeVisible();
  const creditsUrl = `${page.url()}/credits`;
  await page.goto(creditsUrl);
  await expect(page.getByRole("heading", { name: "No plan yet" })).toBeVisible();
  await page.goto("/app");
  await logOut(page);

  const staff = newPerson("plan-staff");
  await page.goto("/register");
  await register(page, staff);
  await expect(page).toHaveURL(/\/app$/);
  setStaffRole(staff.email, "platform_admin");
  try {
    await enableMfa(page);
    await page.goto("/app/platform/plans");
    const growth = page.getByRole("region", { name: "Growth" });
    await expect(growth.getByLabel("Price a month (US$)")).toHaveValue("1499");
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/plans.png`, fullPage: true });
    // A wrong price is refused and what was typed stays; nothing is saved.
    await growth.getByLabel("Price a month (US$)").fill("lots");
    await growth.getByRole("button", { name: "Save plan" }).click();
    await expect(growth.getByRole("alert")).toContainText("Write a price like 299");
    await expect(growth.getByLabel("Price a month (US$)")).toHaveValue("lots");
    await growth.getByLabel("Price a month (US$)").fill("1499");
    await growth.getByRole("button", { name: "Save plan" }).click();
    await expect(growth.getByRole("status")).toContainText("Saved.");

    // Started for this company with its own agreed terms.
    await page.goto("/app/platform/orgs");
    const row = page.getByRole("row").filter({ hasText: orgName });
    await expect(row).toContainText("No plan");
    await row.getByRole("link", { name: "Manage plan" }).click();
    await expect(page.getByRole("heading", { level: 1, name: orgName })).toBeVisible();
    const card = page.getByRole("region", { name: /^Plan: / });
    await card.getByText("Start a plan").first().click();
    await card.getByLabel("Plan", { exact: true }).selectOption({ label: "Growth" });
    await card.getByLabel("Price a month (US$)").fill("1,200.50");
    await card.getByLabel("AI credits a month").fill("40");
    await card.getByLabel("Note (only C2C staff see it)").fill("Secret discount");
    await card.getByRole("button", { name: "Start a plan" }).click();
    await expect(card).toContainText("40 credits a month, next");
    await expect(card).toContainText("Credit balance: 45"); // 5 introductory + 40
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/plans-orgs.png` });
    await page.goto("/app");
    await logOut(page);

    await logIn(page, client);
    await expect(page).toHaveURL(/\/app/);
    await page.goto(creditsUrl);
    const yours = page.getByRole("region", { name: "Your plan: Growth" });
    await expect(yours).toContainText("$1,200.50 a month with 40 AI credits.");
    await expect(page.getByText("Secret discount")).toHaveCount(0);
    await expect(page.getByRole("definition").first()).toHaveText("45");
    await expect(page.getByRole("table", { name: "Credit history" }).getByRole("cell", { name: "+40" })).toBeVisible();
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/plans-client.png`, fullPage: true });
  } finally {
    setStaffRole(staff.email, null);
  }
});
