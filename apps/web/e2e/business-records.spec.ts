import { expect, test } from "@playwright/test";
import { newPerson, register } from "./helpers";

const SHOTS = process.env.E2E_SCREENSHOT_DIR; // set locally to keep screenshots for a visual check

test("an owner adds, finds, edits and deletes business records", async ({ page }) => {
  if (SHOTS) page.on("console", (m) => m.type() === "error" && console.log(`[browser error] ${m.text()}`));
  // Next.js keeps the previous page mounted but hidden: only the visible field counts.
  const field = (label: string | RegExp) => page.getByLabel(label).filter({ visible: true });
  const owner = newPerson("records");
  const orgName = `Records Co ${Date.now().toString(36)}`;
  await page.goto("/register");
  await register(page, owner);
  await field("Organization name").fill(orgName);
  await page.getByRole("button", { name: "Create organization" }).click();
  await expect(page.getByRole("heading", { level: 1, name: orgName })).toBeVisible(); // lands on the company overview
  const menu = page.getByRole("navigation", { name: `${orgName} menu` });

  // Clients: empty list, form problems shown next to the field, then two clients.
  await menu.getByRole("link", { name: "Clients" }).click();
  await expect(page.getByText("No clients yet.")).toBeVisible();
  await page.getByRole("link", { name: "New client" }).click();
  await field("Email").fill("not-an-email");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByText("Please fill this in.")).toBeVisible();
  await expect(page.getByText("Enter an email address like name@company.com.")).toBeVisible();
  await field("Name").fill("Northwind Ltd");
  await field("Email").fill("ops@example.com");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page).toHaveURL(/\/clients$/);
  await page.getByRole("link", { name: "New client" }).click();
  await field("Name").fill("Contoso");
  await field("Status").selectOption("lead");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByText("2 records")).toBeVisible();

  // Search and filter.
  await page.getByRole("searchbox", { name: "Search", exact: true }).filter({ visible: true }).fill("north");
  await page.getByRole("button", { name: "Apply" }).click();
  await expect(page.getByText("1 record", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Northwind Ltd" })).toBeVisible();
  await page.getByRole("link", { name: "Clear" }).click();
  await expect(page).toHaveURL(/\/clients$/);
  await expect(page.getByRole("searchbox", { name: "Search", exact: true }).filter({ visible: true })).toHaveValue("");
  await page.getByRole("search").getByLabel("Status").selectOption("lead");
  await page.getByRole("button", { name: "Apply" }).click();
  await expect(page.getByRole("link", { name: "Contoso" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Northwind Ltd" })).toHaveCount(0);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/records-list.png` });

  // A project for a client, with a deliverable.
  await menu.getByRole("link", { name: "Projects" }).click();
  await page.getByRole("link", { name: "New project" }).click();
  await field("Name").fill("Year-end accounts");
  await field("Client").selectOption({ label: "Northwind Ltd" });
  await field("Status").selectOption("active");
  await field("Due date").fill("2027-01-31");
  await page.getByRole("button", { name: "Create" }).click();
  const row = page.getByRole("row", { name: /Year-end accounts/ });
  await expect(row).toContainText("Northwind Ltd");
  await expect(row).toContainText("Active");
  await menu.getByRole("link", { name: "Deliverables" }).click();
  await page.getByRole("link", { name: "New deliverable" }).click();
  await field("Title").fill("Accounts pack");
  await field("Project").selectOption({ label: "Year-end accounts" });
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByRole("row", { name: /Accounts pack/ })).toContainText("Year-end accounts");

  // Edit: the trail shows where you are; saving keeps you on the page.
  await menu.getByRole("link", { name: "Projects" }).click();
  await page.getByRole("link", { name: "Year-end accounts" }).click();
  await expect(page.getByRole("navigation", { name: "Breadcrumb" })).toContainText("Details");
  await field("Status").selectOption("on_hold");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Saved.")).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/records-edit.png`, fullPage: true });

  // Delete needs the tick; a project with a deliverable is refused with a clear reason.
  const del = page.getByRole("button", { name: "Delete" });
  await expect(del).toBeDisabled();
  await field(/Yes, delete this project/).check();
  await del.click();
  await expect(page.getByText("Delete or move this project's deliverables first")).toBeVisible();

  // Phone: the list fits the screen.
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto(page.url().replace(/\/projects\/.*$/, "/projects"));
  await expect(page.getByRole("heading", { name: "Projects" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/records-phone.png`, fullPage: true });
});
