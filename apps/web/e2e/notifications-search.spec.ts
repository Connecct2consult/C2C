import { expect, test } from "@playwright/test";
import { logIn, logOut, newPerson, register } from "./helpers";

const SHOTS = process.env.E2E_SCREENSHOT_DIR; // set locally to keep screenshots for a visual check

test("members are notified about requests, manage their notifications, and search only their own records", async ({
  page,
}) => {
  test.setTimeout(120_000); // three sign-ups, two log-ins and an invitation: longer than most tests
  const field = (label: string | RegExp) => page.getByLabel(label).filter({ visible: true });
  const tag = Date.now().toString(36);
  const owner = newPerson("notify-owner");
  const member = newPerson("notify-member");
  const stranger = newPerson("notify-stranger");
  const orgName = `Notify Co ${tag}`;
  const title = `Payroll review ${tag}`;

  // Owner creates an organisation and invites a standard employee.
  await page.goto("/register");
  await register(page, owner);
  await field("Organization name").fill(orgName);
  await page.getByRole("button", { name: "Create organization" }).click();
  await expect(page.getByRole("heading", { level: 1, name: orgName })).toBeVisible();
  const menu = page.getByRole("navigation", { name: `${orgName} menu` });
  await menu.getByRole("link", { name: "Members" }).click();
  await field("Email").fill(member.email);
  await page.getByLabel("Role").filter({ visible: true }).last().selectOption("standard_employee");
  await page.getByRole("button", { name: "Create invitation" }).click();
  const link = await field("Invitation link").inputValue();
  await logOut(page);

  // The member joins and submits a service request.
  await page.goto("/register");
  await register(page, member);
  await expect(page).toHaveURL(/\/app$/);
  await page.goto(link);
  await page.getByRole("button", { name: "Accept invitation" }).click();
  await expect(page.getByRole("heading", { level: 1, name: orgName })).toBeVisible();
  await menu.getByRole("link", { name: "Service requests" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Service requests" })).toBeVisible();
  await page.getByRole("link", { name: "New service request" }).click();
  await field("Title").fill(title);
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByRole("row", { name: new RegExp(title) })).toBeVisible();
  // Nobody is told about their own action.
  await expect(page.getByRole("link", { name: "Notifications, none unread" })).toBeVisible();
  await logOut(page);

  // The owner sees the bell count and opens the notification, which goes to the request.
  await logIn(page, owner);
  await expect(page).toHaveURL(/\/app/);
  const bell = page.getByRole("link", { name: "Notifications, 1 unread" });
  await expect(bell).toBeVisible();
  await bell.click();
  await expect(page.getByRole("heading", { level: 1, name: "Notifications" })).toBeVisible();
  const item = page.getByRole("listitem").filter({ hasText: `New service request: ${title}` });
  await expect(item).toContainText(orgName);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/notifications.png`, fullPage: true });
  await item.getByRole("button", { name: "Open" }).click();
  await expect(page).toHaveURL(/\/requests\/[\w-]+$/);
  await expect(page.getByRole("link", { name: "Notifications, none unread" })).toBeVisible();

  // Changing the status tells the person who submitted it.
  await field("Status").selectOption("in_progress");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Saved.")).toBeVisible();

  // Settings: switching a kind off is kept.
  await page.goto("/app/notifications");
  const newRequests = field("New service requests");
  await expect(newRequests).toBeChecked();
  await newRequests.uncheck();
  await page.getByRole("button", { name: "Save settings" }).click();
  await expect(page.getByText("Settings saved.")).toBeVisible();
  await page.reload();
  await expect(field("New service requests")).not.toBeChecked();

  // Header search finds the request in the owner's organisation.
  const search = page.getByRole("searchbox", { name: "Search records" }).filter({ visible: true });
  await search.fill(title);
  await search.press("Enter");
  await expect(page.getByRole("status").filter({ hasText: `Results for “${title}”` })).toBeVisible();
  await expect(page.getByRole("link", { name: title })).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/search.png`, fullPage: true });
  await logOut(page);

  // The member was told about the status change, and marks everything read.
  await logIn(page, member);
  await expect(page).toHaveURL(/\/app/);
  await page.getByRole("link", { name: "Notifications, 1 unread" }).click();
  await expect(page.getByRole("listitem").filter({ hasText: `Your request “${title}” is now In progress` })).toBeVisible();
  await page.getByRole("button", { name: "Mark all as read" }).click();
  await expect(page.getByText("Nothing unread")).toBeVisible();

  // Phone: the page fits the screen.
  await page.setViewportSize({ width: 375, height: 812 });
  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: "Notifications" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Notifications, none unread" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/notifications-phone.png`, fullPage: true });
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: "Notifications" })).toBeVisible();
  await logOut(page);

  // Someone in another organisation cannot find it.
  await page.goto("/register");
  await register(page, stranger);
  await expect(page).toHaveURL(/\/app$/);
  await field("Organization name").fill(`Other Co ${tag}`);
  await page.getByRole("button", { name: "Create organization" }).click();
  await page.goto(`/app/search?q=${encodeURIComponent(title)}`);
  await expect(page.getByText(`Nothing found for “${title}”.`)).toBeVisible();
});
