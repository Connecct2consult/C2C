import { expect, test } from "@playwright/test";
import { enableMfa, logIn, logOut, newPerson, register } from "./helpers";

test("signed-out visitors are sent to login and returned afterwards", async ({ page }) => {
  await page.goto("/app");
  await expect(page).toHaveURL(/\/login\?next=%2Fapp$/);
});

test("login ignores off-site return addresses (open-redirect guard)", async ({ page }) => {
  const p = newPerson("redir");
  await page.goto("/register");
  await register(page, p);
  await expect(page).toHaveURL(/\/app$/);
  await logOut(page);
  await page.goto("/login?next=https%3A%2F%2Fevil.example%2Fsteal");
  await logIn(page, p);
  await expect(page).toHaveURL("http://localhost:3000/app");
});

test("owner creates an organisation, invites a new person, who signs up and joins with the right role", async ({
  page,
}) => {
  const owner = newPerson("owner");
  const stranger = newPerson("stranger");
  const invitee = newPerson("invitee");
  const orgName = `Playwright Co ${Date.now().toString(36)}`;

  // Owner signs up and creates an organisation.
  await page.goto("/register");
  await register(page, owner);
  await expect(page.getByRole("heading", { name: "Welcome" })).toBeVisible();
  await page.getByLabel("Organization name").filter({ visible: true }).fill(orgName);
  await page.getByRole("button", { name: "Create organization" }).click();
  await expect(page.getByRole("heading", { level: 1, name: orgName })).toBeVisible(); // lands on the company overview
  await page.getByRole("navigation", { name: `${orgName} menu` }).getByRole("link", { name: "Members" }).click();
  await expect(page.getByRole("heading", { name: "Members" })).toBeVisible();

  // Invites someone who has no account yet, as Finance Manager.
  await page.getByLabel("Email").filter({ visible: true }).fill(invitee.email);
  await page.getByLabel("Role").filter({ visible: true }).last().selectOption("finance_manager");
  await page.getByRole("button", { name: "Create invitation" }).click();
  const link = await page.getByLabel("Invitation link").filter({ visible: true }).inputValue();
  expect(link).toMatch(/\/invite\/[\w-]{40,}$/);
  await logOut(page);

  // A different signed-in person cannot use the link.
  await page.goto("/register");
  await register(page, stranger);
  await expect(page).toHaveURL(/\/app$/);
  await page.goto(link);
  await page.getByRole("button", { name: "Accept invitation" }).click();
  await expect(page.getByText(/for a different email/)).toBeVisible();
  await expect(page.getByText(`Signed in as ${stranger.email}.`)).toBeVisible();

  // They switch account from the invitation page and are asked to log in, keeping the invitation.
  await page.getByRole("button", { name: "Use a different account" }).click();
  await expect(page).toHaveURL(/\/login\?next=%2Finvite%2F/);

  // The invitee has no account yet: creates one instead of logging in, and comes back.
  await page.getByRole("link", { name: "Create an account" }).click();
  await expect(page).toHaveURL(/\/register\?next=/);
  await register(page, invitee);
  await expect(page).toHaveURL(new RegExp(link.replace(/^https?:\/\/[^/]+/, "") + "$"));
  await page.getByRole("button", { name: "Accept invitation" }).click();

  // Joined with the invited role; sees members read-only and no settings.
  await expect(page.getByRole("heading", { level: 1, name: orgName })).toBeVisible(); // lands on the company overview
  await page.getByRole("navigation", { name: `${orgName} menu` }).getByRole("link", { name: "Members" }).click();
  await expect(page.getByRole("heading", { name: "Members" })).toBeVisible();
  const rows = page.getByRole("row");
  await expect(rows.filter({ hasText: invitee.email })).toContainText("Finance Manager");
  await expect(rows.filter({ hasText: owner.email })).toContainText("Organization Owner");
  await expect(page.getByRole("heading", { name: "Invite a member" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Settings" })).toHaveCount(0);

  // The link is single-use.
  await page.goto(link);
  await page.getByRole("button", { name: "Accept invitation" }).click();
  await expect(page.getByText(/Invitation is invalid/)).toBeVisible();
});

test("owner renames and deletes an organisation", async ({ page }) => {
  const owner = newPerson("lifecycle");
  await page.goto("/register");
  await register(page, owner);
  await page.getByLabel("Organization name").filter({ visible: true }).fill("Lifecycle Co");
  await page.getByRole("button", { name: "Create organization" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Lifecycle Co" })).toBeVisible(); // lands on the company overview

  await page.getByRole("link", { name: "Settings" }).click();
  await expect(page.getByRole("heading", { name: "Organization settings" })).toBeVisible();
  await page.getByLabel("Organization name").filter({ visible: true }).fill("Lifecycle Renamed Co");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Organization renamed")).toBeVisible();

  // Deleting needs two-factor sign-in: the page says so instead of offering the button.
  await expect(page.getByRole("button", { name: "Delete organization" })).toHaveCount(0);
  await expect(page.getByText(/needs two-factor sign-in/)).toBeVisible();
  const settingsUrl = page.url();
  await enableMfa(page);
  await page.goto(settingsUrl);

  const confirm = page.getByLabel("Type Lifecycle Renamed Co to confirm").filter({ visible: true });
  await confirm.fill("not the name");
  await page.getByRole("button", { name: "Delete organization" }).click();
  await expect(page.getByText("does not match")).toBeVisible();
  await confirm.fill("Lifecycle Renamed Co");
  await page.getByRole("button", { name: "Delete organization" }).click();
  await expect(page).toHaveURL(/\/app$/);
  // Only the visible page counts: Next.js keeps the previous page hidden in memory.
  await expect(page.getByRole("complementary")).toContainText("No organization yet."); // the side menu
  await expect(page.getByText("Lifecycle Renamed Co").filter({ visible: true })).toHaveCount(0);
});
