import { expect, test } from "@playwright/test";
import { newPerson, register } from "./helpers";

/** My team: default names, Emma coming soon, renaming by the owner, and the new name on the pages
 *  that show who did the work. Works with the simulated AI. */
test("an owner renames an AI employee and sees the name everywhere", async ({ page }) => {
  test.setTimeout(240_000);
  const owner = newPerson("team-owner");
  const orgName = `My Team Co ${Date.now().toString(36)}`;
  await page.goto("/register");
  await register(page, owner);
  await page.getByLabel("Organization name").filter({ visible: true }).fill(orgName);
  await page.getByRole("button", { name: "Create organization" }).click();
  await expect(page.getByRole("heading", { level: 1, name: orgName })).toBeVisible();

  const menu = page.getByRole("navigation", { name: `${orgName} menu` });
  await menu.getByRole("link", { name: "My team" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "My team", exact: true })).toBeVisible();
  const teamUrl = page.url();
  const cards = page.getByRole("main").getByRole("listitem");
  for (const [name, title] of [["Adam", "Executive AI"], ["Maya", "Business Analyst AI"], ["Sarah", "Marketing AI"], ["David", "Finance AI"], ["Omar", "FP&A AI"]]) {
    const card = cards.filter({ has: page.getByText(name, { exact: true }) });
    await expect(card.getByText(title, { exact: true })).toBeVisible();
    await expect(card.getByRole("link", { name: `Give work: ${name}` })).toHaveAttribute("href", /\/command$/);
  }
  const emma = cards.filter({ has: page.getByText("Emma", { exact: true }) });
  await expect(emma.getByText("Coming soon")).toBeVisible();
  await expect(emma.getByRole("link")).toHaveCount(0);

  await page.getByRole("link", { name: "Name and face: Adam" }).click();
  const name = page.getByLabel("Name", { exact: true }).filter({ visible: true });
  await name.fill("www.evil.com");
  await page.getByRole("button", { name: "Save" }).filter({ visible: true }).click();
  await expect(page.getByText(/letters, spaces, hyphens and apostrophes only/)).toBeVisible();
  await expect(name).toHaveValue("www.evil.com"); // what was typed is kept
  await name.fill("Bilal Khan");
  // Its own face, the second look and the free ones; never one a colleague uses.
  await expect(page.getByRole("radio")).toHaveCount(7);
  await expect(page.getByRole("radio", { name: "Face 1" })).toBeChecked();
  await page.getByRole("radio", { name: "Face 2" }).check({ force: true });
  await page.getByRole("button", { name: "Save" }).filter({ visible: true }).click();
  await expect(page.getByText("Saved", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { level: 1, name: "Bilal Khan" })).toBeVisible();
  await expect(page.getByRole("radio", { name: "Face 1" })).toHaveAttribute("value", "adam-2"); // the chosen one comes first
  await expect(page.getByRole("img", { name: /Picture of Bilal Khan, an invented person made by AI/ })).toBeVisible();

  await menu.getByRole("link", { name: "Command Center" }).click();
  await expect(page.getByText(/Bilal Khan \(Executive AI\) reads your request/)).toBeVisible();
  await page.getByLabel("What do you need?").fill("What is the profit if revenue is 100 and costs are 70?");
  await page.getByRole("button", { name: "Send to the AI team" }).click();
  await expect(page.getByRole("region", { name: "Progress" }).getByText("Bilal Khan (Executive AI) finished.").first()).toBeVisible({ timeout: 180_000 });
  await expect(page.getByRole("region", { name: "Who worked on it" }).getByText(/^Bilal Khan/).first()).toBeVisible();
  await expect(page.getByText("Your answer is ready.")).toBeVisible({ timeout: 180_000 });

  await page.setViewportSize({ width: 375, height: 800 });
  await page.goto(teamUrl);
  await expect(page.getByText("1 request finished in the last 7 days").first()).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
});
