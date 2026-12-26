import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { markMadeUpData, newPerson, register } from "./helpers";

const SHOTS = process.env.E2E_SCREENSHOT_DIR; // set locally to keep screenshots for a visual check

test("a company adds, finds, opens, restricts and deletes a file; nobody else can reach it", async ({ page, browser }) => {
  test.setTimeout(180_000);
  const orgName = `Files Co ${Date.now().toString(36)}`;
  await page.goto("/register");
  await register(page, newPerson("files-owner"));
  await page.getByLabel("Organization name").filter({ visible: true }).fill(orgName);
  await page.getByRole("button", { name: "Create organization" }).click();
  await expect(page.getByRole("heading", { level: 1, name: orgName })).toBeVisible();
  const orgId = page.url().match(/orgs\/([0-9a-f-]{36})/)![1];
  const filesUrl = `/app/orgs/${orgId}/files`;

  // A real client cannot add files until virus scanning is running.
  await page.getByRole("navigation", { name: `${orgName} menu` }).getByRole("link", { name: "Files" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Files" })).toBeVisible();
  await expect(page.getByText(/opens for your company once virus scanning is running/)).toBeVisible();
  await expect(page.getByLabel("Choose files")).toHaveCount(0);

  markMadeUpData(orgId);
  await page.goto(filesUrl);
  const text = "Leave policy: 25 days a year, agreed in Zürich.";
  await page.getByLabel("Choose files").setInputFiles([
    { name: "Leave policy ü.txt", mimeType: "text/plain", buffer: Buffer.from(text) },
    { name: "costs.csv", mimeType: "text/csv", buffer: Buffer.from("item,amount\nTea,4\n") },
    { name: "program.exe", mimeType: "application/octet-stream", buffer: Buffer.from("MZ") },
    { name: "fake.pdf", mimeType: "application/pdf", buffer: Buffer.from("<html>") },
  ]);
  await page.getByLabel("Folder (optional)").fill("HR");
  await page.getByRole("button", { name: "Add files now" }).click();
  const results = page.getByRole("list", { name: "Result for each file" });
  await expect(results.getByText("Leave policy ü.txt: added")).toBeVisible({ timeout: 60_000 });
  await expect(results.getByText("costs.csv: added")).toBeVisible({ timeout: 30_000 });
  await expect(results.getByText(/program\.exe: not added\. Only PDF/)).toBeVisible();
  await expect(results.getByText(/fake\.pdf: not added\. The file is damaged/)).toBeVisible({ timeout: 30_000 });
  const row = page.getByRole("row").filter({ hasText: "Leave policy ü.txt" });
  await expect(row).toContainText("Not scanned for viruses");
  await expect(row).toContainText("HR");
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/files.png`, fullPage: true });

  // The download is exactly the file that was added.
  const [download] = await Promise.all([page.waitForEvent("download"), row.getByRole("link", { name: /^Download/ }).click()]);
  expect(download.suggestedFilename()).toBe("Leave policy ü.txt");
  expect(readFileSync(await download.path(), "utf-8")).toBe(text);

  // Searching inside files finds the text and says which file it is in.
  await page.getByLabel("Search inside files").fill("How many days of leave a year?");
  await page.getByRole("button", { name: "Find in files" }).click();
  const found = page.getByRole("list", { name: "Found in your files" });
  await expect(found.getByRole("link", { name: "Leave policy ü.txt" })).toBeVisible();
  await expect(found).toContainText("25 days a year");

  await page.getByLabel("Search by name").fill("POLICY");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(page).toHaveURL(/q=POLICY/);
  await expect(page.getByRole("row")).toHaveCount(2); // the heading and one file
  await page.getByRole("link", { name: "Leave policy ü.txt", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Leave policy ü.txt" })).toBeVisible();
  await expect(page.getByText(text)).toBeVisible();
  await page.getByLabel("Folder (optional)").filter({ visible: true }).fill("Policies");
  await page.getByLabel(/Only owners, administrators/).filter({ visible: true }).check();
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Saved.")).toBeVisible();
  await expect(page.getByText("Managers only").filter({ visible: true })).toBeVisible();

  // A new version replaces the text; the earlier one is listed.
  const newer = "Leave policy: 28 days a year from 2027.";
  await page.getByLabel("Choose the new version").setInputFiles({ name: "new.txt", mimeType: "text/plain", buffer: Buffer.from(newer) });
  await page.getByRole("button", { name: "Upload new version" }).click();
  await expect(page.getByText("Saved as the newest version.")).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText(newer)).toBeVisible();
  await expect(page.getByRole("heading", { name: "Earlier versions" })).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/file.png`, fullPage: true });
  const fileUrl = page.url();

  // Someone signed out, and someone from another company, get nothing.
  const context = await browser.newContext();
  try {
    const stranger = await context.newPage();
    await stranger.goto(`${fileUrl}/download`);
    await expect(stranger).toHaveURL(/\/login/);
    await stranger.goto("/register");
    await register(stranger, newPerson("files-stranger"));
    await expect(stranger).toHaveURL(/\/app$/);
    const status = (path: string) => stranger.evaluate(async (p) => (await fetch(p)).status, path);
    expect(await status(`${new URL(fileUrl).pathname}/download`)).toBe(404);
    const upload = await stranger.evaluate(
      async (p) => (await fetch(p, { method: "POST", body: "x", headers: { "X-File-Name": "x.txt" } })).status,
      `${filesUrl}/upload`,
    );
    expect(upload).toBe(404);
  } finally {
    await context.close();
  }

  // On a phone the page itself never scrolls sideways.
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto(filesUrl);
  await expect(page.getByRole("heading", { level: 1, name: "Files" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);

  await page.goto(fileUrl);
  await page.getByLabel("I want to delete this file").check();
  await page.getByRole("button", { name: "Delete file" }).click();
  await expect(page).toHaveURL(new RegExp(`${filesUrl}$`));
  await expect(page.getByRole("link", { name: "costs.csv", exact: true })).toBeVisible();
  await expect(page.getByRole("row").filter({ hasText: "Leave policy ü.txt" })).toHaveCount(0);
});
