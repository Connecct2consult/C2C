import { expect, test } from "@playwright/test";
import { enableMfa, logOut, newPerson, register, setStaffRole } from "./helpers";

const SHOTS = process.env.E2E_SCREENSHOT_DIR; // set locally to keep screenshots for a visual check

test("C2C staff see what the AI did for a client, never what was asked or answered", async ({ page }) => {
  test.setTimeout(240_000);
  const tag = Date.now().toString(36);
  const orgName = `AI Log Co ${tag}`;
  const secret = `ZEBRA-${tag}`;

  // A client asks the AI team something.
  await page.goto("/register");
  await register(page, newPerson("ai-client"));
  await page.getByLabel("Organization name").filter({ visible: true }).fill(orgName);
  await page.getByRole("button", { name: "Create organization" }).click();
  await expect(page.getByRole("heading", { level: 1, name: orgName })).toBeVisible();
  await page.getByRole("navigation", { name: `${orgName} menu` }).getByRole("link", { name: "Command Center" }).click();
  await page.getByLabel("What do you need?").fill(`Revenue for ${secret} was 48,000 and is now 55,200. How much did it grow?`);
  await page.getByRole("button", { name: "Send to the AI team" }).click();
  await expect(page.getByRole("heading", { name: "Answer" })).toBeVisible({ timeout: 180_000 });
  await page.goto("/app");
  await logOut(page);

  const staff = newPerson("ai-staff");
  await page.goto("/register");
  await register(page, staff);
  await expect(page).toHaveURL(/\/app$/);
  setStaffRole(staff.email, "platform_admin");
  try {
    // Closed without two-factor sign-in.
    await page.goto("/app/platform/ai");
    await expect(page.getByText(/Staff tools need two-factor sign-in/).filter({ visible: true })).toBeVisible();
    await expect(page.getByRole("table")).toHaveCount(0);
    await enableMfa(page);

    await page.goto("/app/platform/ai");
    const row = page.getByRole("row").filter({ hasText: orgName });
    await expect(row).toHaveCount(1);
    await expect(row).toContainText("Done");
    await expect(page.getByText(secret)).toHaveCount(0);
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/ai-work.png`, fullPage: true });

    // Filters: only this company, then only failed requests (it has none).
    await row.getByRole("link", { name: orgName }).click();
    await expect(page).toHaveURL(/org_id=/);
    await expect(page.getByRole("row")).toHaveCount(2); // the heading and this company's one request
    await page.getByLabel("Status").selectOption("failed");
    await page.getByRole("button", { name: "Apply" }).click();
    await expect(page.getByText("No AI requests match these filters.")).toBeVisible();
    await page.getByRole("link", { name: "Clear filters" }).click();

    // One request: steps, calls and timeline, still without the client's text.
    await page.getByRole("row").filter({ hasText: orgName }).getByRole("rowheader").getByRole("link").click();
    await expect(page.getByRole("heading", { level: 1, name: "AI request" })).toBeVisible();
    await expect(page.getByRole("table", { name: "Steps" })).toContainText("Executive AI: plan");
    await expect(page.getByRole("table", { name: "AI calls" })).toContainText("Answered");
    await expect(page.getByText("Answer ready")).toBeVisible();
    await expect(page.getByText(secret)).toHaveCount(0);
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/ai-request.png`, fullPage: true });

    // The AI employees and their versions.
    await page.goto("/app/platform/agents");
    for (const name of ["Executive AI", "Finance AI", "FP&A AI", "Business Analyst AI", "Marketing AI"])
      await expect(page.getByRole("heading", { level: 2, name, exact: true })).toBeVisible();
    await page.getByText(/^\d+ versions?$/).first().click();
    await expect(page.getByText("In use", { exact: true }).filter({ visible: true }).first()).toBeVisible();
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/ai-employees.png`, fullPage: true });

    // On a phone the page itself never scrolls sideways (wide tables scroll inside their own box).
    await page.setViewportSize({ width: 375, height: 812 });
    for (const path of ["ai", "agents"]) {
      await page.goto(`/app/platform/${path}`);
      await expect(page.getByRole("heading", { level: 1 }).filter({ visible: true })).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
    }

    // Looking was recorded, with a plain label.
    await page.goto("/app/platform/audit");
    const log = page.getByRole("row").filter({ hasText: staff.email });
    await expect(log.filter({ hasText: "Opened the AI work list" }).first()).toBeVisible();
    await expect(log.filter({ hasText: "Opened one AI request" }).first()).toBeVisible();
  } finally {
    setStaffRole(staff.email, null);
  }
});
