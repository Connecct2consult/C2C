import { expect, test } from "@playwright/test";
import { newPerson, register } from "./helpers";

const SHOTS = process.env.E2E_SCREENSHOT_DIR; // set locally to keep screenshots for a visual check

/** Works with either AI setting of the local API: the simulated provider (CI, no key) or the real
 *  free models (a laptop with AI_PROVIDER=cloudflare). Either way the task must finish, show its
 *  answer, its live timeline and who worked on it. */
test("an owner asks the AI team, watches the progress and reads the answer", async ({ page }) => {
  test.setTimeout(240_000);
  const tag = Date.now().toString(36);
  const owner = newPerson("command-owner");
  const orgName = `Command Co ${tag}`;
  const request = `Our revenue was 48,000 in October and 55,200 in November (${tag}). What was the growth in percent?`;

  await page.goto("/register");
  await register(page, owner);
  await page.getByLabel("Organization name").filter({ visible: true }).fill(orgName);
  await page.getByRole("button", { name: "Create organization" }).click();
  await expect(page.getByRole("heading", { level: 1, name: orgName })).toBeVisible();

  await page.getByRole("navigation", { name: `${orgName} menu` }).getByRole("link", { name: "Command Center" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Command Center" })).toBeVisible();
  await expect(page.getByText("No requests yet.")).toBeVisible();
  const team = page.getByRole("complementary", { name: "Your AI team" });
  for (const name of ["Adam", "David", "Omar", "Maya", "Sarah"])
    await expect(team.getByText(name, { exact: true })).toBeVisible();
  for (const title of ["Executive AI", "Finance AI", "FP&A AI", "Business Analyst AI", "Marketing AI"])
    await expect(team.getByText(title, { exact: true })).toBeVisible();

  // Too short: refused before anything is sent.
  const box = page.getByLabel("What do you need?");
  await box.fill("hi");
  await box.evaluate((el: HTMLTextAreaElement) => el.removeAttribute("minlength"));
  await page.getByRole("button", { name: "Send to the AI team" }).click();
  await expect(page.getByText("Write at least 5 characters.")).toBeVisible();

  await page.getByLabel("What do you need?").fill(request);
  await page.getByRole("button", { name: "Send to the AI team" }).click();
  await expect(page).toHaveURL(/\/command\/[\w-]+$/);
  const taskUrl = page.url();
  await expect(page.getByText(request)).toBeVisible();

  // The page follows the task live and shows the answer when it is done.
  await expect(page.getByRole("heading", { name: "Answer" })).toBeVisible();
  await expect(page.getByText("Written by AI. Check figures and conclusions before relying on them.")).toBeVisible({
    timeout: 180_000,
  });
  const timeline = page.getByRole("region", { name: "Progress" });
  await expect(timeline.getByText("Your request was received by the AI team.")).toBeVisible();
  await expect(timeline.getByText("Your answer is ready.")).toBeVisible();
  await expect(page.getByRole("region", { name: "Who worked on it" }).getByRole("listitem")).toHaveCount(3);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/command-task.png`, fullPage: true });

  // It is listed in the Command Center.
  await page.getByRole("navigation", { name: `${orgName} menu` }).getByRole("link", { name: "Command Center" }).click();
  await expect(page.getByRole("heading", { level: 2, name: "Your requests" })).toBeVisible();
  await expect(page.getByRole("link", { name: new RegExp(`\\(${tag}\\)`) })).toBeVisible();
  const listUrl = page.url();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/command-center.png`, fullPage: true });

  // Both pages fit a phone screen.
  await page.setViewportSize({ width: 375, height: 800 });
  for (const url of [listUrl, taskUrl]) {
    await page.goto(url);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  }
});
