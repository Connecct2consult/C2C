import { expect, test } from "@playwright/test";
import { enableMfa, newPerson, register, setStaffRole } from "./helpers";

const SHOTS = process.env.E2E_SCREENSHOT_DIR; // set locally to keep screenshots for a visual check

test("a client gives C2C support time-limited read access, sees every look, and ends it", async ({ page, browser }, info) => {
  const field = (p: typeof page, label: string | RegExp) => p.getByLabel(label).filter({ visible: true });

  // The client: an organisation with one client record.
  const owner = newPerson("support-owner");
  const orgName = `Support Client ${Date.now().toString(36)}`;
  await page.goto("/register");
  await register(page, owner);
  await field(page, "Organization name").fill(orgName);
  await page.getByRole("button", { name: "Create organization" }).click();
  await expect(page.getByRole("heading", { level: 1, name: orgName })).toBeVisible();
  const menu = page.getByRole("navigation", { name: `${orgName} menu` });
  await menu.getByRole("link", { name: "Clients" }).click();
  await page.getByRole("link", { name: "New client" }).click();
  await field(page, "Name").fill("Fabrikam Traders");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByText("1 record")).toBeVisible();

  // Give access: a too-short reason is refused and what was chosen is kept.
  await menu.getByRole("link", { name: "Support access" }).click();
  await expect(page.getByText("C2C support cannot see your records right now.")).toBeVisible();
  await field(page, "What do you need help with?").fill("Hi");
  await field(page, "For how long").selectOption("24");
  await page.getByRole("button", { name: "Give access" }).click();
  await expect(page.getByText("Please describe what you need help with (at least 5 characters).")).toBeVisible();
  await expect(field(page, "For how long")).toHaveValue("24");
  await field(page, "What do you need help with?").fill("Please check our client list import");
  await page.getByRole("button", { name: "Give access" }).click();
  await expect(page.getByText("Support access given.")).toBeVisible();
  await expect(page.getByRole("listitem").filter({ hasText: "Please check our client list import" })).toContainText("Until");
  await expect(page.getByRole("row").filter({ hasText: "Gave access for 24 hours" })).toContainText(owner.email);

  // A C2C staff member, in their own browser.
  const staffContext = await browser.newContext({ baseURL: info.project.use.baseURL });
  const staffPage = await staffContext.newPage();
  const staff = newPerson("support-staff");
  await staffPage.goto("/register");
  await register(staffPage, staff);
  await expect(staffPage).toHaveURL(/\/app$/);
  setStaffRole(staff.email, "internal_employee");
  try {
    await enableMfa(staffPage);
    await staffPage.goto("/app/platform");
    const nav = staffPage.getByRole("navigation", { name: "C2C staff" });
    await nav.getByRole("link", { name: "Support access" }).click();
    const row = staffPage.getByRole("row").filter({ hasText: orgName });
    await expect(row).toContainText("Please check our client list import");
    await row.getByRole("link", { name: orgName }).click();
    await expect(staffPage.getByRole("heading", { level: 1, name: orgName })).toBeVisible();
    await expect(staffPage.getByRole("note").filter({ hasText: "Read-only support access" })).toContainText(owner.email);
    await expect(staffPage.getByRole("row").filter({ hasText: "Fabrikam Traders" })).toBeVisible();
    await staffPage.getByRole("link", { name: /^Projects/ }).click();
    await expect(staffPage.getByText("No records.")).toBeVisible();
    if (SHOTS) await staffPage.screenshot({ path: `${SHOTS}/support-staff.png`, fullPage: true });
    // Nothing to change: no create, save or delete buttons.
    await expect(staffPage.getByRole("button", { name: /Create|Save|Delete/ })).toHaveCount(0);

    // The client sees each look.
    await page.reload();
    const log = page.getByRole("table", { name: "What support did" });
    await expect(log.getByRole("row").filter({ hasText: "Viewed your clients" })).toContainText(staff.email);
    await expect(log.getByRole("row").filter({ hasText: "Viewed your projects" })).toContainText(staff.email);
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/support-client.png`, fullPage: true });

    // Ending access closes it straight away.
    await page.getByRole("button", { name: "End access now" }).click();
    await expect(page.getByText("C2C support cannot see your records right now.")).toBeVisible();
    await expect(page.getByRole("row").filter({ hasText: "Ended access" })).toContainText(owner.email);
    await expect(page.getByRole("listitem").filter({ hasText: "Please check our client list import" })).toContainText("Ended");
    await staffPage.reload();
    await expect(staffPage.getByText("This access has ended or was never given.")).toBeVisible();
    await staffPage.goto("/app/platform/support");
    await expect(staffPage.getByRole("row").filter({ hasText: orgName })).toHaveCount(0);

    // Administration is for platform admins: user accounts and live system checks.
    await expect(nav.getByRole("link", { name: "Administration" })).toHaveCount(0);
    setStaffRole(staff.email, "platform_admin");
    await staffPage.goto("/app/platform/admin");
    await expect(staffPage.getByRole("heading", { level: 1, name: "Administration" })).toBeVisible();
    const health = staffPage.getByRole("region", { name: "System health" });
    await expect(health.getByText("Working").first()).toBeVisible();
    await expect(health.getByText("Credit balances")).toBeVisible(); // each balance against its ledger
    await expect(health.getByText(/^\d{4}_\w+$/)).toBeVisible(); // the latest database migration
    await staffPage.getByLabel("Search by email or name").fill(staff.email);
    await staffPage.getByRole("button", { name: "Search" }).click();
    await expect(staffPage.getByText("1 account", { exact: true })).toBeVisible();
    const userRow = staffPage.getByRole("row").filter({ hasText: staff.email });
    await expect(userRow).toContainText("Platform Administrator");
    await expect(userRow).toContainText("On"); // two-factor
    if (SHOTS) await staffPage.screenshot({ path: `${SHOTS}/admin.png`, fullPage: true });
  } finally {
    setStaffRole(staff.email, null);
    await staffContext.close();
  }
});
