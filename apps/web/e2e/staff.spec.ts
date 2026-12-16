import { expect, type Page, test } from "@playwright/test";
import { enableMfa, logOut, newPerson, register, setStaffRole } from "./helpers";

/** Pages stream, so a hidden page still answers 200; what the person sees is the not-found screen. */
async function expectNotFound(page: Page, url: string) {
  await page.goto(url);
  await expect(page.getByRole("heading", { name: "This page could not be found." })).toBeVisible();
}

test("C2C staff see client organisations (metadata only) and their own activity log, never client data", async ({ page }) => {
  // A client creates an organisation.
  const client = newPerson("client");
  const orgName = `Hidden Books ${Date.now().toString(36)}`;
  await page.goto("/register");
  await register(page, client);
  await page.getByLabel("Organization name").filter({ visible: true }).fill(orgName);
  await page.getByRole("button", { name: "Create organization" }).click();
  await expect(page.getByRole("heading", { level: 1, name: orgName })).toBeVisible(); // lands on the company overview
  const clientMembersUrl = page.url();
  // Clients have no staff area.
  await expect(page.getByRole("navigation", { name: "C2C staff" })).toHaveCount(0);
  await expectNotFound(page, "/app/platform");
  await page.goto("/app");
  await logOut(page);

  // A new C2C employee signs up and is given a staff role by the operator.
  const staff = newPerson("staff");
  await page.goto("/register");
  await register(page, staff);
  await expect(page).toHaveURL(/\/app$/);
  setStaffRole(staff.email, "internal_employee");
  try {
    await page.goto("/app/platform");
    const nav = page.getByRole("navigation", { name: "C2C staff" });
    await expect(nav.getByRole("link", { name: "Client organizations" })).toBeVisible();
    await expect(nav.getByRole("link", { name: "Staff activity" })).toHaveCount(0); // employees can't read the log
    await expect(page.getByText("Your staff role: Internal Employee")).toBeVisible();
    await expect(page.getByText("See the list of client organizations (no business data)")).toBeVisible();

    // Without two-factor sign-in the client list stays closed.
    await nav.getByRole("link", { name: "Client organizations" }).click();
    await expect(page.getByText(/Staff tools need two-factor sign-in/).filter({ visible: true })).toBeVisible();
    await expect(page.getByRole("table")).toHaveCount(0);

    await enableMfa(page);
    await page.goto("/app/platform/orgs");
    const row = page.getByRole("row").filter({ hasText: orgName });
    await expect(row).toContainText("Active");
    await expect(row.getByRole("cell").nth(2)).toHaveText("1");

    // Staff are not members: the client's own pages stay closed to them.
    await expectNotFound(page, clientMembersUrl);
    await expectNotFound(page, "/app/platform/audit");

    // Promoted to platform administrator: the staff activity log appears and records what happened.
    setStaffRole(staff.email, "platform_admin");
    await page.goto("/app/platform/audit");
    await expect(page.getByRole("heading", { name: "Staff activity" })).toBeVisible();
    const rows = page.getByRole("row");
    await expect(rows.filter({ hasText: "Opened client list" }).filter({ hasText: staff.email }).first()).toBeVisible();
    await expect(page.getByText("platform.", { exact: false }).filter({ visible: true })).toHaveCount(0); // every event has a plain label
    await expect(rows.filter({ hasText: "Staff role given" }).filter({ hasText: `${staff.email} → Platform Administrator` })).toContainText(
      "Operator (command line)",
    );
    await expect(page.getByText(orgName).filter({ visible: true })).toHaveCount(0); // no client names or activity in the staff log
  } finally {
    setStaffRole(staff.email, null);
  }
});
