import { expect, test } from "@playwright/test";
import { newPerson, register } from "./helpers";

const SHOTS = process.env.E2E_SCREENSHOT_DIR; // set locally to keep screenshots for a visual check

test("app menu: highlights the current page, shows the trail, and works as a slide-in menu on phones", async ({
  page,
}) => {
  if (SHOTS) page.on("console", (m) => m.type() === "error" && console.log(`[browser error] ${m.text()}`));
  const owner = newPerson("shell");
  const orgName = `Shell Co ${Date.now().toString(36)}`;

  await page.goto("/register");
  await register(page, owner);
  await page.getByLabel("Organization name").filter({ visible: true }).fill(orgName);
  await page.getByRole("button", { name: "Create organization" }).click();
  await expect(page.getByRole("heading", { level: 1, name: orgName })).toBeVisible(); // lands on the company overview
  await page.getByRole("navigation", { name: `${orgName} menu` }).getByRole("link", { name: "Members" }).click();
  await expect(page.getByRole("heading", { name: "Members" })).toBeVisible();

  // Desktop: the menu is always there, the current page is marked, and the trail names the organisation.
  const menu = page.getByRole("navigation", { name: `${orgName} menu` });
  await expect(menu.getByRole("link", { name: "Members" })).toHaveAttribute("aria-current", "page");
  const trail = page.getByRole("navigation", { name: "Breadcrumb" });
  await expect(trail).toContainText(orgName);
  await expect(trail.getByRole("link", { name: "Home" })).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/app-desktop.png` });

  // Phone: the menu is hidden behind a button, opens, takes you to a page and closes again.
  await page.setViewportSize({ width: 375, height: 812 });
  await expect(menu.getByRole("link", { name: "Settings" })).toBeHidden();
  await page.getByRole("button", { name: "Open menu" }).click();
  await expect(menu.getByRole("link", { name: "Settings" })).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/app-phone-menu.png` });
  await menu.getByRole("link", { name: "Settings" }).click();
  await expect(page).toHaveURL(/\/settings$/);
  await expect(menu.getByRole("link", { name: "Settings" })).toBeHidden();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/app-phone.png` });

  // Escape closes the menu too.
  await page.getByRole("button", { name: "Open menu" }).click();
  await page.keyboard.press("Escape");
  await expect(menu.getByRole("link", { name: "Settings" })).toBeHidden();
});
