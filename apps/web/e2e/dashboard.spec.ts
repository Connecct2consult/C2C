import { expect, test } from "@playwright/test";
import { newPerson, register } from "./helpers";

const SHOTS = process.env.E2E_SCREENSHOT_DIR; // set locally to keep screenshots for a visual check

function utcDay(offset: number): string {
  const d = new Date();
  d.setUTCDate(d.getUTCDate() + offset);
  return d.toISOString().slice(0, 10);
}

test("the company overview shows real counts, work due soon and what comes later", async ({ page }) => {
  if (SHOTS) page.on("console", (m) => m.type() === "error" && console.log(`[browser error] ${m.text()}`));
  const field = (label: string | RegExp) => page.getByLabel(label).filter({ visible: true });
  const owner = newPerson("dash");
  const orgName = `Dash Co ${Date.now().toString(36)}`;
  await page.goto("/register");
  await register(page, owner);
  await field("Organization name").fill(orgName);
  await page.getByRole("button", { name: "Create organization" }).click();

  // A new company: the overview, all zeros, a way to start, and later phases clearly marked.
  await expect(page.getByRole("heading", { level: 1, name: orgName })).toBeVisible();
  await expect(page.getByText("Your role: Organization Owner")).toBeVisible();
  await expect(page.getByText("1 member", { exact: true })).toBeVisible();
  const card = (label: string) => page.getByRole("listitem").filter({ hasText: label });
  await expect(card("Active clients")).toContainText("0");
  await expect(page.getByText("Nothing is overdue or due in the next 14 days.")).toBeVisible();
  const later = page.getByRole("region", { name: "Coming in later phases" });
  await expect(later).toContainText("Paying for plans and credits by card");
  await expect(later).not.toContainText("approvals"); // approvals are built and shown on the overview
  await expect(later).not.toContainText("AI employees"); // the AI team is live on the overview now
  await expect(page.getByRole("region", { name: "Working for you right now" })).toBeVisible();
  const menu = page.getByRole("navigation", { name: `${orgName} menu` });
  await expect(menu.getByRole("link", { name: "Overview" })).toHaveAttribute("aria-current", "page");

  // Start: a client, then a project for them due in 3 days, and an open request.
  await page.getByRole("link", { name: "Add a client" }).click();
  await field("Name").fill("Northwind Ltd");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page).toHaveURL(/\/clients$/);
  await menu.getByRole("link", { name: "Projects" }).click();
  await page.getByRole("link", { name: "New project" }).click();
  await field("Name").fill("Year-end accounts");
  await field("Client").selectOption({ label: "Northwind Ltd" });
  await field("Status").selectOption("active");
  await field("Due date").fill(utcDay(3));
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page).toHaveURL(/\/projects$/);
  await menu.getByRole("link", { name: "Service requests" }).click();
  await page.getByRole("link", { name: "New service request" }).click();
  await field("Title").fill("Payroll question");
  await field("Priority").selectOption("urgent");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page).toHaveURL(/\/requests$/);

  // Back on the overview, the numbers and lists match what was added.
  await menu.getByRole("link", { name: "Overview" }).click();
  await expect(card("Active clients")).toContainText("1");
  await expect(card("Open projects")).toContainText("1");
  await expect(card("Open service requests")).toContainText("1");
  await expect(page.getByRole("link", { name: "Add a client" })).toHaveCount(0);
  const due = page.getByRole("region", { name: "Due soon" });
  await expect(due).toContainText("Year-end accounts");
  await expect(due).toContainText("Due in 3 days");
  await expect(due).toContainText("Client: Northwind Ltd");
  const requests = page.getByRole("region", { name: "Open service requests" });
  await expect(requests).toContainText("Payroll question");
  await expect(requests).toContainText("Urgent");
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/dashboard-desktop.png`, fullPage: true });

  // Items open their own page; the trail's company name leads back to the overview.
  await due.getByRole("link", { name: "Year-end accounts" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Year-end accounts" })).toBeVisible();
  await page.getByRole("navigation", { name: "Breadcrumb" }).getByRole("link", { name: orgName }).click();
  await expect(page.getByRole("heading", { level: 1, name: orgName })).toBeVisible();

  // Phone: everything fits the screen width.
  await page.setViewportSize({ width: 375, height: 812 });
  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: orgName })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/dashboard-phone.png`, fullPage: true });
});
